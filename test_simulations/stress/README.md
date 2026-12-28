# Stress tests

Finite element tests of the printed cooler, using the real STL parts.

## Run

```
apt-get install calculix-ccx
pip install -r ../requirements.txt
python geometry_checks.py   # wall thickness, vane tails, printed mass (1 min)
python run_fea.py           # all load cases, about 1 h on one core
python run_fea.py joint     # or a single case
python report.py            # scales the results, writes summary.json and figures
```

Scratch files go to `/tmp/stress` (change with `STRESS_WORK`). `report.py`
draws from fields saved there, so run it after `run_fea.py` on the same machine.

## Model

- Quadratic tetrahedra, 4 to 4.5 mm (2.8 mm for the refinement check), linear elastic.
- The snap-off ribs and fins are cut away before meshing.
- Covers rest on the base with push-only support and are held at their two screws.
  Wherever the base has no material under a cover, the cover is unsupported.
- Covers: treated as solid. Printed on edge, a 2.5 mm plate is two 0.84 mm walls
  around a thin core, and the walls carry 96.5 % of the bending stiffness.
- Print direction comes from the Bambu project: rear bases lie flat, all other parts stand
  on edge. Front covers have their layers stacked along y, the rest along x.
- Bases: solid skin (4 walls rear, 2 walls front, 1.0 mm top, 0.6 mm bottom) around
  infill with 6 % of solid stiffness. The 6 % is an assumption.
- Stiffness 2160 MPa, the softer across-layer value. Stresses barely depend on it;
  deflections scale with it.
- Joint: bolts hold the bores of the front tabs and the rear part can only push.
- The sweep over foot positions uses a second solver written in `fem.py`. The worst
  case is run again in CalculiX and the two are compared.

## Files in `results/`

| File | Content |
|---|---|
| `summary.json` | Loads, safety factors, creep, joint, printing estimate, verification |
| `fea_*.json` | Raw results per reference load (100 N, or 1000 N mm for the joint) |
| `geometry.json` | Wall thickness, vane tails, printed mass |
| `cover_stress.png` | Stress under a 200 N hand on each cover |
| `foot_position_sweep.png` | Cover sag against laptop foot position |
| `temperature_safety.png` | Front cover safety factor against PLA temperature |

## Sources

- Strength, stiffness, density, softening point: [Bambu PLA Basic data sheet](https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf)
  (samples were 100 % infill and annealed, so real parts may be weaker).
- Stiffness against temperature: [Grasso et al., printed PLA at 20 to 60 °C](https://uhra.herts.ac.uk/id/eprint/7027/).
  Strength is assumed to fall in the same proportion.
- Creep: [flexural creep of printed PLA, 170 h at 20 °C](https://arxiv.org/abs/2302.11240). One year is an extrapolation.
- Warp formula: simplified from [a beam model fitted to ABS](https://re.public.polimi.it/bitstream/11311/1048317/4/RCIM-2018%20postprint%20%281%29.pdf). The thermal
  expansion used for PLA (68e-6 per K) is a common handbook value that was not traced to a source.
