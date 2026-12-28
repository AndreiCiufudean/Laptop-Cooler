"""Geometry checks that need no FEA: thinnest walls, vane trailing edges, bolt
bores and printed mass. Writes results/geometry.json."""
import json

import numpy as np
import trimesh
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon

from fem import HERE, clean_part, load
from geometry import BASES, COVERS

RHO = 1.24e-6          # kg/mm3, Bambu PLA Basic data sheet
LINE = 0.42            # mm, one printed line
MIRROR = {"Front Right Cover": "Front Left Cover", "Rear Right Cover": "Rear Left Cover"}


def wall_thickness(mesh):
    """Ray-cast thickness from 20 000 surface points. Sharp corners read near 0,
    so the 1st percentile is given along with the median."""
    p, f = trimesh.sample.sample_surface(mesh, 20000, seed=1)
    d = -mesh.face_normals[f]
    loc, ir, _ = mesh.ray.intersects_location(p + d * 1e-3, d, multiple_hits=False)
    t = np.linalg.norm(loc - p[ir], axis=1)
    return {"p1_mm": round(float(np.percentile(t, 1)), 2),
            "median_mm": round(float(np.median(t)), 2),
            "area_share_under_1mm": round(float((t < 1.0).mean()), 4)}


def vanes(name):
    out = []
    sec = load(name).section(plane_origin=[0, 0, 8], plane_normal=[0, 0, 1])
    for c in sec.discrete:
        v = Polygon(c[:, :2])
        if not 60 < v.area < 250:
            continue
        x0, y0, x1, y1 = v.bounds
        ys = np.arange(y0 + 0.02, y1, 0.1)
        w = np.array([v.intersection(LineString([(x0 - 1, y), (x1 + 1, y)])).length for y in ys])
        ang = np.cos(np.arctan2(abs((x1 - x0)), (y1 - y0)))   # chord slope, x width -> thickness
        w = w * ang
        out.append({"x_range": [round(x0), round(x1)], "max_thickness_mm": round(float(w.max()), 2),
                    "tail_thinner_than_one_line_mm": round(float((ys[np.argmax(w > LINE)] - y0) / ang), 1),
                    "tail_thinner_than_two_lines_mm": round(float((ys[np.argmax(w > 2 * LINE)] - y0) / ang), 1)})
    return out


def printed_mass(name):
    m = clean_part(MIRROR.get(name, name))
    side, top, bottom = (0.84,) * 3 if "Cover" in name else (1.68 if "Rear" in name else 0.84, 1.0, 0.6)
    pts = trimesh.sample.volume_mesh(m, 30000)
    s, fi = trimesh.sample.sample_surface(m, 300000, seed=0)
    nz = m.face_normals[fi][:, 2]
    lim = np.where(nz > .7, top, np.where(nz < -.7, bottom, side))
    d, i = cKDTree(s).query(pts)
    f = (d < lim[i]).mean()
    return float(m.volume * RHO * (f + 0.15 * (1 - f)))


if __name__ == "__main__":
    np.random.seed(0)
    res = {"walls": {n: wall_thickness(load(n)) for n in BASES + COVERS},
           "vanes": {n: vanes(n) for n in ("Rear Left Base", "Rear Right Base")},
           "printed_mass_kg": {n: round(printed_mass(n), 3) for n in BASES + COVERS}}
    res["printed_mass_kg"]["total"] = round(sum(res["printed_mass_kg"].values()), 3)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "geometry.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
