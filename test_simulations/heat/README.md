# Heat tests

Run `python3 run_all.py` (about 30 s), then `python3 verify.py` for the checks.
Results go to `results/summary.json` and the figures beside it. `airflow_input.status`
in that file says whether CFD results or the hand-estimated fallback were used.

| File | What it does |
| --- | --- |
| `flow_input.py` | Reads duct loss and exhaust recirculation from `../airflow/results/summary.json` |
| `laptop_model.py` | Laptop fans, blowers, rim leak and chip temperatures as a network |
| `measured_fit.py` | Corrects the laptop model with the runs in `measurements.json`. Run it on its own (about 20 s). It writes `results/measured_fit.json` and `.png` |
| `power_check.py` | Works out the real power from the power bank's charge and its effect on chargers, the booster and the 12 V prediction. Run it on its own (about 20 s). It writes `results/power_check.json` |
| `laptop_study.py` | 24,000 random input sets, sensitivity ranking, warm-up |
| `body_study.py` | 2D heat conduction in four y-z slices of the real STL parts |
| `electronics_study.py` | USB power, booster heat in the side bay, fan noise |
| `verify.py` | Calibration, energy balance, seed and mesh checks |

**The laptop temperatures from `laptop_study.py` are the first prediction, and the measurements proved them
far too pessimistic.** Use `measured_fit.py` for those. The other tests are not affected.

## How the laptop model works

- Each laptop fan has a pressure-flow curve. The two blowers on a side feed the space
  under the vent. The code finds the pressure there at which blower flow equals laptop
  intake plus rim leakage. Fan flows are not simply added.
- Each input set is calibrated to two published figures for the 5600H + RTX 3050 85 W
  version: 98 C in a CPU-only test and 82 C on the GPU while gaming. Sets that cannot
  match both are rejected.
- Results are changes against the laptop flat on a desk, given as a median and a
  10-90 % range. The range covers the assumed inputs, not errors in the model itself.

## Limits

- Laptop fan curves, heatsink split, rim gap and the laptop's own re-ingestion on the desk are placeholders.
  See `RANGES` in `laptop_model.py`.
- Temperatures are not capped. A CPU figure above about 100 C means the real laptop
  would slow down instead.
- Direct cooling of the laptop's inside by the blown air is missing from `laptop_study.py`. `measured_fit.py`
  adds it as one fitted number per side.
- The corrected model fits high load only. It misses the low-load run, where the laptop's fans may slow down.
- The laptop underside and the air over the rear deck are swept, not predicted.
- The power and booster figures from `electronics_study.py` use the listed fan current and came out far too low.
  Use `power_check.py` instead.
- Booster efficiency, its hot-spot rise and the start-up surge are placeholders.
  The actual module is unknown.
