"""Ways to spread the air at the hexagonal outlet, in the left duct at the 9 V flow.

    python3 05_outlet_options.py geometry             build the inserts (also as STL for a look)
    python3 05_outlet_options.py NAME [NAME ...]      run cases
    python3 05_outlet_options.py test_part             the 25 % plate as a printable part (mm)
    python3 05_outlet_options.py report               results/outlet_options.json and figure

Every case uses the blower-like inlet of 02_duct_cfd.py. Inserts stand between the ends of the
airfoils (y = 80) and the rim, so they would drop in from above without reprinting the base.
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from shapely.affinity import translate
from shapely.geometry import MultiPolygon, Polygon, box
from scipy.interpolate import griddata

import foam

geo = __import__("01_geometry")
cfd = __import__("02_duct_cfd")
post = __import__("04_postprocess")

HERE = Path(__file__).resolve().parent
RIM_Z = geo.RIM_Z
Q = 1.1e-3                  # m3/s per blower, 9 V
WALL = 0.84                 # mm, two lines of a 0.4 mm nozzle
Y_IN, LIP, FLOOR = 79.5, 21.3, 4.7     # mm: inlet plane, duct roof and floor there [CAD]
Z_OUT = 25.0                # mm, top of the insert, level with the deck

PLATE_Z = (23.0, 24.2)       # mm, a 1.2 mm plate just above the base
HOLE = 3.2                  # mm across the flats of the hexagonal holes

# name: (insert, laptop vent on top, iterations)
CASES = {f"{kind}{tag}": (kind, vent, 400) for kind in ("plate40", "plate25", "honeycomb", "vanes", "honeycomb_tuned")
         for tag, vent in (("", False), ("_vent", True))}


def path(v, skew=1.0, n=14):
    """Centre line from height share v at the inlet to the same share of the opening (v = 0 at the
    fan side, 1 at the front): a quarter ellipse, level at the start and upright at the end.
    skew below 1 makes the inlets of the fan-side channels taller and the front ones lower."""
    a = np.linspace(0, np.pi / 2, n)
    z0, y1 = LIP - (LIP - FLOOR) * v ** skew, 80 - 50 * v
    return np.c_[y1 + (Y_IN - y1) * (1 - np.sin(a)), z0 + (Z_OUT - z0) * (1 - np.cos(a))]


def sheet(a, b, skew=1.0, extend=0.15):
    """Solid wall, WALL thick, swept along the paths of the pattern edge a-b, each an (x, v) point."""
    a, b = np.array(a, float), np.array(b, float)
    pts = []
    for x, v in (a, b):
        yz = path(np.clip(v, 1e-3, 1 - 1e-3), skew)
        pts.append(np.c_[np.full(len(yz), x), yz])
    p, q = pts
    u = q - p
    u /= np.linalg.norm(u, axis=1)[:, None]
    p, q = p - extend * u, q + extend * u
    n = np.cross(np.gradient(0.5 * (p + q), axis=0), u)
    n *= WALL / 2 / np.linalg.norm(n, axis=1)[:, None]
    ring = np.stack([p - n, q - n, q + n, p + n], axis=1)      # (stations, 4, 3)
    k = len(ring)
    faces = [[0, 1, 2], [0, 2, 3]] + [[4 * (k - 1) + i for i in t] for t in ([0, 2, 1], [0, 3, 2])]
    for s in range(k - 1):
        for i in range(4):
            j = (i + 1) % 4
            o, t = 4 * s, 4 * (s + 1)
            faces += [[o + i, t + i, t + j], [o + i, t + j, o + j]]
    m = trimesh.Trimesh(ring.reshape(-1, 3), faces, process=True)
    m.fix_normals()
    return m


def insert(kind, rows=4, flat=3.0, slope=5.5, skew=0.75):
    """'honeycomb': cells pointed along x. 'honeycomb_tuned': the same with uneven inlet heights.
    'vanes': 3 sheets."""
    walls = []
    skew = skew if kind.endswith("tuned") else 1.0
    if kind == "vanes":
        for i in range(1, rows):
            walls.append(sheet((-141, i / rows), (-9, i / rows)))
    else:
        pitch, h = flat + slope, 1 / rows
        for c in range(-1, int(134 / pitch) + 2):
            x0 = -142 + c * pitch
            for r in range(-1, rows + 1):
                v = (r + 0.5 * (c % 2)) * h
                # one flat and the two slopes on its right; neighbours supply the rest
                for a, b in (((x0, v), (x0 + flat, v)),
                             ((x0 + flat, v), (x0 + pitch, v + h / 2)),
                             ((x0 + flat, v), (x0 + pitch, v - h / 2))):
                    lo, hi = min(a[1], b[1]), max(a[1], b[1])
                    if hi <= 1e-6 or lo >= 1 - 1e-6 or (lo == hi and not 1e-6 < lo < 1 - 1e-6):
                        continue
                    walls.append(sheet(a, b, skew))
    return trimesh.boolean.union(walls, engine="manifold")


def hexagons(open_share):
    pitch = HOLE / np.sqrt(open_share)
    a = np.radians(np.arange(6) * 60 + 30)
    hexagon = Polygon(np.c_[np.cos(a), np.sin(a)] * HOLE / np.sqrt(3))
    holes = []
    for j, y in enumerate(np.arange(28, 83, pitch * np.sqrt(3) / 2)):
        for x in np.arange(-142 + (j % 2) * pitch / 2, -8, pitch):
            holes.append(translate(hexagon, x, y))
    return holes


def plate(open_share):
    """Flat plate with hexagonal holes in a honeycomb layout."""
    return geo.extrude(box(-143, 27, -7, 83).difference(MultiPolygon(hexagons(open_share))), *PLATE_Z)


def drop_in(open_share, path_out):
    """The plate as a printable tray for a test: it hangs on the 1 mm ledge between the opening and
    the rubber groove, so nothing is glued and nothing in the cooler is reprinted. One file fits both
    sides, because the two openings are mirror images and each is symmetric."""
    opening = Polygon([(65, 0), (50, -25), (-50, -25), (-65, 0), (-50, 25), (50, 25)])
    outer = opening.buffer(-0.25, join_style="mitre")
    inner = outer.buffer(-1.26, join_style="mitre")                # three print lines
    z0, rim = PLATE_Z[0] - RIM_Z, 0.0
    holes = [translate(h, 75, -55).intersection(inner) for h in hexagons(open_share)]
    holes = [h for h in holes if h.area > 3]                       # smaller slits would print shut
    print(f"{len(holes)} holes, {sum(h.area for h in holes) / opening.area:.1%} of the opening")
    base = geo.extrude(inner.buffer(0.01).difference(MultiPolygon(holes)), z0, z0 + PLATE_Z[1] - PLATE_Z[0])
    wall = geo.extrude(outer.difference(inner), z0, rim + 0.01)
    lip = geo.extrude(opening.buffer(0.8, join_style="mitre").difference(inner), rim, rim + 0.6)
    tray = trimesh.boolean.union([base, wall, lip], engine="manifold")
    tray = max(tray.split(only_watertight=True), key=lambda p: p.volume)
    tray.apply_translation([0, 0, -tray.bounds[0][2]])
    tray.export(path_out)
    print(f"{path_out}: watertight {tray.is_watertight}, size {np.round(tray.extents, 1)}, {tray.volume / 1000:.1f} cm3")


def geometry(kinds):
    air = geo.duct("left")
    for kind in kinds:
        solid = plate(int(kind[5:]) / 100) if kind.startswith("plate") else insert(kind)
        cut = trimesh.boolean.difference([air, solid], engine="manifold")
        cut = max(cut.split(only_watertight=True), key=lambda p: p.volume)
        tag = geo.split_patches(cut, "left")
        c = cut.triangles_center
        near = np.where((c[:, 1] < Y_IN + 1) & (c[:, 2] < Z_OUT + 1) & (tag == "walls"))[0]
        d = trimesh.proximity.closest_point(solid, c[near])[1]
        tag[near[d < 2e-3]] = "insert"
        folder = foam.GEOM / f"left_{kind}"
        folder.mkdir(parents=True, exist_ok=True)
        for patch in ("in1", "in2", "outlet", "walls", "insert"):
            cut.submesh([np.where(tag == patch)[0]], append=True).export(folder / f"{patch}.stl", file_type="stl_ascii")
        printed = trimesh.boolean.intersection([solid, air], engine="manifold")
        printed.export(folder / "printed_part.stl")
        a_in = cut.section(plane_origin=[0, Y_IN - 1.0, 0], plane_normal=[0, 1, 0])
        open_in = sum(p.area for p in a_in.to_2D()[0].polygons_full)
        a0 = air.section(plane_origin=[0, Y_IN - 1.0, 0], plane_normal=[0, 1, 0]).to_2D()[0].area
        print(kind, "watertight", cut.is_watertight, "insert faces", int((tag == "insert").sum()),
              f"open inlet area {open_in:.0f} of {a0:.0f} mm2, plastic {printed.volume / 1000:.1f} cm3")


def mesh(kind, cell=1.4):
    return foam.make_mesh(f"left_{kind}", cell, fine=("insert",))


def solve(name, cores=1):
    kind, vent, n = CASES[name]
    m = mesh(kind)
    case = foam.ROOT / f"run_outlet_{name}"
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir()
    shutil.copytree(m / "constant/polyMesh", case / "constant/polyMesh")
    foam.base_dicts(case, n, 20)
    foam.put(case, "constant/transportProperties", f"transportModel Newtonian; nu {foam.NU};")
    foam.put(case, "constant/turbulenceProperties",
             "simulationType RAS; RAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }")
    cfd.fields(case, (Q, Q))
    for f in (case / "0").iterdir():                       # the insert is a wall like any other
        f.write_text(re.sub(r"\bwalls \{", '"(walls|insert)" {', f.read_text()))
    f = case / "0/U"
    text = f.read_text()
    for i in (1, 2):
        u = cfd.blower_inlet(m, "left_blower_0", i, Q)
        rows = "\n".join(f"({x:.6g} {y:.6g} {z:.6g})" for x, y, z in u)
        old = f"in{i} {{ type flowRateInletVelocity; volumetricFlowRate {Q}; value uniform (0 0 0); }}"
        assert old in text
        text = text.replace(old, f"in{i} {{ type fixedValue; value nonuniform List<vector> {len(u)} (\n{rows}\n); }}")
    f.write_text(text)
    if vent:
        cfd.add_grille(case)
    t = time.time()
    if cores > 1:
        foam.put(case, "system/decomposeParDict", f"numberOfSubdomains {cores}; method simple; simpleCoeffs {{ n ({cores} 1 1); delta 0.001; }}")
        foam.run(case, ["decomposePar"], "log.decompose")
        foam.run(case, ["mpirun", "--allow-run-as-root", "--oversubscribe", "-np", str(cores), "simpleFoam", "-parallel"],
                 "log.simple")
        foam.run(case, ["reconstructPar"], "log.reconstruct")
    else:
        foam.run(case, ["simpleFoam"], "log.simple")
    (case / "done").write_text("")
    print(name, foam.cells(m), f"{time.time() - t:.0f} s", flush=True)


def band_shares(xy, w, a):
    """Share of the air through each of five equal strips of the opening, front to fan side,
    divided by the strip's share of the area (1 = even). Hides patches smaller than a strip."""
    out = []
    for lo in range(30, 80, 10):
        m = (xy[:, 1] >= lo) & (xy[:, 1] < lo + 10)
        out.append(float((w * a)[m].sum() / (w * a).sum() / (a[m].sum() / a.sum())))
    return out


