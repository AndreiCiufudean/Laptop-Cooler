"""Shared inputs for all simulations. SI units unless the name says otherwise.

Every value is tagged:
  [CAD]         measured from the STL files
  [BAMBU]       read from 3D models/V0.0.3mf
  [SOURCE]      published figure, link given
  [PLACEHOLDER] assumed, not confirmed by the designer; sweep it before trusting a result
"""
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STL_DIR = REPO / "3D models"

# --- Air at about 25 C -----------------------------------------------------
RHO = 1.184          # kg/m3
NU = 1.56e-5         # m2/s
CP = 1007.0          # J/kg/K
K_AIR = 0.026        # W/m/K
T_AMB = 25.0         # C  [PLACEHOLDER]

# --- Coordinates (mm, as in the STLs once scaled by 1000) ------------------
# x: left(-) / right(+), y: front(-) / rear(+), z: up from the desk.
DUCT_FLOOR_Z = 2.5   # [CAD]
DUCT_ROOF_Z = 15.0   # [CAD]
DECK_Z = 25.0        # [CAD] top of the covers
RIM_Z = 28.0         # [CAD] top of the raised rims around the hexagonal outlets
OUTLET_Y = (30.0, 80.0)  # [CAD] hexagonal outlets, front to rear

# --- Blowers: 4x 5015, the designer's own part ------------------------------
# [SOURCE] https://sigmanortec.ro/Ventilator-turbina-5015-12V-50x50x15-p136271486
# Listed: 12 V, 0.1 A, 4600 rpm, 23 dBA. The shop gives no flow or pressure, so
# those come from a similar blower, Mechatronics B5015M12 (12 V, 4500 rpm, 3 CFM,
# 8.89 mmH2O, 0.13 A, 35 dBA), scaled by speed [PLACEHOLDER].
# [SOURCE] https://www.mechatronics.com/products/dc-fans/dc-blowers/b5015
SHOP = dict(rpm=4600, volts=12.0, amps=0.10, dba=23)
SIMILAR = dict(rpm=4500, volts=12.0, amps=0.13, cfm=3.0, mmh2o=8.89, dba=35)


def _at_voltage(volts):
    """Fan laws, with speed proportional to voltage [PLACEHOLDER]. Noise and
    current are kept as a (shop, similar blower) pair because the two disagree."""
    r = volts / 12.0                                # speed relative to 12 V
    s = r * SHOP["rpm"] / SIMILAR["rpm"]            # speed relative to the similar blower
    noise = 50 * math.log10(r)
    return dict(volts=volts, rpm=r * SHOP["rpm"], cfm=SIMILAR["cfm"] * s,
                mmh2o=SIMILAR["mmh2o"] * s ** 2,
                # Current taken as not falling below 12 V: the cautious case
                amps=SIMILAR["amps"], amps_shop=SHOP["amps"],
                dba=SIMILAR["dba"] + noise, dba_shop=SHOP["dba"] + noise)


# 9 V is the booster setting in use (confirmed by the designer). 6 V and 12 V
# cover the planned per-channel control.
FANS = {"fan_6V": _at_voltage(6.0), "fan_9V": _at_voltage(9.0), "fan_12V": _at_voltage(12.0)}
FAN_BASE = "fan_9V"
CFM = 4.719474e-4        # m3/s
MMH2O = 9.80665          # Pa


def fan_curve(name=FAN_BASE):
    """Return (free-air flow m3/s, shut-off pressure Pa). The curve between
    them is taken as dp = p0 * (1 - (q/q0)**2) [PLACEHOLDER shape]."""
    f = FANS[name]
    return f["cfm"] * CFM, f["mmh2o"] * MMH2O


# --- Laptop: Lenovo IdeaPad Gaming 3 15ACH6, machine type 82K2 -------------
# [SOURCE] https://psref.lenovo.com/syspool/Sys/PDF/IdeaPad/IdeaPad_Gaming_3_15ACH6/IdeaPad_Gaming_3_15ACH6_Spec.html
LAPTOP_W, LAPTOP_D, LAPTOP_H = 359.6, 251.9, 24.2   # mm
LAPTOP_MASS = 2.25       # kg
GPU_TGP = 85.0           # W, RTX 3050 Ti in this model
CPU_POWER = 45.0         # W, 5800H default TDP [PLACEHOLDER for sustained power]
# Published stress temperatures, sister configuration (5600H + RTX 3050 85 W):
# [SOURCE] https://laptopmedia.com/review/lenovo-ideapad-gaming-3-15-2021/
CPU_STRESS_T = 98.0      # C, CPU-only load, 10-15 min
GPU_GAMING_T = 82.0      # C, gaming, 30 min
# Placement: centred in x by eye, display along the joint between the big and small
# top panels (y = 135), so the fan grilles stay open behind it. Confirmed by the
# designer; the rear edge is taken level with the display [PLACEHOLDER, +-15 mm].
LAPTOP_REAR_Y = 135.0                             # mm
LAPTOP_FRONT_Y = LAPTOP_REAR_Y - LAPTOP_D         # mm
# Exhaust: out of the sides, per the designer and a Lenovo answer
# [SOURCE] https://www.bestbuy.com/site/questions/lenovo-ideapad-gaming-3-15-laptop-amd-ryzen-5-5600h-nvidia-geforce-gtx-1650-8gb-memory-512gb-ssd-shadow-black/6455137/question/d9de03c1-a48c-3576-ab3f-ca64efb8ca69
# but the laptopmedia review above counts two more vents at the back, so both are tested.

# --- Printed material: Bambu PLA Basic -------------------------------------
INFILL = 0.15            # [BAMBU] 3D honeycomb
WALLS = {"rear_base": 4, "other": 2}   # [BAMBU] 0.42 mm lines
LAYER_H = 0.2            # mm [BAMBU]
# Print orientation, from the item transforms in the 3mf [BAMBU]:
#   rear bases: flat, layers stack in z
#   front bases, rear covers, fan covers: standing on edge, layers stack in x
#   front covers: standing on edge, leaning 10 degrees, layers stack (nearly) in y
# Bending a cover along its stacking direction loads the bonds between layers.
