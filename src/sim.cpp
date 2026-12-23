#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <string>
using std::clamp;
constexpr double PI = 3.14159265358979, G = 9.81, RHO = 1.225, DT = 0.0025;
constexpr double MASS = 3.2, DISK = 0.454, CDA = 0.045, MOTOR_LAG = 0.05;
constexpr double CAPACITY_AH = 10.0, R_BATT = 0.03;

struct V { double x = 0, y = 0, z = 0; };

struct Normal {
  bool have = false; double spare = 0;
  static double canonical(std::mt19937& r) {
    double lo = (double)r(), hi = (double)r();
    return (lo + hi * 4294967296.0) / 18446744073709551616.0;
  }
  double operator()(std::mt19937& r) {
    if (have) { have = false; return spare; }
    double x, y, q;
    do { x = 2 * canonical(r) - 1; y = 2 * canonical(r) - 1; q = x * x + y * y; } while (q > 1 || q == 0);
    double m = std::sqrt(-2 * std::log(q) / q);
    spare = x * m; have = true; return y * m;
  }
};

struct Sim {
  std::mt19937 rng; Normal n;
  V p, v, bias, gust; double wind;
  double roll = 0, pitch = 0, pr = 0, qr = 0, tr = 0, tp = 0, thrust = 0;
  double ir = 0, ip = 0; V vi;
  double used = 0, volts = 25.2, amps = 0, t = 0; int k = 0;
  bool link = true;
  Sim(double w, unsigned s) : rng(s), wind(w) {}

  double ou(double x, double sigma, double tau) {
    return x + (-x / tau) * DT + sigma * std::sqrt(2 * DT / tau) * n(rng);
  }
  V estimate() const { return {p.x + bias.x, p.y + bias.y, p.z + bias.z}; }

  void step(V sp, V vff, const char* mode, double vmax, bool fixed = false, double rs = 0, double ps = 0) {
    bias = {ou(bias.x, .15, 60), ou(bias.y, .15, 60), ou(bias.z, .10, 60)};
    double turb = 0.15 * wind;
    gust = {ou(gust.x, turb, 3), ou(gust.y, turb, 3), ou(gust.z, .4 * turb, 1.5)};
    V air{gust.x + wind, gust.y, gust.z};

    V e = estimate();
    auto lim = [](double a, double m) { return clamp(a, -m, m); };
    double vx = 0.95 * (sp.x - e.x) + vff.x, vy = 0.95 * (sp.y - e.y) + vff.y;
    double s = std::hypot(vx, vy); if (s > vmax) { vx *= vmax / s; vy *= vmax / s; }
    double vz = lim(1.0 * (sp.z - e.z) + vff.z, 2.5);
    V ev{vx - v.x, vy - v.y, vz - v.z};
    vi.x = lim(vi.x + 0.6 * ev.x * DT, 6); vi.y = lim(vi.y + 0.6 * ev.y * DT, 6); vi.z = lim(vi.z + 1.0 * ev.z * DT, 4);
    double ax = lim(2.2 * ev.x + vi.x, 6), ay = lim(2.2 * ev.y + vi.y, 6), az = lim(3.5 * ev.z + vi.z, 4);
    if (!fixed) { ps = std::atan2(ax, G); rs = -std::atan2(ay, G); }
    ps = lim(ps, .52); rs = lim(rs, .52);
    double tcmd = MASS * (G + az) / (std::cos(roll) * std::cos(pitch));
    tcmd = clamp(tcmd, 5.0, 62.0);

    double er = lim(7.0 * (rs - roll), 3.5) - pr, ep = lim(7.0 * (ps - pitch), 3.5) - qr;
    ir = lim(ir + 8 * er * DT, 10); ip = lim(ip + 8 * ep * DT, 10);
    double cr = lim(17 * er + ir, 60), cp = lim(17 * ep + ip, 60);
    tr += (cr - tr) * DT / MOTOR_LAG; tp += (cp - tp) * DT / MOTOR_LAG;
    thrust += (tcmd - thrust) * DT / MOTOR_LAG;
    pr += (tr - 0.4 * pr + 0.25 * gust.y * n(rng)) * DT; qr += (tp - 0.4 * qr + 0.25 * gust.x * n(rng)) * DT;
    roll += pr * DT; pitch += qr * DT;

    V rel{v.x - air.x, v.y - air.y, v.z - air.z};
    double sp3 = std::sqrt(rel.x * rel.x + rel.y * rel.y + rel.z * rel.z), d = 0.5 * RHO * CDA * sp3;
    v.x += (thrust / MASS * std::sin(pitch) * std::cos(roll) - d * rel.x / MASS) * DT;
    v.y += (-thrust / MASS * std::sin(roll) - d * rel.y / MASS) * DT;
    v.z += (thrust / MASS * std::cos(roll) * std::cos(pitch) - G - d * rel.z / MASS) * DT;
    p.x += v.x * DT; p.y += v.y * DT; p.z += v.z * DT;
    if (p.z < 0) { p.z = 0; v = {}; }

    double hs = std::hypot(rel.x, rel.y), vh2 = thrust / (2 * RHO * DISK);
    double w = std::sqrt(std::sqrt(hs * hs * hs * hs / 4 + vh2 * vh2) - hs * hs / 2);
    double mech = 1.15 * thrust * w + 38 * (1 + 4.65 * std::pow(hs / 95, 2)) + d * sp3 * sp3;
    double elec = mech / 0.68 + 15;
    double soc = 1 - used / CAPACITY_AH;
    double ocv = 6 * (3.45 + 0.60 * soc + 0.15 * std::pow(soc, 8) - 0.35 * std::exp(-22 * soc));
    amps = (ocv - std::sqrt(std::max(0.0, ocv * ocv - 4 * R_BATT * elec))) / (2 * R_BATT);
    volts = ocv - amps * R_BATT; used += amps * DT / 3600;

    if (k++ % 8 == 0) {
      e = estimate();
      double noise[10]; for (double& x : noise) x = n(rng);
      printf("%.2f,%s,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.4f,%.2f,%.2f,%.3f,%.3f,%.3f\n",
        t, mode, link, sp.x, sp.y, sp.z, e.x + .02 * noise[9], e.y + .02 * noise[8], e.z + .03 * noise[7],
        v.x + .05 * noise[6], v.y + .05 * noise[5], v.z + .05 * noise[4], rs * 57.29578, ps * 57.29578,
        roll * 57.29578 + .1 * noise[3], pitch * 57.29578 + .1 * noise[2], volts + .02 * noise[1], amps + .15 * noise[0],
        used, air.x, air.y, p.x, p.y, p.z);
    }
    t += DT;
  }
  void hold(V sp, double sec, const char* m) { for (int i = 0; i < sec / DT; ++i) step(sp, {}, m, 8); }
  V line(V a, V b, double speed, const char* m) {
    double L = std::hypot(b.x - a.x, b.y - a.y, b.z - a.z), s = 0, u = 0;
    if (L < 1e-6) return b;
    V d{(b.x - a.x) / L, (b.y - a.y) / L, (b.z - a.z) / L};
    while (s < L - 1e-3) {
      u = std::min({speed, u + 2 * DT, std::sqrt(2 * 2.0 * (L - s)) + .02}); s += u * DT;
      step({a.x + d.x * s, a.y + d.y * s, a.z + d.z * s}, {d.x * u, d.y * u, d.z * u}, m, speed + 6);
    }
    return b;
  }
  void takeoff(double h) { line({0, 0, 0}, {0, 0, h}, 2, "TAKEOFF"); hold({0, 0, h}, 8, "SETTLE"); }
};