def coarse_evenness(xy, w, a, size=12.5):
    """Uniformity index after averaging over size x size mm squares, about what a fan inlet a few
    millimetres above feels. 1 = perfectly even."""
    key = np.floor(xy[:, 0] / size).astype(int) * 1000 + np.floor((xy[:, 1] - 30) / size).astype(int)
    q, mean = (w * a).sum(), (w * a).sum() / a.sum()
    dev = sum(abs((w * a)[key == k].sum() - mean * a[key == k].sum()) for k in np.unique(key))
    return float(1 - dev / (2 * q))


def measure(run):
    """Outlet quality and the flow four fans would still deliver, for one finished run."""
    s, xy, w, a = post.outlet_stats(run, "left")
    _, patches, hist = foam.read_snapshots(foam.ROOT / f"run_{run}")
    ks, pt = [], 0.0
    for i in (1, 2):
        c = patches[f"in{i}"].cell_data
        qi = float(-((c["U"] * c["Normals"]).sum(1) * c["Area"]).sum())
        ks.append(float(np.mean(hist[f"in{i}"])) * cfd.RHO / qi ** 2)
        dyn = -((c["p"] + 0.5 * (c["U"] ** 2).sum(1)) * (c["U"] * c["Normals"]).sum(1) * c["Area"]).sum() / qi
        pt += 0.5 * cfd.RHO * float(dyn)
    return dict(area_for_80pct=s["area_for_80pct_flow"], reversed_area=s["reversed_area"],
                uniformity=s["uniformity_index"], coarse_evenness=coarse_evenness(xy, w, a), max_speed=s["max_w"],
                mean_speed=s["mean_w"], tilt_deg=s["mean_tilt_deg"], strips=band_shares(xy, w, a),
                total_pressure_pa=pt, flow_9V=post.operating(ks, "fan_9V")), (xy, w)


