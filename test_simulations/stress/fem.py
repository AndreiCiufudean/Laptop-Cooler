"""Small FEA toolkit: STL part -> quadratic tet mesh -> CalculiX -> stresses.

Units are N, mm, MPa. Meshing uses fTetWild (pytetwild) because it copes with
the raw STL triangles directly. CalculiX (ccx) solves the linear static problem.

How the 15 % infill is modelled: each element gets a stiffness mixed from
solid skin and infill core, by the share of its volume that lies within the
skin thickness of the surface. Stresses are then reported for the solid skin
(strain x skin stiffness), which is where printed parts crack.
"""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import trimesh
from scipy.sparse.linalg import splu
from scipy.optimize import nnls
from scipy.spatial import cKDTree
from shapely import contains_xy
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from geometry import load  # noqa: E402

os.environ["OMP_NUM_THREADS"] = "1"
WORK = Path(os.environ.get("STRESS_WORK", "/tmp/stress"))
(WORK / "mesh").mkdir(parents=True, exist_ok=True)

NU = 0.35
EDGES = [(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)]
# ccx face number -> (corner nodes, mid nodes) of a C3D10 element
FACES = [((0, 1, 2), (4, 5, 6)), ((0, 3, 1), (7, 8, 4)),
         ((1, 3, 2), (8, 9, 5)), ((2, 3, 0), (9, 7, 6))]


def _box(lo, hi):
    return trimesh.creation.box(bounds=[lo, hi])


def clean_part(name):
    """Return the part without its snap-off print braces."""
    m = load(name)
    if name == "Front Left Cover":
        cuts = [_box([x - 3, -140, -5], [x + 3, 5, 22.5]) for x in (-160, -85, -10)]
    elif name == "Rear Left Cover":
        cuts = [_box([-200, 91, 25.0], [5, 97, 40])]
    else:
        return m
    return trimesh.boolean.difference([m] + cuts, engine="manifold")


def tet_mesh(name, h, mesh=None):
    """Quadratic tet mesh (cached). Returns (nodes, elements with 10 nodes)."""
    cache = WORK / "mesh" / f"{name.replace(' ', '_')}_{h}.npz"
    if cache.exists():
        d = np.load(cache)
        return d["p"], d["t"]
    import pytetwild
    m = mesh if mesh is not None else clean_part(name)
    eps = 0.06 / np.linalg.norm(m.extents)      # 0.06 mm surface tolerance
    v, t = pytetwild.tetrahedralize(np.asarray(m.vertices, float),
                                    np.asarray(m.faces, np.int32),
                                    edge_length_abs=h, epsilon=eps, num_threads=1)
    Path("__tracked_surface.stl").unlink(missing_ok=True)   # left behind by fTetWild
    a = v[t]
    if np.linalg.det(a[:, 1:] - a[:, :1]).sum() < 0:
        t = t[:, [0, 2, 1, 3]]
    e = np.sort(np.concatenate([t[:, list(x)] for x in EDGES]), axis=1)
    u, inv = np.unique(e, axis=0, return_inverse=True)
    mid = inv.reshape(6, -1).T + len(v)
    p = np.vstack([v, v[u].mean(axis=1)])
    t = np.hstack([t, mid])
    np.savez_compressed(cache, p=p, t=t)
    return p, t


