"""Act 1: the tissue forms stable, structured voltage patterns, and different patterns are
different stable states of the same tissue.

Outputs: figures/fig1_patterns.*, results/act1.json"""
import json
import os
import sys

import numpy as np
from scipy.ndimage import gaussian_filter, label

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, State, Tissue, binarize, from_pattern, simulate  # noqa: E402
from tissue import anatomy as A  # noqa: E402
from tissue import plotting as P  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
P.setup()
SEED = 20261210
rng = np.random.default_rng(SEED)
H = W = 30
CV = 0.10  # cell-to-cell variability of channel and junction expression (lognormal CV)
res = {}


def random_fields(n, H, W, rng):
    """Smoothed-noise initial voltage maps with random spatial scale and depolarized fraction."""
    out = []
    for _ in range(n):
        sc = rng.uniform(1.0, 4.0)
        frac = rng.uniform(0.15, 0.6)
        f = gaussian_filter(rng.standard_normal((H, W)), sc)
        out.append((f > np.quantile(f, 1 - frac)).astype(float))
    return np.array(out)


# ---- (a) memory window: pattern retention vs gap junction coupling ---------------------------
G_list = [0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5, 2.0]
test_pats = random_fields(48, H, W, rng)
window = {}
for expr in (False, True):
    rows = []
    for G in G_list:
        p = Params(G_gj=G, expr=expr)
        t = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED)
        s = from_pattern(test_pats, p) if expr else State(np.where(test_pats > 0, -12.6, -46.5),
                                                           np.ones_like(test_pats), p)
        s1 = simulate(t, s, 60000.0)
        kept = (binarize(s1) == test_pats).mean(axis=(1, 2))
        rows.append([float(kept.mean()), float(kept.std())])
    window["with_expression_feedback" if expr else "fast_circuit_only"] = rows
res["memory_window"] = {"G_gj_nS": G_list, **window,
                        "note": "fraction of cells whose state after 60 s matches the initial pattern; mean, sd over 48 patterns"}
print("memory window done", flush=True)

# ---- (b) multistability: many stable patterns in one tissue ---------------------------------
p = Params()
t = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED)
N = 256
ics = random_fields(N, H, W, rng)
tB = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED)  # identical tissue, broadcast over batch
s30 = simulate(tB, from_pattern(ics, p), 30000.0)
s330 = simulate(tB, s30, 300000.0)
b30, b330 = binarize(s30), binarize(s330)
stable = (b30 == b330).all(axis=(1, 2))
keys = {bb.tobytes() for bb in b330}
dep_frac = b330.mean(axis=(1, 2))
res["multistability"] = {
    "n_initial_conditions": N,
    "n_settled_patterns_unchanged_30s_to_330s": int(stable.sum()),
    "n_distinct_final_patterns": len(keys),
    "depolarized_fraction_range": [float(dep_frac.min()), float(dep_frac.max())],
    "n_uniform_polarized": int((dep_frac == 0).sum()),
    "n_uniform_depolarized": int((dep_frac == 1).sum()),
    "mean_cells_changed_from_initial_condition": float((b330 != ics).sum(axis=(1, 2)).mean()),
}
ncomp = np.array([label(bb)[1] for bb in b330])
res["multistability"]["depolarized_domains_per_pattern_range"] = [int(ncomp.min()), int(ncomp.max())]
print(res["multistability"], flush=True)

# smallest stable domain: square dep patches of side s
sizes = [1, 2, 3, 4]
sq = []
for s_ in sizes:
    pat = np.zeros((H, W)); pat[13:13 + s_, 13:13 + s_] = 1; sq.append(pat)
sq = np.array(sq)
fin = simulate(tB, from_pattern(sq, p), 60000.0)
res["smallest_stable_square_domain"] = {str(s_): int(binarize(fin)[k].sum()) for k, s_ in enumerate(sizes)}

