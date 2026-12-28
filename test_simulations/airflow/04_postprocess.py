"""Turn the raw CFD runs into numbers, figures and results/summary.json."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.interpolate import griddata

import foam

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from params import FANS, fan_curve  # noqa: E402

RES = HERE / "results"
RHO = 1.184
RAW = foam.ROOT / "raw"


def raw(prefix=""):
    return {p.stem: json.loads(p.read_text()) for p in sorted(RAW.glob(f"{prefix}*.json"))}


def outlet_stats(name, side):
    """Quality of the flow leaving the hexagon (time-averaged field)."""
    _, patches, _ = foam.read_snapshots(foam.ROOT / f"run_{name}")
    c = patches["outlet"].cell_data
    a, u = np.asarray(c["Area"]), np.asarray(c["U"])
    w, sp = u[:, 2], np.linalg.norm(u, axis=1)
    xy = patches["outlet"].cell_centers().points * 1e3
    q = (w * a).sum()
    wm = q / a.sum()
    up = w > 0
    order = np.argsort(-w)
    ca, cq = np.cumsum(a[order]), np.cumsum((w * a)[order])
    tilt = np.degrees(np.arccos(np.clip(w[up] / sp[up], -1, 1)))
    s = dict(mean_w=wm, max_w=float(w.max()),
             uniformity_index=float(1 - (abs(w - wm) * a).sum() / (2 * wm * a.sum())),
             reversed_area=float(a[w < 0].sum() / a.sum()),
             dead_area=float(a[w < 0.25 * wm].sum() / a.sum()),
             backflow_share=float(-(w * a)[w < 0].sum() / q),
             area_for_80pct_flow=float(ca[np.searchsorted(cq, 0.8 * q)] / a.sum()),
             mean_tilt_deg=float((tilt * (w * a)[up]).sum() / (w * a)[up].sum()),
             front_half_share=float((w * a)[xy[:, 1] < 55].sum() / q),
             left_half_share=float((w * a)[True
                                            & (xy[:, 0] < (-75 if side == "left" else 75))].sum() / q))
    return s, xy, w, a


def slice_field(name, z=9.0):
    mesh, _, _ = foam.read_snapshots(foam.ROOT / f"run_{name}")
    return mesh, mesh.slice(normal="z", origin=(0, 0, z * 1e-3))


def passages(mesh, side, y=110.0):
    """Flow through each of the six passages and its reversed share, at constant y."""
    s = mesh.slice(normal="y", origin=(0, y * 1e-3, 0)).compute_cell_sizes(length=False, volume=False)
    conn = s.connectivity()
    x = conn.cell_centers().points[:, 0] * 1e3
    v, a, rid = -np.asarray(conn["U"])[:, 1], np.asarray(conn["Area"]), np.asarray(conn.cell_data["RegionId"])
    out = []
    for r in np.unique(rid):
        m = rid == r
        out.append(dict(x=float((x[m] * a[m]).sum() / a[m].sum()), q=float((v * a)[m].sum()),
                        area_mm2=float(a[m].sum() * 1e6),
                        reversed_area=float(a[m & (v < 0)].sum() / a[m].sum())))
    out = sorted((o for o in out if o["area_mm2"] > 5), key=lambda o: o["x"])
    tot = sum(o["q"] for o in out)
    for o in out:
        o["share"] = o["q"] / tot
    return out


def operating(ks, name, pb=0.0):
    """Flow per duct where the blower curve meets the duct's static curve.

    ks = static pressure at each mouth / q_blower^2. pb adds a uniform pressure at the
    laptop vent (positive resists, negative = laptop suction)."""
    q0, p0 = fan_curve(name)
    total = 0.0
    for k in ks:
        q2 = (p0 - pb) / (p0 / q0 ** 2 + k)
        total += np.sqrt(max(q2, 0))
    return total


def draw_ducts(titles, path):
    """Speed in the tunnels and at the outlet, one column per run. titles: {run: title}."""
    names = [n for n in titles if (foam.ROOT / f"run_{n}").exists()]
    fig, ax = plt.subplots(2, len(names), figsize=(6.2 * len(names), 9), squeeze=False,
                           gridspec_kw=dict(height_ratios=[1.5, 1]))
    for j, n in enumerate(names):
        _, s = slice_field(n)
        c = s.cell_centers().points * 1e3
        u = np.asarray(s["U"])
        gx, gy = np.meshgrid(np.linspace(c[:, 0].min(), c[:, 0].max(), 400),
                             np.linspace(c[:, 1].min(), c[:, 1].max(), 400))
        from scipy.spatial import cKDTree
        d, i = cKDTree(c[:, :2]).query(np.c_[gx.ravel(), gy.ravel()])
        sp = np.where(d < 1.1, np.linalg.norm(u, axis=1)[i], np.nan).reshape(gx.shape)
        ux = np.where(d < 1.1, u[i, 0], np.nan).reshape(gx.shape)
        uy = np.where(d < 1.1, u[i, 1], np.nan).reshape(gx.shape)
        im = ax[0, j].pcolormesh(gx, gy, sp, cmap="viridis", vmin=0, vmax=8, shading="auto")
        ax[0, j].contour(gx, gy, np.nan_to_num(uy, nan=-1), levels=[0], colors="w", linewidths=.8)
        ax[0, j].streamplot(gx, gy, np.nan_to_num(ux), np.nan_to_num(uy), color="w", density=1.6,
                            linewidth=.35, arrowsize=.5)
        ax[0, j].set(title=f"{titles[n]}: speed at z = 9 mm (m/s)", aspect="equal", xlabel="x (mm)", ylabel="y (mm)")
        fig.colorbar(im, ax=ax[0, j])
        _, xy, w, _ = outlet_stats(n, n.split("_")[0])
        gx, gy = np.meshgrid(np.linspace(xy[:, 0].min(), xy[:, 0].max(), 260),
                             np.linspace(30, 80, 100))
        W = griddata(xy[:, :2], w, (gx, gy), method="linear")
        im = ax[1, j].pcolormesh(gx, gy, W, cmap="RdBu_r", vmin=-3, vmax=3, shading="auto")
        ax[1, j].set(title="Upward speed at the hexagonal outlet (m/s)", aspect="equal",
                     xlabel="x (mm)", ylabel="y (mm)")
        fig.colorbar(im, ax=ax[1, j])
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


BLOWER_CASES = [f"{side}_blower_{t}" for side in ("left", "right") for t in ("0", "p15", "m15")]


def blower_plots(out):
    """Blower-like inlet against the straight, even one."""
    draw_ducts({"left_9v": "Left, even inlet", "left_blower_0": "Left, blower-like inlet",
                "right_9v": "Right, even inlet", "right_blower_0": "Right, blower-like inlet"},
               RES / "blower_inlet_flow.png")
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4), sharey=True)
    for a, side in zip(ax, ("left", "right")):
        real = 100 * np.array([[p["share"] for p in out["passages"][n]] for n in BLOWER_CASES if n.startswith(side)])
        even = [100 * p["share"] for p in out["passages"][f"{side}_9v"]]
        x = np.arange(1, 7)
        a.vlines(x, real.min(0), real.max(0), color="#2a78d6", lw=7, alpha=.35, label="Blower-like, lean -15 to +15 deg")
        a.plot(x, real[0], "o", color="#2a78d6", label="Blower-like, no lean")
        a.plot(x, even, "x", color="#d03b3b", ms=9, mew=2, label="Even inlet")
        a.axhline(100 / 6, color="k", lw=.7, ls="--")
        a.set(title=f"{side.capitalize()} duct", xlabel="Passage, from left to right", xticks=x)
        a.grid(alpha=.25)
    ax[0].set_ylabel("Share of the duct's air (%). Dashed: even split")
    ax[0].set_ylim(0)
    ax[0].legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(RES / "blower_inlet_split.png", dpi=120)
    plt.close(fig)


def plots(info):
    draw_ducts({"left_9v": "Left duct at 9 V", "right_9v": "Right duct at 9 V",
                "left_novanes": "Left duct without vanes, 1.4x flow"}, RES / "duct_flow.png")

    fig, ax = plt.subplots(figsize=(7, 4.6))
    pb = np.linspace(-20, 150, 200)
    for n, col in zip(FANS, ("#2a78d6", "#1baf7a", "#d03b3b")):
        ax.plot([1e3 * operating(info["ks"]["left"], n, p) for p in pb], pb, color=col, label=n)
    ax.axhline(0, color="k", lw=.6)
    ax.set(xlabel="Flow delivered by one duct, two blowers (L/s)",
           ylabel="Uniform pressure at the laptop vent (Pa)",
           title="Left duct flow against laptop back-pressure (+) or suction (-)")
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(RES / "operating_points.png", dpi=120)


def recirc_plot():
    names = [p.stem.replace("recirc_", "") for p in sorted(RAW.glob("recirc_*.json"))]
    pick = [n for n in ("base", "rear_half", "rear_half_barrier_40mm") if n in names]
    if not pick:
        return
    titles = dict(base="Exhaust to the sides", rear_half="If half the exhaust left at the back",
                  rear_half_barrier_40mm="Same, with a 40 mm barrier behind the laptop")
    fig, ax = plt.subplots(len(pick), 1, figsize=(9, 3.4 * len(pick)), squeeze=False)
    for a, n in zip(ax[:, 0], pick):
        mesh, _, _ = foam.read_snapshots(foam.ROOT / f"recirc_{n}", ("U",))
        mesh.cell_data["T"] = 100 * np.load(foam.ROOT / f"recirc_{n}" / "exhaust_fraction.npy")
        s = mesh.slice(normal="x", origin=(-0.1251, 0, 0))
        c = s.cell_centers().points * 1e3
        from scipy.spatial import cKDTree
        gy, gz = np.meshgrid(np.linspace(60, 360, 500), np.linspace(0, 160, 270))
        d, i = cKDTree(c[:, 1:]).query(np.c_[gy.ravel(), gz.ravel()])
        T = np.where(d < 7, np.asarray(s["T"])[i], np.nan).reshape(gy.shape)
        im = a.pcolormesh(gy, gz, T, cmap="inferno", vmin=0, vmax=100, shading="auto")
        a.set(title=f"{titles[n]}: share of exhaust in the air (%)", aspect="equal",
              xlabel="y (mm)", ylabel="z (mm)")
        fig.colorbar(im, ax=a)
    fig.tight_layout()
    fig.savefig(RES / "recirculation.png", dpi=110)


def main():
    runs = {k: v for k, v in raw().items() if not k.startswith("recirc_") and k != "smoke"}
    rec = raw("recirc_")
    out = dict(runs=runs, outlet={}, passages={}, recirculation=rec)
    for n in runs:
        side = n.split("_")[0]
        out["outlet"][n] = outlet_stats(n, side)[0]
        mesh, _, _ = foam.read_snapshots(foam.ROOT / f"run_{n}")
        out["passages"][n] = passages(mesh, side)
    ks = {}
    for side in ("left", "right"):
        r = [runs[f"{side}_{t}"] for t in ("9v",) if f"{side}_{t}" in runs]
        q = np.array([abs(x["q_in1"]) for x in r])
        ks[side] = [float((np.array([x[f"p_in{i}_pa"] for x in r]) * q ** 2).sum() / (q ** 4).sum())
                    for i in (1, 2)]
        kt = [float(((x["pt_in1_pa"] + x["pt_in2_pa"]) / 2) / (2 * qq) ** 2) for x, qq in zip(r, q)]
        out[f"k_total_{side}"] = kt
    out["ks_static_per_blower"] = ks
    # The same with a blower-like inlet, to see whether the operating point moves
    done = [n for n in BLOWER_CASES if n in runs]
    out["blower_inlet_flow_change_percent"] = {
        n: {f: 100 * (operating([runs[n][f"p_in{i}_pa"] / abs(runs[n][f"q_in{i}"]) ** 2 for i in (1, 2)], f)
                      / operating(ks[n.split("_")[0]], f) - 1) for f in FANS} for n in done}
    table = {}
    for n in FANS:
        table[n] = {f"{pb:+d}Pa": dict(left=operating(ks["left"], n, pb), right=operating(ks["right"], n, pb))
                    for pb in (-20, -10, 0, 10, 20, 40)}
    out["back_pressure_sweep_m3s"] = table
    fan = foam_grille()
    out["grille"] = fan
    (RES / "airflow_results.json").write_text(json.dumps(out, indent=1))

    s = dict(status="final" if len(runs) >= 11 and len(rec) >= 5 else "preliminary")
    for n in FANS:
        ql, qr = operating(ks["left"], n), operating(ks["right"], n)
        s[n] = dict(q_left_m3s=ql, q_right_m3s=qr,
                    dp_pa=float(np.mean([k * (ql / 2) ** 2 for k in ks["left"]])))
    s["system_curve_k_left"] = float(np.mean(ks["left"]) / 4)
    s["system_curve_k_right"] = float(np.mean(ks["right"]) / 4)
    s["system_curve_k_total_pressure_left"] = float(np.mean(out["k_total_left"]))
    s["system_curve_k_total_pressure_right"] = float(np.mean(out["k_total_right"]))
    s["recirculation_fraction"] = rec["recirc_base"]["recirculation_fraction"] if rec.get("recirc_base") else None
    s["recirculation_by_variant"] = {k[7:]: v["recirculation_fraction"] for k, v in rec.items()}
    s["back_pressure_sweep_m3s"] = table
    s["notes"] = ("dp and k are static pressure at the blower mouths above ambient, k on total duct flow "
                  "(Pa per (m3/s)^2). It is close to zero, so the blowers run near their free-air flow. That is an "
                  "upper bound: the fit between blower outlet and mouth, and real blower tolerance, are not included. "
                  "recirculation_fraction = share of the blower intake air that is laptop exhaust; laptop exhaust "
                  "flow is a placeholder. base and side_* = exhaust to the sides only; rear_half* = half of it "
                  "leaving at the back of the laptop.")
    (RES / "summary.json").write_text(json.dumps(s, indent=1))
    plots(dict(ks=ks))
    if len(done) == len(BLOWER_CASES):
        blower_plots(out)
    recirc_plot()
    print(json.dumps(s, indent=1))


def foam_grille():
    """Open area of the fan grilles and the space above a 15 mm blower."""
    from geometry import load
    from shapely.geometry import Polygon
    n, a = 0, 0.0
    for side in ("Left", "Right"):
        s = load(f"Rear Fan {side} Cover").section(plane_origin=[0, 0, 23.7], plane_normal=[0, 0, 1])
        t = [Polygon(c[:, :2]).area for c in s.discrete]
        t = [x for x in t if 200 < x < 400]
        n, a = n + len(t), a + sum(t)
    per = a / 4
    return dict(triangles=n, open_area_per_blower_mm2=per,
                intake_speed_at_base_flow_ms=fan_curve()[0] / (per * 1e-6),
                pocket_floor_z=2.5, cover_underside_z=22.5, gap_above_15mm_blower_mm=22.5 - 2.5 - 15.0)


if __name__ == "__main__":
    main()