class Part:
    def __init__(self, name, h, skin, mesh=None):
        """skin: (side, top, bottom) solid thickness in mm."""
        self.name, self.p = name, None
        self.surface = mesh if mesh is not None else clean_part(name)
        self.p, self.t = tet_mesh(name, h, mesh)
        self._boundary()
        self._skin_fraction(skin)

    def _boundary(self):
        t = self.t
        f = np.concatenate([np.sort(t[:, list(c)], axis=1) for c, _ in FACES])
        _, idx, cnt = np.unique(f, axis=0, return_index=True, return_counts=True)
        b = idx[cnt == 1]
        el, fc = b % len(t), b // len(t)
        self.bc = np.array([t[e, list(FACES[k][0])] for e, k in zip(el, fc)])
        self.bm = np.array([t[e, list(FACES[k][1])] for e, k in zip(el, fc)])
        a = self.p[self.bc]
        n = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
        self.barea = np.linalg.norm(n, axis=1) / 2
        self.bn = n / (2 * self.barea[:, None] + 1e-30)
        self.bcen = a.mean(axis=1)
        out = np.einsum("ij,ij->i", self.bn, self.bcen - self.p[t[el, :4]].mean(axis=1))
        self.bn[out < 0] *= -1

    def _skin_fraction(self, skin):
        side, top, bottom = skin
        s, fi = trimesh.sample.sample_surface(self.surface, 400000, seed=0)
        nz = self.surface.face_normals[fi][:, 2]
        lim = np.where(nz > 0.7, top, np.where(nz < -0.7, bottom, side))
        w = np.random.default_rng(0).dirichlet(np.ones(4), 16)
        pts = np.einsum("qk,ekd->qed", w, self.p[self.t[:, :4]]).reshape(-1, 3)
        d, i = cKDTree(s).query(pts, distance_upper_bound=2.0)
        inside = np.zeros(len(pts), bool)
        ok = np.isfinite(d)
        inside[ok] = d[ok] < lim[i[ok]]
        self.frac = inside.reshape(16, -1).mean(axis=0)

    def faces(self, normal, plane=None, tol=0.12):
        """Boundary faces pointing along `normal`, optionally on plane (axis, value)."""
        sel = self.bn @ np.asarray(normal, float) > 0.98
        if plane:
            sel &= np.abs(self.bcen[:, plane[0]] - plane[1]) < tol
        return np.flatnonzero(sel)

    def patch_load(self, faces, force):
        """Spread a total force vector over faces. Mid-side nodes carry it all,
        which is the consistent load for uniform pressure on a quadratic face."""
        f = np.zeros((len(self.p), 3))
        a = self.barea[faces] / self.barea[faces].sum()
        for k in range(3):
            np.add.at(f, self.bm[faces, k], a[:, None] / 3 * np.asarray(force, float))
        return f

    def gravity(self, mass_kg, direction=(0, 0, -1), g=9.81):
        """Self-weight as nodal loads, scaled to the printed mass."""
        a = self.p[self.t[:, :4]]
        v = np.abs(np.linalg.det(a[:, 1:] - a[:, :1])) / 6
        f = np.zeros((len(self.p), 3))
        for k in range(4, 10):
            np.add.at(f, self.t[:, k], (v / v.sum() * mass_kg * g / 6)[:, None]
                      * np.asarray(direction, float))
        return f

    def solve(self, loads, fixed, contact=(), e_skin=2160.0, core=0.06,
              tag="job", max_iter=14):
        """Linear static solve with one-way supports.

        fixed:   list of (node array, dof 0..2)
        contact: list of (node array, dof, sign); the support can only push in
                 +sign direction. Nodes that would be pulled are released, and
                 released nodes that would penetrate are put back.
        """
        active = [np.ones(len(n), bool) for n, _, _ in contact]
        for it in range(max_iter):
            bc = list(fixed) + [(n[a], d) for (n, d, _), a in zip(contact, active)]
            u, rf = self._ccx(loads, bc, e_skin, core, tag)
            changed = 0
            for (n, d, s), a in zip(contact, active):
                pull = a & (rf[n, d] * s < -1e-6)
                sink = ~a & (u[n, d] * s < -1e-6)
                a[pull] = False
                a[sink] = True
                changed += pull.sum() + sink.sum()
            total = sum(len(n) for n, _, _ in contact)
            if changed <= 0.004 * total:
                break
        self.contact_iterations, self.contact_changed = it + 1, int(changed)
        self.rf, self.active = rf, active
        return u

    def _ccx(self, loads, bc, e_skin, core, tag, nlgeom=False):
        job = WORK / tag
        bins = np.clip(np.round(self.frac * 10), 0, 10).astype(int)
        self.e_elem = e_skin * (core + (1 - core) * bins / 10)
        with open(f"{job}.inp", "w") as fh:
            fh.write("*NODE,NSET=NALL\n")
            np.savetxt(fh, np.column_stack([np.arange(1, len(self.p) + 1), self.p]),
                       fmt="%d,%.7g,%.7g,%.7g")
            for b in np.unique(bins):
                sel = np.flatnonzero(bins == b)
                fh.write(f"*ELEMENT,TYPE=C3D10,ELSET=E{b}\n")
                # ccx order: corners, 12 23 31, 14 24 34
                np.savetxt(fh, np.column_stack([sel + 1, self.t[sel] + 1]), fmt="%d", delimiter=",")
                fh.write(f"*MATERIAL,NAME=M{b}\n*ELASTIC\n"
                         f"{e_skin * (core + (1 - core) * b / 10):.6g},{NU}\n"
                         f"*SOLID SECTION,ELSET=E{b},MATERIAL=M{b}\n")
            fh.write("*BOUNDARY\n")
            for nodes, d in bc:
                for n in nodes:
                    fh.write(f"{n + 1},{d + 1}\n")
            fh.write("*STEP,NLGEOM\n*STATIC\n0.25,1.\n*CLOAD\n" if nlgeom
                     else "*STEP\n*STATIC\n*CLOAD\n")
            for n, d in np.argwhere(np.abs(loads) > 1e-12):
                fh.write(f"{n + 1},{d + 1},{loads[n, d]:.8g}\n")
            fh.write("*NODE PRINT,NSET=NALL\nU\n*NODE PRINT,NSET=NALL\nRF\n*END STEP\n")
        r = subprocess.run(["ccx", str(job)], capture_output=True, text=True, cwd=WORK)
        if "Job finished" not in r.stdout:
            raise RuntimeError(r.stdout[-1500:])
        rows = [ln.split() for ln in open(f"{job}.dat") if len(ln.split()) == 4]
        a = np.array(rows, float)
        n = len(self.p)
        if len(a) < 2 * n or len(a) % (2 * n):
            raise RuntimeError(f"expected {2 * n} result rows, got {len(a)}")
        a = a[-2 * n:]          # last load increment
        for ext in (".inp", ".dat", ".frd", ".sta", ".cvg", ".12d"):
            Path(f"{job}{ext}").unlink(missing_ok=True)
        return a[:n, 1:], a[n:, 1:]

    def skin_stress(self, u, e_skin=2160.0, large=False):
        """Volume-averaged nodal stress (corner nodes) in the solid skin,
        shape (n, 3, 3). NaN at mid-side nodes."""
        t = self.t
        x = self.p[t[:, :4]]
        jinv = np.linalg.inv(np.transpose(x[:, 1:] - x[:, :1], (0, 2, 1)))
        dl = np.concatenate([-jinv.sum(axis=1, keepdims=True), jinv], axis=1)  # dL/dx
        vol = np.abs(np.linalg.det(x[:, 1:] - x[:, :1])) / 6
        acc = np.zeros((len(self.p), 3, 3))
        wt = np.zeros(len(self.p))
        lam = e_skin * NU / ((1 + NU) * (1 - 2 * NU))
        mu = e_skin / (2 * (1 + NU))
        ue = u[t]
        for c in range(4):
            L = np.eye(4)[c]
            dn = np.empty((len(t), 10, 3))
            for i in range(4):
                dn[:, i] = (4 * L[i] - 1) * dl[:, i]
            for k, (i, j) in enumerate(EDGES):
                dn[:, 4 + k] = 4 * (L[i] * dl[:, j] + L[j] * dl[:, i])
            g = np.einsum("eni,enj->eij", ue, dn)
            eps = (g + np.transpose(g, (0, 2, 1))) / 2
            if large:           # Green-Lagrange strain for large rotations
                eps += np.einsum("eki,ekj->eij", g, g) / 2
            s = 2 * mu * eps + lam * np.trace(eps, axis1=1, axis2=2)[:, None, None] * np.eye(3)
            np.add.at(acc, t[:, c], s * vol[:, None, None])
            np.add.at(wt, t[:, c], vol)
        wt[wt == 0] = np.nan
        return acc / wt[:, None, None]


