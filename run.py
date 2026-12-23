"""Builds the simulator, flies every test, checks the results and draws the charts.

    python run.py                     the standard campaign
    python run.py --hover-wind 18     fly the hover test in a stronger wind
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIM = ROOT / 'build' / ('sim.exe' if os.name == 'nt' else 'sim')
CRITERIA_SHA256 = '3e41f36232e1dba20cee3ac315fc183e1bb0ffeac404b42d9c4be3d0b7ed3073'


def build():
    source = ROOT / 'src' / 'sim.cpp'
    if SIM.exists() and SIM.stat().st_mtime > source.stat().st_mtime:
        return
    SIM.parent.mkdir(exist_ok=True)
    if shutil.which('g++'):
        compiler = ['g++']
    else:
        compiler = [sys.executable, '-m', 'ziglang', 'c++']
    print('Building the simulator (the first time can take a minute)...', flush=True)
    if subprocess.run([*compiler, '-O2', '-std=c++17', str(source), '-o', str(SIM)]).returncode:
        sys.exit('The simulator could not be built. Did "pip install -r requirements.txt" succeed?')


def fly(name, card, wind, seed):
    with open(ROOT / 'logs' / f'{name}.csv', 'wb') as log:
        subprocess.run([str(SIM), card, str(wind), str(seed)], stdout=log, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--hover-wind', type=float, default=8, metavar='M/S', help='mean wind of flight FT-02, 0 to 25')
    parser.add_argument('--allow-changed-limits', action='store_true', help='accept an edited criteria.json')
    args = parser.parse_args()
    if not 0 <= args.hover_wind <= 25:
        parser.error('--hover-wind must be from 0 to 25')

    text = (ROOT / 'criteria.json').read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(text).hexdigest() != CRITERIA_SHA256:
        if not args.allow_changed_limits:
            sys.exit('criteria.json has been changed. To use it anyway: python run.py --allow-changed-limits')
        print('Note: criteria.json is not the original.')

    for folder in ('logs', 'out'):
        (ROOT / folder).mkdir(exist_ok=True)
    build()
    print('Flying 11 simulated tests...', flush=True)
    fly('FT01_hover', 'hover', 3, 11)
    fly('FT02_hover', 'hover', args.hover_wind, 12)
    fly('FT03_steps', 'steps', 2, 13)
    fly('FT04_speeds', 'speeds', 3, 14)
    fly('FT05_survey', 'survey', 8, 15)
    fly('FT06_endurance', 'endurance', 5, 16)
    for i in range(1, 6):
        fly(f'FT07_linkloss_{i}', 'linkloss', 5, 20 + i)
    print('Analysing...\n', flush=True)
    sys.exit(subprocess.run([sys.executable, 'src/analyse.py', str(args.hover_wind)], cwd=ROOT).returncode)


if __name__ == '__main__':
    main()
