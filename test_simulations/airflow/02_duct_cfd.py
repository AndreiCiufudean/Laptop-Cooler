"""RANS (simpleFoam, k-omega SST) of the duct volumes cut out by 01_geometry.py.

    python3 02_duct_cfd.py NAME [NAME ...]     run the named cases one after another
    python3 02_duct_cfd.py --list

Each run leaves /tmp/airflow/run_NAME and a small JSON in /tmp/airflow/raw/.
The last AVG iterations are averaged because separated flow keeps wandering a little.
"""
import json
import shutil
import sys
import time

import numpy as np
from scipy.spatial import cKDTree

import foam

MOUTHS = __import__("01_geometry").MOUTHS

AVG = 200
RHO = 1.184
# name: (geometry, base cell in mm, flow of blower 1, flow of blower 2 in m3/s, iterations)
# None as a flow means a dead blower whose mouth is simply open to the room.
# "grille" puts a resistance over the top 2 mm of the outlet, standing in for the laptop's
# own vent grille: loss coefficient GRILLE_K = 4, about a 40 % open perforated plate [PLACEHOLDER].
GRILLE_K = 4.0
CASES = {
    # Flow of the fitted fans at 9 V: these two set the operating point
    "left_9v": ("left", 1.4, 1.1e-3, 1.1e-3, 400),
    "right_9v": ("right", 1.4, 1.1e-3, 1.1e-3, 500),
    # Higher flow, for comparisons between variants
    "left_mid": ("left", 1.4, 1.5e-3, 1.5e-3, 400),
    "right_mid": ("right", 1.4, 1.5e-3, 1.5e-3, 500),
    "left_novanes": ("left_novanes", 1.4, 1.5e-3, 1.5e-3, 400),
    "left_grille": ("left", 1.4, 1.5e-3, 1.5e-3, 400),
    "left_fine": ("left", 1.1, 1.5e-3, 1.5e-3, 400),
    # Coarse mesh: flow-rate dependence, mesh check and dead blower
    "left_coarse": ("left", 2.0, 1.5e-3, 1.5e-3, 500),
    "left_coarse_low": ("left", 2.0, 1.0e-3, 1.0e-3, 400),
    "left_coarse_high": ("left", 2.0, 2.2e-3, 2.2e-3, 400),
    "left_coarse_dead2": ("left", 2.0, 1.5e-3, None, 400),
}
# Runs with a blower-like inlet instead of a straight, even one: see blower_profile().
# name: (lean of the air in degrees, + = towards the scroll's outer wall; fast side)
BLOWER = {}
for _side in ("left", "right"):
    for _tag, _lean in (("0", 0), ("p15", 15), ("m15", -15)):
        CASES[f"{_side}_blower_{_tag}"] = (_side, 1.4, 1.1e-3, 1.1e-3, 500)
        BLOWER[f"{_side}_blower_{_tag}"] = (_lean, "outer")
for _name, _geometry, _cell, _fast in (("flipped", "left", 1.4, "inner"),    # fast side swapped
                                       ("novanes", "left_novanes", 1.4, "outer"),
                                       ("fine", "left", 1.1, "outer"),
                                       ("grille", "left", 1.4, "outer")):
    CASES[f"left_blower_{_name}"] = (_geometry, _cell, 1.1e-3, 1.1e-3, 500)
    BLOWER[f"left_blower_{_name}"] = (0, _fast)
SWIRL = 0.2      # peak cross-flow of the vortex pair / mean speed [PLACEHOLDER]


def blower_profile(s, h):
    """Speed through a 5015 outlet relative to its mean, before normalising.

    s: 0 at the scroll's outer wall, 1 at the tongue. h: 0 at the floor, 1 at the roof.
    Published work on a blower of the same class (64 blades, 20 x 20 mm outlet, 5000 rpm,
    https://doi.org/10.3390/en16237864) finds a C-shaped fast zone, and jet measurements
    (https://pubs.aip.org/aip/pof/article-abstract/33/6/065126/1065719/Particle-image-velocimetry-and-constant) a vortex pair and a jet that leaves at an angle.
    No usable numbers could be read from either, so the strength here is a PLACEHOLDER:
    fast along the outer wall, floor and roof, slow in the middle of the tongue side."""
    ramp = 1.7 - 1.4 * s
    arms = 0.5 * s * np.abs(2 * h - 1) ** 2
    return np.clip(ramp + arms, 0.1, None)