class FastContact:
    """Second, independent solver for many loads on one part: the stiffness
    matrix is factorised once and the one-way support is solved on the contact
    nodes only. Used for the sweeps; single cases are checked against ccx."""

    def __init__(self, part, fixed, sup, e_skin):
        self.part, self.sup = part, sup
        n3 = 3 * len(part.p)
        t = part.t
        x = part.p[t[:, :4]]
        jac = x[:, 1:] - x[:, :1]
        jinv = np.linalg.inv(np.transpose(jac, (0, 2, 1)))
        dl = np.concatenate([-jinv.sum(axis=1, keepdims=True), jinv], axis=1)
        vol = np.abs(np.linalg.det(jac)) / 6
        lam = e_skin * NU / ((1 + NU) * (1 - 2 * NU))
        mu = e_skin / (2 * (1 + NU))
        ke = np.zeros((len(t), 10, 3, 10, 3))
        for q in range(4):
            L = np.full(4, 0.1381966011)
            L[q] = 0.5854101966
            dn = np.empty((len(t), 10, 3))
            for i in range(4):
                dn[:, i] = (4 * L[i] - 1) * dl[:, i]
            for k, (i, j) in enumerate(EDGES):
                dn[:, 4 + k] = 4 * (L[i] * dl[:, j] + L[j] * dl[:, i])
            w = vol / 4
            ke += np.einsum("e,eai,ebj->eaibj", w * lam, dn, dn)
            ke += np.einsum("e,eaj,ebi->eaibj", w * mu, dn, dn)
            g = np.einsum("e,eak,ebk->eab", w * mu, dn, dn)
            for d in range(3):
                ke[:, :, d, :, d] += g
        dof = (3 * t[:, :, None] + np.arange(3)).reshape(len(t), 30)
        k = sp.coo_matrix((ke.reshape(-1), (np.repeat(dof, 30, axis=1).ravel(),
                                            np.tile(dof, (1, 30)).ravel())), (n3, n3)).tocsc()
        free = np.ones(n3, bool)
        for nodes, d in fixed:
            free[3 * nodes + d] = False
        used = np.zeros(n3, bool)
        used[dof.ravel()] = True
        self.free = np.flatnonzero(free & used)
        self.lu = splu(k[self.free][:, self.free], permc_spec="MMD_AT_PLUS_A",
                       diag_pivot_thresh=0.0, options={"SymmetricMode": True})
        pos = np.full(n3, -1)
        pos[self.free] = np.arange(len(self.free))
        self.c = pos[3 * sup + 2]
        self.c = self.c[self.c >= 0]
        self.flex = np.empty((len(self.free), len(self.c)), np.float32)
        for a in range(0, len(self.c), 64):
            idx = self.c[a:a + 64]
            rhs = np.zeros((len(self.free), len(idx)))
            rhs[idx, np.arange(len(idx))] = 1
            self.flex[:, a:a + 64] = self.lu.solve(rhs)
        a = self.flex[self.c].astype(float)
        a = (a + a.T) / 2
        # a tiny extra give at each support node keeps the matrix well behaved
        a[np.diag_indices_from(a)] += 1e-4 * np.median(np.diag(a))
        w, v = np.linalg.eigh(a)
        w = np.maximum(w, 1e-10 * w.max())
        self.root = np.sqrt(w)[:, None] * v.T
        self.iroot = v.T / np.sqrt(w)[:, None]
        self.n3 = n3

    def solve(self, loads):
        """Push-only support reactions r >= 0 minimise r.A.r/2 + g.r."""
        u0 = self.lu.solve(loads.ravel()[self.free])
        r, _ = nnls(self.root, -self.iroot @ u0[self.c], maxiter=20 * len(self.c))
        u = np.zeros(self.n3)
        u[self.free] = u0 + self.flex @ r
        return u.reshape(-1, 3)


