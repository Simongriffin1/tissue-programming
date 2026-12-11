"""Act 3: steering the tissue. Evolutionary search for minimal stimulation protocols, compared with
naive baselines, tested for robustness to noise and cell-to-cell variability, plus a closed-loop
policy distilled from what the search found (the one the browser demo runs).

Outputs: results/act3.json, results/act3_solutions.npz, figures/fig3_*.  Takes ~1 h on 4 cores."""
import json
import os
import sys
import time

import numpy as np
from scipy.ndimage import distance_transform_edt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, State, Tissue, binarize, from_pattern, simulate  # noqa: E402
from tissue.controller import A_MAX, error, evolve, rollout  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
SEED = 7
CV = 0.10
p = Params()
H = W = 30
ii, jj = np.mgrid[:H, :W]
GENS = int(os.environ.get("GENS", 80))
RELAX_SEARCH, RELAX_TEST = 15000.0, float(os.environ.get("RELAX_TEST", 120000.0))
TOL = 0.0  # search tolerance: exact match
SUCCESS = 0.01  # test success: >= 99% of cells correct (at most 9 of 900 wrong)
t_nom = Tissue.heterogeneous(H, W, p, cv=CV, rng=SEED)


def settle(pat, T=60000.0, tissue=t_nom):
    return simulate(tissue, from_pattern(pat, p), T)


from tissue.tasks import TASKS  # noqa: E402


def success_rate(tissues_starts, target, mask, A, D, noise=0.0, seed=0):
    """Evaluate one protocol on a batch of (tissue, start) variants."""
    t_b, s_b = tissues_starts
    B = s_b.V.shape[0]
    fin = rollout(t_b, s_b, target, np.broadcast_to(mask, (B, H, W)), np.full(B, A), np.full(B, D),
                  relax=RELAX_TEST, noise_pA=noise, seed=seed)
    e = error(fin, target)
    return float(np.mean(e <= SUCCESS)), e


def variant_batch(start_pat, n=32, seed=1000):
    """n fresh tissues (new variability draws), each settled from the same start pattern."""
    t_b = Tissue.heterogeneous(H, W, p, cv=CV, rng=seed, batch=n)
    s_b = simulate(t_b, from_pattern(np.broadcast_to(start_pat, (n, H, W)), p), 60000.0)
    return t_b, s_b


def closed_loop(tissue, start, target, A=60.0, pulse=3000.0, period=6000.0, max_t=120000.0, noise=0.0, seed=0):
    """The demo's policy, batched: every period, pulse a checkerboard-parity subset of wrong cells,
    plus any wrong cell that was already pulsed before. Returns success, cells used, time."""
    st = start.copy()
    B = st.V.shape[0]
    tried = np.zeros((B, H, W), bool)
    used = np.zeros((B, H, W), bool)
    parity = ((ii + jj) % 2 == 0)[None]
    sign = np.where(target > 0, A, -A)[None]
    t_done = np.full(B, np.nan)
    t = 0.0
    while t < max_t:
        wrong = binarize(st) != target[None]
        done = ~wrong.any(axis=(1, 2))
        t_done[np.isnan(t_done) & done] = t
        if done.all():
            break
        sel = wrong & (tried | parity)
        used |= sel
        tried |= wrong
        st = simulate(tissue, st, protocol=[(pulse, {"I_stim": sel * sign}), (period - pulse, {})],
                      noise_pA=noise, seed=seed + int(t))
        t += period
    st = simulate(tissue, st, RELAX_TEST, noise_pA=noise, seed=seed + 1)
    e = error(st, target)
    return e, used.sum(axis=(1, 2)), t_done


out = {"config": {"generations": GENS, "relax_search_ms": RELAX_SEARCH, "relax_test_ms": RELAX_TEST,
                  "success_threshold_error": SUCCESS, "cv": CV, "A_max_pA": A_MAX}, "tasks": {}}
