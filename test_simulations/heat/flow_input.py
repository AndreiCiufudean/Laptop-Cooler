"""Read the airflow results, or fall back to a labelled hand estimate."""
import json
from pathlib import Path

AIRFLOW_FILE = Path(__file__).resolve().parents[1] / "airflow/results/summary.json"

# This package uses dp = k*q^2 with q the flow of ONE blower. The airflow file gives
# k on the total flow of a duct (two blowers), so it is multiplied by 2^2 below.
# Fallback: one dynamic head at the 17.6 x 12.5 mm blower mouth, if the CFD is missing.
FALLBACK_K = 7.8e6      # Pa/(m3/s)^2


def _number(value):
    return float(value) if isinstance(value, (int, float)) else None


def load():
    """Return branch loss k for each side, exhaust recirculation (or None) and provenance."""
    out = dict(k_left=FALLBACK_K, k_right=FALLBACK_K, recirculation=None, recirculation_range=None,
               recirculation_rear_vents=None, status="fallback (no airflow file)")
    if AIRFLOW_FILE.exists():
        data = json.loads(AIRFLOW_FILE.read_text())
        k_left = _number(data.get("system_curve_k_left"))
        k_right = _number(data.get("system_curve_k_right"))
        if k_left is not None and k_right is not None:
            out.update(k_left=4 * k_left, k_right=4 * k_right,
                       status=f"airflow file, status: {data.get('status', 'not stated')}")
            out["recirculation"] = _number(data.get("recirculation_fraction"))
            runs = data.get("recirculation_by_variant", {})
            # Exhaust to the sides gives almost exactly zero in the CFD, which has still room
            # air and nothing beside the laptop. Up to 3 % is allowed for a real desk [PLACEHOLDER].
            side = [v for k, v in runs.items() if k == "base" or k.startswith("side_")]
            if side:
                out["recirculation_range"] = [0.0, max(0.03, 1.5 * max(side))]
            out["recirculation_rear_vents"] = runs.get("rear_half")
    return out
