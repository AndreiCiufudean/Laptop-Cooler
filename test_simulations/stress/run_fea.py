"""Run the finite element load cases. Usage: python run_fea.py [case ...]

Cases: check, front_cover, rear_cover, fan_cover_left, fan_cover_right,
       duct_roof, joint.  With no argument, runs all of them.
Each writes results/fea_<case>.json. All solves use unit-type loads; report.py
scales them to the real loads and temperatures (the model is linear, and the
one-way supports do not depend on the size of the load).
"""
import json
import sys
import time

import numpy as np
import trimesh

from fem import HERE, FastContact, Part, in_polygon, section_polygon, summarise, surface_nodes

E_SKIN = 2160.0        # MPa, Bambu PLA Basic across layers (Z), the soft direction
CORE = 0.06            # stiffness of 15 % infill relative to solid, see README
# Covers print on edge, so a 2.5 mm plate is wall 0.84 / infill 0.82 / wall 0.84.
# The walls carry 96.5 % of the bending stiffness, so the covers are modelled as
# solid (3 % too stiff). Averaging skin and core per element would wrongly
# soften them by a third, because one element spans the thickness.
COVER_SKIN = (9.0, 9.0, 9.0)
BASE_SKIN = {"Rear Left Base": (1.68, 1.0, 0.6), "Front Left Base": (0.84, 1.0, 0.6)}
LOAD = 100.0           # N reference load
FOOT = (20.0, 8.0)     # mm, assumed rubber foot
HAND = (30.0, 30.0)    # mm, person leaning
RESULTS = HERE / "results"

COVERS = {
    "front_cover": dict(part="Front Left Cover", base="Front Left Base", layers="y",
                        screws=[(-165, -10), (-5, -100)],
                        gx=range(-170, -9, 20), gy=range(-125, -9, 11)),
    "rear_cover": dict(part="Rear Left Cover", base="Rear Left Base", layers="x",
                       screws=[(-15, 87), (-141, 35)],
                       gx=range(-172, -9, 18), gy=range(10, 131, 15)),
    "fan_cover_left": dict(part="Rear Fan Left Cover", base="Rear Left Base", layers="x",
                           screws=[(-175, 177.5), (-10, 177.5)],
                           gx=range(-172, -9, 14), gy=range(142, 216, 12)),
    "fan_cover_right": dict(part="Rear Fan Right Cover", base="Rear Right Base", layers="x",
                            screws=[(10, 177.5), (175, 177.5)],
                            gx=range(14, 173, 14), gy=range(142, 216, 12)),
}


def patch(part, faces, centre, size):
    d = np.abs(part.bcen[faces, :2] - np.asarray(centre, float))
    return faces[(d[:, 0] < size[0] / 2) & (d[:, 1] < size[1] / 2)]


def setup_cover(cfg, h):
    part = Part(cfg["part"], h, COVER_SKIN)
    under = part.faces([0, 0, -1], (2, 22.5))
    nodes = surface_nodes(part, under)
    poly = section_polygon(cfg["base"], 22.4)
    sup = nodes[in_polygon(poly, part.p[nodes, :2])]
    fixed = []
    for x, y in cfg["screws"]:
        hole = np.flatnonzero(np.hypot(part.p[:, 0] - x, part.p[:, 1] - y) < 1.6)
        fixed += [(hole, d) for d in range(3)]
    excl = [((x, y, 23.7), 6.0) for x, y in cfg["screws"]]
    return part, sup, fixed, excl


