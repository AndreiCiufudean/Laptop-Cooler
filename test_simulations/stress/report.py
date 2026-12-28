"""Scale the FEA results to real loads, temperatures and time.
Writes results/summary.json and the figures."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fem import HERE, WORK

R = HERE / "results"


def read(n):
    return json.loads((R / f"{n}.json").read_text())


# Strength of printed Bambu PLA Basic, MPa (data sheet: 100 % infill, annealed)
IN_LAYER, ACROSS = 39.0, 35.0
# Stiffness left relative to 30 C, printed PLA filament (Grasso et al. 2018,
# 1400/1143/961/350 MPa at 30/40/50/60 C). 55 C interpolated. Strength is
# assumed to fall by the same ratio, because only a chart is published.
TEMP = {"25": 1.0, "40": 1143 / 1400, "50": 961 / 1400, "55": (961 + 350) / 2800, "60": 350 / 1400}
# Creep: flexural creep modulus after 170 h at 20 C and 4.8 MPa was 1040 MPa
# against 1860 MPa short-term (arXiv:2302.11240). One year is a power law
# through 1 minute and 170 h: an extrapolation, not a measurement.
WEEK = 1860 / 1040
YEAR = WEEK ** (np.log(365 * 24 * 60) / np.log(170 * 60))
G = 9.81
LAPTOP = 2.25 * G
PALMS = 40.0           # N, both hands resting/typing [PLACEHOLDER]
LEAN = 200.0           # N, person leaning (abuse)
FOOT_LOADS = {"laptop, 4 feet": LAPTOP / 4, "laptop rocking on 2 feet": LAPTOP / 2,
              "laptop + palms, front foot": LAPTOP / 4 + PALMS / 2,
              "200 N lean through 2 front feet": LAPTOP / 4 + LEAN / 2}


def sf(r, k, hot=1.0):
    return round(hot * min(IN_LAYER / (r["max_principal_MPa"] * k),
                           ACROSS / (max(r["max_across_layers_MPa"], 1e-9) * k)), 2)


def scale(r, load, ref=100.0):
    k = load / ref
    return {"load_N": round(load, 1),
            "deflection_mm": round(r["max_deflection_mm"] * k, 2),
            "stress_MPa": round(r["max_principal_MPa"] * k, 1),
            "stress_across_layers_MPa": round(r["max_across_layers_MPa"] * k, 1),
            "safety_factor": {f"{t} C": sf(r, k, f) for t, f in TEMP.items()}}


geo, chk, jnt, duct = read("geometry"), read("fea_check"), read("fea_joint"), read("fea_duct_roof")
covers = {n: read(f"fea_{n}") for n in ("front_cover", "rear_cover", "fan_cover_left", "fan_cover_right")}
out = {"assumptions": {"strength_in_layer_MPa": IN_LAYER, "strength_across_layers_MPa": ACROSS,
                       "stiffness_and_strength_kept_vs_temperature": {k: round(v, 2) for k, v in TEMP.items()},
                       "creep_multiplier_1_week": round(WEEK, 2),
                       "creep_multiplier_1_year_extrapolated": round(float(YEAR), 2),
                       "E_MPa": 2160, "palms_N": PALMS, "lean_N": LEAN}, "covers": {}}
for n, c in covers.items():
    # stress and sag each from their own worst foot position
    worst = c["worst_stress_foot"] | {"max_deflection_mm": c["worst_deflection_foot"]["max_deflection_mm"]}
    d = {k: scale(worst, v) for k, v in FOOT_LOADS.items()}
    d["200 N hand on bare cover"] = scale(c["hand_patch"], LEAN)
    s = c["worst_deflection_foot"]["max_deflection_mm"] * FOOT_LOADS["laptop, 4 feet"] / 100
    out["covers"][n] = {
        "worst_foot_position_xy": c["worst_deflection_foot"]["foot_at"], "layer_axis": c["layer_axis"],
        "across_layer_share_of_peak_stress": round(c["worst_deflection_foot"]["max_across_layers_MPa"]
                                                   / c["worst_deflection_foot"]["max_principal_MPa"], 2),
        "cases": d, "creep_sag_laptop_only_mm": {
            "now": round(s, 2), "1 week 20 C": round(s * WEEK, 2),
            "1 year 20 C": round(float(s * YEAR), 2),
            "1 year 50 C (rough, at least)": round(float(s * YEAR / TEMP["50"]), 2)}}
if "hand_200N_large_deflection" in covers["front_cover"]:
    r = covers["front_cover"]["hand_200N_large_deflection"]
    out["covers"]["front_cover"]["200 N hand, large-deflection solve"] = scale(r, 100) | {"load_N": 200.0}
out["laptop_on_rims"] = scale(covers["rear_cover"]["laptop_on_rim"], LAPTOP / 2)
out["duct_roof_200N"] = [scale(r, LEAN) | {"at": r["at"]} for r in duct["patches"]]

# --- joint between front and rear bases (moments at y = 0, N mm) -----------
m = geo["printed_mass_kg"]
front = (m["Front Left Base"] + m["Front Left Cover"]) * 2 * G
rear = sum(m[f"Rear {s} {k}"] for s in ("Left", "Right") for k in ("Base", "Cover")) * G \
    + (m["Rear Fan Left Cover"] + m["Rear Fan Right Cover"] + 0.1) * G   # 4 fans of 25 g assumed
A, B = 128.0, 210.0    # corner holes: distance in front of / behind the joint


def beam(loads):
    """Mid-joint moment of a beam on supports at y = -A and +B."""
    ra = sum(p * (B - y) for p, y in loads) / (A + B)
    return ra * A - sum(p * -y for p, y in loads if y < 0)


FRONT_FEET, REAR_FEET = -100.0, 115.0   # laptop feet, 17-20 mm in from its edges [PLACEHOLDER]
own = [(front, -65.0), (rear, 105.0)]
lap = [(LAPTOP / 2, FRONT_FEET), (LAPTOP / 2, REAR_FEET)]
moments = {
    "corner feet: laptop": ("standing_on_corner_feet", beam(own + lap), 2),
    "corner feet: laptop + palms": ("standing_on_corner_feet", beam(own + lap + [(PALMS, -100)]), 2),
    "corner feet: 200 N lean mid-deck": ("standing_on_corner_feet", beam(own + lap + [(LEAN, -10)]), 2),
    "lifted by rear edge, empty": ("held_by_rear_edge", front * 65, 2),
    "lifted by rear edge with laptop, 2x jolt": ("held_by_rear_edge", 2 * (front * 65 + LAPTOP / 2 * -FRONT_FEET), 2),
    "lifted by one rear corner with laptop, 2x jolt": ("held_by_rear_edge", 2 * (front * 65 + LAPTOP / 2 * -FRONT_FEET), 1),
}
out["joint"] = {}
for k, (case, mom, halves) in moments.items():
    r = jnt[case]
    s = mom / halves / 1000.0
    ang = r["front_edge_travel_mm"] / jnt["arm_mm"] * s
    d = {"moment_at_joint_Nmm": round(mom), "stress_typical_peak_MPa": round(r["p99_9_principal_MPa"] * s, 1),
         "stress_at_bolt_edge_MPa": round(r["max_principal_MPa"] * s, 1),
         "safety_factor_typical": round(IN_LAYER / (r["p99_9_principal_MPa"] * s), 1),
         "safety_factor_at_bolt_edge": round(min(IN_LAYER / r["max_principal_MPa"],
                                                 ACROSS / r["max_across_layers_MPa"]) / s, 1),
         "opening_angle_deg": round(float(np.degrees(ang)), 2)}
    if "corner" in k and case.startswith("standing"):
        d["sag_at_joint_mm"] = round(ang * A * B / (A + B), 2)
    else:
        d["front_edge_droop_mm"] = round(r["front_edge_travel_mm"] * s, 2)
    out["joint"][k] = d

# --- printing estimates ----------------------------------------------------
CTE, TG = 68e-6, 60.0  # CTE: common handbook value for PLA; Tg: data sheet
eps = CTE * (TG - 25)
L = 225.0
lift = {f"section {h} mm thick": round(0.75 * CTE * (TG - 40) * L ** 2 * 0.2 / h ** 2, 2) for h in (2.5, 10.0, 22.5)}
bar = lambda half: round(half * eps, 2)
out["printing_estimate"] = {
    "label": "ESTIMATE from thermal contraction, not a measurement",
    "shrinkage_percent": round(eps * 100, 2),
    "rear_base_shorter_by_mm_over_225": bar(225), "front_base_shorter_by_mm_over_190": bar(190),
    "hex_outlet_130mm_shrinks_by_mm": bar(130), "hex_centres_150mm_apart_shift_mm": bar(150),
    "bolt_row_105mm_pitch_error_mm": bar(105),
    "corner_lift_mm_if_it_lets_go_of_the_bed": lift,
    "bolt_bore_CAD_mm": 3.9, "M4_free_fit_hole_mm": 4.3, "head_recess_CAD_mm": 7.0, "M4_cap_head_mm": 7.0}
# --- small hand calculations ----------------------------------------------
slat = 10 * 17 / 8 * 1.5 / (0.87 * 3.0 ** 3 / 12)
out["hand_calcs"] = {"vent_slat_10N_push_MPa": round(slat, 1), "vent_slat_safety_factor": round(ACROSS / slat, 1),
                     "laptop_on_foot_pressure_kPa": round(LAPTOP / 4 / 160 * 1000, 1)}
out["geometry"] = {"thinnest_vane_tail_mm_lost": max(v["tail_thinner_than_one_line_mm"] for b in geo["vanes"].values() for v in b),
                   "printed_mass_kg": m["total"]}
fe = chk["fea"]["3.0 mm elements"]["max_deflection_mm"]
ref = list(chk["front_cover_refinement"].values())
c = covers["front_cover"]
out["verification"] = {
    "plate_hand_calc_mm": round(chk["hand_calc_deflection_mm"], 3), "plate_fea_mm": round(fe, 3),
    "refinement_stress_change_percent": round(100 * (ref[1]["max_principal_MPa"] / ref[0]["max_principal_MPa"] - 1), 1),
    "refinement_deflection_change_percent": round(100 * (ref[1]["max_deflection_mm"] / ref[0]["max_deflection_mm"] - 1), 1),
    "two_solvers_stress_difference_percent": {n: round(100 * (v["hand_patch_second_solver"]["max_principal_MPa"]
                                              / v["hand_patch"]["max_principal_MPa"] - 1), 1) for n, v in covers.items()}}
(R / "summary.json").write_text(json.dumps(out, indent=1))

# --- figures ---------------------------------------------------------------
fig, ax = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
names = {"front_cover": "Front left cover", "rear_cover": "Rear left cover",
         "fan_cover_left": "Fan cover left", "fan_cover_right": "Fan cover right"}
for a, (n, t) in zip(ax.flat, names.items()):
    f = np.load(WORK / f"field_{n}.npz")
    pc = a.tripcolor(f["p"][:, 0], f["p"][:, 1], f["tri"], f["pr"] * 2, shading="gouraud", cmap="viridis", vmin=0)
    fig.colorbar(pc, ax=a, label="tensile stress, MPa")
    r = out["covers"][n]["cases"]["200 N hand on bare cover"]
    a.set_title(f"{t}, underside: safety factor {r['safety_factor']['25 C']} at 25 °C", loc="left")
    a.set_aspect("equal"); a.set_xlabel("x, mm"); a.set_ylabel("y, mm")
fig.suptitle("200 N hand load on the softest spot of each cover")
fig.savefig(R / "cover_stress.png", dpi=130); plt.close(fig)

fig, ax = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
k = FOOT_LOADS["laptop + palms, front foot"] / 100
for a, (n, t) in zip(ax.flat, names.items()):
    s = covers[n]["sweep"]
    x, y = np.array([r["foot_at"] for r in s]).T
    d = np.array([r["max_deflection_mm"] for r in s]) * k
    sc = a.scatter(x, y, c=d, s=170, marker="s", cmap="viridis", vmin=0)
    fig.colorbar(sc, ax=a, label="sag, mm")
    a.set_title(f"{t}: worst {d.max():.2f} mm", loc="left"); a.set_aspect("equal")
    a.set_xlabel("foot x, mm"); a.set_ylabel("foot y, mm")
fig.suptitle(f"Cover sag against foot position, {k*100:.0f} N per foot (laptop + palms)")
fig.savefig(R / "foot_position_sweep.png", dpi=130); plt.close(fig)

fig, a = plt.subplots(figsize=(8.5, 5), constrained_layout=True)
T = [25, 40, 50, 55, 60]
for case, col in zip(("laptop + palms, front foot", "200 N lean through 2 front feet", "200 N hand on bare cover"),
                     ("#2a78d6", "#1baf7a", "#eb6834")):
    a.plot(T, [out["covers"]["front_cover"]["cases"][case]["safety_factor"][f"{t} C"] for t in T],
           marker="o", lw=2, color=col, label=case)
a.axhline(1, color="#555", ls="--", lw=1); a.text(25, 1.05, "breaks below this line", color="#555")
a.set_yscale("log"); a.set_yticks([.5, 1, 2, 5, 10]); a.set_yticklabels(["0.5", "1", "2", "5", "10"])
a.set_xlabel("PLA temperature, °C"); a.set_ylabel("safety factor (log scale)")
a.set_title("Front cover safety factor against temperature", loc="left"); a.legend(frameon=False)
a.spines[["top", "right"]].set_visible(False)
fig.savefig(R / "temperature_safety.png", dpi=130)
print(json.dumps(out, indent=1))
