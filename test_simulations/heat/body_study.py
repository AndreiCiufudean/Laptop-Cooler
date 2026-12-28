"""Test 2: temperature of the printed PLA body, 2D finite volumes on real sections.

Sections are cut from the STL files in the y-z plane. Snap-off print braces are
left out. Boundary air temperatures are swept because they are not known."""
import numpy as np
from matplotlib.path import Path as Polygon
from scipy.ndimage import distance_transform_edt
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

import laptop_model as lm  # sets the path to common/
from geometry import load
from plotstyle import MUTED, plt, save

p = lm.p
H = 0.5e-3                       # cell size, m
SECTIONS = [-120, -60, 60, 120]  # mm; x planes that avoid the snap-off ribs
K_SOLID = 0.22                   # W/m/K, solid printed PLA: pmc.ncbi.nlm.nih.gov/articles/PMC10707084
K_INFILL = 0.07                  # 15 % PLA + air + radiation, estimate [PLACEHOLDER]
K_CAVITY = 0.15                  # still air pocket incl. convection and radiation [PLACEHOLDER]
SHELL = 1.5                      # mm of solid walls around the infill [BAMBU, averaged]
# Bambu PLA Basic datasheet: cdn.shopify.com/.../Bambu_PLA_Basic_Technical_Data_Sheet.pdf
LIMITS = {"heat deflection at 1.8 MPa": 54.0, "Vicat softening": 57.0, "glass transition": 60.0}
UNDERSIDE = [40.0, 46.6, 55.0, 60.0]   # C; 46.6 = measured max on the 2022 15ARH7, notebookcheck.net
DECK_AIR = [30.0, 40.0, 50.0, 60.0, 70.0]   # C, exhaust air touching the deck behind the laptop
LAPTOP_REAR_Y = p.LAPTOP_REAR_Y
EMPTY, SOLID, CAVITY, FLUID = 0, 1, 2, 3


def raster(x, parts):
    """Cell types on a (y, z) grid, from the STL section at this x."""
    y = np.arange(-135, 220, H * 1000) + H * 500
    z = np.arange(0, 28, H * 1000) + H * 500
    yy, zz = np.meshgrid(y, z, indexing="ij")
    points = np.column_stack([yy.ravel(), zz.ravel()])
    solid = np.zeros(yy.size, bool)
    for mesh in parts:
        cut = mesh.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
        if cut is None:
            continue
        inside = np.zeros(yy.size, bool)
        for loop in cut.discrete:
            if loop[:, 2].min() > 26:        # snap-off fin above the rear covers
                continue
            inside ^= Polygon(loop[:, 1:]).contains_points(points)
        solid |= inside
    solid = solid.reshape(yy.shape)
    kind = np.where(solid, SOLID, EMPTY)
    void = ~solid & (zz < 25)
    kind[void & (yy > 28)] = FLUID           # ducts, outlet, fan pocket
    kind[void & (yy <= 28)] = CAVITY         # front compartments, cable channel
    return y, z, kind


def solve(y, z, kind, underside, deck_air, inlet, fans_on):
    """Steady temperature field in C and the heat balance error (relative)."""
    ny, nz = kind.shape
    if not fans_on:
        kind = np.where(kind == FLUID, CAVITY, kind)
    solve_for = (kind == SOLID) | (kind == CAVITY)
    pad = np.pad(kind == SOLID, 1)
    depth = distance_transform_edt(pad)[1:-1, 1:-1] * H * 1000
    k = np.where(kind == SOLID, np.where(depth <= SHELL, K_SOLID, K_INFILL), K_CAVITY)
    index = -np.ones(kind.shape, int)
    index[solve_for] = np.arange(solve_for.sum())
    diag, rhs = np.zeros(solve_for.sum()), np.zeros(solve_for.sum())
    rows, cols, vals, links = [], [], [], []

    def to_air(cells, h, temp):
        """Join cells to a fixed temperature through a surface coefficient."""
        g = H / (1 / h + H / 2 / k[cells])
        np.add.at(diag, index[cells], g)
        np.add.at(rhs, index[cells], g * temp)
        links.append((index[cells], g, temp))

    for axis in (0, 1):
        a = tuple(slice(0, -1) if i == axis else slice(None) for i in (0, 1))
        b = tuple(slice(1, None) if i == axis else slice(None) for i in (0, 1))
        both = solve_for[a] & solve_for[b]
        g = 2 / (1 / k[a] + 1 / k[b])
        i, j, gv = index[a][both], index[b][both], g[both]
        rows += [i, j]
        cols += [j, i]
        vals += [-gv, -gv]
        np.add.at(diag, i, gv)
        np.add.at(diag, j, gv)
        for this, other in ((a, b), (b, a)):         # walls washed by duct air
            wet = np.zeros(kind.shape, bool)
            wet[this] = solve_for[this] & (kind[other] == FLUID)
            cells = np.nonzero(wet)
            if len(cells[0]):
                to_air(cells, np.where(y[cells[0]] > 140, 15.0, 30.0), inlet)

    iy = np.arange(ny)
    bottom = (iy[solve_for[:, 0]], np.zeros(solve_for[:, 0].sum(), int))
    to_air(bottom, 5.0, p.T_AMB)
    for col in (0, ny - 1):
        rows_z = np.nonzero(solve_for[col])[0]
        to_air((np.full(len(rows_z), col), rows_z), 8.0, p.T_AMB)
    # top surface: highest solved cell of each column, if it is below the open sky
    top = np.where(solve_for.any(1), nz - 1 - np.argmax(solve_for[:, ::-1], axis=1), -1)
    under = (y < LAPTOP_REAR_Y)
    has = top >= 0
    clear = np.array([not (kind[i, top[i] + 1:] == FLUID).any() if has[i] else False for i in range(ny)])
    gap = np.maximum(28 - (z[np.maximum(top, 0)] + H * 500), 0)
    cells = np.nonzero(has & under & clear)[0]
    h_gap = np.where(gap[cells] < 0.75, 300.0, p.K_AIR / (np.maximum(gap[cells], 0.5) / 1000) + 6.0)
    to_air((cells, top[cells]), h_gap, underside)
    cells = np.nonzero(has & ~under & clear)[0]
    to_air((cells, top[cells]), 25.0, deck_air)

    n = len(diag)
    rows.append(np.arange(n)), cols.append(np.arange(n)), vals.append(diag)
    matrix = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    t = spsolve(matrix, rhs)
    fluxes = [np.sum(g * (temp - t[i])) for i, g, temp in links]
    gross = sum(np.sum(np.abs(g * (temp - t[i]))) for i, g, temp in links)
    field = np.full(kind.shape, np.nan)
    field[solve_for] = t
    field[kind != SOLID] = np.nan
    return field, abs(sum(fluxes)) / gross


