# Conclusions from the simulations

Airflow, stress and heat tests of the cooler as modelled in `3D models/`, in its real setup:
four [5015 12 V blowers](https://sigmanortec.ro/Ventilator-turbina-5015-12V-50x50x15-p136271486)
at 9 V (10 V since January 2027), a Lenovo IdeaPad Gaming 3 15ACH6 (type 82K2) with its display along the joint between
the big and small top panels, and hot exhaust leaving at the laptop's sides.

**Updated on 2 January 2027** with the first measurements on the real laptop. They showed that the
cooler works far better than first predicted, so the heat section was corrected.

Everything else here is simulated, not measured. The ducts, the parts and the print settings come from
your files. The fan curve, the laptop's own airflow and its foot positions are estimates, so
trust the weak points more than the exact numbers.

For the measured results and a comparison with other coolers, see [the results page](../docs/results.md).

## Short version

**The cooler works.** At full load the GPU ran 12 °C cooler than on the desk, and the CPU did 10.5 % more
work while running 4 °C cooler.

The basic idea holds: the fans breathe clean air, the ducts barely slow them down, and normal
use will not break anything. Four weaknesses remain.

| # | Weakness | What the tests show | First fix to try |
|---|---|---|---|
| 1 | It is loud at 10 V | You measured about 48 dBA in a 35 dBA room. 12 V would add about 4 dBA for only about 1 °C | Use 7.25 V, which you called basically silent and should cost about 2 °C |
| 2 | Air leaves only along the front edge of each hexagon | 80 % of the air uses 12 % of the opening, and over half the opening flows backwards | Hang a plate with 25 % holes in each opening. See [ways to spread the air](#ways-to-spread-the-air-at-the-outlet) |
| 3 | The front covers are weak along their open outer edge | They reach their breaking strength at about 200 N, a firm lean with both hands on the laptop | Thicken them to 4 mm or add a support, and change the print direction |
| 4 | It draws about 14 W at 10 V, and the booster may run hot | A 10 W charger and the laptop's USB-A are too weak. The air around the booster could pass the 54 °C where PLA softens, even with its grille | Use a supply of 15 W or more, and check the booster's temperature |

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

- **The air overshoots.** It follows the long, smooth curve of the duct floor, stays attached to it and leaves as a
  thin sheet at the front edge. The rear part of the opening mostly swirls. The curve is in the simulation
  exactly as you modelled it, so rounding it more would not fix this. With a stand-in for the laptop's vent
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

### Ways to spread the air at the outlet

Your duct floor already rises gently and then curves up, and there is no height left for a softer curve.
So the inserts below sit in the opening instead. Each was simulated in 3D in the left duct at 9 V. The
strips run from the front edge to the fan side. A perfectly even outlet would read 1.0 in all five, and
a negative number means air flowing back down.

| Insert | Air in five strips, front to fan side | Opening flowing backwards, with laptop vent | Evenness, with laptop vent | Airflow cost |
|---|---|---|---|---|
| None (now) | 5.6, 1.3, −0.2, −0.5, −0.8 | 33 % | 0.43 | |
| 3 turning vanes | 2.1, 1.8, 1.0, 0.4, −0.2 | not run | not run | none |
| Plate with 40 % holes | 2.0, 1.4, 1.0, 0.5, 0.1 | 3 % | 0.77 | 1 % |
| Your lofted honeycomb | 1.7, 1.2, 0.9, 0.8, 0.5 | 1 % | 0.73 | 1 % |
| Honeycomb with tuned inlets | 1.1, 1.0, 0.8, 1.1, 1.0 | 0 % | 0.79 | 1 % |
| **Plate with 25 % holes** | 1.4, 1.0, 1.0, 0.9, 0.8 | 1 % | **0.92** | 3 % |

The strips are for an outlet open to still air. Evenness compares 12.5 mm squares over the whole opening, and 1 is perfect.

![Air speed at the outlet with each insert](airflow/results/outlet_options.png)

- **Print the 25 % plate first.** It is the most even overall, because it also evens out left and right.
  The honeycomb cannot do that: each channel keeps the share of air it receives, so the side fed by the
  weakest passage stays weak.
- **The honeycomb idea works**, and the tuned version spreads the air best from front to back. Its
  channels near the duct's roof are taller at the inlet, because less air arrives there. Four rows fit in the 17 mm duct
  height, with 0.84 mm walls (two print lines) and about 3.3 mm of clear height per channel.
- **Widening channels still separate.** They open about three times, so air clings to one wall of each.
  The extra resistance costs little, because the air is slow there.
- **The honeycomb takes more work to print.** It uses about 20 cm³ of plastic against 7, should be printed
  on its side, and needs its ends trimmed to pass through the opening and its loose edge pieces joined.
- **Noise was not simulated.** The fans' load barely changes, so a clear difference is not expected.
  Small holes can whistle, so listen for it.

**The test part.** [outlet_plate_25_percent.stl](airflow/results/outlet_plate_25_percent.stl) is a separate
tray in millimetres. It hangs on the 1 mm ledge inside the rubber groove, and its lip stands 0.6 mm above
the rim. Print two in PLA with the perforated side down. The same part fits both openings. The
lip overhangs by about 1 mm, so its underside may need a light trim. The simulated plate had
no side wall or lip, and the tray's fit has only been checked against the STL.

**Not known:** the effect in °C. The laptop's own fans also have to pull their air through the plate, which
could cancel some of the gain. The vent is a stand-in, only the left duct was run, and only one fan-air
lean was used. A 10 V Full session with and without the plates will settle it.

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
air would be exhaust and the first heat model gave a GPU about 14 °C hotter than on the desk. The real GPU
ran 12 °C cooler, so this is not happening in any serious amount and no barrier is needed.

## 2. Heat

Files: [heat/](heat/). Method: 400,000 random combinations of the unknown inputs, each set to match
your desk run, keeping only those that also match your cooler run.

### Measured on the real laptop

Full session test of the [test app](../performance_test/), 1 and 2 January 2027. High load on CPU and GPU,
average of the last 5 of 15 minutes. The cooler ran at 10 V with a rubber band sealing each rim.

| | Flat on the desk | On the cooler | Change |
|---|---|---|---|
| GPU temperature | 86.0 °C at 71 W | 74.0 °C at 72 W | **−12.0 °C** |
| CPU temperature | 98.3 °C at 30 W | 94.5 °C at 38 W | **−3.8 °C** |
| CPU work done | 824 GFLOPS | 911 GFLOPS | **+10.5 %** |
| GPU work done | 2418 GFLOPS | 2419 GFLOPS | Same |

- **The CPU was throttling on the desk.** It sat at 98 °C while its power fell from 39 to 30 W. On the
  cooler it settled at 94.5 °C and kept 38 W. Most of the CPU's gain is speed, not temperature.
- **The GPU also looks limited on the desk.** It stayed at 86 °C for ten minutes while its power and clock fell.

### Why the first prediction was wrong

Before this test, the model predicted a GPU about 1 °C cooler at 9 V. Given the conditions of the real run,
it even predicts a GPU 3 °C warmer. To find the cause, each assumption was widened on its own until the
model matched both runs.

| Assumption | Can it explain the result alone? |
|---|---|
| The blown air cools only through the laptop's own fans and fins | **Yes, most easily.** It needs about 1.1 W/°C of extra cooling per side |
| On the desk, the laptop breathes almost clean room air | Yes, if the air going in is 30 to 47 % hot exhaust instead of 0 to 10 % |
| The gap above the desk causes 10 to 50 % of the air resistance | Only at 73 to 89 %, and then your fans-off test should have shown most of the gain |
| The laptop's own fan flow, tested from 1.5 to 11 CFM | **No** |
| Blower strength, heatsink efficiency, vent fit | Practically no, only at extreme values |

**The most likely mistake is the first one.** The model left out air that cools the inside of the laptop
directly, such as the heat pipes, the board and the bottom panel. Your Quick checks support this: with
the cooler's fans off, the GPU had only about a tenth of the gain it had at 7.25 V. So the blowing
matters, not the lifting. That rests on a 1.4 °C difference in 2-minute runs, so it is a hint, not proof.

### What the corrected model predicts

GPU change from the desk, at the same chip power. The range covers 80 % of the input sets that match your
tests. The 10 V figure is larger than the measured 12 °C because the real CPU used the extra cooling
to draw 8 W more.

| Setup | GPU | Status |
|---|---|---|
| Lifted, nothing blowing | −4.4 °C (−8.3 to −1.6) | Not measured |
| Cooler, fans off, no rubber | −2.3 °C (−6.3 to +1.0) | 2-minute check only |
| Cooler at 7.25 V | −13.3 °C (−15.0 to −11.6) | Not measured with rubber |
| Cooler at 9 V | −14.9 °C (−16.5 to −13.3) | Not measured |
| **Cooler at 10 V (now)** | **−15.8 °C (−17.4 to −14.2)** | **Fitted to your test** |
| Cooler at 12 V | −17.3 °C (−19.0 to −15.7) | Not measured |

![Measured, first and corrected model](heat/results/measured_fit.png)

- **12 V should add only about 1 °C over 10 V** (0 to 1.6 °C), on both GPU and CPU. This is less than the table shows.
  The table was made before the power bank check, and fans that draw more power also warm their own air more,
  by about 2 °C at 10 V. Each of the three explanations above gives a small gain too.
- **Going down to 7.25 V should cost only about 2 °C** (0.7 to 2.9 °C) and make the cooler clearly quieter.
- **The rubber seal hardly matters in the model**, at most about 1.5 °C warmer. Only a run without
  rubber can show its real effect.
- **The corrected model still fails at low load.** It predicts 3 °C cooler for both chips. You measured
  8.5 °C on the CPU and 6.3 °C on the GPU. Its desk CPU temperature is also far too low there, probably
  because the laptop's own fans slow down. Use it for heavy load only.

### The printed parts

- With side exhaust and a laptop underside of about 47 °C, the hottest PLA reaches **46 °C**, at the
  outlet rims. PLA starts to soften at about 54 °C, so this is fine.
- An underside of 60 °C would bring the rims to 58 °C. That is too hot for PLA under load.
- Do not leave the cooler in a hot car.

### Power and noise

Your power bank shows that the fans and booster draw **far more than first estimated**. It fell from 50 % to
9 or 10 % over about 45 minutes of tests. That means about **14 W from USB at 10 V**, most likely 12 to 17 W,
where the shop's fan data gave 4.7 to 6.1 W. Even the most cautious reading gives 8 W.

| Voltage | Power from USB | Laptop USB-A (4.5 W) | 10 W charger | USB-C 5 V, 3 A (15 W) | Predicted noise, 4 fans |
|---|---|---|---|---|---|
| 6 V | 4 to 7 W | At the limit or too much | OK | OK | 14 to 26 dBA |
| 7.25 V | 6 to 9 W | Too much | Just OK | OK | 18 to 30 dBA |
| 9 V | 10 to 14 W | Too much | **Too weak** | OK | 23 to 35 dBA |
| **10 V (now)** | **12 to 17 W** | **Too much** | **Too weak** | **At the limit** | **25 to 37 dBA, measured about 48** |
| 12 V | 17 to 25 W | Too much | Too weak | **Too weak** | 29 to 41 dBA |

- **The 10 V row comes from your power bank.** The others are scaled from it, because fan power grows quickly with
  voltage. A charge gauge is a rough meter, so check it with a USB power meter between the power bank and the cooler.
- **This may be why 10 V is the most you can get.** 14 W is close to the 15 W that plain 5 V USB-C can give.
- **12 V needs a different supply**, such as a USB-C PD charger of 30 W or more that feeds the booster at 9 V, or
  12 V directly with no booster. Check that the booster accepts the higher input first.
- Each fan would then draw about 0.3 A, three times the listed 0.1 A. The booster may also waste more than assumed.
- **The noise estimate was too low for where you sit.** It is for 1 m away. You measured about 48 dBA with
  the laptop idle, against 35 dBA in the room. A shorter distance explains part of the gap, but the
  distance and the meter are not known. By the usual fan rule, 12 V would be about 52 dBA, 9 V about 46 and
  7.25 V about 41.
- **48 dBA will be noticed in a quiet classroom**, so the earlier "likely fine" no longer holds.
- **The booster may run hot at 10 V.** It would lose about 1 to 3 W, not 0.6 to 0.8 W. The estimate counts your grille
  (seven slots, about 3 cm² in the 3D model). After hours of use, the air around the booster could reach 48 to 74 °C:
  the low end if air moves easily through the grille, the high end if it barely moves. PLA softens at about 54 °C.
- **This is still a guess**, because the booster's efficiency is not known. No part of the cooler felt hot from outside
  after the tests, but the booster inside was not checked. Look at it before you run long sessions unattended at 10 V.
- At 7.25 V the same estimate gives 40 to 56 °C. The stronger booster or the two boosters you plan would also help.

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

1. **Run a Full session at 7.25 V** with the rubber on. If the GPU stays within about 3 °C of the 10 V run,
   you get most of the cooling with much less noise.
2. **Run one at 10 V without rubber and one lifted 3 cm**, if you want to know what the seal and the blowing
   each contribute. Repeat the desk run at the end to see whether the room changed.
3. **Strengthen the front covers.** At 4 mm the stress falls to about 40 %, which would raise the
   0.9 safety factor to about 2.3. The compartment has room for the extra thickness underneath. Printing
   them flat, or adding a post or rib near the open edge, also helps.
4. **Spread the air at the outlets.** Print the 25 % plate twice, hang one in each opening and repeat the
   10 V Full session. If temperatures improve, try the tuned honeycomb next. Leave the front ends of the vanes until you know which way
   the fans' air leans.
5. **12 V is not worth it for cooling alone.** Expect about 1 °C for about 4 dBA more noise and up
   to twice the power. With separate
   voltages per side, 12 V on the CPU side and less on the GPU side makes more sense, because the CPU is
   the one still running close to its limit.

## What the measurements changed

| Earlier conclusion | Now |
|---|---|
| The GPU gets only about 1 °C cooler | **Wrong.** 12 °C measured |
| The CPU stays past its limit in every setup, and the cooler changes that by 1 to 2 °C | **Wrong.** It settled at 94.5 °C with 8 W more power |
| Lifting the laptop can beat the cooler | **Very unlikely.** The corrected model gives lifting about 4 °C. Not measured yet |
| Leave a gap around the rims so the laptop can draw extra air | **Withdrawn.** The sealed cooler worked well |
| 12 V gives the most gain | True, but only about 1 °C over 10 V |
| A 10 W charger is enough at every voltage | **Wrong.** Only up to about 7.25 V |
| The booster bay stays at 44 to 47 °C | **Doubtful at 10 V.** It could reach 48 to 74 °C |
| 9 V is likely quiet enough for a classroom | **Not at 10 V**, with about 48 dBA measured. At 7.25 V you called it basically silent |
| Exhaust from the back could ruin the cooling | **Ruled out** in practice |
| Airflow pattern in the ducts, printed parts, stress | Unchanged. These tests did not measure them |

## How far to trust this

| Input | Status |
|---|---|
| Duct and part shapes, print settings and directions | Measured from your files |
| Laptop temperatures and power at high load | Measured by you, one run per setup |
| Room temperature | Not measured. Taken as 18 to 27 °C and the same in both runs |
| Power from USB at 10 V | Worked out from your power bank's charge, good to about a third |
| Noise | Measured by you. Fans taken to be at 10 V, distance not known |
| Fan model, voltage, laptop placement, side exhaust | Confirmed by you |
| Ribs and tall fins under or on the covers | Treated as snap-off print supports and left out. Not confirmed |
| How the air leaves each fan | Estimated shape, tested at three angles |
| Fan airflow and pressure | Estimated from a similar 5015 blower. The shop does not list them |
| Laptop's own fan flow and vent resistance | Estimated, with wide ranges |
| Extra cooling by the blown air | Fitted to your test, not simulated in detail |
| Laptop feet, rim gap, room at 25 °C, resting hands at 40 N | Assumed |

Checks that passed: air mass balance within 0.15 % at 9 V (0.7 % with the stand-in grille), three CFD mesh sizes gave the same outlet pattern (two with the realistic inlet), the
stress model matched a hand calculation within 2 %, and the heat model's energy balance closes. The low-load check of the heat model failed, as described above.
CFD residuals levelled off rather than reaching zero, which is normal for separated flow, so results
are averaged. Drop impact, fatigue and vibration were not tested.
