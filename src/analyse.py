"""Turns flight logs into measurements, verdicts and charts. Uses only what a real log would hold;
columns true_* stand in for two things that need outside equipment: a reference position to judge
the logged one by, and a tape measure at touchdown."""
import glob
import json
import os
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.alpha': .25, 'figure.dpi': 140})
BLUE, RED, GREY = '#2a6fdb', '#c8372d', '#6b7280'
WIND = float(sys.argv[1]) if len(sys.argv) > 1 else 8.0
REQ = json.load(open('criteria.json', encoding='utf-8'))
load = lambda name: pd.read_csv(f'logs/{name}.csv')
m = {}
extra = {}

def check(d, name):
    """Data quality first: a gap or a frozen channel would make every number below worthless."""
    dt = np.diff(d.t)
    return {'flight': name, 'rows': len(d), 'minutes': round((d.t.iloc[-1] - d.t.iloc[0]) / 60, 1),
            'worst_gap_s': round(float(dt.max()), 3), 'missing': int(d.isna().sum().sum())}

quality = [check(pd.read_csv(f), os.path.basename(f)[:-4]) for f in sorted(glob.glob('logs/*.csv'))]

hov = {}
for w, f in ((3, 'FT01_hover'), (WIND, 'FT02_hover')):
    d = load(f); d = d[d['mode'] == 'HOVER']
    e = np.hypot(d.x - d.sp_x, d.y - d.sp_y); tr = np.hypot(d.true_x - d.sp_x, d.true_y - d.sp_y)
    hov[w] = (d, e)
    extra[f'hover_{w:g}'] = {'p95_m': np.percentile(e, 95), 'max_m': e.max(), 'p95_true_m': np.percentile(tr, 95)}
m['R1'] = extra[f'hover_{WIND:g}']['p95_m']

d = load('FT03_steps'); rises, overs, traces = [], [], {'roll': [], 'pitch': []}
seg = (d['mode'] != d['mode'].shift()).cumsum()
for _, g in d.groupby(seg):
    if not g['mode'].iloc[0].startswith('STEP'): continue
    ax = g['mode'].iloc[0][5:].lower(); sp = g[ax + '_sp'].iloc[0]
    y = g[ax].to_numpy() / sp; t = (g.t - g.t.iloc[0]).to_numpy()
    y0 = y[0]; y = (y - y0) / (1 - y0)
    t10, t90 = (np.interp(q, y[:np.argmax(y > .95) + 1], t[:np.argmax(y > .95) + 1]) for q in (.1, .9))
    rises.append(t90 - t10); overs.append(100 * (y.max() - 1)); traces[ax].append((t, y))
m['R2a'] = np.mean(rises); m['R2b'] = max(overs)
extra['steps'] = {'n': len(rises), 'rise_sd_s': np.std(rises, ddof=1), 'overshoot_mean_pct': np.mean(overs)}

d = load('FT04_speeds'); rows = []; worst_h = 0
for sp in range(2, 17, 2):
    g = d[d['mode'] == f'LEG_{sp}']; steady = g[np.abs(np.abs(g.vx) - sp) < .6]
    p = steady.volts * steady.amps
    out, back = p[steady.vx > 0].mean(), p[steady.vx < 0].mean()
    h = np.abs(g.z - g.sp_z).max(); worst_h = max(worst_h, h)
    rows.append({'speed': sp, 'downwind_w': out, 'upwind_w': back, 'power_w': (out + back) / 2,
                 'wh_per_km': (out + back) / 2 / 3.6 / sp, 'height_err_m': h})
sweep = pd.DataFrame(rows); m['R4'] = worst_h
sweep.to_csv('out/speed_sweep.csv', index=False)
extra['best_endurance_speed'] = float(sweep.speed[sweep.power_w.idxmin()])
extra['best_range_speed'] = float(sweep.speed[sweep.wh_per_km.idxmin()])

d = load('FT05_survey'); g = d[d['mode'] == 'SURVEY']; line = (g.sp_x / 25).round() * 25
ct = (g.x - line); m['R3'] = np.percentile(np.abs(ct), 95)
extra['survey'] = {'max_m': np.abs(ct).max(), 'mean_signed_m': ct.mean()}
sv = d

d = load('FT06_endurance'); g = d[d['mode'] == 'HOVER']
m['R5'] = (d.t.iloc[-1] - d.t.iloc[0]) / 60
extra['endurance'] = {'mean_w': (g.volts * g.amps).mean(), 'end_volts': g.volts.iloc[-50:].mean(), 'used_ah': d.used_ah.iloc[-1]}
en = d

rt, td, runs = [], [], []
for f in sorted(glob.glob('logs/FT07*.csv')):
    d = pd.read_csv(f); lost = d.t[d.link == 0].iloc[0]; start = d.t[d['mode'] == 'RTH_CLIMB'].iloc[0]
    land = d[d['mode'] == 'LANDED'].iloc[-1]
    rt.append(start - lost); td.append(np.hypot(land.true_x, land.true_y)); runs.append(d)
m['R6a'], m['R6b'] = max(rt), max(td)
extra['linkloss'] = {'react_s': [round(x, 2) for x in rt], 'touchdown_m': [round(x, 2) for x in td]}

table = []
for k, r in REQ.items():
    if k[0] == '_': continue
    if k == 'R1': r['text'] = f'Hold position in a mean wind of {WIND:g} m/s'
    ok = m[k] <= r['limit'] if r['sense'] == 'max' else m[k] >= r['limit']
    table.append({'id': k, 'requirement': r['text'], 'metric': r['metric'], 'limit': r['limit'], 'unit': r['unit'],
                  'measured': round(float(m[k]), 2), 'verdict': 'PASS' if ok else 'FAIL'})