TITLES = {"now": "Now", "vanes": "3 turning vanes", "honeycomb": "Lofted honeycomb", "honeycomb_tuned": "Honeycomb, tuned inlets", "plate40": "Plate, 40 % open", "plate25": "Plate, 25 % open"}


def report():
    runs = {"now": "left_blower_0", "now_vent": "left_blower_grille", **{n: f"outlet_{n}" for n in CASES}}
    out, maps = {}, {}
    for name, run in runs.items():
        if (foam.ROOT / f"run_{run}" / "done").exists() or not run.startswith("outlet_"):
            out[name], maps[name] = measure(run)
    for name, r in out.items():
        ref = out["now_vent" if name.endswith("_vent") else "now"]
        r["flow_change_percent"] = 100 * (r["flow_9V"] / ref["flow_9V"] - 1)
        print(f"{name:16s}", {k: np.round(v, 2).tolist() for k, v in r.items()})
    (HERE / "results/outlet_options.json").write_text(json.dumps(out, indent=1) + "\n")
    shown = [n for n in TITLES if n in maps]
    fig, ax = plt.subplots(len(shown), 2, figsize=(10, 2.15 * len(shown)), squeeze=False, layout="constrained")
    gx, gy = np.meshgrid(np.linspace(-140, -10, 260), np.linspace(30, 80, 100))
    for i, n in enumerate(shown):
        for j, key in enumerate((n, f"{n}_vent")):
            ax[i, j].set(aspect="equal", xticks=[], yticks=[], xlim=(-140, -10), ylim=(30, 80))
            if key not in maps:
                ax[i, j].text(-75, 55, "not run", ha="center", va="center")
                continue
            xy, w = maps[key]
            im = ax[i, j].pcolormesh(gx, gy, griddata(xy[:, :2], w, (gx, gy)), cmap="RdBu_r", vmin=-2, vmax=2)
            ax[i, j].set_title(TITLES[n] + (", with laptop vent" if j else ", open air"), fontsize=10)
        ax[i, 0].set_ylabel("front      fans", fontsize=9)
    fig.colorbar(im, ax=ax, label="Upward speed (m/s), blue flows back down", shrink=0.5)
    fig.savefig(HERE / "results/outlet_options.png", dpi=120)


if __name__ == "__main__":
    args = sys.argv[1:]
    cores = int(args.pop(0)[2:]) if args and args[0].startswith("-n") else 1
    for a in args:
        if a.startswith("geometry"):       # geometry or geometry:kind,kind
            geometry(a[9:].split(",") if a[9:] else ("plate40", "plate25", "honeycomb", "vanes", "honeycomb_tuned"))
        elif a == "test_part":
            drop_in(0.275, HERE / "results/outlet_plate_25_percent.stl")
        elif a == "report":
            report()
        else:
            solve(a, cores)
