"""Does the laptop's hot exhaust get pulled back into the cooler's fan grilles?

    python3 03_recirculation.py NAME [NAME ...]    (names in VARIANTS)

Left half of the assembly on a desk, symmetry at x = 0. simpleFoam gives the flow;
the exhaust is then tracked as a passive scalar (1 in the exhaust, 0 in room air) on
the averaged flow. Buoyancy is left out: near the grilles the jet is far stronger
than it (Richardson number about 0.05). (The Boussinesq solver in Ubuntu's v1912
build diverges within ten steps even with buoyancy set to zero, so it is not used.)

PLACEHOLDERS: exact rear edge of the laptop, laptop exhaust flow (4.4e-3 m3/s in total, what 130 W
needs for a 25 K air rise), vent sizes, lid angle.
"""
import json
import re
import shutil
import sys
import time

import numpy as np
import trimesh
from scipy import sparse
from scipy.sparse.linalg import bicgstab

import foam

Q_FAN = 1.08e-3       # m3/s per cooler blower at 9 V, near the CFD operating point
FANS_X = (-131.1, -49.5)
FANS_Y = (179.0, 180.4)
FAN_SIDE = 39.5       # mm, square with the open area of one hexagonal grille (15.6 cm2)
BASE = dict(rear_y=135.0, side_share=1.0, q_laptop=4.4e-3, angle=0.0, barrier=None, q_fan=Q_FAN)
VARIANTS = {
    "base": {},
    "side_flow_x1.6": dict(q_laptop=7.0e-3),
    "side_laptop_back_15mm": dict(rear_y=150.0),
    # In case some exhaust also leaves at the back, as one review says
    "rear_half": dict(side_share=0.5),
    "rear_half_barrier_40mm": dict(side_share=0.5, barrier=(140.0, 65.0)),
}
VENT_X, VENT_Z = (-165.0, -70.0), (33.0, 45.0)     # rear vent on the laptop, mm
SIDE_LEN = 70.0
EPS = 0.05