sol = {}
rng = np.random.default_rng(SEED)
for name, (sp, tp) in TASKS.items():
    t0 = time.time()
    start = settle(sp)
    target = binarize(settle(tp)).astype(float)  # the stable version of the drawn target
    diff = binarize(start) != target
    print(f"\n== {name}: target {int(target.sum())} depolarized cells, {int(diff.sum())} cells differ", flush=True)
    r = evolve([t_nom], [start], target, generations=GENS, rng=rng.integers(1 << 30), relax=RELAX_SEARCH,
               tol=TOL, verbose=True)
    best = r.best
    fin = rollout(t_nom, start, target, best.mask[None], [best.A], [best.D], relax=RELAX_TEST)
    nominal_err = float(error(fin, target)[0])
    print(f"GA: {best.n_cells} cells, A {best.A:.0f} pA, D {best.D:.0f} ms, long-relax err {nominal_err:.4f}", flush=True)

    # --- baselines on the nominal tissue ---
    k = best.n_cells
    nd = int(diff.sum())
    base = {}
    # clamp every differing cell (A max, 4 s)
    f1 = rollout(t_nom, start, target, diff[None], [A_MAX], [4000.0], relax=RELAX_TEST)
    base["clamp_differing_cells"] = {"cells": nd, "error": float(error(f1, target)[0])}
    allm = np.ones((H, W), bool)
    f2 = rollout(t_nom, start, target, allm[None], [A_MAX], [4000.0], relax=RELAX_TEST)
    base["clamp_every_cell"] = {"cells": H * W, "error": float(error(f2, target)[0])}
    # random subsets of the differing cells, same amplitude and duration as the GA protocol
    rnd = {}
    idx = np.argwhere(diff)
    for mult in (1.0, 1.25, 1.5, 2.0):
        kk = min(nd, int(round(k * mult)))
        masks = np.zeros((64, H, W), bool)
        for b in range(64):
            pick = idx[rng.choice(len(idx), size=kk, replace=False)]
            masks[b, pick[:, 0], pick[:, 1]] = True
        fr = rollout(t_nom, start, target, masks, np.full(64, best.A), np.full(64, best.D), relax=RELAX_TEST)
        rnd[f"{mult}x"] = {"cells": kk, "success": float(np.mean(error(fr, target) <= SUCCESS)),
                           "mean_error": float(error(fr, target).mean())}
    base["random_subset_of_differing_cells"] = rnd
    # checkerboard heuristic, open loop (one parity of differing cells)
    cb = diff & ((ii + jj) % 2 == 0)
    fc = rollout(t_nom, start, target, cb[None], [best.A], [best.D], relax=RELAX_TEST)
    base["checkerboard_open_loop"] = {"cells": int(cb.sum()), "error": float(error(fc, target)[0])}

    # --- robustness: nominal solution on fresh tissues and with noise ---
    vb = variant_batch(sp, n=32, seed=1000 + len(sol))
    rob = {}
    for noise in (0.0, 10.0, 20.0, 40.0):
        s_rate, e = success_rate(vb, target, best.mask, best.A, best.D, noise=noise, seed=3)
        # clamp baseline under the same conditions
        c_rate, _ = success_rate(vb, target, diff, A_MAX, 4000.0, noise=noise, seed=3)
        rob[str(noise)] = {"ga_success": s_rate, "ga_mean_error": float(e.mean()), "clamp_success": c_rate}
    # --- closed-loop distilled policy on the same fresh tissues ---
    cl = {}
    for noise in (0.0, 20.0):
        e, used, td = closed_loop(vb[0], vb[1], target, noise=noise, seed=11)
        cl[str(noise)] = {"success": float(np.mean(e <= SUCCESS)), "cells_mean": float(used.mean()),
                          "cells_range": [int(used.min()), int(used.max())],
                          "time_to_target_s_median": float(np.nanmedian(td) / 1000) if np.isfinite(td).any() else None}
    # --- structure of the solution ---
    m = best.mask
    dist_in = distance_transform_edt(target > 0)  # distance inside target domains
    dist_out = distance_transform_edt(target == 0)
    d_signed = np.where(target > 0, dist_in, -dist_out)
    nb = np.zeros_like(m, int)
    nb[1:] += m[:-1]; nb[:-1] += m[1:]; nb[:, 1:] += m[:, :-1]; nb[:, :-1] += m[:, 1:]
    adj_frac = float((nb[m] > 0).mean()) if m.any() else 0.0
    # random expectation of adjacency at the same density inside the differing set
    adj_rand = []
    for b in range(200):
        pick = idx[rng.choice(len(idx), size=k, replace=False)]
        mm = np.zeros((H, W), bool); mm[pick[:, 0], pick[:, 1]] = True
        nb2 = np.zeros_like(mm, int)
        nb2[1:] += mm[:-1]; nb2[:-1] += mm[1:]; nb2[:, 1:] += mm[:, :-1]; nb2[:, :-1] += mm[:, 1:]
        adj_rand.append((nb2[mm] > 0).mean())
    on_diff = int((m & diff).sum())
    out["tasks"][name] = {
        "target_cells": int(target.sum()), "differing_cells": nd,
        "ga": {"cells": best.n_cells, "A_pA": best.A, "D_ms": best.D, "charge_nC": best.charge_nC,
               "nominal_error_after_120s": nominal_err, "evaluations": r.evaluations,
               "fraction_of_differing_cells": best.n_cells / nd, "cells_outside_differing_set": best.n_cells - on_diff,
               "history": r.history},
        "baselines": base, "robustness_nominal_solution": rob, "closed_loop_policy": cl,
        "structure": {"fraction_stimulated_cells_with_stimulated_neighbor": adj_frac,
                      "random_expectation": float(np.mean(adj_rand)),
                      "stimulated_signed_distance_hist": np.bincount((d_signed[m] + 10).astype(int).clip(0, 30), minlength=31).tolist()},
        "seconds": time.time() - t0,
    }
    sol[name] = dict(start=start.V, start_g=start.g, target=target, mask=best.mask, A=best.A, D=best.D, final=fin.V[0])
    print(json.dumps({k2: v for k2, v in out["tasks"][name].items() if k2 not in ("ga",)}, indent=1)[:1500], flush=True)
    with open(os.path.join(ROOT, "results", "act3.json"), "w") as f:
        json.dump(out, f, indent=1)
    np.savez_compressed(os.path.join(ROOT, "results", "act3_solutions.npz"),
                        **{f"{n}|{kk}": v for n, d in sol.items() for kk, v in d.items()})

