"""Fairer brute-force baseline: clamp every cell that must change, at several amplitudes, on the same
32 fresh tissues used in Act 3. Clamping at the 150 pA cap overshoots (depolarization spreads past the
target edge), so the baseline is reported at its best amplitude. Output: results/act3_extra.json"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tissue import Params, Tissue, binarize, from_pattern, simulate  # noqa: E402
from tissue.controller import error, rollout  # noqa: E402
from tissue.tasks import TASKS  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
R = json.load(open(os.path.join(ROOT, "results", "act3.json")))
Z = np.load(os.path.join(ROOT, "results", "act3_solutions.npz"))
p = Params()
H = W = 30
CV = R["config"]["cv"]
SUCCESS = R["config"]["success_threshold_error"]
RELAX = R["config"]["relax_test_ms"]
out = {}
for k, name in enumerate(R["tasks"]):
    target = Z[f"{name}|target"]
    start_pat = TASKS[name][0]
    t_b = Tissue.heterogeneous(H, W, p, cv=CV, rng=1000 + k, batch=32)  # same fresh tissues as Act 3
    s_b = simulate(t_b, from_pattern(np.broadcast_to(start_pat, (32, H, W)), p), 60000.0)
    row = {}
    for A in (30.0, 60.0, 100.0, 150.0):
        res = {}
        for noise in (0.0, 20.0):
            diff = binarize(s_b) != target[None]
            fin = rollout(t_b, s_b, target, diff, np.full(32, A), np.full(32, 3000.0), relax=RELAX,
                          noise_pA=noise, seed=3)
            e = error(fin, target)
            res[str(noise)] = {"success": float(np.mean(e <= SUCCESS)), "cells_mean": float(diff.sum(axis=(1, 2)).mean())}
        row[f"{int(A)}pA_3s"] = res
    out[name] = row
    print(name, row, flush=True)
json.dump(out, open(os.path.join(ROOT, "results", "act3_extra.json"), "w"), indent=1)
