# UAV flight test

Flies a simulated survey drone through 11 test flights, measures how it did, and passes or fails it
against limits fixed beforehand. Everything is simulated: no real aircraft is involved.

The drone is a generic 3.2 kg survey quadrotor, not a model of any real product. The project shows a
complete flight test campaign: requirements written before flying, repeatable simulated flights,
telemetry logs, automatic pass/fail verdicts, charts and an animated replay in the browser.

## Languages used

| Language | Used for | Files |
| --- | --- | --- |
| C++ (C++17) | The flight simulator: physics, wind, flight controller, battery | `src/sim.cpp` |
| Python | Running the campaign, analysing the logs, drawing charts, building the replay | `run.py`, `src/analyse.py`, `src/replay.py` |
| HTML, CSS, JavaScript | The animated replay page | `src/replay.html` |
| JSON | The pass limits | `criteria.json` |

Python packages: numpy, pandas, matplotlib, and ziglang (a C++ compiler that pip can install).

## Results

| Requirement | Limit | Measured | Verdict |
| --- | --- | --- | --- |
| R1 Hold position in an 8 m/s wind | 0.5 m | 0.13 m | PASS |
| R2a Roll and pitch respond quickly | 0.3 s | 0.15 s | PASS |
| R2b Roll and pitch are well damped | 15 % | 9.93 % | PASS |
| R3 Follow a survey line in an 8 m/s crosswind | 1 m | 0.22 m | PASS |
| R4 Hold height across the speed range | 1 m | 0.15 m | PASS |
| R5 Hover endurance to 20% battery reserve | 25 min | 35.72 min | PASS |
| R6a React to loss of the command link | 3 s | 2.44 s | PASS |
| R6b Land at home after loss of link | 1.5 m | 0.33 m | PASS |

![Hover position error](out/hover.png)

## Run it (Windows)

Open a terminal in this folder and type:

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python run.py

The first two lines are needed only once. On Linux or a Mac, use `.venv/bin/python` instead.

## Try to break it

    .venv\Scripts\python run.py --hover-wind 18

The drone can no longer hold its position well enough, so R1 fails.

## Watch the replay

    .venv\Scripts\python src\replay.py
    start out\replay\index.html

## What is where

| Path | What it is |
| --- | --- |
| `run.py` | Start here: builds, flies, analyses |
| `src/sim.cpp` | The flight simulator, in C++ |
| `src/analyse.py` | Measurements, verdicts and charts, in Python |
| `src/replay.py`, `src/replay.html` | The animated replay page |
| `criteria.json` | The pass limits |
| `requirements.txt` | Python packages, including a C++ compiler (ziglang) |
| `logs/` | Flight logs, written by each run |
| `out/` | Charts and `results.json`, written by each run |
