"""Test 1b: correct the laptop model with the designer's own measurements.

Every input set is calibrated so that the laptop on the desk matches the measured
desk run exactly. The cooler run then has to come out right by itself.

1. Re-predict the measured cooler run with the first model.
2. Widen one assumption at a time and see whether any set matches.
3. Widen all suspects together, keep the sets that match, and predict other setups.
"""
import json
from pathlib import Path

import numpy as np

import flow_input
import laptop_model as lm
from laptop_model import p
from plotstyle import BLUE, GREEN, MUTED, ORANGE, plt, save

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "measurements.json").read_text())
HIGH, LOW, QUICK = (DATA[k] for k in ("full_session_high_load", "full_session_low_load", "quick_check_high_load"))
DRAWS, SEED = 400000, 11
ROOM = (18.0, 27.0)            # C, not measured. The GPU idled at 28 C on the cooler, so 27 is the top [PLACEHOLDER]
SEALED_GAP = (0.0, 0.3)        # mm left under the rubber band [PLACEHOLDER]
# Allowed mismatch, one standard deviation: one run each, room may have drifted [PLACEHOLDER]
SIGMA_CPU, SIGMA_GPU, SIGMA_RATIO = 2.0, 1.5, 0.25
VOLTS = {f"{v:g}V": v for v in (7.25, 9.0, 10.0, 12.0)}
for _name, _volts in VOLTS.items():
    p.FANS.setdefault(f"fit_{_name}", p._at_voltage(_volts))

# What each suspect is widened to. Names not in lm.RANGES are new inputs, zero in the first model.
WIDE = {
    "laptop_fan_cfm": (1.5, 11.0),
    "laptop_fan_pa": (30.0, 500.0),
    "operating_fraction": (0.10, 0.75),
    "fin_effectiveness": (0.20, 0.95),
    "fin_exponent": (0.30, 1.00),
    "fan_strength": (0.8, 1.6),
    "vent_match": (0.5, 1.2),
    "desk_share": (0.10, 0.90),          # laptop starved by the small gap above the desk
    "desk_reingestion": (0.00, 0.50),    # warm air drawn in on the desk
    "extra_W_K": (0.0, 2.0),             # per side at 10 V: blown air cooling the inside directly
}
JOINT = ("desk_share", "desk_reingestion", "extra_W_K")


def draw(wide, seed=SEED, n=DRAWS):
    flow = flow_input.load()
    s = lm.sample(n, seed, flow["recirculation_range"])
    rng = np.random.default_rng(seed + 1)
    s["room"] = rng.uniform(*ROOM, n)
    s["sealed_gap"] = rng.uniform(*SEALED_GAP, n)
    s["extra_W_K"] = np.zeros(n)
    # With the cooler's fans stopped, the laptop may still draw in some of the warm air it
    # does on the desk. The CFD only covers running fans, so the share is left free.
    s["fans_off_warm_share"] = rng.uniform(0, 1, n)
    for key in wide:
        s[key] = rng.uniform(*WIDE[key], n)
    g_cpu, g_gpu, ok = desk_calibration(s)
    return {k: v[ok] for k, v in s.items()}, g_cpu[ok], g_gpu[ok], flow


def desk_calibration(s):
    """Chip-to-sink conductances that give the measured desk run, solved directly."""
    desk, phi = HIGH["desk"], s["desk_reingestion"]
    q = lm.side_flow(s, 0, None, "desk")[0]
    a, b, _, _ = lm._sink(s, q, phi, 0.0)
    cpu, gpu = desk["cpu_C"] - s["room"], desk["gpu_C"] - s["room"]
    pipe = s["shared_pipe_W_K"] * (cpu - gpu)
    heat_cpu, heat_gpu = desk["cpu_W"] - pipe, desk["gpu_W"] + pipe
    drop_cpu, drop_gpu = cpu - (heat_cpu + b) / a, gpu - (heat_gpu + b) / a
    ok = (heat_cpu > 0) & (drop_cpu > heat_cpu / 50) & (drop_gpu > heat_gpu / 100)
    with np.errstate(divide="ignore", invalid="ignore"):
        return heat_cpu / drop_cpu, heat_gpu / drop_gpu, ok


def temps(model, mode, run, volts=10.0, sealed=True):
    """CPU and GPU temperature in C at the powers of a measured run."""
    s, g_cpu, g_gpu, flow = model
    s = dict(s)
    if sealed:
        s["rim_gap_mm"] = s["sealed_gap"]
    if mode == "cooler_off":
        s["cooler_reingestion"] = np.maximum(s["cooler_reingestion"], s["fans_off_warm_share"] * s["desk_reingestion"])
    extra = s["extra_W_K"] * (volts / 10.0) ** 0.8 if mode == "cooler" else 0.0
    fan = None if mode in ("desk", "raised") else f"fit_{volts:g}V"
    r = lm.predict(s, g_cpu, g_gpu, flow, fan, mode, run["cpu_W"], run["gpu_W"], extra)
    assert r["imbalance_W"] < 1e-6
    shift = s["room"] - p.T_AMB
    return r["cpu_C"] + shift, r["gpu_C"] + shift, r


