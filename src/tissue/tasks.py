"""The five steering tasks used in Act 3 (drawn start and target patterns, 30 x 30)."""
import numpy as np
from scipy.ndimage import gaussian_filter

H = W = 30
ii, jj = np.mgrid[:H, :W]


def rand_pattern(seed):
    r = np.random.default_rng(seed)
    f = gaussian_filter(r.standard_normal((H, W)), 3.0)
    return (f > np.quantile(f, 0.62)).astype(float)


disk = (((ii - 14.5) ** 2 + (jj - 14.5) ** 2) <= 49).astype(float)
two_heads = ((jj < 7) | (jj > 22)).astype(float)
one_head = (jj < 7).astype(float)
ring = ((np.hypot(ii - 14.5, jj - 14.5) >= 6) & (np.hypot(ii - 14.5, jj - 14.5) <= 11)).astype(float)
blank = np.zeros((H, W))
TASKS = {
    "blank -> disk": (blank, disk),
    "blank -> ring": (blank, ring),
    "one head -> two heads": (one_head, two_heads),
    "two heads -> one head": (two_heads, one_head),
    "pattern A -> pattern B": (rand_pattern(1), rand_pattern(2)),
}