def blower_inlet(mesh, name, i, q):
    """Velocity on every face of mouth i, scaled to the flow q. Returns (n, 3) in m/s."""
    lean, fast = BLOWER[name]
    side = name.split("_")[0]
    c, sf = foam.patch_faces(mesh, f"in{i}")            # centres (m), area vectors (outwards)
    a, b = (np.array(p, float) for p in MOUTHS[side][i - 1])
    # In all four pockets the mouth sits at the same corner of the 50 mm blower face, so the
    # scroll's outer wall is at the first mouth point. See README.
    t = (b - a) / np.linalg.norm(b - a)
    s = np.clip(((c[:, :2] * 1e3 - a) @ t) / np.linalg.norm(b - a), 0, 1)
    h = np.clip((c[:, 2] * 1e3 - 2.5) / 12.5, 0, 1)
    area = np.linalg.norm(sf, axis=1)
    n = -sf.sum(0) / np.linalg.norm(sf.sum(0))          # into the duct
    w = blower_profile(1 - s if fast == "inner" else s, h)
    w *= q / (w * (-sf @ n)).sum()
    t3, up = np.r_[t, 0.0], np.array([0.0, 0.0, 1.0])
    mean = q / area.sum()
    vs = -np.tan(np.radians(lean)) * w + SWIRL * mean * np.sin(np.pi * s) * np.cos(2 * np.pi * h)
    vh = -SWIRL * mean * 0.5 * np.cos(np.pi * s) * np.sin(2 * np.pi * h)
    u = w[:, None] * n + vs[:, None] * t3 + vh[:, None] * up
    return u * (q / -(u * sf).sum())


def fields(case, q):
    area = 2.2e-4
    ub = max(v for v in q if v) / area
    k, om = 1.5 * (0.1 * ub) ** 2, None       # 10 % blower turbulence, 1 mm length scale
    om = np.sqrt(k) / (0.09 ** 0.25 * 1e-3)
    ins = {"U": "", "p": "", "k": "", "omega": "", "nut": ""}
    for i, v in enumerate(q, 1):
        if v is None:
            ins["U"] += f"in{i} {{ type pressureInletOutletVelocity; value uniform (0 0 0); }}\n"
            ins["p"] += f"in{i} {{ type totalPressure; p0 uniform 0; value uniform 0; }}\n"
            ins["k"] += f"in{i} {{ type inletOutlet; inletValue uniform {k*.01}; value uniform {k*.01}; }}\n"
            ins["omega"] += f"in{i} {{ type inletOutlet; inletValue uniform {om*.1}; value uniform {om*.1}; }}\n"
        else:
            ins["U"] += f"in{i} {{ type flowRateInletVelocity; volumetricFlowRate {v}; value uniform (0 0 0); }}\n"
            ins["p"] += f"in{i} {{ type zeroGradient; }}\n"
            ins["k"] += f"in{i} {{ type fixedValue; value uniform {k}; }}\n"
            ins["omega"] += f"in{i} {{ type fixedValue; value uniform {om}; }}\n"
        ins["nut"] += f"in{i} {{ type calculated; value uniform 0; }}\n"
    foam.put(case, "0/U", f"""dimensions [0 1 -1 0 0 0 0]; internalField uniform (0 0 0);
boundaryField {{ {ins['U']} walls {{ type noSlip; }}
 outlet {{ type pressureInletOutletVelocity; value uniform (0 0 0); }} }}""", "volVectorField")
    foam.put(case, "0/p", f"""dimensions [0 2 -2 0 0 0 0]; internalField uniform 0;
boundaryField {{ {ins['p']} walls {{ type zeroGradient; }}
 outlet {{ type totalPressure; p0 uniform 0; value uniform 0; }} }}""", "volScalarField")
    foam.put(case, "0/k", f"""dimensions [0 2 -2 0 0 0 0]; internalField uniform {k*.2};
boundaryField {{ {ins['k']} walls {{ type kLowReWallFunction; value uniform {k*.2}; }}
 outlet {{ type inletOutlet; inletValue uniform {k*.01}; value uniform {k*.01}; }} }}""", "volScalarField")
    foam.put(case, "0/omega", f"""dimensions [0 0 -1 0 0 0 0]; internalField uniform {om*.5};
boundaryField {{ {ins['omega']} walls {{ type omegaWallFunction; blended true; value uniform {om}; }}
 outlet {{ type inletOutlet; inletValue uniform {om*.1}; value uniform {om*.1}; }} }}""", "volScalarField")
    foam.put(case, "0/nut", f"""dimensions [0 2 -1 0 0 0 0]; internalField uniform 0;
boundaryField {{ {ins['nut']} walls {{ type nutUSpaldingWallFunction; value uniform 0; }}
 outlet {{ type calculated; value uniform 0; }} }}""", "volScalarField")


