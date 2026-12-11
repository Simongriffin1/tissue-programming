"""Act 2: patterns are functional. Realistic interventions change the stored state predictably.

1. Local K+-channel block writes a new, permanent domain.
2. Gap junction coupling: transient block freezes the pattern, transient increase rewrites it.
3. Strength-duration curve for writing a domain with injected current (optogenetic range).
4. In silico version of Pai et al. 2018 (nicotine depolarizes the neural-tube prepattern; HCN2 rescues).
5. Test of the Durant et al. 2017 octanol result (reported honestly: not reproduced).

Outputs: figures/fig2_perturbation.*, figures/fig2b_pai2018.*, results/act2.json"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, Tissue, binarize, from_pattern, simulate  # noqa: E402
from tissue import anatomy as A  # noqa: E402
from tissue import plotting as P  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
P.setup()
SEED = 20261211
CV = 0.10
p = Params()
res = {}
H = W = 30
ii, jj = np.mgrid[:H, :W]

# ---- base pattern: two domains --------------------------------------------------------------
base = np.zeros((H, W))
base[4:14, 4:16] = 1
base[((ii - 21) ** 2 + (jj - 20) ** 2) <= 20] = 1
t = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED)
s_base = simulate(t, from_pattern(base, p), 30000.0)
b_base = binarize(s_base)

# 1. local K-channel block (e.g. a K+ channel blocker applied locally / dominant-negative K channel)
blk = np.zeros((H, W)); blk[18:24, 3:9] = 1
prot = [(10000.0, {"G_pol_mult": np.where(blk > 0, 0.2, 1.0)}), (60000.0, {})]
s_k, tk, Vk, gk = simulate(t, s_base, protocol=prot, record_every=500.0)
during = Vk[np.argmin(np.abs(tk - 10000.0))]
res["k_block"] = {
    "region_cells": int(blk.sum()),
    "block": "G_pol x 0.2 in a 6x6 region for 10 s, then washout",
    "region_depolarized_after_60s_washout": int(binarize(s_k)[blk > 0].sum()),
    "cells_changed_outside_region": int(((binarize(s_k) != b_base) & (blk == 0)).sum()),
}
# same block for a shorter time (expression has no time to switch)
s_k2 = simulate(t, s_base, protocol=[(1000.0, {"G_pol_mult": np.where(blk > 0, 0.2, 1.0)}), (60000.0, {})])
res["k_block"]["region_depolarized_after_1s_block"] = int(binarize(s_k2)[blk > 0].sum())

# 2. coupling perturbations
s_gjlow = simulate(t, s_base, protocol=[(60000.0, {"gj_mult": 0.05}), (120000.0, {})])
s_gjhigh, th, Vh, gh = simulate(t, s_base, protocol=[(60000.0, {"gj_mult": 4.0}), (120000.0, {})],
                                record_every=1000.0)
res["coupling"] = {
    "block_x0.05_60s_cells_changed": int((binarize(s_gjlow) != b_base).sum()),
    "increase_x4_60s_cells_changed": int((binarize(s_gjhigh) != b_base).sum()),
    "increase_x4_depolarized_fraction_before_after": [float(b_base.mean()), float(binarize(s_gjhigh).mean())],
}
print(res, flush=True)

# 3. strength-duration curve for writing a 4x4 domain into a polarized sheet
amps = np.arange(0, 151, 5.0)
durs = [250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0]
tgt = np.zeros((H, W)); tgt[13:17, 13:17] = 1
nA = len(amps)
tb = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED, batch=None)
blank = simulate(tb, from_pattern(np.zeros((nA, H, W)), p), 5000.0)
sd = {}
for gjm, name in ((1.0, "normal coupling"), (0.1, "gap junctions blocked during pulse")):
    thr = []
    for d in durs:
        I = amps[:, None, None] * tgt[None]
        out = simulate(tb, blank, protocol=[(d, {"I_stim": I, "gj_mult": gjm}), (30000.0, {})])
        b = binarize(out)
        ok = (b[:, tgt > 0].sum(1) >= 12) & (b[:, tgt == 0].sum(1) <= 4)
        thr.append(float(amps[np.argmax(ok)]) if ok.any() else None)
    sd[name] = thr
res["strength_duration"] = {"durations_ms": durs, "threshold_pA_per_cell": sd,
                            "domain": "4x4 cells, success = >=12/16 depolarized and <=4 stray cells 30 s after pulse"}
print(res["strength_duration"], flush=True)

with open(os.path.join(ROOT, "results", "act2.json"), "w") as f:
    json.dump(res, f, indent=2)

# ---- figure 2 ----------------------------------------------------------------------------------
fig = P.plt.figure(figsize=(13, 6.6))
gs = fig.add_gridspec(2, 5, hspace=0.3, wspace=0.12, width_ratios=[1, 1, 1, 0.35, 1.6],
                      left=0.03, right=0.98, bottom=0.14, top=0.93)
ax = fig.add_subplot(gs[0, 0]); P.vmap(ax, s_base.V, "a  Before", outline=blk)
ax = fig.add_subplot(gs[0, 1]); P.vmap(ax, during, "K+ block in box (10 s)", outline=blk)
ax = fig.add_subplot(gs[0, 2]); P.vmap(ax, s_k.V, "60 s after washout", outline=blk)
ax = fig.add_subplot(gs[1, 0]); P.vmap(ax, s_base.V, "b  Before")
ax = fig.add_subplot(gs[1, 1]); P.vmap(ax, s_gjlow.V, "Coupling x0.05 for 60 s")
ax = fig.add_subplot(gs[1, 2]); P.vmap(ax, s_gjhigh.V, "Coupling x4 for 60 s")
cax = fig.add_axes([0.08, 0.06, 0.42, 0.022])
cb = fig.colorbar(P.plt.cm.ScalarMappable(norm=P.VMEM_NORM, cmap=P.VMEM_CMAP), cax=cax, orientation="horizontal")
cb.set_label("Vmem (mV)"); cb.set_ticks([-55, -45, -30, -15, -5])
ax = fig.add_subplot(gs[:, 4])
for (name, thr), c in zip(sd.items(), (P.SERIES[0], P.SERIES[1])):
    x = [d / 1000 for d, v in zip(durs, thr) if v is not None]
    y = [v for v in thr if v is not None]
    ax.plot(x, y, "-o", color=c, ms=5, label=name)
ax.axhline(170, color=P.TEXT2, lw=0.8, ls="--")
ax.text(durs[0] / 1000, 176, "ChR2 plateau photocurrent, ~170 pA (Lin et al. 2009)", fontsize=7, color=P.TEXT2)
ax.set_xscale("log"); ax.set_xlabel("Pulse duration (s)")
ax.set_ylabel("Current per cell needed to write a 4x4 domain (pA)")
ax.set_title("c  Strength-duration curve"); ax.legend(fontsize=7)
ax.set_ylim(0, 200); ax.legend(fontsize=7, loc='center right')
P.save(fig, os.path.join(ROOT, "figures", "fig2_perturbation"))

# ---- 4. Pai et al. 2018 in silico ------------------------------------------------------------
EH, EW, B = 24, 36, 64
tube = np.zeros((EH, EW), bool); tube[:, 15:21] = True
K_TUBE = 2.0  # neural-tube cells express 2x the polarizing (K+) channel: the genetic prepattern
te = Tissue.heterogeneous(EH, EW, p, cv=CV, rng=SEED + 1, batch=B)
te.G_pol = te.G_pol * np.where(tube, K_TUBE, 1.0)
pat = np.broadcast_to((~tube).astype(float), (B, EH, EW))
e0 = simulate(te, from_pattern(pat, p), 30000.0)
Vt0 = e0.V[:, tube].mean()
pf = p.with_(expr=False)


def acute(prot_kw):
    """Fast response with expression frozen (minutes after exposure, before channel turnover)."""
    tf = Tissue(EH, EW, pf, G_pol=te.G_pol, G_dep=te.G_dep * e0.g, G_leak=te.G_leak, gj_scale=te.gj_scale)
    return simulate(tf, e0, protocol=[(3000.0, prot_kw)])


def lost(s):
    return binarize(s)[:, tube].mean(1) >= 0.5


doses = np.round(np.linspace(0.3, 1.2, 10), 3)
dV_acute, f_lost = [], []
for d in doses:
    dV_acute.append(float(acute({"G_extra": d}).V[:, tube].mean() - Vt0))
    f_lost.append(float(lost(simulate(te, e0, protocol=[(60000.0, {"G_extra": d}), (60000.0, {})])).mean()))
# dose giving the measured ~15 mV acute depolarization (Pai et al. 2018)
d15 = float(np.interp(15.0, dV_acute, doses))
HCN = 1.5  # HCN2-like hyperpolarizing conductance added in every cell: G_pol x 1.5
nic = simulate(te, e0, protocol=[(60000.0, {"G_extra": d15}), (60000.0, {})])
nic_h = simulate(te, e0, protocol=[(60000.0, {"G_extra": d15, "G_pol_mult": HCN}), (60000.0, {"G_pol_mult": HCN})])
ctl_h = simulate(te, e0, protocol=[(60000.0, {"G_pol_mult": HCN})])
nic_during = simulate(te, e0, protocol=[(60000.0, {"G_extra": d15})])
nic_h_during = simulate(te, e0, protocol=[(60000.0, {"G_extra": d15, "G_pol_mult": HCN})])
res["pai2018"] = {
    "tube_K_expression_multiplier": K_TUBE,
    "baseline_tube_mV": float(Vt0), "baseline_outside_mV": float(e0.V[:, ~tube].mean()),
    "published_model_mV": {"tube": -50, "outside": -5, "source": "Pai et al. 2018 BETSE model"},
    "dose_scan_nS": doses.tolist(), "acute_tube_depolarization_mV": dV_acute, "fraction_tube_pattern_lost": f_lost,
    "dose_matching_measured_15mV_nS": d15,
    "nicotine_fraction_lost": float(lost(nic).mean()),
    "nicotine_plus_HCN2_fraction_lost": float(lost(nic_h).mean()),
    "control_fraction_lost": float(lost(e0).mean()),
    "HCN2_alone_tube_shift_mV": float(ctl_h.V[:, tube].mean() - Vt0),
    "HCN2_alone_outside_shift_mV": float(ctl_h.V[:, ~tube].mean() - e0.V[:, ~tube].mean()),
    "HCN2_alone_outside_fraction_still_depolarized": float(binarize(ctl_h)[:, ~tube].mean()),
    "experiment": {"nicotine_major_brain_defects": "55-60%", "nicotine_plus_HCN2": "~6%", "controls": "6-7%",
                   "nicotine_tube_depolarization_mV": 15, "HCN2_tube_hyperpolarization_mV_measured": 15,
                   "source": "https://pmc.ncbi.nlm.nih.gov/articles/PMC5843655"},
}
print(res["pai2018"], flush=True)

# ---- 5. Durant et al. 2017 test --------------------------------------------------------------
FH, FW, BF = A.FRAG_H, A.FRAG_W, 64
tf = Tissue.heterogeneous(FH, FW, p, cv=CV, rng=SEED + 2, batch=BF)
f0 = simulate(tf, from_pattern(np.broadcast_to(A.one_head_pattern(), (BF, FH, FW)), p), 20000.0)
x = np.arange(FW)[::-1]
durant = {}
for I0 in (15.0, 20.0, 30.0):
    Iw = np.broadcast_to(I0 * np.exp(-x / 1.5) * (x < 6), (FH, FW))
    row = {}
    for gjm, name in ((1.0, "normal"), (0.1, "octanol (coupling x0.1)")):
        out = simulate(tf, f0, protocol=[(2000.0, {"I_stim": Iw, "gj_mult": gjm}), (10000.0, {"gj_mult": gjm}), (60000.0, {})],
                       noise_pA=10.0, seed=1)
        row[name] = float(np.mean(A.classify(out.V) == "two heads"))
    durant[f"wound_current_{int(I0)}pA"] = row
res["durant2017_test"] = {
    "fraction_two_headed": durant,
    "experiment": "about 25% two-headed after 48 h octanol, ~0% in controls (https://pmc.ncbi.nlm.nih.gov/articles/PMC5443973)",
    "verdict": "not reproduced: in this model coupling helps the wound depolarization recruit neighbors, so blocking it lowers, not raises, the two-headed fraction",
}
print(res["durant2017_test"], flush=True)

with open(os.path.join(ROOT, "results", "act2.json"), "w") as f:
    json.dump(res, f, indent=2)

# ---- figure 2b: Pai 2018 ----------------------------------------------------------------------
fig, axs = P.plt.subplots(1, 4, figsize=(13, 3.1), gridspec_kw={"width_ratios": [1, 1, 1, 1.3]})
k = int(np.argmax(lost(nic) & ~lost(nic_h))) if (lost(nic) & ~lost(nic_h)).any() else 0
P.vmap(axs[0], e0.V[k], "a  Control prepattern", outline=tube.astype(float))
P.vmap(axs[1], nic_during.V[k], f"b  Nicotine-like ({d15:.2f} nS)", outline=tube.astype(float))
P.vmap(axs[2], nic_h_during.V[k], "c  Nicotine + HCN2-like", outline=tube.astype(float))
ax = axs[3]
labels = ["Control", "Nicotine", "Nicotine\n+ HCN2"]
model = [res["pai2018"]["control_fraction_lost"], res["pai2018"]["nicotine_fraction_lost"],
         res["pai2018"]["nicotine_plus_HCN2_fraction_lost"]]
expt = [0.065, 0.575, 0.06]
xx = np.arange(3)
ax.bar(xx - 0.18, model, 0.34, color=P.SERIES[0], label="Model: tube prepattern lost")
ax.bar(xx + 0.18, expt, 0.34, color=P.SERIES[1], label="Pai 2018: major brain defects")
for xi, m, e in zip(xx, model, expt):
    ax.text(xi - 0.18, m + 0.02, f"{100 * m:.0f}%", ha="center", fontsize=7)
    ax.text(xi + 0.18, e + 0.02, f"{100 * e:.0f}%", ha="center", fontsize=7)
ax.set_xticks(xx); ax.set_xticklabels(labels, fontsize=8)
ax.set_ylabel("Fraction of embryos"); ax.set_ylim(0, 1.45)
ax.set_title("d  Model vs experiment (n = 64 model embryos)"); ax.legend(fontsize=7, loc="upper left", ncol=1)
ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
ax.grid(axis="x", visible=False)
fig.tight_layout()
P.save(fig, os.path.join(ROOT, "figures", "fig2b_pai2018"))
print("done")
