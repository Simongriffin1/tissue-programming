"""Evolutionary search for minimal stimulation protocols that move a tissue between stable patterns.

An intervention is: a set of cells (binary mask), one current amplitude A (pA) and one pulse duration
D (ms). Each chosen cell gets +A if its target state is depolarized and -A if polarized (a
depolarizing or hyperpolarizing optogenetic actuator). After the pulse the tissue runs free; the
score is measured after relaxation, so success means the tissue holds the new pattern by itself.

Why evolution and not gradients or RL: the outcome is a near-discontinuous function of the inputs
(each cell either crosses its switching threshold or not), the decision variables are mostly binary
(which cells), and the simulator is cheap and batched, so a population of 64 candidate protocols is
evaluated in one vectorized call. Gradients through a bistable switch are zero almost everywhere
and huge at the threshold; RL would need many more rollouts for a one-shot open-loop design.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .model import State, Tissue, binarize, simulate

A_MIN, A_MAX = 20.0, 150.0  # pA; 150 pA cap ~ ChR2 plateau photocurrent (Lin et al. 2009)
D_MIN, D_MAX = 500.0, 8000.0  # ms


@dataclass
class Protocol:
    mask: np.ndarray  # (H, W) bool
    A: float
    D: float

    @property
    def n_cells(self):
        return int(self.mask.sum())

    @property
    def charge_nC(self):
        return self.n_cells * self.A * self.D * 1e-6  # pA * ms = fC; 1e-6 -> nC

    def current(self, target):
        return np.where(self.mask, np.where(target > 0, self.A, -self.A), 0.0)


def rollout(tissue: Tissue, start: State, target, masks, A, D, relax=20000.0, noise_pA=0.0, seed=None):
    """Batch rollout. masks (B, H, W), A and D arrays (B,). Pulses of different duration are handled
    by splitting into segments where each candidate's current is on or off."""
    masks = np.asarray(masks, bool)
    B = masks.shape[0]
    A = np.broadcast_to(np.asarray(A, float), (B,))
    D = np.broadcast_to(np.asarray(D, float), (B,))
    sign = np.where(target > 0, 1.0, -1.0)
    I_full = masks * sign[None] * A[:, None, None]
    st = State(np.broadcast_to(start.V, (B,) + start.V.shape[-2:]),
               np.broadcast_to(start.g, (B,) + start.g.shape[-2:]))
    # segments: sort unique durations
    edges = np.unique(np.concatenate([[0.0], D]))
    prot = []
    for a, b in zip(edges[:-1], edges[1:]):
        on = (D >= b)[:, None, None]
        prot.append((b - a, {"I_stim": I_full * on}))
    prot.append((relax, {}))
    return simulate(tissue, st, protocol=prot, noise_pA=noise_pA, seed=seed)


def error(final, target):
    return (binarize(final) != target[None]).mean(axis=(1, 2))


@dataclass
class GAResult:
    best: Protocol
    history: list  # per generation: (best_err, best_ncells)
    evaluations: int