def cover_case(name):
    cfg = COVERS[name]
    part, sup, fixed, excl = setup_cover(cfg, 4.0)
    deck = part.faces([0, 0, 1], (2, 25.0))
    out = {"part": cfg["part"], "reference_load_N": LOAD, "layer_axis": cfg["layers"],
           "nodes": len(part.p), "sweep": []}
    tested = []
    fast = FastContact(part, fixed, sup, E_SKIN)
    for gx in cfg["gx"]:
        for gy in cfg["gy"]:
            f = patch(part, deck, (gx, gy), FOOT)
            if len(f) < 3:
                continue
            u = fast.solve(part.patch_load(f, [0, 0, -LOAD]))
            r = summarise(part, u, cfg["layers"], excl)
            r["foot_at"] = [gx, gy]
            tested.append(r)
    out["sweep"] = tested
    by_s = max(tested, key=lambda r: r["max_principal_MPa"])
    by_d = max(tested, key=lambda r: r["max_deflection_mm"])
    out["worst_stress_foot"], out["worst_deflection_foot"] = by_s, by_d
    # hand-sized patch at the softest spot
    f = patch(part, deck, by_d["foot_at"], HAND)
    u = part.solve(part.patch_load(f, [0, 0, -LOAD]), fixed, [(sup, 2, 1)], E_SKIN, CORE, tag=name)
    out["hand_patch"] = summarise(part, u, cfg["layers"], excl) | {"at": by_d["foot_at"]}
    save_field(part, u, name)
    # same case with the independent solver used for the sweep
    out["hand_patch_second_solver"] = summarise(
        part, fast.solve(part.patch_load(f, [0, 0, -LOAD])), cfg["layers"], excl)
    if name == "front_cover":     # 200 N bends the plate more than its thickness
        bc = fixed + [(sup[part.active[0]], 2)]
        u, _ = part._ccx(part.patch_load(f, [0, 0, -200.0]), bc, E_SKIN, CORE, name, nlgeom=True)
        out["hand_200N_large_deflection"] = summarise(part, u, cfg["layers"], excl, large=True)
    if name == "rear_cover":
        rim = np.flatnonzero((part.bn[:, 2] > 0.98) & (part.bcen[:, 2] > 27.3))
        u = part.solve(part.patch_load(rim, [0, 0, -LOAD]), fixed, [(sup, 2, 1)],
                       E_SKIN, CORE, tag=name)
        out["laptop_on_rim"] = summarise(part, u, cfg["layers"], excl)
    return out


def save_field(part, u, name):
    top = part.bn[:, 2] < -0.9
    s = part.skin_stress(u)
    pr = np.full(len(part.p), np.nan)
    ok = np.isfinite(s[:, 0, 0])
    pr[ok] = np.linalg.eigvalsh(s[ok])[:, 2]
    from fem import WORK
    np.savez_compressed(WORK / f"field_{name}.npz", p=part.p, tri=part.bc[top], u=u, pr=pr)


def check():
    """Mesh refinement and hand calculation on a simply supported solid plate
    the size of the front compartment (148 x 110 x 2.5 mm, 30 mm square load)."""
    a, b, t = 148.0, 110.0, 2.5
    from fem import NU
    D = E_SKIN * t ** 3 / 12 / (1 - NU ** 2)
    q = LOAD / 900.0
    w = 0.0
    for m in range(1, 60, 2):          # Navier series
        for n in range(1, 60, 2):
            qmn = (16 * q / (np.pi ** 2 * m * n) * np.sin(m * np.pi / 2)
                   * np.sin(n * np.pi / 2) * np.sin(m * np.pi * 15 / a)
                   * np.sin(n * np.pi * 15 / b))
            w += qmn * np.sin(m * np.pi / 2) * np.sin(n * np.pi / 2) / (
                np.pi ** 4 * D * (m ** 2 / a ** 2 + n ** 2 / b ** 2) ** 2)
    box = trimesh.creation.box(bounds=[[0, 0, 0], [a, b, t]])
    out = {"hand_calc_deflection_mm": w, "fea": {}}
    for h in (4.0, 3.0):
        p = Part("check_plate", h, (9, 9, 9), mesh=box)
        x, y, z = p.p.T
        edge = np.flatnonzero((np.abs(z) < .01) & ((x < .05) | (x > a - .05) | (y < .05) | (y > b - .05)))
        c0 = np.array([np.linalg.norm(p.p, axis=1).argmin()])
        c1 = np.array([np.linalg.norm(p.p - [a, 0, 0], axis=1).argmin()])
        f = patch(p, p.faces([0, 0, 1], (2, t)), (a / 2, b / 2), HAND)
        u = p.solve(p.patch_load(f, [0, 0, -LOAD]),
                    [(edge, 2), (c0, 0), (c0, 1), (c1, 1)], (), E_SKIN, tag="check")
        out["fea"][f"{h} mm elements"] = summarise(p, u, "x", [((i, j, 0), 8) for i in (0, a) for j in (0, b)])
    # refinement on the real front cover
    cfg = COVERS["front_cover"]
    out["front_cover_refinement"] = {}
    for h in (4.0, 2.8):
        part, sup, fixed, excl = setup_cover(cfg, h)
        f = patch(part, part.faces([0, 0, 1], (2, 25.0)), (-85, -70), HAND)
        u = part.solve(part.patch_load(f, [0, 0, -LOAD]), fixed, [(sup, 2, 1)], E_SKIN, CORE, tag="check")
        out["front_cover_refinement"][f"{h} mm elements"] = summarise(part, u, "x", excl) | {"nodes": len(part.p)}
    return out