int main(int argc, char** argv) {
  if (argc != 4) { fprintf(stderr, "usage: sim CARD MEAN_WIND SEED\n"); return 2; }
  std::string card = argv[1]; Sim s(atof(argv[2]), (unsigned)atoi(argv[3]));
  puts("t,mode,link,sp_x,sp_y,sp_z,x,y,z,vx,vy,vz,roll_sp,pitch_sp,roll,pitch,volts,amps,used_ah,wind_x,wind_y,true_x,true_y,true_z");
  if (card == "hover") { s.takeoff(40); s.hold({0, 0, 40}, 180, "HOVER"); }
  else if (card == "steps") {
    s.takeoff(50);
    for (int i = 0; i < 10; ++i) for (int axis = 0; axis < 2; ++axis) for (int sg : {1, -1}) {
      s.hold({0, 0, 50}, 8, "SETTLE"); s.vi.z = 0;
      const char* m = axis ? "STEP_PITCH" : "STEP_ROLL"; double a = sg * 15 / 57.29578;
      double r0 = axis ? 0 : a, p0 = axis ? a : 0;
      for (int k = 0; k < 1.2 / DT; ++k) s.step(s.estimate().z > 0 ? V{s.p.x, s.p.y, 50} : V{}, {}, m, 8, true, r0, p0);
    }
  } else if (card == "speeds") {
    s.takeoff(50); V a{0, 0, 50};
    for (int sp = 2; sp <= 16; sp += 2) {
      std::string m = "LEG_" + std::to_string(sp); V b{std::max(120.0, sp * 25.0), 0, 50};
      s.line(a, b, sp, m.c_str()); s.hold(b, 4, "TURN"); s.line(b, a, sp, m.c_str()); s.hold(a, 4, "TURN");
    }
  } else if (card == "survey") {
    s.takeoff(50); V at{0, 0, 50};
    for (int i = 0; i < 6; ++i) {
      V a{i * 25.0, i % 2 ? 200.0 : 0.0, 50}, b{i * 25.0, i % 2 ? 0.0 : 200.0, 50};
      s.line(at, a, 5, "TRANSIT"); s.line(a, b, 10, "SURVEY"); at = b;
    }
  } else if (card == "endurance") {
    s.takeoff(40);
    while (s.used < 0.8 * CAPACITY_AH) s.hold({0, 0, 40}, 1, "HOVER");
  } else if (card == "linkloss") {
    s.takeoff(40); V a = s.line({0, 0, 40}, {150, 120, 40}, 8, "MISSION");
    s.link = false; V b{200, 160, 40}; double t0 = s.t;
    double check = .5 * Normal::canonical(s.rng);
    V d{.78087, .62470, 0}; double u = 0; (void)b; V sp = a;
    while (s.t - t0 < 2.0 + check) { u = std::min(8.0, u + 2 * DT); sp.x += d.x * u * DT; sp.y += d.y * u * DT; s.step(sp, {d.x * u, d.y * u, 0}, "MISSION", 14); }
    V up{sp.x, sp.y, 60}; s.line(sp, up, 2, "RTH_CLIMB"); s.line(up, {0, 0, 60}, 8, "RTH_CRUISE"); s.hold({0, 0, 60}, 3, "RTH_CRUISE");
    s.line({0, 0, 60}, {0, 0, 5}, 2, "RTH_DESCENT");
    double z = 5; while (s.p.z > 0.02) { z -= .5 * DT; s.step({0, 0, z}, {0, 0, -.5}, "RTH_LAND", 8); }
    for (int i = 0; i < 80; ++i) { s.k = 0; s.t += .02 - DT; s.v = {}; s.p.z = 0; s.step({s.p.x, s.p.y, 0}, {}, "LANDED", 0); }
  } else { fprintf(stderr, "unknown card\n"); return 2; }
}
