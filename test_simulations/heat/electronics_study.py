"""Test 3: USB power budget, booster heat in the side bay, fan noise."""
import numpy as np

import laptop_model as lm
from plotstyle import BLUE, GREEN, MUTED, ORANGE, plt, save

p = lm.p
EFFICIENCY = [0.80, 0.85, 0.90, 0.95]
# chromium.googlesource.com/chromiumos/platform/ec .../docs/usb_power.md
PORTS = {"USB-A 3.x (0.9 A)": 4.5, "USB-C 1.5 A": 7.5, "10 W charger or power bank": 10.0,
         "USB-C 3 A": 15.0}   # W at 5 V
SURGE = 2.0             # start-up current / rated current [PLACEHOLDER]
SPOT_K_PER_W = 25.0     # booster chip above bay air [PLACEHOLDER]

# Side bay in Rear Left Base, about 35 x 113 x 20 mm [CAD]
BAY = dict(x=0.035, y=0.113, z=0.020)
SLOT_AREA = 7 * 0.00225 * 0.019      # m2, seven slots in the left wall [CAD]


def bay_temperature(watts, deck_temp):
    """Air temperature in the closed bay. Wall: 2.5 mm printed PLA."""
    inside, wall = 8.0, 0.15 / 0.0025
    top = bottom = BAY["x"] * BAY["y"]
    side = BAY["y"] * BAY["z"]                              # outer wall
    inner = (BAY["y"] + 2 * BAY["x"]) * BAY["z"]            # other walls, thick infill
    def u(outside):
        return 1 / (1 / inside + 1 / wall + 1 / outside)
    g_top, g_room = u(15.0) * top, u(5.0) * bottom + u(8.0) * side + 3.0 * inner
    # one-sided vent: half the slot area in, half out, at the buoyant velocity
    t = p.T_AMB + 10
    for _ in range(200):
        dt = max(t - p.T_AMB, 0.01)
        velocity = 0.25 * np.sqrt(9.81 * 0.019 * dt / 298)
        g_vent = p.RHO * p.CP * velocity * SLOT_AREA / 2
        new = (watts + g_top * deck_temp + (g_room + g_vent) * p.T_AMB) / (g_top + g_room + g_vent)
        t = 0.5 * (t + new)
    return t


def run(out):
    """Fan power is given twice: 'shop' uses the listed 0.1 A, 'cautious' the 0.13 A of
    the similar blower. Neither is reduced below 12 V, so both sit on the high side."""
    rows = {}
    for name, f in p.FANS.items():
        row = dict(noise_4_fans_dBA=dict(shop=round(f["dba_shop"] + 10 * np.log10(4), 1),
                                         cautious=round(f["dba"] + 10 * np.log10(4), 1)))
        for label, amps in (("shop", f["amps_shop"]), ("cautious", f["amps"])):
            fan_w = 4 * f["volts"] * amps
            by_eff = {}
            for eff in EFFICIENCY:
                need = fan_w / eff
                loss = need - fan_w
                bay = bay_temperature(loss, 46.6)
                by_eff[f"{eff:.2f}"] = dict(
                    input_W=round(need, 2), input_A_at_5V=round(need / 5, 2),
                    surge_A_at_5V=round(SURGE * need / 5, 2),
                    fits={port: bool(need <= w) for port, w in PORTS.items()},
                    booster_loss_W=round(loss, 2), bay_air_C=round(float(bay), 1),
                    booster_spot_C=round(float(bay + SPOT_K_PER_W * loss), 1))
            row[label] = dict(fan_power_W=round(fan_w, 2), by_efficiency=by_eff)
        rows[name] = row

    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for i, r in enumerate(rows.values()):
        lo, hi = (r[c]["by_efficiency"]["0.85"]["input_W"] for c in ("shop", "cautious"))
        ax.barh(i, lo, color=BLUE, height=0.5, label="At the shop's 0.10 A per fan" if i == 0 else None)
        ax.barh(i, hi - lo, left=lo, color=BLUE, alpha=0.4, height=0.5,
                label="At a similar fan's 0.13 A" if i == 0 else None)
        ax.text(hi + 0.15, i, f"{lo:.1f} to {hi:.1f} W", va="center", zorder=5,
                bbox=dict(fc="white", ec="none", pad=1.5))
    ax.set_yticks(range(len(rows)), [f"{f['volts']:.0f} V" + (" (now)" if n == p.FAN_BASE else "")
                                     for n, f in p.FANS.items()])
    for (port, watts), colour in zip(PORTS.items(), (ORANGE, GREEN, MUTED, MUTED)):
        ax.axvline(watts, color=colour, lw=1.5, ls="--")
        ax.text(watts, 2.48, port, rotation=20, color=colour, fontsize=8)
    ax.set(xlabel="Power taken from USB (W), booster at 85 %", xlim=(0, 17), ylim=(-0.5, 2.5))
    ax.legend(loc="lower right", fontsize=8, framealpha=1, edgecolor="none")
    ax.set_title("Four fans against USB limits", pad=62)
    save(fig, out / "usb_power.png")
    return dict(ports_W=PORTS, surge_factor=SURGE, fans=rows)
