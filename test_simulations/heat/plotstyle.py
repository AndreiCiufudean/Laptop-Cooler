"""Common look for the heat figures."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, MUTED = "#1f2430", "#6b7280"
BLUE, ORANGE, GREEN, RED = "#2a6fbb", "#d9822b", "#2f8f6b", "#c0392b"
plt.rcParams.update({
    "figure.dpi": 130, "font.size": 10, "text.color": INK, "axes.labelcolor": INK,
    "axes.edgecolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
