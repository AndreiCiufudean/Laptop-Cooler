# Laptop Cooler

A flat, 3D-printed cooling base for a Lenovo gaming laptop. Four small blowers push room air
straight into the laptop's bottom intakes, instead of blowing at the whole underside.

![The six top panels and the base, seen from the front left](docs/cooler.png)

## Why

Flat on a desk, the laptop cannot draw enough air and starts to throttle above 90 °C under heavy
load. Lifting it already helps. This base lifts it by less than 3 cm and also feeds the intakes.

**Goals:** stop the overheating, stay quiet enough for a classroom, and keep the laptop flat with
its own keyboard usable. Power draw is not a concern.

## How it works

1. Four 5015 blowers at the back take in cool air through the grilles behind the display.
2. On each side, two blowers feed a Y-shaped duct. The left and right ducts are separate, one for
   the CPU side and one for the GPU side.
3. Two airfoil-shaped vanes after each blower split the widening duct into narrower channels. They
   also hold up the duct roof during printing.
4. The two streams meet at a hexagonal outlet under the laptop's intake, where the laptop's own fans
   help to pull the air in.
5. The laptop blows its hot air out at the sides, away from the blowers.

## Specifications

| | |
|---|---|
| Laptop | Lenovo IdeaPad Gaming 3 15ACH6 (type 82K2), Ryzen 7 5800H, RTX 3050 Ti |
| Size | 370 × 355 mm, 25 mm high, 28 mm at the outlet rims |
| Fans | 4 × [5015 blower, 12 V, 0.1 A](https://sigmanortec.ro/Ventilator-turbina-5015-12V-50x50x15-p136271486), run at 10 V |
| Power | 5 V USB from a phone charger or power bank, through a 3-position switch and a voltage booster |
| USB power | About 14 W at 10 V (12 to 17 W, worked out from a power bank's charge). Use a supply of 15 W or more |
| Noise | About 48 dBA at 10 V in a 35 dBA room (measured, distance not noted). Basically silent at 7.25 V, by ear |
| Front compartments | Two open pockets for storage. The left one can hold a power bank |

## Printing

Designed for a Bambu Lab P1S. The project file `3D models/V0.0.3mf` has the parts, orientation and
settings: PLA, 0.2 mm layers, 15 % 3D honeycomb infill, 4 walls on the rear bases and 2 elsewhere.

- The STL files are in metres. If you use them instead of the project file, scale them by 1000 (100,000 %).
- The thin ribs under the front covers and the tall fins on the rear covers appear to be print
  supports that snap off. This still needs confirming.

| Parts | Role |
|---|---|
| Rear Left / Right Base | Blower pockets, ducts, outlets, electronics bay (left) |
| Front Left / Right Base | Storage compartments |
| Rear Left / Right Cover | Deck around the outlets, with raised rims |
| Rear Fan Left / Right Cover | Intake grilles |
| Front Left / Right Cover | Deck over the compartments |

## Using it

Line up the laptop by hand so its bottom intakes sit over the two hexagons. The display then stands
roughly along the joint between the big and small top panels, which leaves the fan grilles open.

## Results

Measured at full load on the real laptop, at 10 V with rubber sealing the rims, against flat on a desk:

- GPU 12 °C cooler (74 instead of 86 °C).
- CPU 4 °C cooler (94.5 instead of 98.3 °C) while doing 10.5 % more work.

**[Full results, and how it compares with cheap and top coolers](docs/results.md)**

![Temperatures and CPU power at full load, desk against cooler](docs/results_full_load.png)

From the airflow, stress and heat simulations:

- The ducts work: 98 % of the fans' open-air flow gets through, and no side exhaust is drawn back in.
- 12 V should add only about 1 °C over 10 V.
- The air leaves mostly along the front edge of each outlet. A perforated plate in the opening should spread it. Not tested yet.
- The front covers are the weakest part. Do not lean on them.

Read [the conclusions](test_simulations/conclusions.md) for the numbers, the weak points and what to try next.

## Testing the real cooler

[`performance_test/`](performance_test/) is a Windows program that loads the CPU and GPU with preset
tests (low load, spikes, high load), records temperatures, clock speeds and power, and compares the
laptop on the desk, lifted, and on the cooler.

## Repository

| Folder | Content |
|---|---|
| `3D models/` | STL parts and the Bambu Studio project |
| `test_simulations/` | Simulation scripts, results and `conclusions.md` |
| `performance_test/` | Windows program that measures the cooling on the real laptop |
| `docs/` | [Results and comparison with other coolers](docs/results.md), and images |

To re-run the tests, install OpenFOAM and CalculiX, run `pip install -r test_simulations/requirements.txt`,
and follow the README in `airflow/`, `stress/` and `heat/`, in that order. The heat test reads the airflow results.

## Status and plans

Version 0.0, a first prototype.

- Pegs or guides to align the laptop
- Separate voltage for the CPU and GPU side, for example 12 V on the busy side and 6 V on the other
- Front compartments as a power hub with batteries, an external drive, or an ESP-based file server

Still open: what the third switch position does, and corrections for print warping and shrinkage.