def quick_ratio():
    """Share of the cooler's GPU gain that was already there with its fans off.

    Compares temperature rise per watt in the three quick checks, at a mid room value."""
    room = sum(ROOM) / 2
    r = {k: (QUICK[k]["gpu_C"] - room) / QUICK[k]["gpu_W"] for k in ("desk", "fans_off", "cooler")}
    return (r["desk"] - r["fans_off"]) / (r["desk"] - r["cooler"])


def likelihood(model, use_quick):
    cpu, gpu, _ = temps(model, "cooler", HIGH["cooler"])
    score = ((cpu - HIGH["cooler"]["cpu_C"]) / SIGMA_CPU) ** 2 + ((gpu - HIGH["cooler"]["gpu_C"]) / SIGMA_GPU) ** 2
    if use_quick:
        base = HIGH["desk"]["gpu_C"]
        off = temps(model, "cooler_off", HIGH["desk"], 7.25, False)[1] - base
        on = temps(model, "cooler", HIGH["desk"], 7.25, False)[1] - base
        score = score + ((off / on - quick_ratio()) / SIGMA_RATIO) ** 2
    return np.exp(-score / 2)


def pct(x):
    lo, mid, hi = np.percentile(x, [10, 50, 90])
    return dict(p10=round(float(lo), 2), median=round(float(mid), 2), p90=round(float(hi), 2))


def keep(model, mask):
    s, a, b, flow = model
    return {k: v[mask] for k, v in s.items()}, a[mask], b[mask], flow


def first_model():
    """The model as published before the measurement, at the measured powers and 10 V."""
    flow = flow_input.load()
    s = lm.sample(24000, 82, flow["recirculation_range"])
    a, b, ok = lm.calibrate(s)
    s, a, b = {k: v[ok] for k, v in s.items()}, a[ok], b[ok]
    s["rim_gap_mm"] = np.random.default_rng(1).uniform(*SEALED_GAP, len(a))
    desk = lm.predict(s, a, b, flow, None, "desk", HIGH["desk"]["cpu_W"], HIGH["desk"]["gpu_W"])
    cool = lm.predict(s, a, b, flow, "fit_10V", "cooler", HIGH["cooler"]["cpu_W"], HIGH["cooler"]["gpu_W"])
    return {c: pct(cool[f"{c}_C"] - desk[f"{c}_C"]) for c in ("cpu", "gpu")}


def figure(out):
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 3.9))
    fit = out["corrected"]
    for i, chip in enumerate(("gpu", "cpu")):
        start = HIGH["desk"][f"{chip}_C"]
        run = fit["cooler_run"][chip]
        bars = ((out["first_model_change"][chip], ORANGE, "First model"),
                ({k: v - start for k, v in run.items()}, BLUE, "Corrected model"))
        for j, (c, colour, label) in enumerate(bars):
            y = 1.5 * i + 0.4 * j
            left.plot([c["p10"], c["p90"]], [y, y], color=colour, lw=6, alpha=0.35, solid_capstyle="round")
            left.plot(c["median"], y, "o", color=colour, ms=8, label=label if i == 0 else None)
            left.annotate(f"{c['median']:+.1f}", (c["median"], y), (0, 8), textcoords="offset points", ha="center")
        value = out["measured_change"][chip]
        left.plot(value, 1.5 * i + 0.8, "D", color=GREEN, ms=8, label="Measured" if i == 0 else None)
        left.annotate(f"{value:+.1f}", (value, 1.5 * i + 0.8), (0, 8), textcoords="offset points", ha="center")
    left.set_yticks([0.4, 1.9], ["GPU", "CPU\n(8 W more\non the cooler)"])
    left.set(title="The measured run: desk to 10 V", xlabel="Temperature change (°C)", ylim=(2.7, -0.5))
    left.legend(frameon=False, loc="lower right", fontsize=8)
    rows = (("lifted", "Lifted, no cooler"), ("fans_off_no_seal", "Cooler, fans off"), ("9V_sealed", "Cooler, 9 V"),
            ("10V_sealed", "Cooler, 10 V (now)"), ("12V_sealed", "Cooler, 12 V"))
    for i, (key, _) in enumerate(rows):
        c = fit["change_at_desk_power"][key]["gpu"]
        right.plot([c["p10"], c["p90"]], [i, i], color=BLUE, lw=6, alpha=0.35, solid_capstyle="round")
        right.plot(c["median"], i, "o", color=BLUE, ms=8)
        right.annotate(f"{c['median']:+.1f}", (c["median"], i), (0, 8), textcoords="offset points", ha="center")
    right.set_yticks(range(len(rows)), [label for _, label in rows])
    right.set(title="Corrected model: GPU in each setup", xlabel="Change from the desk at equal chip power (°C)",
              ylim=(4.6, -0.6))
    for ax in (left, right):
        ax.axvline(0, color=MUTED, lw=1)
    fig.suptitle("Dot: median, bar: 10-90 % of matching input sets.", fontsize=9, color=MUTED)
    save(fig, HERE / "results/measured_fit.png")