def add_grille(case):
    foam.put(case, "system/topoSetDict", """actions (
 { name slab; type cellSet; action new; source boxToCell; box (-1 -1 0.026) (1 1 0.029); }
 { name grille; type cellZoneSet; action new; source setToCellZone; set slab; } );""")
    foam.run(case, ["topoSet"], "log.topoSet")
    f = GRILLE_K / 0.002
    foam.put(case, "constant/fvOptions", f"""grille {{ type explicitPorositySource; active yes;
 explicitPorositySourceCoeffs {{ selectionMode cellZone; cellZone grille; type DarcyForchheimer;
  d (0 0 0); f ({f} {f} {f}); coordinateSystem {{ origin (0 0 0); e1 (1 0 0); e2 (0 1 0); }} }} }}""")


def solve(name):
    variant, cell, q1, q2, n = CASES[name]
    mesh = foam.make_mesh(variant, cell)
    case = foam.ROOT / f"run_{name}"
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir()
    shutil.copytree(mesh / "constant/polyMesh", case / "constant/polyMesh")
    foam.base_dicts(case, n, AVG // 10)
    foam.put(case, "constant/transportProperties", f"transportModel Newtonian; nu {foam.NU};")
    foam.put(case, "constant/turbulenceProperties",
             "simulationType RAS; RAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }")
    fields(case, (q1, q2))
    if name in BLOWER:
        f = case / "0/U"
        text = f.read_text()
        for i, q in ((1, q1), (2, q2)):
            u = blower_inlet(mesh, name, i, q)
            rows = "\n".join(f"({x:.6g} {y:.6g} {z:.6g})" for x, y, z in u)
            old = f"in{i} {{ type flowRateInletVelocity; volumetricFlowRate {q}; value uniform (0 0 0); }}"
            assert old in text
            text = text.replace(old, f"in{i} {{ type fixedValue; value nonuniform List<vector> {len(u)} (\n{rows}\n); }}")
        f.write_text(text)
    if name.endswith("grille"):
        add_grille(case)
    t = time.time()
    # All cases start from still air. (potentialFoam's starting field made the runs with a
    # blower-like inlet diverge, and had no effect on the others.)
    foam.run(case, ["simpleFoam"], "log.simple")
    r = dict(case=name, geometry=variant, cell_mm=cell, cells=foam.cells(mesh)[0],
             iterations=n, wall_time_s=round(time.time() - t))
    _, patches, hist = foam.read_snapshots(case)
    if name in BLOWER:        # the solver must have used the profile on the right faces
        for i, q in ((1, q1), (2, q2)):
            want = blower_inlet(mesh, name, i, q)
            c = patches[f"in{i}"]
            near = cKDTree(foam.patch_faces(mesh, f"in{i}")[0]).query(c.cell_centers().points)[1]
            err = np.abs(want[near] - np.asarray(c.cell_data["U"])).max()
            r[f"profile_error_{i}"] = float(err)
    for p in ("in1", "in2", "outlet"):
        c = patches[p].cell_data
        un = (c["U"] * c["Normals"]).sum(1)      # normals point out of the air volume
        ar = c["Area"]
        pr = np.array(hist[p]) * RHO
        r[f"q_{p}"] = float((un * ar).sum())
        r[f"p_{p}_pa"] = float(pr.mean())
        r[f"p_{p}_std_pa"] = float(pr.std())
        r[f"p_{p}_drift_pa"] = float(pr[5:].mean() - pr[:5].mean())
        # Flux-averaged total pressure
        pt = RHO * (c["p"] + 0.5 * (c["U"] ** 2).sum(1))
        r[f"pt_{p}_pa"] = float((pt * un * ar).sum() / (un * ar).sum())
    r["mass_imbalance"] = abs(r["q_in1"] + r["q_in2"] + r["q_outlet"]) / abs(r["q_outlet"])
    log = (case / "log.simple").read_text()
    res = {}
    for v in ("Ux", "Uy", "Uz", "p", "k", "omega"):
        i = log.rfind(f"Solving for {v}, Initial residual = ")
        res[v] = float(log[i:].split("=")[1].split(",")[0])
    r["final_initial_residuals"] = res
    raw = foam.ROOT / "raw"
    raw.mkdir(exist_ok=True)
    (raw / f"{name}.json").write_text(json.dumps(r, indent=1))
    print(json.dumps(r), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        print("\n".join(CASES))
    for n in [a for a in sys.argv[1:] if not a.startswith("--")]:
        solve(n)