def duct_roof():
    """Left duct cut out of the rear base, standing on the desk, 200 N type
    patch straight on the roof (the cover above it is ignored: conservative).
    The floor is held flat: with one-way desk contact the first patch gave
    7.0 MPa and 0.15 mm, so the simplification does not matter."""
    from fem import clean_part
    m = trimesh.boolean.intersection(
        [clean_part("Rear Left Base"),
         trimesh.creation.box(bounds=[[-150, 22, -1], [-5, 172, 30]])], engine="manifold")
    p = Part("Rear Left Duct", 4.5, BASE_SKIN["Rear Left Base"], mesh=m)
    roof = p.faces([0, 0, 1], (2, 22.5))
    desk = surface_nodes(p, p.faces([0, 0, -1], (2, 0.0)))
    pin = desk[[np.argmin(p.p[desk, 0]), np.argmax(p.p[desk, 0])]]
    out = {"reference_load_N": LOAD, "nodes": len(p.p), "layer_axis": "z", "patches": []}
    for c in ((-83, 86), (-60, 100), (-125, 100), (-83, 140)):
        f = patch(p, roof, c, HAND)
        if len(f) < 3:
            continue
        u = p.solve(p.patch_load(f, [0, 0, -LOAD]), [(pin, 0), (pin, 1), (desk, 2)], (),
                    E_SKIN, CORE, tag="duct")
        r = summarise(p, u, "z") | {"at": c}
        print("duct_roof", r, flush=True)
        out["patches"].append(r)
    return out


def joint():
    """Front left base bolted to the rear base at (-135, 0) and (-30, 0), loaded
    at its front edge: up = cooler standing on corner feet, down = held by the
    rear edge. Bolts hold the tab bores; the rear part can only push."""
    p = Part("Front Left Base", 4.0, BASE_SKIN["Front Left Base"])
    fixed, bores = [], []
    for x in (-135, -30):
        d = np.hypot(p.p[:, 0] - x, p.p[:, 1])
        n = np.flatnonzero((d < 2.1) & (p.p[:, 2] > 3.5))
        bores.append(n)
        fixed += [(n, k) for k in range(3)]
    back = p.faces([0, 1, 0])
    back = surface_nodes(p, back[p.bcen[back, 1] > -0.1])
    tabs = np.flatnonzero((p.bn[:, 2] > 0.6) & (p.bcen[:, 1] > -5.5) & (p.bcen[:, 2] > 3)
                          & (p.bcen[:, 2] < 17)
                          & (np.minimum(abs(p.bcen[:, 0] + 135), abs(p.bcen[:, 0] + 30)) < 11))
    tabs = np.setdiff1d(surface_nodes(p, tabs), np.concatenate(bores))
    back = np.setdiff1d(back, np.concatenate(bores))
    edge = p.faces([0, 0, -1], (2, 0.0))
    edge = edge[p.bcen[edge, 1] < -122]
    arm = -float((p.bcen[edge, 1] * p.barea[edge]).sum() / p.barea[edge].sum())
    out = {"reference_moment_Nmm": 1000.0, "arm_mm": arm, "nodes": len(p.p), "layer_axis": "x",
           "note": "moment per half (left side, two bolts)"}
    for name, s in (("standing_on_corner_feet", 1), ("held_by_rear_edge", -1)):
        u = p.solve(p.patch_load(edge, [0, 0, s * 1000.0 / arm]), fixed,
                    [(back, 1, -1), (tabs, 2, -1)], E_SKIN, CORE, tag="joint")
        # the front bases print standing on edge, so their layers stack in x
        r = summarise(p, u, "x", [((x, 0, 7), 3.2) for x in (-135, -30)])
        r["bolt_force_N"] = [np.round(p.rf[n].sum(axis=0), 2).tolist() for n in bores]
        r["front_edge_travel_mm"] = float(np.abs(u[surface_nodes(p, edge), 2]).max())
        r["not_settled"] = p.contact_changed
        print(name, r, flush=True)
        out[name] = r
    return out


CASES = {"check": check, "duct_roof": duct_roof, "joint": joint,
         **{k: (lambda k=k: cover_case(k)) for k in COVERS}}

if __name__ == "__main__":
    RESULTS.mkdir(exist_ok=True)
    for case in sys.argv[1:] or CASES:
        t0 = time.time()
        res = CASES[case]()
        res["seconds"] = round(time.time() - t0)
        (RESULTS / f"fea_{case}.json").write_text(json.dumps(res, indent=1))
        print(case, "done in", res["seconds"], "s", flush=True)