ZONES = {"front covers": (-135, 0, 22.5, 28), "rear covers and rims": (0, 135, 22.5, 28),
         "fan covers": (135, 220, 22.5, 28), "duct roof": (85, 135, 14, 22.5),
         "front base": (-135, 0, 0, 22.5)}


def run(reingestion, exhaust, out):
    """exhaust: median GPU-side exhaust temperature (C) from the laptop study, full load."""
    from geometry import BASES, COVERS
    meshes = [load(n) for n in BASES + COVERS]
    grids = {x: raster(x, meshes) for x in SECTIONS}
    inlet = p.T_AMB + reingestion * (exhaust - p.T_AMB)
    worst_error, table, zones, share = 0.0, {}, {}, {}
    for fans_on in (True, False):
        key = "fans_on" if fans_on else "fans_off_still_air"
        table[key], zones[key], share[key] = {}, {}, {}
        for tu in UNDERSIDE:
            for td in DECK_AIR:
                hottest, zone_max, over, cells = 0, {}, 0, 0
                for x, (y, z, kind) in grids.items():
                    field, err = solve(y, z, kind, tu, td, inlet, fans_on)
                    worst_error = max(worst_error, err)
                    hottest = max(hottest, float(np.nanmax(field)))
                    over += int((field >= LIMITS["heat deflection at 1.8 MPa"]).sum())
                    cells += int(np.isfinite(field).sum())
                    for zone, (y0, y1, z0, z1) in ZONES.items():
                        part = field[(y > y0) & (y < y1)][:, (z > z0) & (z < z1)]
                        if np.isfinite(part).any():
                            zone_max[zone] = max(zone_max.get(zone, 0), float(np.nanmax(part)))
                name = f"underside_{tu:g}_deck_air_{td:g}"
                table[key][name] = round(hottest, 1)
                zones[key][name] = {k: round(v, 1) for k, v in zone_max.items()}
                share[key][name] = round(100 * over / cells, 1)

    fig, axes = plt.subplots(3, 1, figsize=(11, 6.2), sharex=True)
    y, z, kind = grids[60]
    picks = [(46.6, 40.0, True, "Fans on, underside 46.6 C, deck air 40 C"),
             (46.6, 60.0, True, "Fans on, exhaust at 60 C washes the rear deck"),
             (60.0, 60.0, False, "Worst case: fans off, underside 60 C, exhaust 60 C")]
    for ax, (tu, td, on, title) in zip(axes, picks):
        field, _ = solve(y, z, kind, tu, td, inlet, on)
        image = ax.pcolormesh(y, z, field.T, vmin=25, vmax=60, cmap="inferno")
        ax.contour(y, z, np.nan_to_num(field, nan=0).T, levels=[54], colors="#35c4f0", linewidths=1.2)
        ax.axvline(LAPTOP_REAR_Y, color=MUTED, ls="--", lw=1)
        ax.set(title=title, ylabel="z (mm)", ylim=(0, 30))
        ax.set_aspect(2)
    axes[-1].set_xlabel("y (mm), front to rear. Dashed: laptop rear edge. Blue: 54 C, PLA heat deflection")
    fig.colorbar(image, ax=axes, label="PLA temperature (C)", shrink=0.8)
    fig.savefig(out / "body_temperature.png")
    plt.close(fig)
    return dict(sections_x_mm=SECTIONS, inlet_air_C=round(inlet, 1), pla_limits_C=LIMITS,
                laptop_rear_edge_y_mm=LAPTOP_REAR_Y, hottest_C=table, zone_max_C=zones,
                percent_of_section_above_54C=share, max_relative_heat_imbalance=worst_error)
