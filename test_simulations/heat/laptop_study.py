"""Test 1: laptop temperatures with and without the cooler (Monte Carlo)."""
import numpy as np

import laptop_model as lm
from laptop_model import p
from plotstyle import BLUE, GREEN, MUTED, ORANGE, RED, plt, save

DRAWS, SEED = 24000, 82
LOADS = {"gaming": (25.0, p.GPU_TGP), "full_load": (p.CPU_POWER, p.GPU_TGP)}   # W
SCENARIOS = {
    "desk": ("desk", None),
    "raised_no_cooler": ("raised", None),
    "cooler_fans_off": ("cooler_off", p.FAN_BASE),
    **{f"cooler_{name}": ("cooler", name) for name in p.FANS},
}


def pct(x):
    lo, mid, hi = np.percentile(x, [10, 50, 90])
    return dict(p10=round(float(lo), 2), median=round(float(mid), 2), p90=round(float(hi), 2))


def _accepted(flow):
    s = lm.sample(DRAWS, SEED, flow["recirculation_range"])
    g_cpu, g_gpu, ok = lm.calibrate(s)
    s = {k: v[ok] for k, v in s.items()}
    return s, g_cpu[ok], g_gpu[ok], float(ok.mean())


def _sensitivity(s, delta):
    """Share of the spread in delta explained by each input, and its low/high effect."""
    rows = []
    for key, value in s.items():
        order = np.array_split(np.argsort(value), 10)
        means = np.array([delta[i].mean() for i in order])
        rows.append(dict(input=key, low=round(float(means[0]), 2), high=round(float(means[-1]), 2),
                         variance_share=round(float(means.var() / delta.var()), 3)))
    return sorted(rows, key=lambda r: -r["variance_share"])


def _transient(s, gc, gg, flow, index):
    """Warm-up from idle, then the cooler is switched on at 15 min. Heat capacities
    are placeholders, so only the time scale is meaningful."""
    one = {k: v[index:index + 1] for k, v in s.items()}
    gc, gg = gc[index:index + 1], gg[index:index + 1]
    caps = np.array([40.0, 60.0, 120.0, 150.0])     # J/K: CPU, GPU, two sinks [PLACEHOLDER]
    cpu_w, gpu_w = LOADS["gaming"]
    gx = one["shared_pipe_W_K"][0]
    times, temps, t = [], [], np.array([20.0, 18.0, 14.0, 14.0])
    dt = 0.5
    for step in range(int(1800 / dt)):
        on = step * dt >= 900
        mode, fan = ("cooler", p.FAN_BASE) if on else ("desk", None)
        if step in (0, int(900 / dt)):
            q = [lm.side_flow(one, k, fan, mode) for k in (flow["k_left"], flow["k_right"])]
            phi = one["cooler_reingestion" if on else "desk_reingestion"]
            f = p.FANS[p.FAN_BASE]
            pre = [2 * f["volts"] * f["amps"] / (p.RHO * p.CP * x[1]) if on else 0 * x[0] for x in q]
            ab = [lm._sink(one, q[i][0], phi, pre[i])[:2] for i in (0, 1)]
        pipe = gx * (t[0] - t[1])
        up_c, up_g = gc[0] * (t[0] - t[2]), gg[0] * (t[1] - t[3])
        power = np.array([cpu_w - up_c - pipe, gpu_w - up_g + pipe,
                          up_c - (ab[0][0][0] * t[2] - ab[0][1][0]),
                          up_g - (ab[1][0][0] * t[3] - ab[1][1][0])])
        times.append(step * dt / 60)
        temps.append(t[:2] + p.T_AMB)
        t = t + dt * power / caps
    return np.array(times), np.array(temps)


