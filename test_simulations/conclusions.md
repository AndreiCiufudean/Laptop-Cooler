# Conclusions from the simulations

Airflow, stress and heat tests of the cooler as modelled in `3D models/`, in its real setup:
four [5015 12 V blowers](https://sigmanortec.ro/Ventilator-turbina-5015-12V-50x50x15-p136271486)
at 9 V, a Lenovo IdeaPad Gaming 3 15ACH6 (type 82K2) with its display along the joint between
the big and small top panels, and hot exhaust leaving at the laptop's sides.

These are simulations, not measurements. The ducts, the parts and the print settings come from
your files. The fan curve, the laptop's own airflow and its foot positions are estimates, so
trust the weak points more than the exact numbers.

## Short version

The basic idea holds: the fans breathe clean air, the ducts barely slow them down, and normal
use will not break anything. Four weaknesses showed up.

| # | Weakness | What the tests show | First fix to try |
|---|---|---|---|
| 1 | The cooling gain looks small at 9 V | GPU about 1 °C cooler than on the desk (from 4 °C cooler to 1 °C warmer). Simply lifting the laptop gave about 3 °C | Measure it first, then let extra air in around the outlets or try 12 V |
| 2 | Air leaves only along the front edge of each hexagon | 80 % of the air uses 12 % of the opening, and over half the opening flows backwards | A fine grille or turning vanes in the outlet |
| 3 | The front covers are weak along their open outer edge | They reach their breaking strength at about 200 N, a firm lean with both hands on the laptop | Thicken them to 4 mm or add a support, and change the print direction |
| 4 | The laptop's USB-A port is at its limit at 9 V | The fans need 4.2 to 5.5 W and USB-A gives 4.5 W | Use a phone charger or power bank |

## 1. Airflow

Files: [airflow/](airflow/). Method: 3D CFD (OpenFOAM) of the real duct volumes.

### What works

- **The ducts are not a bottleneck.** At 9 V each duct passes 2.1 L/s, about 98 % of what its two
  fans would move in open air. All four together move 4.3 L/s (9 CFM).
- **Left and right match**, although their shapes differ.
- **You were right about the exhaust.** With the exhaust leaving at the sides, practically none
  (under 0.01 %) reached the fan grilles.
- **The fan grilles are large enough.** Air enters at 0.7 m/s and there is 5 mm of space above each fan.
- **The vanes help a little.** Without them, more of the outlet flows backwards (64 % instead of
  57 %) and the air leaves more slanted (44° instead of 28°).

### Weak points

- **The air overshoots.** It arrives fast and almost flat, hits the front wall of the hexagon and
  rises there. The rear part of the opening mostly swirls. With a stand-in for the laptop's vent
  grille on top, this improves: 80 % of the air then uses 28 % of the opening, at almost no cost
  in fan pressure.
- **Air separates beside the vanes.** Halfway down, up to 45 % of a passage flows backwards. The
  passages widen at 5 to 17°, so the average is close to your 11° target but the worst are above it.
- **The air splits unevenly between the passages.** The weakest one gets 4 to 12 % of its duct's air,
  where an even split would be 17 %. Which one that is depends on how the air leaves the fan. See below.
- **If a fan dies**, its duct loses half of its flow.

![Air speed in the ducts and at the outlets](airflow/results/duct_flow.png)

### Re-run with a realistic fan outlet

The first runs blew air straight and evenly into each duct. A real 5015 blows harder along the outer
wall of its spiral, swirls, and can lean to one side. Ten more runs at 9 V included this, with the air
leaning 15° either way or not at all. The fan pockets show that all four fans sit the same way round,
so the side of the outer wall is known.

| | Even inlet | Realistic inlet, all leans | Verdict |
|---|---|---|---|
| Opening used by 80 % of the air | 12 % | 11 to 12 % | Same |
| Opening that flows backwards | 58 to 60 % | 57 to 59 % | Same |
| Air delivered per duct | 2.13 L/s | −0.2 to +2.7 % | Same |
| Outlet with a stand-in vent grille on top | 28 % | 28 % | Same |
| Backward flow without vanes (left duct) | 64 % | 65 % | Same |
| Share of the outer left passage | 9 % | 4 to 24 % | **Changes** |
| Weakest passage, left duct | Outermost, 9 % | Outermost or innermost, 4 to 8 % | **Changes** |
| Weakest passage, right duct | Innermost, 11 % | Innermost or outermost, 4 to 12 % | **Changes** |
| Worst backward flow in a passage, left duct | 41 % | 33 to 45 % | Similar |

Innermost means nearest the middle of the cooler.

![Share of the air in each passage](airflow/results/blower_inlet_split.png)

**What this means for the vanes**

- **Do not move the vanes to feed the weak outer left passage.** That result came from the even inlet.
  With a different lean, the same passage is one of the strongest.
- **The front ends of the vanes, near the fans, set the split.** Their position and angle should wait
  until you know which way the air leans. Hold a thin strip of paper at each fan's outlet to see it.
- **Backward flow stays in the same places**: the left duct's two outer passages and its innermost
  one, and all but the two middle passages on the right. Making those widen more gently is a safe
  change with any lean.
- **Vanes will not fix the outlet.** The air rushes to the front edge of the hexagon in every run, so
  that needs a change at the outlet itself.

**Other tests were not repeated.** Of these, only the heat test uses the duct flow, and that changed by
less than 3 %. The heat test already allows for a fan 20 % stronger or weaker.

The strength of the uneven flow is an estimate. Published work on a
[similar small blower](https://doi.org/10.3390/en16237864) and on
[the jet from one](https://pubs.aip.org/aip/pof/article-abstract/33/6/065126/1065719/Particle-image-velocimetry-and-constant) describes a C-shaped fast zone, swirl and a
slanted jet, but gave no numbers that could be used here.

### One thing to check on the laptop

A [Lenovo answer](https://www.bestbuy.com/site/questions/lenovo-ideapad-gaming-3-15-laptop-amd-ryzen-5-5600h-nvidia-geforce-gtx-1650-8gb-memory-512gb-ssd-shadow-black/6455137/question/d9de03c1-a48c-3576-ab3f-ca64efb8ca69)
agrees that the exhaust is on the sides only. [One review](https://laptopmedia.com/review/lenovo-ideapad-gaming-3-15-2021/)
counts two more vents at the back. If half of the exhaust did leave there, 38 % of the fans' intake
air would be exhaust and the GPU would run about 14 °C hotter than on the desk. Hold your hand behind
the hinge under load. If you feel hot air, a 40 mm barrier between the display and the fan grilles
cut this to 0.3 %.

## 2. Heat

Files: [heat/](heat/). Method: 24,000 random combinations of the unknown inputs, keeping only those
that reproduce published temperatures for a sister model (Ryzen 5 5600H, RTX 3050).

### Laptop temperatures while gaming

Change against the laptop flat on the desk. The range covers 80 % of the combinations.

| Setup | GPU | CPU |
|---|---|---|
| Lifted, nothing blowing | −2.7 °C (−5.1 to −1.2) | −2.0 °C (−4.0 to −0.9) |
| Cooler, fans off | 0.0 °C (−3.2 to +4.6) | 0.0 °C (−2.5 to +3.6) |
| Cooler at 6 V | −0.7 °C (−3.6 to +2.0) | −0.3 °C (−2.6 to +1.7) |
| **Cooler at 9 V** | **−1.2 °C (−4.1 to +1.1)** | **−0.7 °C (−3.0 to +1.1)** |
| Cooler at 12 V | −1.7 °C (−4.6 to +0.5) | −1.1 °C (−3.5 to +0.6) |

![Temperature change per setup](heat/results/laptop_temperature_change.png)

**Why lifting can beat blowing.** At 9 V the cooler supplies about 9 CFM, while the laptop's own fans
are estimated to want about 11 to 13. When the hexagons sit tight against the laptop, its fans must
suck the missing air through your fans. A lifted laptop has no such limit. This depends on the laptop's
real airflow, which Lenovo does not publish. If it is lower than estimated, the cooler does better.

**This does not promise an end to throttling.** With CPU and GPU both at full load, the model puts the
CPU past its limit in every setup, and the cooler changes that by only 1 to 2 °C. The model leaves out
direct cooling of the laptop's bottom panel, which would help a little.

### The printed parts

- With side exhaust and a laptop underside of about 47 °C, the hottest PLA reaches **46 °C**, at the
  outlet rims. PLA starts to soften at about 54 °C, so this is fine.
- An underside of 60 °C would bring the rims to 58 °C. That is too hot for PLA under load.
- Do not leave the cooler in a hot car.

### Power and noise

| Voltage | Power from USB | Laptop USB-A (4.5 W) | 10 W charger or power bank | Noise, 4 fans |
|---|---|---|---|---|
| 6 V | 2.8 to 3.7 W | OK | OK | 14 to 26 dBA |
| **9 V (now)** | **4.2 to 5.5 W** | **At the limit** | OK | **23 to 35 dBA** |
| 12 V | 5.7 to 7.3 W | Too much | OK | 29 to 41 dBA |

- The low figures use the shop's data, the high ones a similar fan from another maker. Expect the
  real noise nearer the high end. At 9 V that is likely fine in a classroom, and below the
  laptop's own fans: a sister model measured [43.5 dBA while gaming](https://www.notebookcheck.net/Lenovo-IdeaPad-Gaming-3i-15-G6-Laptop-Review-Budget-Gaming-Laptop-with-Poor-Display.609585.0.html).
- This may be why 9 V was the most you could get: a weak port sags when asked for more.
- The booster loses about 0.6 to 0.8 W in its closed bay. The air there would reach 44 to 47 °C and
  the chip itself roughly 60 to 68 °C (its heat resistance is a guess), so keep the chip from touching the plastic.

## 3. Stress

Files: [stress/](stress/). Method: finite element analysis (CalculiX) of the real parts in PLA. The
safety factor is strength divided by stress. Below 1 means it breaks, and 2 or more is comfortable.

| Load | Weakest part | Safety factor at 25 °C | At 50 °C |
|---|---|---|---|
| Laptop alone, one foot on the worst spot | Front cover | 17 | 12 |
| Laptop plus resting hands | Front cover | 3.8 | 2.6 |
| 200 N lean on the laptop | Front cover | **0.9** | **0.6** |
| 200 N hand straight on a front cover | Front cover | **0.6** | **0.4** |
| 200 N hand on a fan grille | Fan cover | **0.4** | **0.3** |
| 200 N hand on a rear cover | Rear cover | 2.9 | 2.0 |
| 200 N on the duct roof | Duct roof | 2.7 | 1.8 |
| Lifted by the rear edge, laptop on top | Front/rear joint | 3.5, or 1.5 right at the bolt edge | not run |
| Lifted by one rear corner, laptop on top | Front/rear joint | 1.7, or **0.7** right at the bolt edge | not run |

200 N is about 20 kg, a person leaning on their hands.

### Weak points

- **Front covers.** They are 2.5 mm thick and span the open compartments. The outer side edge has no
  support at all because of the pocket opening. They are also printed standing up, so 99 % of the
  bending there pulls the layers apart, which is the weak direction. Under the laptop alone the edge
  sags 0.4 mm at once and an estimated 0.8 mm after a year.
- **Fan grilles.** The 1.2 mm spokes break under a hand. The laptop does not reach them, so this only
  matters when the cooler is carried or packed in a bag.
- **Front/rear joint.** It holds in normal use. Do not lift the cooler by one corner with the laptop on it.
- **Vane tails.** The last 2 to 5 mm are thinner than one 0.42 mm print line, so they may come out
  shorter than drawn.
- **Bolt holes.** They are 3.9 mm. If you use M4 bolts, they need about 4.3 mm to pass freely.

Shrinkage is estimated at 0.24 %, or about 0.5 mm over a rear base. That is an estimate, not a simulation.

![Stress under a 200 N hand](stress/results/cover_stress.png)

## What to do next, in order

1. **Measure before redesigning.** Run the same game for 15 minutes in each of these setups and note
   CPU and GPU temperature, clock speed and room temperature:
   flat on the desk, lifted about 28 mm on books, on the cooler with fans off, and on the cooler at 9 V.
   This settles the biggest unknown, which is how much the laptop suffers from sitting on the desk.
2. **If lifting beats the cooler**, leave a gap of a few millimetres around the hexagon rims so the
   laptop can also draw room air. Then try 12 V from a charger.
3. **Strengthen the front covers.** At 4 mm the stress falls to about 40 %, which would raise the
   0.9 safety factor to about 2.3. The compartment has room for the extra thickness underneath. Printing
   them flat, or adding a post or rib near the open edge, also helps.
4. **Spread the air at the outlets** with a fine grille, a honeycomb or small turning vanes, and make
   the widest passages open more gently. Leave the front ends of the vanes until you know which way
   the fans' air leans.
5. **For the planned per-channel voltage**, this supports the idea: 12 V on the busy side gives the
   most gain, and one side at 12 V with the other at 6 V needs about as much power as 9 V on both.

## How far to trust this

| Input | Status |
|---|---|
| Duct and part shapes, print settings and directions | Measured from your files |
| Fan model, 9 V, laptop placement, side exhaust | Confirmed by you |
| Ribs and tall fins under or on the covers | Treated as snap-off print supports and left out. Not confirmed |
| How the air leaves each fan | Estimated shape, tested at three angles |
| Fan airflow and pressure | Estimated from a similar 5015 blower. The shop does not list them |
| Laptop's own fan flow and vent resistance | Estimated, with wide ranges |
| Laptop temperatures used for calibration | Published for a sister model, not yours |
| Laptop feet, rim gap, room at 25 °C, resting hands at 40 N | Assumed |

Checks that passed: air mass balance within 0.15 % at 9 V (0.7 % with the stand-in grille), three CFD mesh sizes gave the same outlet pattern (two with the realistic inlet), the
stress model matched a hand calculation within 2 %, and the heat model's energy balance closes.
CFD residuals levelled off rather than reaching zero, which is normal for separated flow, so results
are averaged. Drop impact, fatigue and vibration were not tested.
