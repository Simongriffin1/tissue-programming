"""Equivalent-circuit model of a 2D sheet of non-excitable cells coupled by gap junctions.

Units: voltage mV, conductance nS, capacitance pF, current pA, time ms.
(nS * mV = pA, and pA / pF = mV / ms, so no conversion factors are needed.)

Per cell i:
    C dV_i/dt = -I_pol(V_i) - I_dep(V_i) - I_leak(V_i) + sum_j I_gj(i<-j) + I_stim,i + noise

    I_pol  = G_pol * 1/(1 + exp( z (V - V_th)/V_T)) * (V - E_pol)   K+-dominated, open when polarized
    I_dep  = G_dep * 1/(1 + exp(-z (V - V_th)/V_T)) * (V - E_dep)   Na+/cation-dominated, open when depolarized
    I_leak = G_leak * (V - E_leak)                                  Cl- leak (my assumption)
    I_gj   = G_gj,ij(dV) * (V_j - V_i),  G_gj,ij = G_gj * [r + (1 - r) sech^2(dV / (2 V0))]

The channel part and its published values follow Cervera et al. 2016 (Sci Rep 6:35201) and
Riol et al. 2021 (Cancers 13:5300). The gap junction gating is the symmetric (V_th = 0) case of
Riol et al. Eq. 3, normalized so G_gj is the conductance at dV = 0, with a residual floor r.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from numba import njit, prange


@dataclass(frozen=True)
class Params:
    # membrane (Cervera et al. 2016; Riol et al. 2021)
    C: float = 100.0  # pF
    G_pol: float = 1.0  # nS
    G_dep: float = 1.4  # nS
    E_pol: float = -55.0  # mV
    E_dep: float = -5.0  # mV
    z: float = 3.0
    V_T: float = 27.0  # mV, RT/F at 310 K
    V_th: float = -27.0  # mV
    # leak (assumption, see writeup/research_brief.md section 5)
    G_leak: float = 0.1  # nS
    E_leak: float = -30.0  # mV
    # gap junctions
    G_gj: float = 0.25  # nS at dV = 0. Cervera 2016 uses 0.5 and 0.05 x G_in; see memory-window sweep
    gj_V0: float = 15.0  # mV, gating width (BETSE half-parameter, Pietak & Levin 2016)
    gj_res: float = 0.2  # residual fraction at large |dV| (assumption, Cx43-like nonzero floor)
    # slow voltage-dependent expression of the depolarizing channel (assumption, after the
    # bioelectric-genetic coupling of Cervera et al. 2016). g multiplies G_dep.
    expr: bool = True
    g_lo: float = 0.3  # relative expression when polarized
    g_hi: float = 2.0  # relative expression when depolarized
    V_g: float = -30.0  # mV, half-activation of voltage-dependent transcription
    k_g: float = 4.0  # mV, slope
    tau_g: float = 2000.0  # ms. Real turnover is ~20 min (Cervera 2016: d = 0.05/min); time is
    # rescaled so tau_g = 20 x tau_V. Only the separation of time scales matters for the results.

    def with_(self, **kw) -> "Params":
        return replace(self, **kw)


@dataclass
class Tissue:
    """A H x W sheet. Per-cell parameter maps may be heterogeneous.

    Arrays have shape (H, W) or (B, H, W) for a batch of tissues; everything broadcasts.
    """

    H: int
    W: int
    p: Params = field(default_factory=Params)
    G_pol: np.ndarray | float | None = None
    G_dep: np.ndarray | float | None = None
    G_leak: np.ndarray | float | None = None
    gj_scale: np.ndarray | float = 1.0  # per-cell multiplier on gap junction expression

    def __post_init__(self):
        if self.G_pol is None:
            self.G_pol = self.p.G_pol
        if self.G_dep is None:
            self.G_dep = self.p.G_dep
        if self.G_leak is None:
            self.G_leak = self.p.G_leak

    # ---- construction helpers -------------------------------------------------
    @classmethod
    def heterogeneous(cls, H, W, p=Params(), cv=0.1, rng=None, batch=None):
        """Cell-to-cell variability: lognormal multipliers with coefficient of variation cv."""
        rng = np.random.default_rng(rng)
        shape = (H, W) if batch is None else (batch, H, W)
        s = np.sqrt(np.log(1 + cv**2))

        def ln():
            return np.exp(rng.normal(-0.5 * s * s, s, size=shape)) if cv > 0 else np.ones(shape)

        return cls(H, W, p, G_pol=p.G_pol * ln(), G_dep=p.G_dep * ln(), G_leak=p.G_leak * ln(),
                   gj_scale=ln())

    # ---- currents -----------------------------------------------------------------
    def membrane_current(self, V, G_pol_mult=1.0, G_dep_mult=1.0):
        """Outward membrane current (pA). Positive = outward = hyperpolarizing drive."""
        p = self.p
        x = p.z * (V - p.V_th) / p.V_T
        s_pol = 0.5 * (1.0 - np.tanh(0.5 * x))  # 1/(1+e^x), overflow safe
        s_dep = 1.0 - s_pol  # 1/(1+e^-x)
        return (self.G_pol * G_pol_mult * s_pol * (V - p.E_pol)
                + self.G_dep * G_dep_mult * s_dep * (V - p.E_dep)
                + self.G_leak * (V - p.E_leak))

    def gj_edges(self, V, gj_mult=1.0):
        """Return horizontal and vertical junction conductances (nS) and voltage differences.

        gh[..., i, j] couples (i, j) and (i, j+1); gv[..., i, j] couples (i, j) and (i+1, j).
        Junction expression = geometric mean of the two cells' gj_scale (each cell contributes a hemichannel).
        """
        p = self.p
        dh = V[..., :, 1:] - V[..., :, :-1]
        dv = V[..., 1:, :] - V[..., :-1, :]
        sc = np.broadcast_to(np.asarray(self.gj_scale * gj_mult, float), V.shape)
        sh = np.sqrt(sc[..., :, 1:] * sc[..., :, :-1])
        sv = np.sqrt(sc[..., 1:, :] * sc[..., :-1, :])
        gate = lambda d: p.gj_res + (1 - p.gj_res) / np.cosh(d / (2 * p.gj_V0)) ** 2
        gh = p.G_gj * sh * gate(dh)
        gv = p.G_gj * sv * gate(dv)
        return gh, gv, dh, dv

    def gj_current(self, V, gj_mult=1.0):
        """Net gap junction current INTO each cell (pA). Sums to zero over the sheet."""
        gh, gv, dh, dv = self.gj_edges(V, gj_mult)
        Ih = gh * dh  # current flowing from (i,j+1) into (i,j)
        Iv = gv * dv
        I = np.zeros_like(V)
        I[..., :, :-1] += Ih
        I[..., :, 1:] -= Ih
        I[..., :-1, :] += Iv
        I[..., 1:, :] -= Iv
        return I

    def dVdt(self, V, I_stim=0.0, gj_mult=1.0, G_pol_mult=1.0, G_dep_mult=1.0):
        return (-self.membrane_current(V, G_pol_mult, G_dep_mult) + self.gj_current(V, gj_mult)
                + I_stim) / self.p.C

    def stable_dt(self, gj_mult=1.0, G_pol_mult=1.0, G_dep_mult=1.0):
        """Forward-Euler step that keeps dt * (max conductance / C) <= 0.2."""
        gmax = (np.max(np.asarray(self.G_pol) * G_pol_mult) + np.max(np.asarray(self.G_dep) * G_dep_mult)
                + np.max(self.G_leak) + 4 * self.p.G_gj * np.max(np.asarray(self.gj_scale) * gj_mult))
        return float(min(1.0, 0.2 * self.p.C / gmax))


class State:
    """Fast membrane voltage V (mV) and slow relative expression g of the depolarizing channel."""

    def __init__(self, V, g=None, p: Params = Params()):
        self.V = np.array(V, dtype=float, copy=True)
        self.g = expression_steady(self.V, p) if g is None else np.array(g, dtype=float, copy=True)

    def copy(self):
        s = State.__new__(State)
        s.V, s.g = self.V.copy(), self.g.copy()
        return s


def g_inf(V, p: Params):
    return p.g_lo + (p.g_hi - p.g_lo) * 0.5 * (1.0 + np.tanh(0.5 * (V - p.V_g) / p.k_g))


def expression_steady(V, p: Params):
    return g_inf(np.asarray(V, float), p) if p.expr else np.ones_like(np.asarray(V, float))


def from_pattern(pattern, p: Params = Params(), V_pol=-51.4, V_dep=-7.9):
    """Initial state for a binary pattern (1 = depolarized) at the single-cell steady states."""
    V = np.where(np.asarray(pattern) > 0, V_dep, V_pol)
    return State(V, None, p)


@njit(cache=True)
def _seed(seed):
    np.random.seed(seed)


@njit(parallel=True, cache=True, fastmath=True)
def _kernel(V, g, Gp, Gd, Gl, sh, sv, Istim, Gp_m, Gd_m, Gx, Ex, nsteps, dt,
            C, E_pol, E_dep, E_leak, z, V_T, V_th, G_gj, V0, res,
            expr, g_lo, g_hi, V_g, k_g, tau_g, noise):
    B, H, W = V.shape
    for b in prange(B):
        Vb = V[b]
        gb = g[b]
        Inet = np.empty((H, W))
        for _ in range(nsteps):
            for i in range(H):
                for j in range(W):
                    Inet[i, j] = 0.0
            # gap junctions
            for i in range(H):
                for j in range(W - 1):
                    d = Vb[i, j + 1] - Vb[i, j]
                    c = np.cosh(d / (2.0 * V0))
                    gg = G_gj * sh[b, i, j] * (res + (1.0 - res) / (c * c))
                    Inet[i, j] += gg * d
                    Inet[i, j + 1] -= gg * d
            for i in range(H - 1):
                for j in range(W):
                    d = Vb[i + 1, j] - Vb[i, j]
                    c = np.cosh(d / (2.0 * V0))
                    gg = G_gj * sv[b, i, j] * (res + (1.0 - res) / (c * c))
                    Inet[i, j] += gg * d
                    Inet[i + 1, j] -= gg * d
            for i in range(H):
                for j in range(W):
                    v = Vb[i, j]
                    x = z * (v - V_th) / V_T
                    s_pol = 0.5 * (1.0 - np.tanh(0.5 * x))
                    Im = (Gp[b, i, j] * Gp_m[b, i, j] * s_pol * (v - E_pol)
                          + Gd[b, i, j] * Gd_m[b, i, j] * gb[i, j] * (1.0 - s_pol) * (v - E_dep)
                          + Gl[b, i, j] * (v - E_leak) + Gx[b, i, j] * (v - Ex))
                    dv = dt * (Inet[i, j] - Im + Istim[b, i, j]) / C
                    if noise > 0.0:
                        dv += noise / C * np.sqrt(dt) * np.random.standard_normal()
                    if expr:
                        gi = g_lo + (g_hi - g_lo) * 0.5 * (1.0 + np.tanh(0.5 * (v - V_g) / k_g))
                        gb[i, j] += dt * (gi - gb[i, j]) / tau_g
                    Vb[i, j] = v + dv


def _b(x, shape):
    return np.ascontiguousarray(np.broadcast_to(np.asarray(x, dtype=np.float64), shape))


def simulate(tissue: Tissue, state: State, T=None, protocol=None, dt=None, noise_pA=0.0, seed=None,
             record_every=None):
    """Integrate fast V and slow g with forward Euler (Euler-Maruyama when noise_pA > 0).

    protocol: list of (duration_ms, dict) segments, dict keys (all optional, scalars or arrays that
        broadcast to the state shape): I_stim (pA), gj_mult, G_pol_mult, G_dep_mult (drug-like
        multipliers), G_extra (nS, an extra ungated conductance) with reversal E_extra (mV). If T is given and protocol is None, runs T ms with no intervention.
    noise_pA: white current noise amplitude, pA per sqrt(ms).
    Returns the final State, and (times, V_frames, g_frames) if record_every is set.
    Works on a single (H, W) state or a batch (B, H, W).
    """
    p = tissue.p
    st = state.copy()
    single = st.V.ndim == 2
    V = st.V[None].copy() if single else st.V.copy()
    g = st.g[None].copy() if single else st.g.copy()
    shape = V.shape
    B, H, W = shape
    if protocol is None:
        protocol = [(T, {})]
    if seed is not None:
        _seed(int(seed))
    sc = _b(tissue.gj_scale, shape)
    Gp, Gd, Gl = _b(tissue.G_pol, shape), _b(tissue.G_dep, shape), _b(tissue.G_leak, shape)
    times, Vf, gf = [0.0], [V.copy()], [g.copy()]
    t = 0.0
    for dur, kw in protocol:
        Ist = _b(kw.get("I_stim", 0.0), shape)
        gpm = _b(kw.get("G_pol_mult", 1.0), shape)
        gdm = _b(kw.get("G_dep_mult", 1.0), shape)
        gx = _b(kw.get("G_extra", 0.0), shape)  # extra ungated conductance, e.g. a drug-opened channel
        ex = float(kw.get("E_extra", p.E_dep))
        sce = sc * _b(kw.get("gj_mult", 1.0), shape)  # per-cell junction expression x drug
        sh = np.ascontiguousarray(np.sqrt(sce[:, :, 1:] * sce[:, :, :-1]))
        sv = np.ascontiguousarray(np.sqrt(sce[:, 1:, :] * sce[:, :-1, :]))
        gmax = (np.max(Gp * gpm) + np.max(Gd * gdm) * (p.g_hi if p.expr else 1.0) + np.max(Gl) + np.max(gx)
                + 4 * p.G_gj * np.max(sce))
        step = dt if dt is not None else float(min(4.0, 0.25 * p.C / gmax))
        n_total = int(round(dur / step))
        chunk = n_total if record_every is None else max(1, int(round(record_every / step)))
        done = 0
        while done < n_total:
            k = min(chunk, n_total - done)
            _kernel(V, g, Gp, Gd, Gl, sh, sv, Ist, gpm, gdm, gx, ex, k, step,
                    p.C, p.E_pol, p.E_dep, p.E_leak, p.z, p.V_T, p.V_th, p.G_gj, p.gj_V0, p.gj_res,
                    p.expr, p.g_lo, p.g_hi, p.V_g, p.k_g, p.tau_g, float(noise_pA))
            done += k
            t += k * step
            if record_every is not None:
                times.append(t); Vf.append(V.copy()); gf.append(g.copy())
    st.V = V[0] if single else V
    st.g = g[0] if single else g
    if record_every is not None:
        Vf, gf = np.array(Vf), np.array(gf)
        if single:
            Vf, gf = Vf[:, 0], gf[:, 0]
        return st, np.array(times), Vf, gf
    return st


def single_cell_fixed_points(p: Params = Params(), g=1.0, lo=-90.0, hi=30.0, n=200001):
    """Zeros of the isolated-cell membrane current at fixed expression g (stable if dI/dV > 0)."""
    t = Tissue(1, 1, p)
    V = np.linspace(lo, hi, n)
    I = t.membrane_current(V, G_dep_mult=g)
    idx = np.where(np.diff(np.sign(I)) != 0)[0]
    out = []
    for k in idx:
        v = V[k] - I[k] * (V[k + 1] - V[k]) / (I[k + 1] - I[k])
        slope = (I[k + 1] - I[k]) / (V[k + 1] - V[k])
        out.append((float(v), bool(slope > 0)))
    return out


def binarize(V, threshold=-30.0):
    """1 = depolarized, 0 = polarized. -30 mV is the midpoint between the two cell states and the
    unstable fixed point of the isolated published circuit (G_dep = 1.4 nS)."""
    if isinstance(V, State):
        V = V.V
    return (np.asarray(V) > threshold).astype(np.int8)