def evolve(tissues, starts, target, generations=120, pop=64, rng=None, relax=20000.0, noise_pA=0.0,
           init_masks=None, tol=0.0, verbose=False):
    """Minimize (error, n_cells, charge) lexicographically.

    tissues/starts: list of (Tissue, State) variants; fitness is the mean over variants (robust mode
    when more than one). Each tissue in the list must be unbatched (H, W).
    """
    rng = np.random.default_rng(rng)
    H, W = target.shape
    nv = len(tissues)
    start_b = binarize(starts[0])
    diff = start_b != target
    # population init: the clamp-the-differences solution, plus random thinned versions of it
    P = []
    P.append((diff.copy(), A_MAX, 4000.0))
    for k in range(pop - 1):
        keep = rng.uniform(0.2, 1.0)
        m = diff & (rng.random((H, W)) < keep)
        if init_masks is not None and k < len(init_masks):
            m = init_masks[k].copy()
        P.append((m, rng.uniform(60, A_MAX), rng.uniform(1000, D_MAX)))
    # stack all variants into one batched tissue
    tb = _stack(tissues, pop)
    sb = _stack_states(starts, pop)
    hist = []
    best = None
    evals = 0

    def score(P):
        nonlocal evals
        masks = np.array([m for m, _, _ in P] * nv)
        A = np.array([a for _, a, _ in P] * nv)
        D = np.array([d for _, _, d in P] * nv)
        fin = rollout(tb, sb, target, masks, A, D, relax=relax, noise_pA=noise_pA,
                      seed=int(rng.integers(1 << 30)) if noise_pA > 0 else None)
        evals += len(P) * nv
        err = error(fin, target).reshape(nv, len(P)).mean(0)
        wrong = (binarize(fin) != target[None]).reshape(nv, len(P), H, W).any(0)
        return err, wrong

    err, wrong = score(P)
    for gen in range(generations):
        n = np.array([m.sum() for m, _, _ in P])
        q = np.array([m.sum() * a * d for m, a, d in P]) / (H * W * A_MAX * D_MAX)
        ok = err <= tol
        key = np.where(ok, n + q, 1e6 + err * 1e4 + n)
        order = np.argsort(key)
        b = order[0]
        if best is None or key[b] < best[0]:
            best = (key[b], P[b][0].copy(), P[b][1], P[b][2], err[b])
        hist.append((float(err[b]), int(n[b]), float(P[b][1]), float(P[b][2])))
        if verbose and gen % 10 == 0:
            print(f"gen {gen}: err {err[b]:.4f} cells {n[b]} A {P[b][1]:.0f} D {P[b][2]:.0f}", flush=True)
        elite = [P[i] for i in order[:pop // 4]]
        elite_wrong = [wrong[i] for i in order[:pop // 4]]
        children = list(elite[:4])
        while len(children) < pop:
            i, j = rng.integers(len(elite), size=2)
            m1, a1, d1 = elite[min(i, j)]  # tournament: lower rank wins
            m2, a2, d2 = elite[max(i, j)]
            # uniform crossover on a random block
            m = m1.copy()
            if rng.random() < 0.5:
                r0, c0 = rng.integers(H), rng.integers(W)
                r1, c1 = r0 + rng.integers(3, H // 2), c0 + rng.integers(3, W // 2)
                m[r0:r1, c0:c1] = m2[r0:r1, c0:c1]
            a = float(np.clip(a1 + rng.normal(0, 10), A_MIN, A_MAX))
            d = float(np.clip(d1 * np.exp(rng.normal(0, 0.15)), D_MIN, D_MAX))
            # mutations: prune active cells, add cells where the parent failed, random flips
            act = np.argwhere(m)
            if len(act) and rng.random() < 0.8:
                for r, c in act[rng.choice(len(act), size=min(len(act), 1 + rng.poisson(1.5)), replace=False)]:
                    m[r, c] = False
            ew = elite_wrong[min(i, j)]
            if ew.any() and rng.random() < 0.7:
                cand = np.argwhere(ew)
                for r, c in cand[rng.choice(len(cand), size=min(len(cand), 1 + rng.poisson(1.0)), replace=False)]:
                    m[r, c] = True
            if rng.random() < 0.3:
                r, c = rng.integers(H), rng.integers(W)
                m[r, c] = ~m[r, c]
            children.append((m, a, d))
        P = children
        err, wrong = score(P)
    n = np.array([m.sum() for m, _, _ in P])
    q = np.array([m.sum() * a * d for m, a, d in P]) / (H * W * A_MAX * D_MAX)
    key = np.where(err <= tol, n + q, 1e6 + err * 1e4 + n)
    b = int(np.argmin(key))
    if key[b] < best[0]:
        best = (key[b], P[b][0].copy(), P[b][1], P[b][2], err[b])
    return GAResult(Protocol(best[1], best[2], best[3]), hist, evals)


def _stack(tissues, pop):
    t0 = tissues[0]

    def cat(attr):
        return np.concatenate([np.broadcast_to(np.asarray(getattr(t, attr), float), (pop, t0.H, t0.W))
                               for t in tissues])
    return Tissue(t0.H, t0.W, t0.p, G_pol=cat("G_pol"), G_dep=cat("G_dep"), G_leak=cat("G_leak"),
                  gj_scale=cat("gj_scale"))


def _stack_states(states, pop):
    V = np.concatenate([np.broadcast_to(s.V, (pop,) + s.V.shape[-2:]) for s in states])
    g = np.concatenate([np.broadcast_to(s.g, (pop,) + s.g.shape[-2:]) for s in states])
    return State(V, g)
