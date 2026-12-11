"""Figures for Act 3 from results/act3.json and results/act3_solutions.npz, plus the hero time-lapse.
Outputs: figures/fig3_controller.*, figures/fig4_robustness.*, figures/fig5_hero.*"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, State, Tissue, binarize, simulate  # noqa: E402
from tissue.controller import rollout  # noqa: E402
from tissue import plotting as P  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
P.setup()
R = json.load(open(os.path.join(ROOT, "results", "act3.json")))
EX_PATH = os.path.join(ROOT, "results", "act3_extra.json")
EX = json.load(open(EX_PATH)) if os.path.exists(EX_PATH) else {}
Z = np.load(os.path.join(ROOT, "results", "act3_solutions.npz"))
sol = {}
for k in Z.files:
    n, f = k.split("|")
    sol.setdefault(n, {})[f] = Z[k]
tasks = [t for t in R["tasks"] if t in sol]
H = W = 30
p = Params()


def stim_dots(ax, mask, target, s=7):
    r, c = np.nonzero(mask)
    col = np.where(target[r, c] > 0, P.SERIES[3], P.SERIES[2])
    ax.scatter(c, r, s=s, c=col, edgecolors=P.TEXT, linewidths=0.4, zorder=5)


# ---- fig 3: every task, start / protocol / result, plus cost comparison -----------------------
nt = len(tasks)
fig = P.plt.figure(figsize=(2.3 * nt + 1, 8.6))
gs = fig.add_gridspec(4, nt, height_ratios=[1, 1, 1, 1.25], hspace=0.35, wspace=0.08)
for k, name in enumerate(tasks):
    d, T = sol[name], R["tasks"][name]
    ax = fig.add_subplot(gs[0, k]); P.vmap(ax, d["start"], outline=d["target"])
    ax.set_title(name, fontsize=8.5)
    if k == 0:
        ax.text(-3, 15, "start\n(target outlined)", rotation=90, ha="center", va="center", fontsize=8)
    ax = fig.add_subplot(gs[1, k]); P.vmap(ax, d["start"], outline=d["target"]); stim_dots(ax, d["mask"], d["target"])
    ax.set_title(f"{T['ga']['cells']} cells, {T['ga']['A_pA']:.0f} pA, {T['ga']['D_ms'] / 1000:.1f} s", fontsize=8)
    if k == 0:
        ax.text(-3, 15, "evolved protocol", rotation=90, ha="center", va="center", fontsize=8)
    ax = fig.add_subplot(gs[2, k]); P.vmap(ax, d["final"], outline=d["target"])
    ax.set_title(f"{100 * (1 - T['ga']['nominal_error_after_120s']):.1f}% correct after 120 s", fontsize=8)
    if k == 0:
        ax.text(-3, 15, "120 s after pulse,\nno input", rotation=90, ha="center", va="center", fontsize=8)
ax = fig.add_subplot(gs[3, :])
x = np.arange(nt)
ga = [R["tasks"][t]["ga"]["cells"] for t in tasks]
cd = [R["tasks"][t]["baselines"]["clamp_differing_cells"]["cells"] for t in tasks]
ca = [R["tasks"][t]["baselines"]["clamp_every_cell"]["cells"] for t in tasks]
wbar = 0.26
for off, vals, c, lab in ((-wbar, ga, P.SERIES[0], "Evolved protocol"),
                          (0, cd, P.SERIES[1], "Clamp every cell that must change"),
                          (wbar, ca, P.SERIES[6], "Clamp every cell")):
    ax.bar(x + off, vals, wbar * 0.92, color=c, label=lab)
    for xi, v in zip(x + off, vals):
        ax.text(xi, v + 12, str(v), ha="center", fontsize=7)
labels = []
for t, g_ in zip(tasks, ga):
    rs = R["tasks"][t]["baselines"]["random_subset_of_differing_cells"]["1.0x"]["success"]
    labels.append(f"{t}\nrandom {g_} cells: {100 * rs:.0f}% success")
ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7.5)
ax.set_ylabel("Cells stimulated"); ax.set_ylim(0, 1150)
ax.legend(fontsize=7, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.0)); ax.grid(axis="x", visible=False)
ax.set_title("Cells stimulated per protocol (nominal tissue)", fontsize=9)
P.save(fig, os.path.join(ROOT, "figures", "fig3_controller"))

# ---- fig 4: robustness ---------------------------------------------------------------------
noises = ["0.0", "10.0", "20.0", "40.0"]
sdmv = R.get("noise_vmem_sd_mV", {})
fig, axs = P.plt.subplots(1, 3, figsize=(13, 3.4), gridspec_kw={"width_ratios": [1.2, 1.2, 1]})
ax = axs[0]
xs = np.arange(len(noises))
for k, t in enumerate(tasks):
    y = [R["tasks"][t]["robustness_nominal_solution"][n]["ga_success"] for n in noises]
    ax.plot(xs, y, "-o", ms=4, color=P.SERIES[k], label=t)
ax.set_xticks(xs)
ax.set_xticklabels([f"{float(n):.0f}" + (f"\n({sdmv[n]:.1f} mV sd)" if n in sdmv else "\n(0 mV sd)") for n in noises], fontsize=7)
ax.set_xlabel("Current noise (pA per sqrt(ms))"); ax.set_ylabel("Success on 32 fresh tissues")
ax.set_ylim(-0.03, 1.05); ax.set_title("a  Evolved protocol, tested on unseen tissues")
ax.legend(fontsize=6.5, loc="lower left")
ax = axs[1]
amps = ["30pA_3s", "60pA_3s", "100pA_3s", "150pA_3s"]
xa = np.arange(len(amps))
for k, t in enumerate(tasks):
    if t not in EX:
        continue
    y = [EX[t][a]["20.0"]["success"] for a in amps]
    ax.plot(xa, y, "-o", ms=4, color=P.SERIES[k], label=t)
ax.set_xticks(xa); ax.set_xticklabels([a.replace("pA_3s", " pA") for a in amps], fontsize=7)
ax.set_xlabel("Clamp amplitude, 3 s pulse"); ax.set_ylabel("Success on 32 fresh tissues")
ax.set_ylim(-0.03, 1.05)
ax.set_title("b  Baseline: clamp every cell that must change")
ax.text(0.02, 0.12, "reliable except at the 150 pA cap,\nwhere strong current overshoots",
        transform=ax.transAxes, fontsize=7, color=P.TEXT2)
ax = axs[2]
names, vals, cols = [], [], []
for k, t in enumerate(tasks):
    cl = R["tasks"][t]["closed_loop_policy"]["20.0"]
    names.append(t); vals.append(cl["cells_mean"] / R["tasks"][t]["differing_cells"]); cols.append(cl["success"])
y = np.arange(len(names))
ax.barh(y, vals, color=P.SERIES[0], height=0.6)
for yi, v, s_ in zip(y, vals, cols):
    ax.text(v + 0.02, yi, f"{100 * v:.0f}% of cells, success {100 * s_:.0f}%", va="center", fontsize=7)
ax.set_yticks(y); ax.set_yticklabels(names, fontsize=7.5); ax.invert_yaxis()
ax.set_xlim(0, 1.25); ax.set_xlabel("Cells stimulated / cells that must change")
ax.set_title("c  Closed-loop checkerboard policy (noise 20)"); ax.grid(axis="y", visible=False)
fig.tight_layout()
P.save(fig, os.path.join(ROOT, "figures", "fig4_robustness"))

# ---- fig 5: hero time-lapse -----------------------------------------------------------------
# task where the evolved protocol touches the smallest share of the cells that must change
frac = {t: R["tasks"][t]["ga"]["fraction_of_differing_cells"] for t in tasks}
hero = min(frac, key=frac.get)
d = sol[hero]
t_nom = Tissue.heterogeneous(H, W, p, cv=R["config"]["cv"], rng=7)
if "start_g" in d:
    start = State(d["start"], d["start_g"], p)
else:  # older result files did not store expression; the start was a settled steady state anyway
    start = simulate(t_nom, State(d["start"], None, p), 60000.0)
target = d["target"]
mask = d["mask"].astype(bool)
A, D = float(d["A"]), float(d["D"])
sign = np.where(target > 0, A, -A)
_, tt, Vf, _ = simulate(t_nom, start, protocol=[(D, {"I_stim": mask * sign}), (120000.0, {})], record_every=250.0)
# random control: same number of cells, drawn from the cells that must change, that fails
rng = np.random.default_rng(3)
diff = binarize(start) != target
idx = np.argwhere(diff)
rm = None
for _ in range(200):
    pick = idx[rng.choice(len(idx), size=int(mask.sum()), replace=False)]
    m2 = np.zeros((H, W), bool); m2[pick[:, 0], pick[:, 1]] = True
    f2 = rollout(t_nom, start, target, m2[None], [A], [D], relax=120000.0)
    if (binarize(f2)[0] != target).mean() > 0.01:
        rm, rfin = m2, f2.V[0]
        break
times_s = [0.0, D / 1000, D / 1000 + 2, D / 1000 + 6, D / 1000 + 120]
fig = P.plt.figure(figsize=(13, 5.6))
gs = fig.add_gridspec(2, len(times_s), hspace=0.32, wspace=0.08)
for k, ts in enumerate(times_s):
    j = int(np.argmin(np.abs(tt - ts * 1000)))
    ax = fig.add_subplot(gs[0, k]); P.vmap(ax, Vf[j], outline=target)
    if k == 0:
        stim_dots(ax, mask, target, s=9)
        ax.set_title(f"t = 0: pulse {int(mask.sum())} cells", fontsize=9)
    elif k == 1:
        ax.set_title(f"t = {ts:.1f} s: pulse ends", fontsize=9)
    else:
        ax.set_title(f"t = {ts:.0f} s, no input", fontsize=9)
    nwrong = int((binarize(Vf[j]) != target).sum())
    ax.text(15, 31.5, f"{nwrong} cells off target", ha="center", va="top", fontsize=8, color=P.TEXT2)
if rm is not None:
    ax = fig.add_subplot(gs[1, 0]); P.vmap(ax, start.V, outline=target); stim_dots(ax, rm, target, s=9)
    ax.set_title(f"Same count, random cells", fontsize=9)
    ax = fig.add_subplot(gs[1, 1]); P.vmap(ax, rfin, outline=target)
    ax.set_title("120 s later", fontsize=9)
    ax.text(15, 31.5, f"{int((binarize(rfin) != target).sum())} cells off target", ha="center", va="top", fontsize=8, color=P.TEXT2)
axt = fig.add_subplot(gs[1, 2:])
axt.axis("off")
T = R["tasks"][hero]
txt = (f"Task: {hero}.  {T['differing_cells']} cells must change state.\n"
       f"The evolved protocol pulses {T['ga']['cells']} of them ({100 * T['ga']['fraction_of_differing_cells']:.0f}%) at {T['ga']['A_pA']:.0f} pA for {T['ga']['D_ms'] / 1000:.1f} s.\n"
       f"Gap junction coupling and voltage-dependent channel expression finish the job,\n"
       f"and the pattern then holds with no input.\n\n"
       f"Random choice of the same number of cells succeeds in "
       f"{100 * T['baselines']['random_subset_of_differing_cells']['1.0x']['success']:.0f}% of 64 draws.")
axt.text(0.02, 0.6, txt, va="center", fontsize=10, color=P.TEXT)
fig.suptitle("The tissue writes most of the pattern itself", fontsize=12, y=0.99)
P.save(fig, os.path.join(ROOT, "figures", "fig5_hero"))
print("figures done; hero task:", hero)