json.dump({'results': table, 'extra': extra, 'quality': quality}, open('out/results.json', 'w'), indent=1, default=float)
for r in table:
    print(f"{r['verdict']}  {r['id']:4} {r['measured']:7.2f} {r['unit']:4} (limit {r['limit']:g})  {r['requirement']}")
failed = sum(r['verdict'] == 'FAIL' for r in table)
print(f'\n{len(table) - failed} of {len(table)} criteria passed. Charts and results.json are in the out folder.')

def save(fig, n): fig.savefig(f'out/{n}.png', bbox_inches='tight'); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
for w, c in ((WIND, BLUE), (3, GREY)):
    d, e = hov[w]; ax[0].plot(d.x - d.sp_x, d.y - d.sp_y, color=c, lw=.7, label=f'{w:g} m/s wind')
    s = np.sort(e); ax[1].plot(s, np.linspace(0, 100, len(s)), color=c, lw=2, label=f'{w:g} m/s wind')
c = plt.Circle((0, 0), .5, fill=False, color=RED, ls='--'); ax[0].add_patch(c)
edge = max(.8, 1.1 * hov[WIND][1].max())
ax[0].set(xlim=(-edge, edge), ylim=(-edge, edge), aspect='equal', xlabel='east error (m)', ylabel='north error (m)', title='Position error in the hover')
ax[1].axvline(.5, color=RED, ls='--'); ax[1].axhline(95, color=GREY, lw=.8, ls=':'); ax[1].text(.505, 10, 'limit', color=RED)
ax[1].set(xlabel='horizontal error (m)', ylabel='% of time below', title='Share of time within an error', xlim=(0, None)); ax[1].legend(frameon=False)
save(fig, 'hover')

fig, ax = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for a, k in zip(ax, ('roll', 'pitch')):
    for t, y in traces[k]: a.plot(t, y * 15, color=BLUE, lw=.8, alpha=.5)
    a.axhline(15, color=GREY, lw=1); a.axhline(15 * 1.15, color=RED, ls='--'); a.text(.62, 17.6, '15% overshoot limit', color=RED)
    a.set(title=f'{k.capitalize()}, 20 steps', xlabel='time since command (s)', xlim=(0, 1.2), ylim=(-1, 19))
ax[0].set_ylabel('angle (deg)'); save(fig, 'steps')

fig, ax = plt.subplots(1, 2, figsize=(10, 4))
ax[0].plot(sweep.speed, sweep.downwind_w, 'v', color=GREY, label='downwind'); ax[0].plot(sweep.speed, sweep.upwind_w, '^', color=GREY, label='upwind')
ax[0].plot(sweep.speed, sweep.power_w, 'o-', color=BLUE, label='mean of both'); ax[0].legend(frameon=False)
ax[0].set(xlabel='ground speed (m/s)', ylabel='electrical power (W)', title='Power', ylim=(0, None))
ax[1].plot(sweep.speed, sweep.wh_per_km, 'o-', color=BLUE); ax[1].set(xlabel='ground speed (m/s)', ylabel='energy per distance (Wh/km)', title='Energy per km', ylim=(0, None))
save(fig, 'power')

fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
ax[0].plot(sv.sp_x, sv.sp_y, color=GREY, lw=2.5, alpha=.5, label='planned'); ax[0].plot(sv.x, sv.y, color=BLUE, lw=1, label='flown'); ax[0].legend(frameon=False, loc='upper right')
ax[0].set(aspect='equal', xlabel='east (m)', ylabel='north (m)', title='Survey pattern, wind from the west', xlim=(-10, 190))
ax[1].plot(g.index * 0 + 0, g.index * 0, alpha=0)
for i, (_, q) in enumerate(sv[sv['mode'] == 'SURVEY'].groupby(line)): ax[1].plot((q.t - q.t.iloc[0]), q.x - round(q.sp_x.iloc[0] / 25) * 25, color=BLUE, lw=.9, alpha=.6)
ax[1].axhline(1, color=RED, ls='--'); ax[1].axhline(-1, color=RED, ls='--')
ax[1].set(xlabel='time on the line (s)', ylabel='cross-track error (m, east positive)', title='Error along each of the 6 lines'); save(fig, 'survey')

fig, ax = plt.subplots(figsize=(10, 3.6))
ax.plot(en.t / 60, en.volts.rolling(50).mean(), color=BLUE); ax.axvline(25, color=RED, ls='--'); ax.text(25.2, 24.3, 'required', color=RED)
ax.set(xlabel='flight time (min)', ylabel='battery (V)', title='Battery voltage in the endurance hover, to 20% reserve'); save(fig, 'endurance')

fig, ax = plt.subplots(figsize=(10, 3.6)); d = runs[0]; t0 = d.t[d.link == 0].iloc[0]
ax.plot(d.t - t0, np.hypot(d.x, d.y), color=BLUE, label='distance from home'); ax.plot(d.t - t0, d.z, color=GREY, label='height')
ax.axvline(0, color=RED, ls='--'); ax.text(1, 5, 'link lost', color=RED); ax.legend(frameon=False)
ax.set(xlabel='time since loss of link (s)', ylabel='m', title='Return home after loss of link, run 1 of 5'); save(fig, 'linkloss')