def box(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box((x1 - x0, y1 - y0, z1 - z0))
    b.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return b


def surfaces(v):
    """Solid outline with shallow (0.05 mm) recesses that mark the vents and fans."""
    ry = v["rear_y"]
    parts = [box(-185, 20, -135, 220, -5, 25), box(-179.8, 20, ry - 251.9, ry, 20, 52.2),
             box(-178, 20, ry - 13, ry - 7, 50, 270)]
    if v["barrier"]:
        y, top = v["barrier"]
        parts.append(box(-185, 20, y, y + 3, 20, top))
    solid = trimesh.boolean.union(parts, engine="manifold")
    cuts = [box(*VENT_X, ry - EPS, ry + 5, *VENT_Z),
            box(-185, -179.8 + EPS, ry - 40 - SIDE_LEN, ry - 40, *VENT_Z)]
    for x, y in zip(FANS_X, FANS_Y):
        h = FAN_SIDE / 2
        cuts.append(box(x - h, x + h, y - h, y + h, 25 - EPS, 27))
    solid = trimesh.boolean.difference([solid] + cuts, engine="manifold")
    c, n = solid.triangles_center, solid.face_normals
    tag = np.full(len(c), "solid", dtype=object)
    tag[(abs(c[:, 1] - (ry - EPS)) < 1e-3) & (n[:, 1] > .99)] = "rearvent"
    tag[(abs(c[:, 0] + 179.8 - EPS) < 1e-3) & (n[:, 0] < -.99)] = "sidevent"
    for i, x in enumerate(FANS_X, 1):
        tag[(abs(c[:, 2] - 25 + EPS) < 1e-3) & (n[:, 2] > .99) & (abs(c[:, 0] - x) < 25)] = f"fan{i}"
    return solid, tag


NAMES = ("solid", "rearvent", "sidevent", "fan1", "fan2")


def build(name):
    v = {**BASE, **VARIANTS[name]}
    case = foam.ROOT / f"recirc_{name}"
    shutil.rmtree(case, ignore_errors=True)
    tri = case / "constant/triSurface"
    tri.mkdir(parents=True)
    solid, tag = surfaces(v)
    areas = {}
    for p in NAMES:
        m = solid.submesh([np.where(tag == p)[0]], append=True)
        areas[p] = m.area * 1e-6
        m.apply_scale(1e-3)
        m.export(tri / f"{p}.stl", file_type="stl_ascii")
    foam.base_dicts(case)
    foam.put(case, "system/blockMeshDict", """
vertices ((-0.48 -0.288 0)(0 -0.288 0)(0 0.72 0)(-0.48 0.72 0)(-0.48 -0.288 0.48)(0 -0.288 0.48)(0 0.72 0.48)(-0.48 0.72 0.48));
blocks ( hex (0 1 2 3 4 5 6 7) (20 42 20) simpleGrading (1 1 1) );
boundary ( desk { type wall; faces ((0 3 2 1)); } symm { type symmetryPlane; faces ((1 2 6 5)); }
 open { type patch; faces ((4 5 6 7)(0 1 5 4)(2 3 7 6)(3 0 4 7)); } );
""")
    geo = "\n".join(f"{p}.stl {{ type triSurfaceMesh; name {p}; }}" for p in NAMES)
    surf = "\n".join(f"{p} {{ level ({'2 2' if p == 'solid' else '3 3'}); patchInfo {{ type "
                     f"{'wall' if p == 'solid' else 'patch'}; }} }}" for p in NAMES)
    foam.put(case, "system/surfaceFeatureExtractDict", "\n".join(
        f"{p}.stl {{ extractionMethod extractFromSurface; extractFromSurfaceCoeffs {{ includedAngle 150; }} }}"
        for p in NAMES))
    feats = "\n".join(f'{{ file "{p}.eMesh"; level {2 if p == "solid" else 3}; }}' for p in NAMES)
    ry = v["rear_y"] / 1e3
    foam.put(case, "system/snappyHexMeshDict", f"""
castellatedMesh true; snap true; addLayers false;
geometry {{ {geo}
 near {{ type searchableBox; min (-0.2 {ry-.02} 0.02); max (0 0.225 0.07); }}
 wake {{ type searchableBox; min (-0.26 0.0 0); max (0 0.36 0.16); }} }}
castellatedMeshControls {{ maxLocalCells 3000000; maxGlobalCells 3000000; minRefinementCells 0;
 nCellsBetweenLevels 2; features ( {feats} ); refinementSurfaces {{ {surf} }} resolveFeatureAngle 30;
 refinementRegions {{ near {{ mode inside; levels ((1 3)); }} wake {{ mode inside; levels ((1 2)); }} }}
 locationInMesh (-0.3003123 0.5007321 0.3001457); allowFreeStandingZoneFaces false; }}
snapControls {{ nSmoothPatch 3; tolerance 1.0; nSolveIter 30; nRelaxIter 5; nFeatureSnapIter 10;
 implicitFeatureSnap false; explicitFeatureSnap true; multiRegionFeatureSnap true; }}
addLayersControls {{ relativeSizes true; layers {{}} expansionRatio 1.2; finalLayerThickness 0.5; minThickness 0.2;
 nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10;
 maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3; minMedianAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 20; }}
meshQualityControls {{ maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80;
 minVol 1e-16; minTetQuality 1e-15; minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05;
 minVolRatio 0.01; minTriangleTwist -1; nSmoothScale 4; errorReduction 0.75; }}
mergeTolerance 1e-6;
""")
    for cmd, log in ((["blockMesh"], "log.blockMesh"), (["surfaceFeatureExtract"], "log.features"),
                     (["snappyHexMesh", "-overwrite"], "log.snappy"), (["checkMesh"], "log.checkMesh")):
        foam.run(case, cmd, log)
    return case, v, areas


def fields(case, v, areas):
    a = np.radians(v["angle"])
    # The half model carries one rear and one side vent, half the exhaust between them.
    ur = v["q_laptop"] / 2 * (1 - v["side_share"]) / areas["rearvent"]
    us = v["q_laptop"] / 2 * v["side_share"] / areas["sidevent"]
    uf = [v["q_fan"] / areas[f"fan{i}"] for i in (1, 2)]
    k, om = 0.02, 60.0
    walls = '"(solid|desk)"'
    vents = '"(rearvent|sidevent)"'
    fans = '"(fan1|fan2)"'
    sym = "symm { type symmetryPlane; }"
    foam.put(case, "constant/transportProperties", f"transportModel Newtonian; nu {foam.NU};")
    foam.put(case, "constant/turbulenceProperties",
             "simulationType RAS; RAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }")
    # In the dictionaries below a later pattern overrides an earlier one, so '.*' goes first.
    # Vertical velocity is Q/A * tan(angle); the flow rate through the vent stays the same.
    foam.put(case, "0/U", f"""dimensions [0 1 -1 0 0 0 0]; internalField uniform (0 0 0);
boundaryField {{ {walls} {{ type noSlip; }} {sym}
 open {{ type pressureInletOutletVelocity; value uniform (0 0 0); }}
 rearvent {{ type fixedValue; value uniform (0 {ur} {ur*np.tan(a)}); }}
 sidevent {{ type fixedValue; value uniform ({-us} 0 0); }}
 fan1 {{ type fixedValue; value uniform (0 0 {-uf[0]}); }} fan2 {{ type fixedValue; value uniform (0 0 {-uf[1]}); }} }}""",
             "volVectorField")
    foam.put(case, "0/p", f"""dimensions [0 2 -2 0 0 0 0]; internalField uniform 0;
boundaryField {{ ".*" {{ type zeroGradient; }} {sym}
 open {{ type totalPressure; p0 uniform 0; value uniform 0; }} }}""", "volScalarField")
    for f, dim, val, wall in (("k", "[0 2 -2 0 0 0 0]", k, "kqRWallFunction"),
                              ("omega", "[0 0 -1 0 0 0 0]", om, "omegaWallFunction")):
        foam.put(case, f"0/{f}", f"""dimensions {dim}; internalField uniform {val*.1};
boundaryField {{ {walls} {{ type {wall}; value uniform {val*.1}; }} {sym}
 open {{ type inletOutlet; inletValue uniform {val*.1}; value uniform {val*.1}; }}
 {vents} {{ type fixedValue; value uniform {val}; }} {fans} {{ type zeroGradient; }} }}""", "volScalarField")
    foam.put(case, "0/nut", f"""dimensions [0 2 -1 0 0 0 0]; internalField uniform 0;
boundaryField {{ ".*" {{ type calculated; value uniform 0; }} {walls} {{ type nutkWallFunction; value uniform 0; }} {sym} }}""",
             "volScalarField")


def foam_list(path, dtype, width=1):
    """Read the first list of a binary OpenFOAM file (label 32 bit, scalar 64 bit)."""
    raw = path.read_bytes()
    m = re.search(rb"(?:nonuniform List<\w+>\s*|\*/\s*|//[^\n]*\s+)(\d+)\s*\(", raw)
    n = int(m.group(1))
    return np.frombuffer(raw, dtype, n * width, m.end()).reshape((n, width) if width > 1 else (n,))


def boundary_values(path, names, sizes):
    """Per-patch face values of a binary surface field (uniform or list)."""
    raw = path.read_bytes()
    raw = raw[raw.index(b"boundaryField"):]
    out = {}
    for p in names:
        i = re.search(rb"\n\s*" + p.encode() + rb"\s*\{", raw).end()
        m = re.compile(rb"value\s+(?:uniform ([-\d.e+]+)|nonuniform List<scalar>\s*(\d+)\s*\()").search(raw, i)
        if m.group(1):
            out[p] = np.full(sizes[p], float(m.group(1)))
        else:
            out[p] = np.frombuffer(raw, "<f8", int(m.group(2)), m.end())
    return out


def scalar_transport(case, scheme="limited"):
    """Steady advection-diffusion of the exhaust fraction on the averaged flow."""
    import pyvista as pv
    mesh_dir = case / "constant/polyMesh"
    own = foam_list(mesh_dir / "owner", "<i4").astype(int)
    nei = foam_list(mesh_dir / "neighbour", "<i4").astype(int)
    ni, nc = len(nei), max(own.max(), nei.max()) + 1
    bnd = {m[0]: (int(m[1]), int(m[2])) for m in re.findall(
        r"(\w+)\s*\{[^}]*?nFaces\s+(\d+);\s*startFace\s+(\d+);", (mesh_dir / "boundary").read_text())}
    sizes = {p: v[0] for p, v in bnd.items()}
    times = sorted((d for d in case.iterdir() if d.name.isdigit() and d.name != "0"), key=lambda d: int(d.name))
    phi, nut, pb = 0, 0, {p: 0 for p in bnd}
    for t in times:
        phi = phi + foam_list(t / "phi", "<f8") / len(times)
        nut = nut + foam_list(t / "nut", "<f8") / len(times)
        v = boundary_values(t / "phi", [p for p in bnd if p not in ("symm", "solid", "desk")], sizes)
        for p in v:
            pb[p] = pb[p] + v[p] / len(times)
    assert len(phi) == ni and len(nut) == nc
    rd = pv.POpenFOAMReader(str(case / "case.foam"))
    rd.set_active_time_value(rd.time_values[-1])
    grid = rd.read()["internalMesh"]
    assert grid.n_cells == nc
    x = grid.cell_centers().points
    vol = np.abs(grid.compute_cell_sizes()["Volume"])
    P, N = own[:ni], nei
    d = np.linalg.norm(x[N] - x[P], axis=1)
    # Face area from the cell sizes is good enough for the diffusive part (near-cubic cells)
    gam = foam.NU / 0.71 + 0.5 * (nut[P] + nut[N]) / 0.85
    g = gam * np.minimum(vol[P], vol[N]) ** (2 / 3) / d
    fp, fm = np.maximum(phi, 0), np.minimum(phi, 0)
    diag = np.zeros(nc)
    np.add.at(diag, P, fp + g)
    np.add.at(diag, N, -fm + g)
    rhs = np.zeros(nc)
    net = np.zeros(nc)
    np.add.at(net, P, phi)
    np.add.at(net, N, -phi)
    for p, v in pb.items():
        if np.ndim(v) == 0:
            continue
        c = own[bnd[p][1]:bnd[p][1] + bnd[p][0]]
        np.add.at(net, c, v)
        np.add.at(diag, c, np.maximum(v, 0))
        np.add.at(rhs, c, -np.minimum(v, 0) * (1.0 if p in ("rearvent", "sidevent") else 0.0))
    diag -= net        # take out the small mass error left by the segregated solver
    A = sparse.csr_matrix((np.r_[diag, fm - g, -fp - g], (np.r_[np.arange(nc), P, N], np.r_[np.arange(nc), N, P])),
                          (nc, nc))
    inv = 1.0 / diag
    M = sparse.diags(inv)
    T, corr = np.zeros(nc), np.zeros(nc)
    for it in range(1 if scheme == "upwind" else 10):
        T, info = bicgstab(A, rhs + corr, x0=T, M=M, rtol=1e-6, atol=1e-14, maxiter=3000)
        assert info == 0
        if scheme == "upwind":
            break
        # Deferred correction towards central differencing, half weight, for less smearing
        dT = 0.5 * 0.5 * (T[N] - T[P])
        flux = np.where(phi > 0, phi * dT, -phi * dT)
        new = np.zeros(nc)
        np.add.at(new, P, -flux)
        np.add.at(new, N, flux)
        if np.abs(new - corr).max() < 1e-9:
            break
        corr = 0.6 * new + 0.4 * corr
    f = {}
    for i in (1, 2):
        c = own[bnd[f"fan{i}"][1]:bnd[f"fan{i}"][1] + bnd[f"fan{i}"][0]]
        v = pb[f"fan{i}"]
        f[i] = float((T[c] * v).sum() / v.sum())
    return T, f


def solve(name, n=400):
    t = time.time()
    case, v, areas = build(name)
    foam.base_dicts(case, n, 20)
    sol = foam.SOLUTION.replace("U 0.8", "U 0.7")
    foam.put(case, "system/fvSolution", sol)
    fields(case, v, areas)
    foam.run(case, ["simpleFoam"], "log.solve")
    (case / "case.foam").write_text("")
    _, up = scalar_transport(case, "upwind")
    T, f = scalar_transport(case)
    np.save(case / "exhaust_fraction.npy", T)
    r = dict(variant=name, **v, cells=foam.cells(case)[0], wall_time_s=round(time.time() - t),
             fraction_outer_fan=f[1], fraction_inner_fan=f[2],
             recirculation_fraction=0.5 * (f[1] + f[2]),
             recirculation_fraction_upwind=0.5 * (up[1] + up[2]),
             u_rear_vent=v["q_laptop"] / 2 * (1 - v["side_share"]) / areas["rearvent"])
    raw = foam.ROOT / "raw"
    raw.mkdir(exist_ok=True)
    (raw / f"recirc_{name}.json").write_text(json.dumps(r, indent=1))
    print(json.dumps(r), flush=True)


if __name__ == "__main__":
    for a in sys.argv[1:]:
        solve(a)
