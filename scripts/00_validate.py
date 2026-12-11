"""Simulator validation: single-cell behavior, current conservation, kernel vs reference,
time-step convergence, and long-run pattern stability. Writes figures/fig0_validation.* and
results/validation.json. Exits non-zero if any check fails."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, State, Tissue, binarize, from_pattern, g_inf, simulate, single_cell_fixed_points  # noqa: E402
from tissue import plotting as P  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
P.setup()
p = Params()
checks = {}

# 1. single cell: fixed points of the fast circuit at fixed expression, and full-model attractors
fp = {g: single_cell_fixed_points(p, g=g) for g in (p.g_lo, 1.0, p.g_hi)}
one = Tissue(1, 1, p)
V0s = np.linspace(-80, 10, 19)
st = State(V0s.reshape(-1, 1, 1), np.ones((len(V0s), 1, 1)), p)
fin, times, Vf, gf = simulate(one, st, 20000.0, record_every=20.0)
finals = fin.V.ravel()
states = sorted(set(np.round(finals, 1)))
checks["single_cell_attractors_mV"] = states
checks["single_cell_two_states_in_physiological_range"] = bool(
    len(states) == 2 and -60 < states[0] < -40 and -15 < states[1] < 0)

# 2. current conservation: gap junction currents sum to zero over the sheet
rng = np.random.default_rng(0)
t = Tissue.heterogeneous(30, 30, p, cv=0.15, rng=1)
V = rng.uniform(-60, 0, (30, 30))
Igj = t.gj_current(V)
checks["gj_current_sum_pA"] = float(Igj.sum())
checks["gj_current_conserved"] = bool(abs(Igj.sum()) < 1e-9 * np.abs(Igj).sum())

# 3. numba kernel matches the numpy reference for one Euler step (heterogeneous tissue, stimulus)
g = rng.uniform(p.g_lo, p.g_hi, (30, 30))
I_st = rng.uniform(-50, 50, (30, 30))
dt = 0.5
ref = V + dt * t.dVdt(V, I_stim=I_st, G_dep_mult=g, gj_mult=0.7)
out = simulate(t, State(V, g, p), protocol=[(dt, {"I_stim": I_st, "gj_mult": 0.7})], dt=dt)
checks["kernel_vs_reference_max_abs_mV"] = float(np.abs(out.V - ref).max())
checks["kernel_matches_reference"] = bool(checks["kernel_vs_reference_max_abs_mV"] < 1e-9)

# 4. charge balance: C * sum(dV) equals the summed membrane + stimulus current (gap junctions cancel)
Im = t.membrane_current(V, G_dep_mult=g)
lhs = p.C * (ref - V).sum() / dt
rhs = (-Im + I_st).sum()
checks["charge_balance_rel_err"] = float(abs(lhs - rhs) / abs(rhs))
checks["charge_balanced"] = bool(checks["charge_balance_rel_err"] < 1e-10)

# 5. time-step convergence on a patterned heterogeneous sheet
pat = np.zeros((30, 30)); pat[8:20, 6:18] = 1; pat[20:26, 20:27] = 1
s0 = from_pattern(pat, p)
ref_fine = simulate(t, s0, 10000.0, dt=0.25)
errs = {}
for d in (4.0, 2.0, 1.0):
    s = simulate(t, s0, 10000.0, dt=d)
    errs[d] = float(np.abs(s.V - ref_fine.V).max())
checks["dt_convergence_max_abs_mV"] = errs
checks["default_dt_accurate"] = bool(errs[4.0] < 0.5 and
                                     (binarize(simulate(t, s0, 10000.0)) == binarize(ref_fine)).all())

# 6. long-run stability: a patterned sheet held for 600 s (300 expression time constants)
s_long, tl, Vl, gl = simulate(t, s0, 600000.0, record_every=5000.0)
b0 = binarize(Vl[1])
flips = [int((binarize(v) != b0).sum()) for v in Vl[1:]]
checks["long_run_cells_changed_after_5s"] = flips[-1]
checks["long_run_max_drift_mV_last_100s"] = float(np.abs(Vl[-1] - Vl[-21]).max())
checks["pattern_stable_long_run"] = bool(flips[-1] == 0 and checks["long_run_max_drift_mV_last_100s"] < 0.01)

ok = all(v for k, v in checks.items() if isinstance(v, bool))
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
with open(os.path.join(ROOT, "results", "validation.json"), "w") as f:
    json.dump(checks, f, indent=2)
print(json.dumps(checks, indent=2))

# ---- figure ----------------------------------------------------------------------
fig, axs = P.plt.subplots(1, 4, figsize=(13, 3.0), gridspec_kw={"width_ratios": [1.15, 1.15, 1, 1]})
ax = axs[0]
Vg = np.linspace(-80, 10, 600)
for gg, c, lab in ((p.g_lo, P.SERIES[0], f"g = {p.g_lo} (polarized expression)"),
                   (1.0, P.TEXT2, "g = 1.0 (published circuit)"),
                   (p.g_hi, P.SERIES[7], f"g = {p.g_hi} (depolarized expression)")):
    ax.plot(Vg, one.membrane_current(Vg, G_dep_mult=gg), color=c, label=lab, lw=1.6)
ax.axhline(0, color=P.TEXT2, lw=0.8)
for v, stable in fp[1.0]:
    ax.plot(v, 0, "o", ms=6, color=P.TEXT if stable else "white", mec=P.TEXT, zorder=5)
ax.set_xlabel("Membrane voltage (mV)"); ax.set_ylabel("Net membrane current (pA)")
ax.set_title("a  Single-cell I-V curves"); ax.set_ylim(-40, 60)
ax.legend(fontsize=7, loc="upper left")

ax = axs[1]
for k in range(Vf.shape[1]):
    ax.plot(times / 1000, Vf[:, k, 0, 0], color=P.SERIES[7] if finals[k] > -30 else P.SERIES[0], lw=1)
ax.set_xlabel("Time (s)"); ax.set_ylabel("Vmem (mV)")
ax.set_title("b  Isolated cell: two stable states")
ax.set_xlim(0, 20)

ax = axs[2]
P.vmap(ax, s_long.V, "c  Patterned sheet after 600 s", cbar=True, fig=fig, outline=pat)

ax = axs[3]
ax.plot(tl[1:] / 1000, flips, color=P.SERIES[0], lw=2)
ax.set_xlabel("Time (s)"); ax.set_ylabel("Cells changed state")
ax.set_title("d  Long-run stability")
ax.set_ylim(-1, max(5, max(flips) + 1))
fig.tight_layout()
P.save(fig, os.path.join(ROOT, "figures", "fig0_validation"))
sys.exit(0 if ok else 1)