def section_polygon(name, z):
    """Solid area of a part at height z, in assembly coordinates."""
    s = load(name).section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    pl, to3d = s.to_2D(to_2D=np.eye(4) + np.array([[0] * 4, [0] * 4, [0, 0, 0, -z], [0] * 4]))
    return unary_union(pl.polygons_full)


def in_polygon(poly, xy):
    return contains_xy(poly, xy[:, 0], xy[:, 1])


def surface_nodes(part, faces):
    return np.unique(part.bm[faces])


def summarise(part, u, layer_axis, exclude=(), e_skin=2160.0, large=False):
    """Peak skin stresses. exclude: list of (centre xyz, radius) around
    idealised point supports where linear FEA is singular."""
    s = part.skin_stress(u, e_skin, large)
    ok = np.isfinite(s[:, 0, 0])
    for c, r in exclude:
        ok &= np.linalg.norm(part.p - np.asarray(c, float), axis=1) > r
    n = np.flatnonzero(ok)
    pr = np.linalg.eigvalsh(s[n])
    vm = np.sqrt(((pr[:, 0] - pr[:, 1]) ** 2 + (pr[:, 1] - pr[:, 2]) ** 2
                  + (pr[:, 2] - pr[:, 0]) ** 2) / 2)
    ax = "xyz".index(layer_axis)
    ly = s[n, ax, ax]
    i, j = pr[:, 2].argmax(), ly.argmax()
    return {
        "max_deflection_mm": float(np.linalg.norm(u, axis=1).max()),
        "max_principal_MPa": float(pr[i, 2]),
        "max_principal_at": part.p[n[i]].round(1).tolist(),
        "max_across_layers_MPa": float(ly[j]),
        "max_across_layers_at": part.p[n[j]].round(1).tolist(),
        "p99_9_principal_MPa": float(np.percentile(pr[:, 2], 99.9)),
        "max_von_mises_MPa": float(vm.max()),
    }