# ---- (c) anatomical states in an elongated fragment -----------------------------------------
FH, FW = A.FRAG_H, A.FRAG_W
tf = Tissue.heterogeneous(FH, FW, p, cv=CV, rng=SEED)
anat_pats = {
    "one head": A.one_head_pattern(),
    "two heads": np.concatenate([np.ones((FH, 6)), np.zeros((FH, FW - 12)), np.ones((FH, 6))], 1),
    "no head": np.zeros((FH, FW)),
    "reversed": A.one_head_pattern()[:, ::-1],
}
anat_final = {}
for k, pat in anat_pats.items():
    s = simulate(tf, from_pattern(pat, p), 300000.0)
    anat_final[k] = s.V
res["anatomical_states"] = {k: {"readout_after_300s": str(A.classify(v)[0]),
                                "cells_changed": int((binarize(v) != anat_pats[k]).sum())}
                            for k, v in anat_final.items()}
print(res["anatomical_states"], flush=True)

with open(os.path.join(ROOT, "results", "act1.json"), "w") as f:
    json.dump(res, f, indent=2)

# ---- figure -------------------------------------------------------------------------------------
fig = P.plt.figure(figsize=(13, 6.4))
gs = fig.add_gridspec(3, 8, height_ratios=[1, 1, 0.75], hspace=0.5, wspace=0.25,
                      left=0.06, right=0.9, top=0.9, bottom=0.04)
ax = fig.add_subplot(gs[0:2, 0:3])
for key, c, lab in (("fast_circuit_only", P.SERIES[1], "Channels only"),
                    ("with_expression_feedback", P.SERIES[0], "Channels + slow expression feedback")):
    m = np.array(window[key])[:, 0]; sd = np.array(window[key])[:, 1]
    ax.plot(G_list, m, "-o", color=c, ms=5, label=lab)
    ax.fill_between(G_list, m - sd, np.minimum(1, m + sd), color=c, alpha=0.12, lw=0)
ax.axvline(0.25, color=P.TEXT2, lw=0.8, ls="--")
ax.text(0.26, 0.42, "default\n(0.25 nS)", fontsize=7, color=P.TEXT2)
ax.set_xscale("log"); ax.set_xlabel("Gap junction conductance per junction (nS)")
ax.set_ylabel("Pattern retained after 60 s (fraction of cells)")
ax.set_title("a  Pattern memory needs a coupling window")
ax.set_ylim(0.3, 1.02); ax.legend(fontsize=7, loc="lower left")

# gallery of distinct stable patterns, chosen to span depolarized fraction
stable_idx = np.where(stable)[0]
order = stable_idx[np.argsort(dep_frac[stable_idx])]
pick = [order[int(q * (len(order) - 1))] for q in np.linspace(0.04, 0.96, 10)]
for k, idx in enumerate(pick):
    r, c = divmod(k, 5)
    axg = fig.add_subplot(gs[r, 3 + c])
    P.vmap(axg, s330.V[idx])
    axg.set_title(f"{100 * dep_frac[idx]:.0f}% depol.", fontsize=7)
fig.text(0.66, 0.95, f"b  {int(stable.sum())} of {N} random starts settle into patterns unchanged from 30 s to 330 s ({len(keys)} distinct)",
         ha="center", fontsize=10)

for k, (name, V) in enumerate(anat_final.items()):
    axa = fig.add_subplot(gs[2, 2 * k:2 * k + 2])
    P.vmap(axa, V)
    axa.set_title(f"'{name}' (stable 300 s)", fontsize=8)
fig.text(0.48, 0.27, "c  Same fragment, four stable states. A depolarized end is read as a head organizer (anterior at left).",
         ha="center", fontsize=10)
cax = fig.add_axes([0.92, 0.08, 0.01, 0.18])
cb = fig.colorbar(P.plt.cm.ScalarMappable(norm=P.VMEM_NORM, cmap=P.VMEM_CMAP), cax=cax)
cb.set_label("Vmem (mV)", fontsize=8); cb.set_ticks([-55, -30, -5])
P.save(fig, os.path.join(ROOT, "figures", "fig1_patterns"))
print("done")