def main():
    out = dict(measured_change={c: round(HIGH["cooler"][f"{c}_C"] - HIGH["desk"][f"{c}_C"], 2) for c in ("cpu", "gpu")},
               first_model_change=first_model(), quick_ratio=round(quick_ratio(), 2), one_at_a_time={})
    rng = np.random.default_rng(SEED)
    for key in (None, *WIDE):
        model = draw([key] if key else [])
        like = likelihood(model, False)
        n = int((rng.random(len(like)) < like).sum())
        gpu = temps(model, "cooler", HIGH["cooler"])[1] - HIGH["desk"]["gpu_C"]
        row = dict(matching_per_10000=round(1e4 * n / DRAWS, 1), best_likelihood=round(float(like.max()), 3),
                   gpu_change=pct(gpu))
        if n > 200:
            kept = keep(model, rng.random(len(like)) < like)
            base = HIGH["desk"]["gpu_C"]
            off = temps(kept, "cooler_off", HIGH["desk"], 7.25, False)[1] - base
            on = temps(kept, "cooler", HIGH["desk"], 7.25, False)[1] - base
            twelve = temps(kept, "cooler", HIGH["cooler"], 12.0)[1] - temps(kept, "cooler", HIGH["cooler"])[1]
            lifted = temps(kept, "raised", HIGH["desk"])[1] - base
            row.update(needed=pct(kept[0][key]), fans_off_ratio=pct(off / on), gpu_12V_vs_10V=pct(twelve),
                       gpu_lifted=pct(lifted))
        out["one_at_a_time"][key or "first ranges"] = row
        print(key, row)

    model = draw(JOINT)
    like = likelihood(model, True)
    kept = keep(model, rng.random(len(like)) < like)
    s = kept[0]
    fit = dict(accepted=len(s["room"]), inputs={k: pct(v) for k, v in s.items() if not k.startswith("cal_")})
    desk, cool = HIGH["desk"], HIGH["cooler"]
    fit["laptop_flow_cfm_desk"] = pct(temps(kept, "desk", desk)[2]["laptop_flow_cfm"])
    fit["change_at_desk_power"] = {}
    cases = {"lifted": ("raised", 10.0, True), "fans_off_no_seal": ("cooler_off", 10.0, False),
             **{f"{n}_{w}": ("cooler", v, w == "sealed") for n, v in VOLTS.items() for w in ("sealed", "no_seal")}}
    for name, (mode, volts, sealed) in cases.items():
        c, g, _ = temps(kept, mode, desk, volts, sealed)
        fit["change_at_desk_power"][name] = dict(cpu=pct(c - desk["cpu_C"]), gpu=pct(g - desk["gpu_C"]))
    c10, g10, _ = temps(kept, "cooler", cool)
    c12, g12, r12 = temps(kept, "cooler", cool, 12.0)
    fit["12V_against_10V_sealed"] = dict(cpu=pct(c12 - c10), gpu=pct(g12 - g10))
    c, g, _ = temps(kept, "cooler", cool, 10.0, False)
    fit["seal_effect_10V"] = dict(cpu=pct(c10 - c), gpu=pct(g10 - g))
    fit["cooler_run"] = dict(cpu=pct(c10), gpu=pct(g10))
    # Not used in the fit: minutes 6 to 10 at low load
    low = {k: temps(kept, m, LOW[k]) for k, m in (("desk", "desk"), ("cooler", "cooler"))}
    fit["low_load_check"] = {c: dict(measured=round(LOW["cooler"][f"{c}_C"] - LOW["desk"][f"{c}_C"], 2),
                                     model=pct(low["cooler"][i] - low["desk"][i]),
                                     desk_measured_C=LOW["desk"][f"{c}_C"], desk_model_C=pct(low["desk"][i])) for i, c in enumerate(("cpu", "gpu"))}
    out["corrected"] = fit
    figure(out)
    (HERE / "results/measured_fit.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(fit, indent=1))


if __name__ == "__main__":
    main()
