"""Draw docs/results_full_load.png and docs/results_comparison.png. Run: python3 plot.py"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "test_simulations/heat"))
from plotstyle import BLUE, GREEN, MUTED, ORANGE, plt, save  # noqa: E402

DESK, COOLER = "20270101-230156-full-desk", "20270102-002329-full-fans-on"
START, END = 1200, 2100      # s, the 15 minutes of full load


def full_load(run):
    with open(HERE / run / "samples.csv") as f:
        rows = [r for r in csv.DictReader(f) if START <= float(r["time_s"]) < END]
    return [(float(r["time_s"]) - START) / 60 for r in rows], rows


def traces():
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.7))
    panels = (("gpu_temp_c", "GPU temperature (°C)"), ("cpu_temp_c", "CPU temperature (°C)"),
              ("cpu_power_w", "CPU power (W)"))
    for run, colour, label in ((DESK, ORANGE, "Flat on the desk"), (COOLER, BLUE, "On the cooler, 10 V")):
        t, rows = full_load(run)
        for ax, (key, title) in zip(axes, panels):
            ax.plot(t, [float(r[key]) for r in rows], color=colour, lw=1.8, label=label)
            ax.set(title=title, xlabel="Minutes at full load", xlim=(0, 15))
            ax.grid(axis="y", alpha=0.25)
    axes[0].legend(frameon=False, loc="lower right")
    save(fig, ROOT / "docs/results_full_load.png")


def comparison():
    # Drop in °C against no cooler. Sources are linked in docs/results.md.
    rows = (("This cooler, 10 V", 12.0, BLUE), ("Havit HV-F2056 (cheap)", 6, MUTED),
            ("IETS GT600 V2", 7, MUTED), ("Llano V12", 12, MUTED), ("Llano V12 Ultra", 27.3, MUTED))
    fig, ax = plt.subplots(figsize=(8, 3.3))
    for i, (name, drop, colour) in enumerate(rows):
        ax.barh(i, drop, color=colour, height=0.55)
        ax.text(drop + 0.4, i, f"{drop:.0f} °C", va="center")
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.invert_yaxis()
    ax.set(title="How much cooler the GPU ran", xlim=(0, 31),
           xlabel="Blue: measured on this laptop. Grey: published, each on a different laptop and load")
    save(fig, ROOT / "docs/results_comparison.png")


if __name__ == "__main__":
    traces()
    comparison()
