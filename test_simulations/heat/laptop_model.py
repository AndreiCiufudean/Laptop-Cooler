"""Laptop + cooler network: flow balance, calibration and temperatures.

All functions work on arrays with one entry per Monte Carlo sample.
Two sides, 0 = CPU heatsink, 1 = GPU heatsink. Each has one laptop fan and,
when the cooler is used, two blowers feeding a sealed-ish plenum below the vent.
Temperatures are rises above room air unless a name ends in _C.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import params as p  # noqa: E402

RIM_LENGTH = 0.31        # m, perimeter of one hexagonal outlet [CAD]
MOUTH_AREA = 220e-6       # m2, 17.6 x 12.5 mm duct mouth at each blower [CAD]
CD = 0.6                 # discharge coefficient of the rim gap
IDLE_GPU_W = 5.0         # W during the CPU-only calibration test

# name: (low, high) of a uniform distribution. Every entry is a [PLACEHOLDER].
RANGES = {
    "laptop_fan_cfm": (5.0, 11.0),       # one laptop fan, free air
    "laptop_fan_pa": (100.0, 300.0),     # one laptop fan, shut-off pressure
    "operating_fraction": (0.45, 0.75),  # flow on the desk / free-air flow
    "vent_match": (1.00, 1.20),          # extra laptop resistance when fed only through the hexagon
    # Share of the laptop's flow resistance caused by the small gap above the desk.
    # Hand check: 5.7 CFM through a 0.3 m x 2-3 mm gap loses 11-25 Pa, about 9-20 % of
    # the total. The designer reports throttling flat on the desk and a clear gain from
    # lifting the laptop, so the range starts at the hand check and reaches higher.
    "desk_share": (0.10, 0.50),
    "fin_effectiveness": (0.45, 0.80),   # heatsink effectiveness at the desk flow
    "fin_exponent": (0.30, 0.70),        # fin UA grows with flow^this
    "shared_pipe_W_K": (0.3, 3.0),       # CPU-GPU coupling
    "cal_cpu_only_W": (45.0, 70.0),      # CPU power during the published 98 C test
    "cal_gaming_cpu_W": (15.0, 35.0),    # CPU power during the published 82 C gaming test
    "desk_reingestion": (0.00, 0.10),    # exhaust returning to the intake, no cooler
    "cooler_reingestion": (0.00, 0.30),  # same with cooler (narrowed if CFD gives a value)
    "rim_gap_mm": (0.1, 2.0),            # gap between rim and laptop
    "duct_k_factor": (0.7, 1.4),         # error band on the duct loss
    "fan_strength": (0.8, 1.2),          # real blower against the scaled curve, flow and speed
    "fit_loss_heads": (0.0, 1.0),        # step loss blower to duct, in dynamic heads
    "stopped_fan_k": (1.0, 3.0),         # stopped blower loss / (p0/q0^2)
}


def sample(n, seed, recirculation_range=None):
    rng = np.random.default_rng(seed)
    s = {key: rng.uniform(lo, hi, n) for key, (lo, hi) in RANGES.items()}
    if recirculation_range is not None:      # from the CFD
        s["cooler_reingestion"] = rng.uniform(*recirculation_range, n)
    return s


def median_sample(recirculation=None):
    s = {key: np.array([(lo + hi) / 2]) for key, (lo, hi) in RANGES.items()}
    if recirculation is not None:
        s["cooler_reingestion"] = np.array([recirculation])
    return s


def _laptop(s):
    q0 = s["laptop_fan_cfm"] * p.CFM
    p0 = s["laptop_fan_pa"]
    q_desk = s["operating_fraction"] * q0
    k_total = p0 * (1 - s["operating_fraction"] ** 2) / q_desk ** 2
    return q0, p0, q_desk, k_total


def side_flow(s, duct_k, fan, mode):
    """Flow through one laptop heatsink.

    mode: 'desk', 'raised' (no cooler, no desk gap loss), 'cooler', 'cooler_off'.
    Returns heatsink flow, total blower flow, plenum pressure, leak (out = +).
    """
    q0, p0, q_desk, k_total = _laptop(s)
    slope = p0 / q0 ** 2
    if mode == "desk":
        return q_desk, 0 * q_desk, 0 * q_desk, 0 * q_desk
    k_open = k_total * (1 - s["desk_share"])
    if mode.startswith("cooler"):
        k_open = k_open * s["vent_match"]
    if mode == "raised":
        return np.sqrt(p0 / (slope + k_open)), 0 * q_desk, 0 * q_desk, 0 * q_desk

    fan_q0, fan_p0 = p.fan_curve(fan)
    fan_q0, fan_p0 = fan_q0 * s["fan_strength"], fan_p0 * s["fan_strength"] ** 2
    fan_slope = fan_p0 / fan_q0 ** 2
    k = duct_k * s["duct_k_factor"] + s["fit_loss_heads"] * 0.5 * p.RHO / MOUTH_AREA ** 2
    leak_area = CD * RIM_LENGTH * s["rim_gap_mm"] / 1000

    def flows(pressure):
        q_laptop = np.sqrt(np.maximum(p0 + pressure, 0) / (slope + k_open))
        leak = np.sign(pressure) * leak_area * np.sqrt(2 * np.abs(pressure) / p.RHO)
        if mode == "cooler":
            head = fan_p0 - pressure
            blowers = 2 * np.sign(head) * np.sqrt(np.abs(head) / (fan_slope + k))
        else:
            blowers = -2 * np.sign(pressure) * np.sqrt(
                np.abs(pressure) / (k + s["stopped_fan_k"] * fan_slope))
        return q_laptop, leak, blowers

    lo, hi = -p0, np.full_like(p0, fan_p0)
    for _ in range(60):                       # bisection on plenum pressure
        mid = (lo + hi) / 2
        q_laptop, leak, blowers = flows(mid)
        surplus = blowers - q_laptop - leak
        lo, hi = np.where(surplus > 0, mid, lo), np.where(surplus > 0, hi, mid)
    q_laptop, leak, blowers = flows(mid)
    return q_laptop, blowers, mid, leak


def _sink(s, q, phi, preheat, extra=0.0):
    """Per side: heat to air = a*T_sink - b, all as rises above room.

    extra: W/K carried straight from the heatsink to the blown air, outside the fins."""
    _, _, q_desk, _ = _laptop(s)
    c_desk = p.RHO * p.CP * q_desk
    ua = -np.log(1 - s["fin_effectiveness"]) * c_desk * (q / q_desk) ** s["fin_exponent"]
    c = p.RHO * p.CP * q
    eff = 1 - np.exp(-ua / c)
    # inlet = phi*exhaust + preheat ; exhaust = inlet + eff*(sink - inlet)
    denom = 1 - phi * (1 - eff)
    a = c * eff * (1 - phi * eff / denom) + extra
    b = c * eff * preheat / denom + extra * preheat
    return a, b, eff, c


def solve(s, g_cpu, g_gpu, q, phi, preheat, cpu_w, gpu_w, extra=0.0):
    """Steady state. Returns chip temperatures, sink temperatures, air out, imbalance."""
    a0, b0, eff0, c0 = _sink(s, q[0], phi, preheat[0], extra)
    a1, b1, eff1, c1 = _sink(s, q[1], phi, preheat[1], extra)
    gx = s["shared_pipe_W_K"]
    zero = np.zeros_like(a0)
    cpu_w, gpu_w = cpu_w + zero, gpu_w + zero
    m = np.array([[g_cpu + gx, -gx, -g_cpu, zero],
                  [-gx, g_gpu + gx, zero, -g_gpu],
                  [-g_cpu, zero, g_cpu + a0, zero],
                  [zero, -g_gpu, zero, g_gpu + a1]]).transpose(2, 0, 1)
    rhs = np.array([cpu_w, gpu_w, b0, b1]).T
    t = np.linalg.solve(m, rhs[..., None])[..., 0].T
    exhaust, heat = [], []
    for sink, eff, c, pre in ((t[2], eff0, c0, preheat[0]), (t[3], eff1, c1, preheat[1])):
        inlet = (phi * eff * sink + pre) / (1 - phi * (1 - eff))
        exhaust.append(inlet + eff * (sink - inlet))
        heat.append(c * (exhaust[-1] - inlet) + extra * (sink - pre))
    imbalance = np.max(np.abs(heat[0] + heat[1] - cpu_w - gpu_w))
    return t[0], t[1], exhaust, imbalance


def calibrate(s):
    """Find chip-to-sink conductances that hit both published temperatures.

    Newton iteration on log conductance. Returns g_cpu, g_gpu, mask of samples
    that can match both published numbers with physical conductances."""
    q = [side_flow(s, 0, None, "desk")[0]] * 2
    phi = s["desk_reingestion"]
    target_cpu, target_gpu = p.CPU_STRESS_T - p.T_AMB, p.GPU_GAMING_T - p.T_AMB

    def residual(x):
        g0, g1 = np.exp(x)
        cpu = solve(s, g0, g1, q, phi, [0, 0], s["cal_cpu_only_W"], IDLE_GPU_W)[0]
        gpu = solve(s, g0, g1, q, phi, [0, 0], s["cal_gaming_cpu_W"], p.GPU_TGP)[1]
        return np.array([cpu - target_cpu, gpu - target_gpu])

    x = np.zeros((2, len(phi)))
    x[1] = 1.5
    for _ in range(60):
        r = residual(x)
        h = 1e-4
        j0 = (residual(x + np.array([[h], [0]])) - r) / h
        j1 = (residual(x + np.array([[0], [h]])) - r) / h
        det = j0[0] * j1[1] - j1[0] * j0[1]
        det = np.where(np.abs(det) < 1e-9, 1e-9, det)
        step = np.array([(r[0] * j1[1] - r[1] * j1[0]) / det,
                         (r[1] * j0[0] - r[0] * j0[1]) / det])
        x = np.clip(x - np.clip(step, -0.5, 0.5), np.log(0.05), np.log(200))
    err = np.max(np.abs(residual(x)), axis=0)
    g = np.exp(x)
    ok = (err < 0.05) & (g[0] < 50) & (g[1] < 100)
    return g[0], g[1], ok


def predict(s, g_cpu, g_gpu, flow, fan, mode, cpu_w=p.CPU_POWER, gpu_w=p.GPU_TGP,
            extra=0.0):
    """Temperatures in C plus flow details for one scenario."""
    # CPU side = left duct is an assumption; the two ducts are nearly alike.
    sides = [side_flow(s, k, fan, mode) for k in (flow["k_left"], flow["k_right"])]
    q = [side[0] for side in sides]
    phi = s["cooler_reingestion"] if mode.startswith("cooler") else s["desk_reingestion"]
    preheat = [np.zeros_like(q[0])] * 2
    if mode == "cooler":
        f = p.FANS[fan]
        watts = 2 * f["volts"] * f["amps"]     # two blowers, all power ends as heat
        preheat = [watts / (p.RHO * p.CP * side[1]) for side in sides]
    cpu, gpu, exhaust, imbalance = solve(s, g_cpu, g_gpu, q, phi, preheat, cpu_w, gpu_w, extra)
    drawn = side_flow(s, 0, None, "desk")[0]
    return dict(cpu_C=cpu + p.T_AMB, gpu_C=gpu + p.T_AMB,
                exhaust_cpu_C=exhaust[0] + p.T_AMB, exhaust_gpu_C=exhaust[1] + p.T_AMB,
                flow_gain_pct=100 * ((q[0] + q[1]) / (2 * drawn) - 1),
                laptop_flow_cfm=(q[0] + q[1]) / p.CFM,
                blower_flow_cfm=(sides[0][1] + sides[1][1]) / p.CFM,
                leak_pct_of_blower=100 * (sides[0][3] + sides[1][3])
                / np.where(mode == "cooler", sides[0][1] + sides[1][1], np.nan),
                plenum_pa=(sides[0][2] + sides[1][2]) / 2,
                fan_preheat_K=(preheat[0] + preheat[1]) / 2,
                imbalance_W=imbalance)
