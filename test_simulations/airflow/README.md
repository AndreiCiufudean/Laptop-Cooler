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
python3 05_outlet_options.py geometry       # inserts that spread the air at the outlet
python3 05_outlet_options.py plate25 honeycomb_tuned      # 20 to 30 min per case, see CASES in the file
python3 05_outlet_options.py test_part report
```

`foam.py` holds the shared OpenFOAM helpers.

## Results

| File | Content |
|---|---|
| `results/geometry.json`, `geometry_area.png` | mouth sizes, passage areas and diffuser angles |
| `results/airflow_results.json` | every CFD run, outlet quality, passage split, back-pressure sweep |
| `results/summary.json` | operating flows used by the heat test |
| `results/duct_flow.png` | speed in the ducts and at the outlets |
| `results/blower_inlet_flow.png`, `blower_inlet_split.png` | even inlet against a blower-like one |
| `results/operating_points.png` | duct flow against laptop back-pressure |
| `results/outlet_options.json`, `outlet_options.png` | vanes, plates and honeycombs in the outlet |
| `results/outlet_plate_25_percent.stl` | printable test plate in mm, print two, fits both sides |
| `results/recirculation.png` | exhaust air travelling over the fan grilles |

## What is assumed

- The shop lists no flow or pressure for the fitted fan, so its curve is scaled from a
  similar 5015 blower and then to 9 V (see `../common/params.py`).
- `left_9v` and `right_9v` set the operating point. The other cases use 1.4 times that
  flow for comparisons; the outlet pattern hardly changes with flow.
- Most cases let air enter each mouth evenly with 10 % turbulence. The `*_blower_*` cases use a
  profile like a real 5015 instead: 1.6 times the mean speed along the scroll's outer wall, a slow
  zone on the tongue side, a vortex pair, and a lean of 0 or 15° towards (`p15`) or away from (`m15`)
  the outer wall. `flipped` swaps the fast side. The strength of all this is an estimate.
- The scroll direction comes from the CAD: in all four pockets the mouth sits at the same corner of the
  50 mm blower face, and the outer wall of a 5015 runs along that corner.
- All cases except the `*_grille` ones let the hexagonal outlet open to still air. Those add
  the resistance of a 40 % open vent grille, a stand-in for the laptop's own.
- A uniform laptop back-pressure or suction shifts the blower's operating point but not
  the flow pattern, so the sweep is worked out from the blower curve instead of new CFD.
- Exhaust test: laptop display along the joint between big and small top panels, exhaust to
  the sides. `rear_half*` cover the case that half of it leaves at the back. Exhaust flow,
  vent sizes and lid angle are placeholders, and the room air is still.
