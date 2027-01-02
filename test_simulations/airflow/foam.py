"""Small helpers that write and run OpenFOAM (v1912) cases for the duct study."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path("/tmp/airflow")
GEOM = ROOT / "geom"
NU = 1.56e-5
# The Ubuntu package needs the project directory set explicitly.
ENV = dict(os.environ, WM_PROJECT_DIR=os.environ.get("WM_PROJECT_DIR", "/usr/share/openfoam"))
PATCHES = ("in1", "in2", "outlet", "walls")

HEAD = """FoamFile
{{ version 2.0; format ascii; class {cls}; object {obj}; }}
"""


def put(case, rel, body, cls="dictionary"):
    f = case / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(HEAD.format(cls=cls, obj=f.name) + body)


def run(case, cmd, log):
    with open(case / log, "w") as fh:
        r = subprocess.run(cmd, cwd=case, env=ENV, stdout=fh, stderr=subprocess.STDOUT)
    if r.returncode:
        raise RuntimeError(f"{cmd} failed in {case}, see {log}")


SCHEMES = """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; limited cellLimited Gauss linear 1; grad(U) $limited; grad(k) $limited; grad(omega) $limited; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwind limited;
 div(phi,k) bounded Gauss limitedLinear 1; div(phi,omega) bounded Gauss limitedLinear 1;
 div(phi,T) bounded Gauss limitedLinear 1;
 div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear limited 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.5; }
wallDist { method meshWave; }
"""
SOLUTION = """
solvers {
 p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.05; }
 Phi { $p; }
 "(U|k|omega|T)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent yes; residualControl { p 1e-5; U 1e-6; "(k|omega)" 1e-6; } }
potentialFlow { nNonOrthogonalCorrectors 5; }
relaxationFactors { equations { U 0.8; k 0.6; omega 0.6; T 0.9; } }
"""


def base_dicts(case, end=1, every=100000):
    # No function objects: they crash in Ubuntu's v1912 build ("error in IOstream sha1"),
    # so snapshots of the last iterations are saved and averaged in Python instead.
    put(case, "system/controlDict", f"""
application simpleFoam; startFrom latestTime; startTime 0; stopAt endTime; endTime {end};
deltaT 1; writeControl timeStep; writeInterval {every}; purgeWrite 10; writeFormat binary;
writePrecision 8; runTimeModifiable false;
""")
    put(case, "system/fvSchemes", SCHEMES)
    put(case, "system/fvSolution", SOLUTION)


def make_mesh(variant, cell_mm, fine=()):
    """snappyHexMesh of one duct variant; walls are refined once (cell/2).

    fine: extra wall patches with thin parts, refined twice (cell/4)."""
    patches = PATCHES + tuple(fine)
    case = ROOT / f"mesh_{variant}_{cell_mm:g}"
    if (case / "constant/polyMesh/owner").exists() and (case / "done").exists():
        return case
    shutil.rmtree(case, ignore_errors=True)
    tri = case / "constant/triSurface"
    tri.mkdir(parents=True)
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for p in patches:
        m = trimesh.load(GEOM / variant / f"{p}.stl")
        lo, hi = np.minimum(lo, m.bounds[0]), np.maximum(hi, m.bounds[1])
        m.apply_scale(1e-3)
        m.export(tri / f"{p}.stl", file_type="stl_ascii")
    lo, hi = lo - 1.7, hi + 1.7
    n = np.ceil((hi - lo) / cell_mm).astype(int)
    hi = lo + n * cell_mm
    lo, hi = lo * 1e-3, hi * 1e-3
    base_dicts(case)
    v = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
    verts = "\n".join(f"({a} {b} {z})" for z in (lo[2], hi[2]) for a, b in v)
    put(case, "system/blockMeshDict", f"""
vertices ( {verts} );
blocks ( hex (0 1 2 3 4 5 6 7) ({n[0]} {n[1]} {n[2]}) simpleGrading (1 1 1) );
boundary ( box {{ type patch; faces ((0 3 2 1)(4 5 6 7)(0 1 5 4)(1 2 6 5)(2 3 7 6)(3 0 4 7)); }} );
""")
    geo = "\n".join(f'{p}.stl {{ type triSurfaceMesh; name {p}; }}' for p in patches)
    sx = -1 if variant.startswith("left") else 1
    inside = f"({sx * 0.0751234} 0.0553457 0.0162319)"   # odd digits keep it off cell faces
    surf = "\n".join(f"{p} {{ level ({2 if p in fine else 1} {2 if p in fine else 1}); patchInfo {{ type {'wall' if p == 'walls' or p in fine else 'patch'}; }} }}"
                     for p in patches)
    put(case, "system/surfaceFeatureExtractDict", "\n".join(
        f"{p}.stl {{ extractionMethod extractFromSurface; extractFromSurfaceCoeffs {{ includedAngle 150; }} }}"
        for p in patches))
    feats = "\n".join(f'{{ file "{p}.eMesh"; level {2 if p in fine else 1}; }}' for p in patches)
    put(case, "system/snappyHexMeshDict", f"""
