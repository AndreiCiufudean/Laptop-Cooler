# Results: did the cooler succeed?

**Yes.** At full load the GPU runs 12 °C cooler than flat on a desk, and the CPU no longer hits its 98 °C
limit. It does this in a 28 mm thick, 3D-printed base with storage. A cheap cooler can be just as thin and is
probably quieter than this one at 10 V. The strongest turbo cooler cools more, but is 2.5 times as thick.

Every number below is marked:
**measured** on the real laptop, **simulated** with the models in [`test_simulations/`](../test_simulations/),
or **published** by someone else.

## Against the project's own goals

| Goal | Result | Basis |
|---|---|---|
| Stop the overheating | **Met.** The CPU spent 94 % of the full-load test at 97 °C or more on the desk, and none of it on the cooler | Measured |
| Lift the laptop by 3 cm at most | **Met by the cooler itself**, 28 mm at the rims. The rubber seal adds a little | 3D model |
| Quiet enough for a classroom | **Met at 7.25 V by ear**: "basically silent". **Not at 10 V**, about 48 dBA in a 35 dBA room | 10 V measured, 7.25 V only heard |
| Keep the laptop flat and its keyboard usable | **Met** | Design |

## Measured performance

Full session test, 1 and 2 January 2027: Lenovo 82K2, Ryzen 7 5800H, RTX 3050 Ti. Flat on the desk, then on
the cooler at 10 V with rubber sealing the two outlets.

| | Desk | Cooler | Change |
|---|---|---|---|
| **Full load, last 5 of 15 minutes** | | | |
| GPU temperature | 86.0 °C | 74.0 °C | **−12.0 °C** |
| CPU temperature | 98.3 °C | 94.5 °C | **−3.8 °C** |
| CPU power | 30.0 W | 38.2 W | +28 % |
| CPU work done | 824 GFLOPS | 911 GFLOPS | **+10.5 %** |
| GPU work done | 2418 GFLOPS | 2419 GFLOPS | Same |
| **Load spikes, hottest moment** | | | |
| GPU / CPU | 74 / 97 °C | 64 / 92 °C | −10 / −5 °C |
| **Low load** | | | |
| GPU / CPU | 41 / 70 °C | 35 / 62 °C | −6 / −8 °C |
| **Idle** | | | |
| GPU / CPU | 34 / 39 °C | 28 / 31 °C | −6 / −7 °C |

![Temperatures and CPU power during 15 minutes of full load](results_full_load.png)

**Why the CPU drops only 4 °C.** On the desk it was held back by its temperature limit. On the cooler it used the
extra cooling to run faster and turned 28 % more power into heat. At the same power, the corrected simulation
puts the CPU about 12 to 15 °C below the desk.

Other measurements:

| | Value | How |
|---|---|---|
| Noise | About 48 dBA, room 35 dBA, laptop idle | Meter and distance not noted. Fans taken to be at 10 V |
| USB power at 10 V | About 14 W, likely 12 to 17 W | Worked out from a power bank's charge |
| Outside of the cooler after the tests | No part felt hot | By hand. The booster inside was not checked |

Limits: one run per setup, 81 minutes apart, room temperature not measured. There is no matching run without the
rubber, lifted, or with the fans off. The raw data is in [`performance_test/results/`](../performance_test/results/).

## Compared with other coolers

