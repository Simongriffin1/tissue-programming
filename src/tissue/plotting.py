"""Shared figure style. Diverging blue (polarized) <-> red (depolarized) map with a gray midpoint
at -30 mV, the boundary between the two cell states."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e4e4e4"

VMEM_CMAP = LinearSegmentedColormap.from_list(
    "vmem", ["#0e3d7e", "#2370cd", "#84b9f3", "#efefef", "#f39a9a", "#ec4647", "#8f1d1e"])
VMIN, VMID, VMAX = -55.0, -30.0, -5.0
VMEM_NORM = TwoSlopeNorm(vmin=VMIN, vcenter=VMID, vmax=VMAX)


def setup():
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 300, "savefig.bbox": "tight",
        "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10,
        "axes.labelsize": 9, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT,
        "xtick.color": TEXT2, "ytick.color": TEXT2, "text.color": TEXT,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
        "legend.frameon": False, "lines.linewidth": 2.0,
    })


def vmap(ax, V, title=None, cbar=False, fig=None, outline=None):
    """Draw a voltage map. outline: optional binary mask drawn as a contour (e.g. target)."""
    im = ax.imshow(V, cmap=VMEM_CMAP, norm=VMEM_NORM, interpolation="nearest")
    ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    if outline is not None:
        ax.contour(outline, levels=[0.5], colors=[TEXT], linewidths=1.0)
    if title:
        ax.set_title(title)
    if cbar:
        cb = (fig or ax.figure).colorbar(im, ax=ax, fraction=0.046, pad=0.03)
        cb.set_label("Vmem (mV)")
        cb.set_ticks([-55, -45, -30, -15, -5])
    return im


def save(fig, path):
    fig.savefig(path + ".png")
    fig.savefig(path + ".pdf")
    plt.close(fig)