castellatedMesh true; snap true; addLayers false;
geometry {{ {geo} }}
castellatedMeshControls {{ maxLocalCells 5000000; maxGlobalCells 6000000; minRefinementCells 0;
 nCellsBetweenLevels 2; features ( {feats} ); refinementSurfaces {{ {surf} }}
 resolveFeatureAngle 30; refinementRegions {{}} locationInMesh {inside}; allowFreeStandingZoneFaces false; }}
snapControls {{ nSmoothPatch 3; tolerance 2.0; nSolveIter 50; nRelaxIter 5; nFeatureSnapIter 10;
 implicitFeatureSnap false; explicitFeatureSnap true; multiRegionFeatureSnap true; }}
addLayersControls {{ relativeSizes true; layers {{}} expansionRatio 1.2; finalLayerThickness 0.5; minThickness 0.2;
 nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10;
 maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3; minMedianAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 20; }}
meshQualityControls {{ maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80;
 minVol 1e-16; minTetQuality 1e-15; minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05;
 minVolRatio 0.01; minTriangleTwist -1; nSmoothScale 4; errorReduction 0.75; }}
mergeTolerance 1e-6;
""")
    run(case, ["blockMesh"], "log.blockMesh")
    run(case, ["surfaceFeatureExtract"], "log.features")
    run(case, ["snappyHexMesh", "-overwrite"], "log.snappy")
    run(case, ["checkMesh"], "log.checkMesh")
    (case / "done").write_text("")
    return case


def patch_faces(mesh, patch):
    """Centres and outward area vectors of a patch, in OpenFOAM's own face order."""
    d = mesh / "constant/polyMesh"
    m = re.search(patch + r"\s*\{[^}]*?nFaces\s+(\d+);\s*startFace\s+(\d+);", (d / "boundary").read_text())
    n, start = int(m.group(1)), int(m.group(2))

    def lists(path):
        raw = path.read_bytes()
        pos = raw.index(b"// * *")
        while m := re.compile(rb"\s(\d+)\s*\(").search(raw, pos):
            yield raw, int(m.group(1)), m.end()
            pos = m.end() + (yield)

    raw, count, at = next(lists(d / "points"))
    pts = np.frombuffer(raw, "<f8", 3 * count, at).reshape(-1, 3)
    # Binary compact face list: offsets, then vertex labels
    g = lists(d / "faces")
    raw, count, at = next(g)
    off = np.frombuffer(raw, "<i4", count, at)
    next(g)
    raw, count, at = g.send(4 * len(off))
    lab = np.frombuffer(raw, "<i4", count, at)
    centres, areas = np.empty((n, 3)), np.empty((n, 3))
    for k in range(n):
        p = pts[lab[off[start + k]:off[start + k + 1]]]
        o = p.mean(0)
        tri = 0.5 * np.cross(p - o, np.roll(p, -1, axis=0) - o)
        areas[k] = tri.sum(0)
        w = np.linalg.norm(tri, axis=1)
        centres[k] = ((p + np.roll(p, -1, axis=0) + o) / 3 * w[:, None]).sum(0) / w.sum()
    return centres, areas


def cells(case):
    t = (case / "log.checkMesh").read_text()
    ok = "Mesh OK" in t
    no = re.search(r"non-orthogonality Max: ([\d.]+)", t)
    return int(re.search(r"cells:\s+(\d+)", t).group(1)), ok, float(no.group(1)) if no else None


def read_snapshots(case, arrays=("U", "p", "k")):
    """Average the saved snapshots. Returns the internal mesh with mean cell data,
    a dict of patch meshes with mean cell data, and per-snapshot patch pressures (kinematic)."""
    import pyvista as pv
    (case / "case.foam").write_text("")
    rd = pv.POpenFOAMReader(str(case / "case.foam"))
    rd.cell_to_point_creation = False
    rd.enable_all_patch_arrays()
    times = [t for t in rd.time_values if t > 0]
    mean, patches, hist = None, None, {p: [] for p in PATCHES}
    for t in times:
        rd.set_active_time_value(t)
        mb = rd.read()
        g, b = mb["internalMesh"], mb["boundary"]
        if mean is None:
            mean = g.copy()
            patches = {p: b[p].compute_cell_sizes(length=False, volume=False).compute_normals(
                cell_normals=True, point_normals=False, consistent_normals=False,
                auto_orient_normals=False) for p in b.keys()}
            acc = {a: np.zeros_like(np.asarray(g.cell_data[a], float)) for a in arrays}
            pacc = {p: {a: np.zeros_like(np.asarray(b[p].cell_data[a], float)) for a in arrays}
                    for p in b.keys()}
        for a in arrays:
            acc[a] += np.asarray(g.cell_data[a]) / len(times)
            for p in b.keys():
                pacc[p][a] += np.asarray(b[p].cell_data[a]) / len(times)
        for p in b.keys():
            ar = patches[p].cell_data["Area"]
            hist.setdefault(p, []).append(float((np.asarray(b[p].cell_data["p"]) * ar).sum() / ar.sum()))
    for a in arrays:
        mean.cell_data[a] = acc[a]
        for p in patches:
            patches[p].cell_data[a] = pacc[p][a]
    return mean, patches, hist
