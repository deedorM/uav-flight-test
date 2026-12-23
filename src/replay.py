"""Makes an animated replay of the flights, to watch in a web browser.

    python src/replay.py          after python run.py

It reads the flight logs and writes out/replay/index.html and out/replay/flights.js.
Open out/replay/index.html in a browser.
"""
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CAPACITY_AH = 10.0

FLIGHTS = [
    ('FT01_hover', 'FT01 Hover', 'Hover at 40 m in a light wind (3 m/s).', 5),
    ('FT02_hover', 'FT02 Hover in wind', 'Hover at 40 m in a stronger wind. Requirement R1: stay within 0.5 m.', 5),
    ('FT03_steps', 'FT03 Tilt steps', 'Hover at 50 m and tilt sharply by 15 degrees, again and again. '
                                      'Requirements R2a and R2b: respond fast and do not overshoot.', 10),
    ('FT04_speeds', 'FT04 Speed sweep', 'Fly back and forth at 2 to 16 m/s. Requirement R4: hold height within 1 m.', 5),
    ('FT05_survey', 'FT05 Survey', 'Fly a lawn-mower survey pattern in an 8 m/s crosswind. '
                                   'Requirement R3: stay within 1 m of each line.', 5),
    ('FT06_endurance', 'FT06 Endurance', 'Hover until the battery reaches its 20% reserve. '
                                         'Requirement R5: last at least 25 minutes.', 1),
    *[(f'FT07_linkloss_{i}', f'FT07 Link loss {i}', 'Fly a mission, then lose the radio link. '
       'Requirements R6a and R6b: start the return home within 3 s and land within 1.5 m of home.', 5)
      for i in range(1, 6)],
]


def flight(name, label, about, rate):
    log = pd.read_csv(ROOT / 'logs' / f'{name}.csv')
    log = log.iloc[::max(1, round(50 / rate))]
    modes = list(dict.fromkeys(log['mode']))
    def col(c, d=2):
        return [round(float(v), d) for v in log[c]]
    return {
        'id': name, 'label': label, 'about': about, 'modes': modes,
        't': col('t'), 'mode': [modes.index(m) for m in log['mode']], 'link': [int(v) for v in log['link']],
        'x': col('x'), 'y': col('y'), 'z': col('z'),
        'sx': col('sp_x'), 'sy': col('sp_y'), 'sz': col('sp_z'),
        'roll': col('roll', 1), 'pitch': col('pitch', 1),
        'rollSp': col('roll_sp', 1), 'pitchSp': col('pitch_sp', 1),
        'soc': [round(100 * (1 - v / CAPACITY_AH), 1) for v in log['used_ah']],
        'volts': col('volts'), 'amps': col('amps', 1),
        'wind': col('wind_x', 1),
    }


def main():
    results = json.loads((ROOT / 'out' / 'results.json').read_text())['results']
    data = {'flights': [flight(*f) for f in FLIGHTS],
            'results': [{k: r[k] for k in ('id', 'requirement', 'limit', 'unit', 'measured', 'verdict')}
                        for r in results]}
    folder = ROOT / 'out' / 'replay'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'flights.js').write_text('window.FLIGHTS = ' + json.dumps(data, separators=(',', ':')) + ';\n')
    shutil.copyfile(ROOT / 'src' / 'replay.html', folder / 'index.html')
    print(f'Replay written. Open {folder / "index.html"} in a browser.')


if __name__ == '__main__':
    main()
