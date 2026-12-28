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

import foam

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
    if name.endswith("grille"):
        add_grille(case)
    t = time.time()
    foam.run(case, ["potentialFoam"], "log.potential")
    foam.run(case, ["simpleFoam"], "log.simple")
    r = dict(case=name, geometry=variant, cell_mm=cell, cells=foam.cells(mesh)[0],
             iterations=n, wall_time_s=round(time.time() - t))
    _, patches, hist = foam.read_snapshots(case)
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
