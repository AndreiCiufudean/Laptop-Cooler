# Airflow tests

CFD of the two air ducts, cut directly from the STL files, plus a check of whether
the laptop's hot exhaust is drawn back into the cooler.

## Run it

Needs `openfoam` (Ubuntu package, v1912) and `pip install -r ../requirements.txt`.
Cases are written to `/tmp/airflow`; only the summaries end up here.

```
python3 01_geometry.py                      # cut out the air volumes, measure passages
python3 02_duct_cfd.py $(python3 02_duct_cfd.py --list)     # 5 to 30 min per case on one core
python3 03_recirculation.py base side_flow_x1.6 side_laptop_back_15mm rear_half rear_half_barrier_40mm
python3 04_postprocess.py                   # results/*.json and *.png
```

`foam.py` holds the shared OpenFOAM helpers.

## Results

| File | Content |
|---|---|
| `results/geometry.json`, `geometry_area.png` | mouth sizes, passage areas and diffuser angles |
| `results/airflow_results.json` | every CFD run, outlet quality, passage split, back-pressure sweep |
| `results/summary.json` | operating flows used by the heat test |
| `results/duct_flow.png` | speed in the ducts and at the outlets |
| `results/operating_points.png` | duct flow against laptop back-pressure |
| `results/recirculation.png` | exhaust air travelling over the fan grilles |

## What is assumed

- The shop lists no flow or pressure for the fitted fan, so its curve is scaled from a
  similar 5015 blower and then to 9 V (see `../common/params.py`).
- `left_9v` and `right_9v` set the operating point. The other cases use 1.4 times that
  flow for comparisons; the outlet pattern hardly changes with flow.
- Air enters each mouth evenly with 10 % turbulence. A real blower outlet is uneven.
- All cases except `left_grille` let the hexagonal outlet open to still air.
  `left_grille` adds the resistance of a 40 % open vent grille, a stand-in for the laptop's own.
- A uniform laptop back-pressure or suction shifts the blower's operating point but not
  the flow pattern, so the sweep is worked out from the blower curve instead of new CFD.
- Exhaust test: laptop display along the joint between big and small top panels, exhaust to
  the sides. `rear_half*` cover the case that half of it leaves at the back. Exhaust flow,
  vent sizes and lid angle are placeholders, and the room air is still.