# --- robust search on one task: train on 4 tissue variants with noise, test on fresh tissues ---
name = "blank -> disk"
sp, tp = TASKS[name]
target = np.array(sol[name]["target"])
variants = [Tissue.heterogeneous(H, W, p, cv=CV, rng=500 + v) for v in range(4)]
starts = [simulate(tv, from_pattern(sp, p), 60000.0) for tv in variants]
t0 = time.time()
r = evolve(variants, starts, target, generations=GENS, pop=16, rng=99, relax=RELAX_SEARCH, noise_pA=20.0,
           tol=0.002, verbose=True)
vb = variant_batch(sp, n=32, seed=1000)
robust = {}
for noise in (0.0, 10.0, 20.0, 40.0):
    s_rate, e = success_rate(vb, target, r.best.mask, r.best.A, r.best.D, noise=noise, seed=3)
    robust[str(noise)] = {"success": s_rate, "mean_error": float(e.mean())}
out["robust_search"] = {"task": name, "cells": r.best.n_cells, "A_pA": r.best.A, "D_ms": r.best.D,
                        "test_on_32_fresh_tissues": robust, "seconds": time.time() - t0}
sol["robust"] = dict(mask=r.best.mask, A=r.best.A, D=r.best.D, target=target)
print(out["robust_search"], flush=True)

# Vmem fluctuation produced by each noise level (for interpretation)
sd = {}
for noise in (10.0, 20.0, 40.0):
    s0 = settle(blank)
    _, tt, Vf, _ = simulate(t_nom, s0, 20000.0, noise_pA=noise, seed=5, record_every=100.0)
    sd[str(noise)] = float(Vf[20:].std(axis=0).mean())
out["noise_vmem_sd_mV"] = sd
with open(os.path.join(ROOT, "results", "act3.json"), "w") as f:
    json.dump(out, f, indent=1)
np.savez_compressed(os.path.join(ROOT, "results", "act3_solutions.npz"),
                    **{f"{n}|{kk}": v for n, d in sol.items() for kk, v in d.items()})
print("done")
