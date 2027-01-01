"""Test 3b: real power from the designer's power bank, and what it changes.

The bank fell from 50 % to 9-10 % over the three cooler tests. A charge gauge is a rough
meter, so every input gets a range and the result is a range too.
"""
import json
from pathlib import Path

import numpy as np

import electronics_study
import measured_fit as fit
from electronics_study import SPOT_K_PER_W, bay_temperature
from laptop_model import p

RESULTS = Path(__file__).resolve().parent / "results"
CELL_WH = 10.0 * 3.7                   # 10,000 mAh at the usual 3.7 V cell voltage
TEST_MINUTES_10V = 3.0 + 38.0          # quick check and full session
TEST_MINUTES_7V = 3.0                  # quick check at 7.25 V
# (low, likely, high) [PLACEHOLDER] unless noted
CHARGE_USED = (0.30, 0.405, 0.50)      # 0.40-0.41 reported, gauge error about 10 points
REAL_CAPACITY = (0.80, 0.95, 1.00)     # share of the printed capacity
CONVERSION = (0.80, 0.87, 0.92)        # power bank, cells to USB
EXTRA_MINUTES = (1.0, 5.0, 15.0)       # the designer reports about 2 %, later runs may add to it
BOOSTER = (0.80, 0.85, 0.95)           # booster efficiency
POWER_EXPONENT = (1.0, 2.0, 3.0)       # fan power grows with voltage^this, 3 is the fan law
DRAWS, SEED = 200000, 5
# The seven slots of the booster grille are counted as drawn. This factor allows for air moving through
# them, and through the gaps around the switch and connectors, more easily than assumed.
EASY_AIR = 5.0
VOLTS = (6.0, 7.25, 9.0, 10.0, 12.0)


def pct(x):
    return [round(float(v), 1) for v in np.percentile(x, [10, 50, 90])]


def main():
    rng = np.random.default_rng(SEED)
    used, capacity, conversion, extra, booster, power = (
        rng.triangular(*r, DRAWS) for r in (CHARGE_USED, REAL_CAPACITY, CONVERSION, EXTRA_MINUTES, BOOSTER,
                                            POWER_EXPONENT))
    energy = used * capacity * conversion * CELL_WH
    hours = (TEST_MINUTES_10V + extra + TEST_MINUTES_7V * 0.725 ** power) / 60
    usb_10 = energy / hours
    out = dict(usb_W_at_10V=dict(range=pct(usb_10), lowest=round(float(usb_10.min()), 1),
                                 highest=round(float(usb_10.max()), 1)), by_voltage={})
    out["amps_per_fan_10V"] = [round(float(v), 2) for v in np.percentile(usb_10 * booster / 40, [10, 50, 90])]
    for volts in VOLTS:
        usb = usb_10 * (volts / 10) ** power
        loss = usb * (1 - booster)
        air = np.array([bay_temperature(w, 46.6) for w in np.percentile(loss, [10, 50, 90])])
        slots = electronics_study.SLOT_AREA
        electronics_study.SLOT_AREA = slots * EASY_AIR
        easy = [bay_temperature(w, 46.6) for w in np.percentile(loss, [10, 50, 90])]
        electronics_study.SLOT_AREA = slots
        out["by_voltage"][f"{volts:g}V"] = dict(
            usb_W=pct(usb), amps_at_5V=pct(usb / 5), booster_loss_W=pct(loss), bay_air_C=pct(air), bay_air_easy_C=pct(easy),
            chip_C=pct(air + SPOT_K_PER_W * np.percentile(loss, [10, 50, 90])),
            chance_within={f"{w:g}W": round(float(np.mean(usb <= w)), 2) for w in (4.5, 10, 15, 18, 20, 30)})

    # More fan power also means warmer air. Refit the laptop model with it.
    out["heat_model"] = {}
    for exponent in (None, 2.0, 3.0):
        if exponent is not None:
            fan_w = float(np.median(usb_10 * booster)) / 4
            for name, volts in fit.VOLTS.items():
                p.FANS[f"fit_{name}"]["amps"] = fan_w * (volts / 10) ** exponent / volts
        model = fit.draw(fit.JOINT)
        like = fit.likelihood(model, True)
        kept = fit.keep(model, np.random.default_rng(SEED).random(len(like)) < like)
        ref = fit.temps(kept, "cooler", fit.HIGH["cooler"])
        row = {}
        for volts in (7.25, 9.0, 12.0):
            t = fit.temps(kept, "cooler", fit.HIGH["cooler"], volts)
            row[f"{volts:g}V_against_10V"] = dict(cpu=pct(t[0] - ref[0]), gpu=pct(t[1] - ref[1]))
        row["air_warming_10V_K"] = pct(ref[2]["fan_preheat_K"])
        row["accepted"] = len(ref[0])
        out["heat_model"]["first power estimate" if exponent is None else f"power bank, exponent {exponent:g}"] = row
    (RESULTS / "power_check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