- **Cheap generic:** [Havit HV-F2056](https://www.newegg.com/havit-hv-f2056/p/0VE-0148-00001), three slow fans blowing at
  the whole underside. It was chosen because Notebookcheck measured it on a gaming laptop.
- **Best on the market:** IETS GT600 V2 and Llano V12, large turbo fans sealed to the laptop with foam.

**This is a rough comparison.** Each cooling figure comes from a different laptop and load.

| | **This cooler** | Havit HV-F2056 | IETS GT600 V2 | Llano V12 / V12 Ultra |
|---|---|---|---|---|
| **GPU** | **−12 °C** | −6 °C [1] | −7 °C [2] | −12 °C [2] / −27 °C, unit not stated [3] |
| **CPU** | **−4 °C with 28 % more power** | −12 °C [1] | −7 °C [2] | −14 °C [2] / not given |
| **Noise** | **About 48 dBA at 10 V**, nearly silent at 7.25 V | 59 dBA with a loaded laptop, which made 54 dBA alone [1] | 65 dB at most [4] | 64 dB at head height [5] |
| **Thickness** | **28 mm** | 28 mm [6] | 70 mm [4] | 70 mm [7] |
| **Desk area** | **370 × 355 mm** | 380 × 280 mm [6] | 400 × 311 mm [4] | 430 × 330 mm [7] |
| **Power** | **About 14 W** | USB, not listed | Own adapter, watts not listed | Own adapter, up to 36 W [7] |
| **Works from a power bank** | **Yes** | Yes, by USB | Not as sold | Not as sold |
| **Extra utility** | **Two storage pockets** | 2 USB ports | 3-port USB hub, adjustable stand, dust filter | 3-port USB hub, adjustable height |
| **Fits** | This laptop only | Up to 17 inch | Many sizes | Many sizes |
| **Price** | Parts and filament, not added up | $37 | 800 lei | From 925 lei / 1,200 lei [8] |

For a local price, a basic [Hama cooler](https://ro.hama.com/00126809/hama-black-laptop-cooler-quiet-up-to-40-cm-15-6-black)
costs 126 lei. It lists one fan, 23 dBA, 350 × 290 × 50 mm and about 1.4 W, but no cooling result.

![Published and measured GPU drops](results_comparison.png)

### Who wins

| | Winner | Why |
|---|---|---|
| GPU cooling | **Llano V12 Ultra**, then this cooler level with the V12 | This cooler got twice the Havit's drop and beat the GT600's figure |
| CPU cooling | **Not clear** | This cooler has the smallest drop, but the CPU also worked 10.5 % harder. The others' CPU power is not given |
| Space | **Tie with the Havit** on thickness | The turbo coolers are 2.5 times as thick. This one takes more desk depth than any of them, because its fans sit behind the display |
| Noise | **Cheap coolers**, probably | At 10 V this cooler is likely quieter than the turbo coolers at full speed. Those can also be turned down |
| Power | **Cheap coolers** | This cooler uses less than half of the V12 Ultra's maximum rating |
| Extra utility | **Depends on your needs** | Only this one has storage. The others have USB ports |
| Versatility | **All the others** | This one is shaped for one laptop |

**In short:** it cools the GPU like an 800 to 950 lei turbo cooler, at the thickness of a cheap slim one. That rests on
published numbers from other laptops. To prove it, test one of them on this laptop with the same Full session.

## Extra utility

**Today:** two open pockets at the front, each about 150 × 110 × 20 mm inside, reached from the sides. A slim
power bank, cables or a 2.5-inch drive fit in there.

**Ideas for later. None of these exist yet:**

- **Built-in power bank** to run the cooler and charge other devices. For scale, a 10,000 mAh bank should run the
  cooler for about 2 hours at 10 V, or about 4 hours at 7.25 V.
- **External SSD or HDD** to add to the laptop's 512 GB. A 2.5-inch drive is about 100 × 70 mm, so it fits.
- **Stronger booster, or two boosters**, one per side. This would spread the heat and allow a different voltage for
  CPU and GPU.

## What the simulations add

- **12 V is not worth it for cooling alone:** about 1 °C better than 10 V, about 4 dBA louder, and 17 to 25 W.
- **7.25 V looks like the best everyday setting:** about 2 °C warmer than 10 V, 6 to 9 W, and far quieter.
  A Full session at 7.25 V would confirm it.
- **The air still leaves mostly at the front edge of each outlet**, so there is room to improve.
  [A plate with 25 % holes](../test_simulations/conclusions.md#ways-to-spread-the-air-at-the-outlet) is the first fix to test.
- **The front covers are the weakest part.** They could break under a firm lean of about 200 N (20 kg).
- **The booster may run hot inside at 10 V**, even with its grille. Check it before long unattended use.

The full analysis, including which early predictions were wrong, is in
[the simulation conclusions](../test_simulations/conclusions.md).

## Sources

Checked on 2 January 2027. Prices change.

1. [Notebookcheck](https://www.notebookcheck.net/How-well-does-a-laptop-cooling-pad-work-We-Amazon-d-one-ourselves-to-find-out.464231.0.html):
   MSI GP65, Core i7-10750H, RTX 2070, *The Witcher 3*. CPU 92 to 80 °C, GPU 76 to 70 °C.
2. [Base of Tech](https://baseoftech.com/llano-v12-vs-iets-gt600/): Legion Pro 7 with an RTX 4090, *Halo Infinite*, flat on a desk.
   **Secondhand:** the site says it did not test the products and does not name who did. Midpoints of its ranges.
3. [TechEBlog](https://www.techeblog.com/?p=263941), reporting a test by TrashBench: RTX 2070 Max-Q at 90 W. 84 to 56.7 at full speed.
   Also secondhand.
4. [eMAG listing](https://www.emag.ro/cooler-laptop-iets-gt600v2-cu-suport-reglabil-rgb-sistem-turbo-etansare-cu-spuma-pentru-racire-rapida-2800-rpm-hub-usb-cu-3-porturi-filtru-anti-praf-pornire-touch-compatibil-cu-laptop-uri-intre-35-8-4/pd/D5J7PW3BM/): size, noise and price of the GT600 V2.
5. [TechRadar](https://www.techradar.com/computing/llano-rgb-laptop-cooling-pad-review): measured at full speed, and 79 dB a few inches away.
   Its temperatures are for the laptop's surface, so they are not used here.
6. [Carrefour UAE listing](https://www.carrefouruae.com/mafuae/en/gaming-leasure/havit-cooling-pad-12-17-laptop-cooler-with-3-ultra-quiet-fans-ergonomic-comfort-notebook-cooler-with-2-usb-ports-hv-f2056/p/782903186721): size of the Havit.
7. [Llano V12 Ultra manual](https://m.media-amazon.com/images/I/C1XSa0YA23L.pdf): size and adapter. It lists 20 to 70 dB. Base of Tech gives the
   V12 the same size and adapter.
8. [eMAG search](https://www.emag.ro/search/llano+v12): lowest prices found for each model.
