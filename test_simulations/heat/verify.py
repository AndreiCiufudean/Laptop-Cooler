"""Checks: calibration, energy balance, seed stability, mesh refinement."""
import numpy as np

import body_study
import flow_input
import laptop_model as lm
import laptop_study
from geometry import BASES, COVERS, load

flow = flow_input.load()
p = lm.p


def main():
    medians = []
    for seed in (1, 2, 3):
        s = lm.sample(12000, seed, flow["recirculation_range"])
        gc, gg, ok = lm.calibrate(s)
        s, gc, gg = {k: v[ok] for k, v in s.items()}, gc[ok], gg[ok]
        cpu = lm.predict(s, gc, gg, flow, None, "desk", s["cal_cpu_only_W"], lm.IDLE_GPU_W)["cpu_C"]
        gpu = lm.predict(s, gc, gg, flow, None, "desk", s["cal_gaming_cpu_W"], p.GPU_TGP)["gpu_C"]
        assert np.abs(cpu - p.CPU_STRESS_T).max() < 0.1 and np.abs(gpu - p.GPU_GAMING_T).max() < 0.1
        load_w = laptop_study.LOADS["gaming"]
        a = lm.predict(s, gc, gg, flow, None, "desk", *load_w)
        b = lm.predict(s, gc, gg, flow, p.FAN_BASE, "cooler", *load_w)
        assert max(a["imbalance_W"], b["imbalance_W"]) < 1e-6
        medians.append(float(np.median(b["gpu_C"] - a["gpu_C"])))
    print("calibration and energy balance pass; median GPU change by seed:", np.round(medians, 2))

    parts = [load(n) for n in BASES + COVERS]
    for h in (1e-3, 0.5e-3, 0.25e-3):
        body_study.H = h
        field, err = body_study.solve(*body_study.raster(60, parts), 46.6, 60.0, 31.0, True)
        print(f"cell {h*1000:.2f} mm: hottest {np.nanmax(field):.2f} C, mean {np.nanmean(field):.2f} C, imbalance {err:.1e}")


if __name__ == "__main__":
    main()
