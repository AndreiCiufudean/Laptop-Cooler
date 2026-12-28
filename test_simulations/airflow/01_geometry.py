"""Cut the real duct air volumes out of the rear base + cover STLs and measure them.

Writes STL patches to CASE_ROOT/geom/<variant>/ and results/geometry.json + geometry.png.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from geometry import load  # noqa: E402
from params import DUCT_FLOOR_Z, DUCT_ROOF_Z, RIM_Z  # noqa: E402

GEOM = Path("/tmp/airflow/geom")

# Mouth end points (mm), read from the z = 8 mm section of the base: where the
# blower recess stops and the tunnel begins. Mouth 1 is the outer-left blower
# on the left side and the inner one on the right side.
MOUTHS = {
    "left": [((-130.5, 144.8), (-117.6, 156.7)), ((-77.8, 161.2), (-60.7, 156.9))],
    "right": [((57.9, 148.2), (73.6, 156.2)), ((113.4, 166.4), (130.0, 160.3))],
}
INSET = 0.3   # mm; start the air volume just inside the tunnel, clear of the pocket wall


def mouth_line(side, i, extend=0.0):
    """Mouth i moved INSET into the tunnel, optionally lengthened at both ends."""
    a, b = (np.array(p, float) for p in MOUTHS[side][i])
    t = (b - a) / np.linalg.norm(b - a)
    n = np.array([t[1], -t[0]])          # points into the tunnel (towards the front)
    return a + INSET * n - extend * t, b + INSET * n + extend * t


# Plan outline that holds the tunnel only; elsewhere it runs inside solid plastic.
OUTLINE = {
    "left": lambda m: [m[0][0], m[0][1], (-105, 163), m[1][0], m[1][1], (-57, 153),
                       (-8.6, 57), (-14, 27), (-135, 27), (-142.5, 50), (-135, 138)],
    "right": lambda m: [m[0][0], m[0][1], (101, 165), m[1][0], m[1][1], (134, 156),
                        (142.5, 57), (136, 27), (14, 27), (7, 57), (53, 143)],
}


def extrude(poly, z0, z1):
    poly = poly if isinstance(poly, Polygon) else Polygon(poly)
    mesh = trimesh.creation.extrude_polygon(poly, z1 - z0)
    mesh.apply_translation([0, 0, z0])
    return mesh


def duct(side, vanes=True):
    """Return the air volume of one duct (mm), optionally with the 4 vanes removed."""
    name = side.capitalize()
    solid = trimesh.boolean.union([load(f"Rear {name} Base"), load(f"Rear {name} Cover")],
                                  engine="manifold")
    tunnel = extrude(OUTLINE[side]([mouth_line(side, i, 1.0) for i in (0, 1)]), 1.0, 22.55)
    # Above the base the air only exists inside the hexagonal rim.
    sx = -1 if side == "left" else 1
    hexagon = [(sx * x, y) for x, y in
               [(140, 55), (125, 30), (25, 30), (10, 55), (25, 80), (125, 80)]]
    chimney = extrude(Polygon(hexagon).buffer(1.0), 22.0, RIM_Z)
    block = trimesh.boolean.union([tunnel, chimney], engine="manifold")
    air = trimesh.boolean.difference([block, solid], engine="manifold")
    parts = sorted(air.split(only_watertight=True), key=lambda p: p.volume)
    air = parts[-1]
    if not vanes:
        air = remove_vanes(air)
    return air


def remove_vanes(air):
    """Fill the four free-standing vanes with air. The splitter between the two
    blowers is attached to the pocket wall and stays."""
    # Vanes are the closed inner loops of the plan section; extrude each loop
    # between the tunnel floor and roof surfaces by using the swept hull of the
    # neighbouring air columns.
    sec = air.section(plane_origin=[0, 0, 11.0], plane_normal=[0, 0, 1])
    planar, tf = sec.to_2D()
    poly = max(planar.polygons_full, key=lambda p: p.area)
    holes = [np.asarray(h.coords) for h in poly.interiors]
    out = air
    for h in holes:
        pts = (tf @ np.c_[h, np.zeros(len(h)), np.ones(len(h))].T).T[:, :2]
        # Floor and roof height vary with y only (checked in the CAD sections).
        n = 40
        y = np.linspace(pts[:, 1].min(), pts[:, 1].max(), n + 1)
        ring = Polygon(pts).buffer(0.05)
        slabs = []
        for a, b in zip(y[:-1], y[1:]):
            clip = ring.intersection(Polygon([(-200, a - .01), (200, a - .01),
                                              (200, b + .01), (-200, b + .01)]))
            zf, zr = height_at(air, 0.5 * (a + b))
            for g in getattr(clip, "geoms", [clip]):
                if g.area > 1e-3:
                    s = trimesh.creation.extrude_polygon(g, zr - zf)
                    s.apply_translation([0, 0, zf])
                    slabs.append(s)
        out = trimesh.boolean.union([out] + slabs, engine="manifold")
    return max(out.split(only_watertight=True), key=lambda p: p.volume)


def height_at(air, y):
    s = air.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0])
    planar, _ = s.to_2D()
    # Median floor/roof over all loops
    zs = [np.asarray(d)[:, 2] for d in s.discrete]
    return float(np.median([z.min() for z in zs])), float(np.median([z.max() for z in zs]))


def split_patches(air, side):
    """Sort the faces into in1, in2, outlet and walls."""
    c, n = air.triangles_center, air.face_normals
    tag = np.full(len(c), "walls", dtype=object)
    tag[(np.abs(c[:, 2] - RIM_Z) < 1e-3) & (n[:, 2] > 0.99)] = "outlet"
    for i in (1, 2):
        a, b = mouth_line(side, i - 1, 1.0)
        t = (b - a) / np.linalg.norm(b - a)
        nn = np.array([-t[1], t[0]])
        on = (np.abs((c[:, :2] - a) @ nn) < 1e-2) & (np.abs(n[:, :2] @ nn) > 0.999)
        s = (c[:, :2] - a) @ t
        tag[on & (s > 0) & (s < np.linalg.norm(b - a))] = f"in{i}"
    return tag


def passages(air):
    """Section the tunnel every 2 mm in y; track the area of each passage."""
    rows = []
    for y in np.arange(150.0, 81.0, -2.0):
        s = air.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0])
        found = []
        for d in s.discrete:
            p = Polygon(d[:, [0, 2]])
            if p.area > 5:
                found.append((p.centroid.x, p.area, p.bounds[2] - p.bounds[0]))
        rows.append((y, sorted(found)))
    return rows


def branch_angles(rows):
    """Equivalent full diffuser angle of every passage where six passages exist.

    Area is taken normal to the passage centreline. The equivalent full angle
    comes from the growth of the hydraulic width sqrt-free 2D form
    2*atan((w2-w1)/(2 L)), the way flat diffusers are normally quoted."""
    six = [(y, f) for y, f in rows if len(f) == 6 and y >= 93]  # rear of the splitter tip
    out = []
    for k in range(6):
        y = np.array([r[0] for r in six])
        x = np.array([r[1][k][0] for r in six])
        w = np.array([r[1][k][2] for r in six])
        a = np.array([r[1][k][1] for r in six])
        slope = np.gradient(x, y)
        cos = 1 / np.sqrt(1 + slope ** 2)
        s = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        wn, an = w * cos, a * cos
        full = np.degrees(2 * np.arctan((wn[-1] - wn[0]) / 2 / s[-1]))
        local = np.degrees(2 * np.arctan(np.gradient(wn, s) / 2))
        out.append(dict(passage=k + 1, y_from=float(y[0]), y_to=float(y[-1]),
                        length_mm=float(s[-1]), width_in=float(wn[0]), width_out=float(wn[-1]),
                        area_in_mm2=float(an[0]), area_out_mm2=float(an[-1]),
                        area_ratio=float(an[-1] / an[0]), full_angle_deg=float(full),
                        max_local_angle_deg=float(np.percentile(local, 90)),
                        direction_out_deg=float(np.degrees(np.arctan(slope[-3])))))
    return out


def main():
    res = {}
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, side in zip(axes, ("left", "right")):
        for vanes in (True, False):
            air = duct(side, vanes)
            tag = split_patches(air, side)
            name = side if vanes else f"{side}_novanes"
            d = GEOM / name
            d.mkdir(parents=True, exist_ok=True)
            for patch in ("in1", "in2", "outlet", "walls"):
                sub = air.submesh([np.where(tag == patch)[0]], append=True)
                sub.export(d / f"{patch}.stl", file_type="stl_ascii")
            areas = {p: float(air.area_faces[tag == p].sum()) for p in ("in1", "in2", "outlet")}
            res[name] = dict(watertight=bool(air.is_watertight), volume_cm3=float(air.volume / 1e3),
                             bounds=air.bounds.tolist(), patch_area_mm2=areas)
            print(name, res[name])
            if vanes:
                rows = passages(air)
                res[name]["passages"] = branch_angles(rows)
                tot = [(y, sum(f[1] for f in fs), len(fs)) for y, fs in rows]
                res[name]["area_along_y"] = tot
                for p in res[name]["passages"]:
                    print("  ", {k: round(v, 1) for k, v in p.items()})
                ax.plot([t[0] for t in tot], [t[1] / 100 for t in tot], "o-", ms=3)
                ax.set(title=f"{side}: open area of constant-y sections", xlabel="y (mm), rear to front",
                       ylabel="area (cm2)")
                ax.invert_xaxis()
                ax.grid(alpha=.3)
    m = {s: [float(np.hypot(b[0] - a[0], b[1] - a[1])) for a, b in MOUTHS[s]] for s in MOUTHS}
    res["mouth_width_mm"] = m
    res["mouth_height_mm"] = DUCT_ROOF_Z - DUCT_FLOOR_Z
    fig.tight_layout()
    fig.savefig(HERE / "results" / "geometry_area.png", dpi=120)
    (HERE / "results" / "geometry.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