def run(flow, out):
    s, gc, gg, accepted = _accepted(flow)
    result = dict(draws=DRAWS, seed=SEED, accepted_fraction=round(accepted, 3),
                  accepted_samples=len(gc), loads={}, chip_to_sink_W_K=dict(cpu=pct(gc), gpu=pct(gg)))
    worst_imbalance, keep = 0.0, {}
    for load, (cw, gw) in LOADS.items():
        base = lm.predict(s, gc, gg, flow, None, "desk", cw, gw)
        rows = {}
        for name, (mode, fan) in SCENARIOS.items():
            r = lm.predict(s, gc, gg, flow, fan, mode, cw, gw)
            worst_imbalance = max(worst_imbalance, float(r["imbalance_W"]))
            row = {k: pct(r[k]) for k in ("cpu_C", "gpu_C", "exhaust_cpu_C", "exhaust_gpu_C", "flow_gain_pct",
                                          "laptop_flow_cfm")}
            row["cpu_change_K"] = pct(r["cpu_C"] - base["cpu_C"])
            row["gpu_change_K"] = pct(r["gpu_C"] - base["gpu_C"])
            row["chance_gpu_cooler"] = round(float(np.mean(r["gpu_C"] < base["gpu_C"])), 2)
            if mode == "cooler":
                for k in ("blower_flow_cfm", "leak_pct_of_blower", "plenum_pa", "fan_preheat_K"):
                    row[k] = pct(r[k])
            rows[name] = row
            keep[load, name] = r
        result["loads"][load] = rows
    result["max_energy_imbalance_W"] = worst_imbalance

    # Same cooler, but no more exhaust re-ingestion than on the desk
    clean = dict(s, cooler_reingestion=s["desk_reingestion"])
    cw, gw = LOADS["gaming"]
    base = keep["gaming", "desk"]
    r = lm.predict(clean, gc, gg, flow, p.FAN_BASE, "cooler", cw, gw)
    result["no_extra_reingestion_gaming"] = dict(cpu_change_K=pct(r["cpu_C"] - base["cpu_C"]),
                                                 gpu_change_K=pct(r["gpu_C"] - base["gpu_C"]))

    # If the laptop also blows half of its exhaust out of the back, as one review says
    if flow["recirculation_rear_vents"] is not None:
        rear = dict(s, cooler_reingestion=np.full_like(gc, flow["recirculation_rear_vents"]))
        r = lm.predict(rear, gc, gg, flow, p.FAN_BASE, "cooler", cw, gw)
        result["half_exhaust_at_back_gaming"] = dict(
            reingestion=round(flow["recirculation_rear_vents"], 3),
            cpu_change_K=pct(r["cpu_C"] - base["cpu_C"]), gpu_change_K=pct(r["gpu_C"] - base["gpu_C"]))

    # Against the laptop merely lifted, with nothing blowing
    r, lifted = keep["gaming", f"cooler_{p.FAN_BASE}"], keep["gaming", "raised_no_cooler"]
    result["cooler_against_just_lifting_gaming"] = {
        f"{c}_change_K": pct(r[f"{c}_C"] - lifted[f"{c}_C"]) for c in ("cpu", "gpu")}

    # Break-even re-ingestion
    grid = np.linspace(0, 0.5, 26)
    curve = {}
    for fan in p.FANS:
        med = []
        for phi in grid:
            r = lm.predict(dict(s, cooler_reingestion=np.full_like(gc, phi)), gc, gg, flow, fan, "cooler", cw, gw)
            med.append(np.percentile(r["gpu_C"] - base["gpu_C"], [10, 50, 90]))
        curve[fan] = np.array(med)
    result["break_even_reingestion"] = {
        fan: round(float(np.interp(0, c[:, 1], grid)), 3) for fan, c in curve.items()}

    delta = keep["gaming", f"cooler_{p.FAN_BASE}"]["gpu_C"] - base["gpu_C"]
    result["sensitivity_gpu_change"] = _sensitivity(s, delta)
    index = int(np.argmin(np.abs(delta - np.median(delta))
                          + np.abs(base["gpu_C"] - np.median(base["gpu_C"]))))
    times, temps = _transient(s, gc, gg, flow, index)
    end = temps[times < 15][-1]
    rise = end - temps[0]
    result["transient"] = dict(
        minutes_to_95pct={n: round(float(times[np.argmax(temps[:, i] - temps[0, i] > 0.95 * rise[i])]), 1)
                          for i, n in enumerate(("cpu", "gpu"))},
        end_desk_C=end.round(1).tolist(), end_cooler_C=temps[-1].round(1).tolist())

    # Figures
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), sharey=True)
    names = list(SCENARIOS)[1:]
    labels = ["Raised, no cooler", "Cooler, fans off", "Cooler, 6 V", "Cooler, 9 V (now)", "Cooler, 12 V"]
    for ax, chip in zip(axes, ("cpu", "gpu")):
        for i, name in enumerate(names):
            c = result["loads"]["gaming"][name][f"{chip}_change_K"]
            ax.plot([c["p10"], c["p90"]], [i, i], color=BLUE, lw=6, alpha=0.35, solid_capstyle="round")
            ax.plot(c["median"], i, "o", color=BLUE, ms=8)
            ax.annotate(f"{c['median']:+.1f}", (c["median"], i), (0, 9), textcoords="offset points", ha="center")
        ax.axvline(0, color=MUTED, lw=1)
        ax.set(title=f"{chip.upper()} temperature change", xlabel="K versus laptop flat on the desk", ylim=(-0.5, 4.7))
    axes[0].set_yticks(range(5), labels)
    axes[0].invert_yaxis()
    fig.suptitle("Gaming load. Dot: median, bar: 10-90 % of samples. Left of zero is cooler.", fontsize=9, color=MUTED)
    save(fig, out / "laptop_temperature_change.png")

    fig, ax = plt.subplots(figsize=(7, 4))
    for fan, colour, label in zip(p.FANS, (GREEN, BLUE, ORANGE), ("6 V", "9 V (now)", "12 V")):
        ax.plot(100 * grid, curve[fan][:, 1], color=colour, lw=2, label=label)
    c = curve[p.FAN_BASE]
    ax.fill_between(100 * grid, c[:, 0], c[:, 2], color=BLUE, alpha=0.15, label="9 V, 10-90 %")
    ax.axhline(0, color=MUTED, lw=1)
    ax.set(title="Hot exhaust drawn back in decides the result", xlabel="Exhaust air in the blower intake (%)",
           ylabel="GPU change versus desk (K)")
    ax.legend(frameon=False)
    save(fig, out / "reingestion_effect.png")

    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    rows = result["sensitivity_gpu_change"][:9]
    for i, row in enumerate(rows):
        ax.plot([row["low"], row["high"]], [i, i], color=MUTED, lw=2)
        ax.plot(row["low"], i, "o", color=BLUE, label="Input in lowest tenth" if i == 0 else None)
        ax.plot(row["high"], i, "o", color=RED, label="Input in highest tenth" if i == 0 else None)
    ax.set_yticks(range(len(rows)), [r["input"].replace("_", " ") for r in rows])
    ax.invert_yaxis()
    ax.set(title="What the GPU result depends on", xlabel="Mean GPU change at 9 V (K)")
    ax.legend(frameon=False, loc="lower right")
    save(fig, out / "sensitivity.png")

    fig, ax = plt.subplots(figsize=(7, 3.8))
    for i, (name, colour) in enumerate((("CPU", ORANGE), ("GPU", BLUE))):
        ax.plot(times, temps[:, i], color=colour, lw=2, label=name)
    ax.axvline(15, color=MUTED, lw=1, ls="--")
    ax.text(15.3, temps.min(), "cooler on")
    ax.set(title="Warm-up from idle, one typical sample", xlabel="Minutes", ylabel="Temperature (C)")
    ax.legend(frameon=False)
    save(fig, out / "warm_up.png")
    return result
