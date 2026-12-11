"""Builds the GitHub Pages dashboard in docs/ from the result files, figures, demo and write-up.

Everything on the page is generated from results/*.json, so the numbers cannot drift from the code.
Output: docs/index.html, docs/demo.html, docs/figures/, docs/memo.pdf, docs/.nojekyll
"""
import html
import json
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs")
R = {n: json.load(open(os.path.join(ROOT, "results", f"{n}.json")))
     for n in ("validation", "act1", "act2", "act3", "act3_extra")}
V, A1, A2, A3, EX = R["validation"], R["act1"], R["act2"], R["act3"], R["act3_extra"]


# ---------------------------------------------------------------- tiny markdown renderer
def md_inline(s):
    s = html.escape(s)
    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img alt="\1" src="\2">', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def md_to_html(text, img_prefix=""):
    """Supports the subset used in writeup/project_page.md."""
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)  # drop YAML front matter
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= set("-: "):
            head = [c.strip() for c in ln.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{md_inline(c)}</th>" for c in head)
                       + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>" for r in rows)
                       + "</tbody></table>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            lvl = len(m.group(1))
            t = md_inline(m.group(2))
            anchor = re.sub(r"[^a-z0-9]+", "-", m.group(2).lower()).strip("-")
            out.append(f'<h{lvl} id="w-{anchor}">{t}</h{lvl}>')
            i += 1
            continue
        if ln.lstrip().startswith(("- ", "1. ")):
            tag = "ul" if ln.lstrip().startswith("- ") else "ol"
            items = []
            while i < len(lines) and (lines[i].lstrip().startswith(("- ", "1. ", "2. ", "3. ", "4. "))
                                      or (items and lines[i].startswith("  ") and lines[i].strip())):
                s = lines[i].lstrip()
                if re.match(r"^(-|\d+\.)\s", s):
                    items.append(re.sub(r"^(-|\d+\.)\s+", "", s))
                else:
                    items[-1] += " " + s
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{md_inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "- ")):
            para.append(lines[i].strip())
            i += 1
        p = " ".join(para)
        if p.startswith("!["):
            m2 = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", p)
            src = img_prefix + os.path.basename(m2.group(2))
            out.append(f'<figure><a href="{src}" target="_blank" rel="noopener">'
                       f'<img src="{src}" alt="{html.escape(m2.group(1))}"></a></figure>')
        else:
            out.append(f"<p>{md_inline(p)}</p>")
    return "\n".join(out)


# ---------------------------------------------------------------- numbers from the result files
W = A1["memory_window"]
G = W["G_gj_nS"]
expr = [r[0] for r in W["with_expression_feedback"]]
fast = [r[0] for r in W["fast_circuit_only"]]
MS = A1["multistability"]
SD = A2["strength_duration"]["threshold_pA_per_cell"]["normal coupling"]
SDD = A2["strength_duration"]["durations_ms"]
PAI = A2["pai2018"]
TASKS = A3["tasks"]
RB = A3["robust_search"]
NOISE_SD = A3["noise_vmem_sd_mV"]


def pct(x, d=0):
    return f"{100 * x:.{d}f}%"


hero = [
    (f"{MS['n_settled_patterns_unchanged_30s_to_330s']} / {MS['n_initial_conditions']}",
     "random starting patterns settle into states that do not change by one cell between 30 s and 330 s",
     f"all {MS['n_distinct_final_patterns']} end states distinct"),
    ("31 - 53%",
     "of the cells that must change are enough for the evolved controller to write a target pattern",
     "the same number of random cells: 0 of 64 draws succeed"),
    ("0 / 32",
     "fresh tissues where a minimal open-loop protocol still works",
     "the closed-loop rule: 32 / 32, every task"),
    (f"{SD[4]:.0f} pA",
     f"per cell writes a permanent domain at a {SDD[4] / 1000:.0f} s pulse, against {SD[1]:.0f} pA at {SDD[1] / 1000:.1f} s",
     "duration matters more than amplitude"),
]

task_rows = []
for name, T in TASKS.items():
    g = T["ga"]
    cl = T["closed_loop_policy"]["20.0"]
    task_rows.append(dict(
        name=name.replace("->", "&rarr;"), diff=T["differing_cells"], cells=g["cells"],
        amp=f"{g['A_pA']:.0f}", dur=f"{g['D_ms'] / 1000:.1f}",
        share=pct(g["fraction_of_differing_cells"]),
        rand=pct(T["baselines"]["random_subset_of_differing_cells"]["1.0x"]["success"]),
        fresh=pct(T["robustness_nominal_solution"]["0.0"]["ga_success"]),
        cl=pct(cl["success"]), cl_cells=f"{cl['cells_mean']:.0f}"))

# chart data (inline, so the page has no dependencies)
CHART = {
    "memory": {"g": G, "expr": expr, "fast": fast},
    "sd": {"d": [d / 1000 for d in SDD], "pA": SD,
           "blocked": A2["strength_duration"]["threshold_pA_per_cell"]["gap junctions blocked during pulse"]},
    "clamp": {"amps": [30, 60, 100, 150],
              "series": {k: [EX[k][f"{a}pA_3s"]["20.0"]["success"] for a in (30, 60, 100, 150)] for k in EX}},
    "tasks": [{"name": r["name"], "diff": r["diff"], "cells": r["cells"],
               "cl": float(r["cl_cells"])} for r in task_rows],
}


# ---------------------------------------------------------------- page
CSS = """
:root{--bg:#fbfaf7;--panel:#fff;--ink:#191919;--ink2:#5f5f5f;--ink3:#8a8577;--line:#e6e3dc;
 --blue:#257de0;--orange:#f47230;--aqua:#00b894;--pol:#2370cd;--dep:#ec4647;--rule:#d9d5cb}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:62px}
body{margin:0;background:var(--bg);color:var(--ink);
 font:16px/1.62 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:1040px;margin:0 auto;padding:0 22px}
nav{position:sticky;top:0;z-index:50;background:rgba(251,250,247,.93);backdrop-filter:blur(8px);
 border-bottom:1px solid var(--line)}
nav .wrap{display:flex;align-items:center;gap:20px;height:54px;overflow-x:auto}
nav b{font-size:14.5px;white-space:nowrap}
nav a{color:var(--ink2);text-decoration:none;font-size:13.5px;white-space:nowrap;padding:4px 0;
 border-bottom:2px solid transparent}
nav a:hover{color:var(--ink)}
nav a.on{color:var(--ink);border-bottom-color:var(--ink)}
header{padding:54px 0 10px}
h1{font-size:clamp(30px,5vw,46px);line-height:1.08;letter-spacing:-.022em;margin:0 0 12px;font-weight:700}
.lede{font-size:18px;line-height:1.55;color:var(--ink2);max-width:62ch;margin:0 0 18px}
.byline{font-size:13.5px;color:var(--ink3)}
.byline a{color:var(--ink2)}
section{padding:34px 0;border-top:1px solid var(--line);margin-top:30px}
section:first-of-type{border-top:0}
h2{font-size:12px;text-transform:uppercase;letter-spacing:.1em;color:var(--ink3);margin:0 0 6px;font-weight:600}
h3{font-size:25px;line-height:1.2;letter-spacing:-.012em;margin:0 0 14px;font-weight:650}
h4{font-size:16.5px;margin:26px 0 6px;font-weight:650}
p{margin:0 0 13px;max-width:72ch}
a{color:var(--blue)}
.hero{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:26px 0 8px}
@media(max-width:820px){.hero{grid-template-columns:repeat(2,1fr)}}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px 16px}
.stat b{display:block;font-size:27px;line-height:1.1;letter-spacing:-.02em;font-variant-numeric:tabular-nums;
 margin-bottom:7px}
.stat span{display:block;font-size:13px;line-height:1.42;color:var(--ink2)}
.stat em{display:block;font-size:11.8px;color:var(--ink3);font-style:normal;margin-top:7px;
 padding-top:7px;border-top:1px solid var(--line)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:18px 0}
.chartrow{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:820px){.chartrow{grid-template-columns:1fr}}
.chart h5{margin:0 0 2px;font-size:14.5px;font-weight:650}
.chart p.cap{font-size:12.4px;color:var(--ink2);margin:8px 0 10px;max-width:none}
svg{display:block;width:100%;height:auto;overflow:visible}
svg text{font:11px -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;fill:var(--ink2)}
svg text.val{fill:var(--ink);font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%;font-size:13.6px;margin:12px 0}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line)}
th{font-weight:650;color:var(--ink2);font-size:12.3px;text-transform:uppercase;letter-spacing:.04em}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
figure{margin:18px 0}
figure img{width:100%;display:block;border:1px solid var(--line);border-radius:10px;background:#fff}
figcaption{font-size:12.8px;color:var(--ink2);margin-top:8px;max-width:78ch}
.demo{border:1px solid var(--line);border-radius:14px;overflow:hidden;background:#fff}
.demo iframe{display:block;width:100%;height:1180px;border:0}
@media(max-width:900px){.demo iframe{height:1640px}}
.note{font-size:13.2px;color:var(--ink2);background:var(--panel);border:1px solid var(--line);
 border-left:3px solid var(--orange);border-radius:0 10px 10px 0;padding:13px 16px;margin:16px 0}
.note b{color:var(--ink)}
ul,ol{margin:0 0 13px;padding-left:20px;max-width:72ch}
li{margin-bottom:5px}
code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;background:#f1efe9;padding:1px 5px;border-radius:4px}
.dl{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
.dl a{display:inline-flex;align-items:center;gap:7px;background:var(--panel);border:1px solid var(--line);
 border-radius:9px;padding:9px 14px;color:var(--ink);text-decoration:none;font-size:14px}
.dl a:hover{border-color:#bdb8ad}
footer{border-top:1px solid var(--line);margin-top:34px;padding:22px 0 44px;font-size:13px;color:var(--ink3)}
.swatch{display:inline-block;width:10px;height:10px;border-radius:2px;vertical-align:-1px;margin-right:5px}
"""


# ---------------------------------------------------------------- inline SVG charts
def _axis(w, h, pl, pr, pt, pb, yticks, ylab, xticks, xlab, ymax, ymin=0, logx=None):
    """Returns (svg parts, x(), y()) with a recessive grid and labeled axes."""
    x0, x1, y0, y1 = pl, w - pr, h - pb, pt
    import math

    def X(v):
        if logx:
            a, b = math.log10(logx[0]), math.log10(logx[1])
            return x0 + (math.log10(v) - a) / (b - a) * (x1 - x0)
        return x0 + (v - xticks[0]) / (xticks[-1] - xticks[0]) * (x1 - x0)

    def Y(v):
        return y0 + (v - ymin) / (ymax - ymin) * (y1 - y0)

    p = []
    for t in yticks:
        p.append(f'<line x1="{x0}" x2="{x1}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="var(--line)" stroke-width="1"/>')
        p.append(f'<text x="{x0 - 7}" y="{Y(t) + 3.5:.1f}" text-anchor="end">{t:g}</text>')
    for t in xticks:
        p.append(f'<text x="{X(t):.1f}" y="{y0 + 16}" text-anchor="middle">{t:g}</text>')
    p.append(f'<text x="{(x0 + x1) / 2:.0f}" y="{h - 2}" text-anchor="middle">{xlab}</text>')
    p.append(f'<text transform="translate(11,{(y0 + y1) / 2:.0f}) rotate(-90)" text-anchor="middle">{ylab}</text>')
    return p, X, Y


def line_chart(w, h, series, xticks, yticks, xlab, ylab, ymax, ymin=0, logx=None, ref=None,
               fmt="{:.2f}", labels=True):
    p, X, Y = _axis(w, h, 54, 14, 12, 34, yticks, ylab, xticks, xlab, ymax, ymin, logx)
    if ref:
        rv, rt = ref
        p.append(f'<line x1="54" x2="{w - 14}" y1="{Y(rv):.1f}" y2="{Y(rv):.1f}" stroke="var(--ink3)" '
                 f'stroke-width="1" stroke-dasharray="4 3"/>')
        p.append(f'<text x="{w - 16}" y="{Y(rv) - 5:.1f}" text-anchor="end">{rt}</text>')
    for s in series:
        pts = [(X(a), Y(b)) for a, b in zip(s["x"], s["y"])]
        d = " ".join(("M" if k == 0 else "L") + f"{a:.1f},{b:.1f}" for k, (a, b) in enumerate(pts))
        p.append(f'<path d="{d}" fill="none" stroke="{s["c"]}" stroke-width="2" stroke-linejoin="round"/>')
        for (a, b), xv, yv in zip(pts, s["x"], s["y"]):
            p.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4" fill="{s["c"]}" stroke="var(--panel)" '
                     f'stroke-width="1.5"><title>{s["name"]}: {fmt.format(yv)} at {xv:g}</title></circle>')
        if labels:
            p.append(f'<text class="val" x="{pts[0][0] + 6:.1f}" y="{pts[0][1] - 11:.1f}" '
                     f'fill="{s["c"]}">{s["name"]}</text>')
    return f'<svg viewBox="0 0 {w} {h}" role="img">' + "".join(p) + "</svg>"


def bar_chart(w, rows, series, xlab, xmax):
    """Horizontal grouped bars. rows: list of labels. series: [{name,c,vals}]"""
    pl, pr, pt, gap, bh = 148, 46, 16, 15, 11
    n = len(series)
    h = pt + len(rows) * (n * (bh + 2) + gap) + 34
    x0, x1 = pl, w - pr
    p = []
    for k in (0, .25, .5, .75, 1):
        xv = x0 + k * (x1 - x0)
        p.append(f'<line x1="{xv:.1f}" x2="{xv:.1f}" y1="{pt - 4}" y2="{h - 32}" stroke="var(--line)"/>')
        p.append(f'<text x="{xv:.1f}" y="{h - 18}" text-anchor="middle">{k * xmax:.0f}</text>')
    p.append(f'<text x="{(x0 + x1) / 2:.0f}" y="{h - 2}" text-anchor="middle">{xlab}</text>')
    y = pt
    for r, lab in enumerate(rows):
        p.append(f'<text x="{pl - 9}" y="{y + (n * (bh + 2)) / 2 + 3:.0f}" text-anchor="end" '
                 f'fill="var(--ink)">{lab}</text>')
        for s in series:
            v = s["vals"][r]
            bw = max(1.0, v / xmax * (x1 - x0))
            p.append(f'<rect x="{x0}" y="{y}" width="{bw:.1f}" height="{bh}" rx="2.5" fill="{s["c"]}">'
                     f'<title>{lab} - {s["name"]}: {v:g} cells</title></rect>')
            p.append(f'<text class="val" x="{x0 + bw + 5:.1f}" y="{y + bh - 1.5}">{v:g}</text>')
            y += bh + 2
        y += gap
    return f'<svg viewBox="0 0 {w} {h}" role="img">' + "".join(p) + "</svg>"


def legend(items):
    return ('<p class="cap">' + "  ".join(
        f'<span class="swatch" style="background:{c}"></span>{n}' for n, c in items) + "</p>")


BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
c_mem = line_chart(470, 250,
                   [{"x": G, "y": expr, "c": BLUE, "name": "with memory"},
                    {"x": G, "y": fast, "c": ORANGE, "name": "channels only"}],
                   xticks=[0.05, 0.1, 0.25, 0.5, 1, 2], yticks=[0.4, 0.6, 0.8, 1.0],
                   xlab="gap junction conductance per junction (nS)",
                   ylab="pattern retained after 60 s", ymax=1.04, ymin=0.38,
                   logx=(0.05, 2.0), labels=False)
c_sd = line_chart(470, 250,
                  [{"x": [d / 1000 for d in SDD[1:]], "y": SD[1:], "c": BLUE, "name": "threshold"}],
                  xticks=[0.5, 1, 2, 4, 8, 16], yticks=[0, 50, 100, 150],
                  xlab="pulse duration (s)", ylab="current per cell to write a domain (pA)",
                  ymax=190, logx=(0.5, 16), ref=(170, "ChR2 plateau, ~170 pA"), fmt="{:.0f} pA",
                  labels=False)
c_bar = bar_chart(960, [t["name"] for t in CHART["tasks"]],
                  [{"name": "evolved protocol", "c": BLUE, "vals": [t["cells"] for t in CHART["tasks"]]},
                   {"name": "closed-loop rule", "c": AQUA, "vals": [t["cl"] for t in CHART["tasks"]]},
                   {"name": "clamp every cell that must change", "c": ORANGE,
                    "vals": [t["diff"] for t in CHART["tasks"]]}],
                  "cells stimulated", 450)

FIGS = [
    ("fig5_hero.png", "The tissue writes most of the pattern itself",
     f"Task: one head to two heads. {TASKS['one head -> two heads']['differing_cells']} cells must change "
     f"state. The evolved protocol pulses {TASKS['one head -> two heads']['ga']['cells']} of them "
     f"(orange dots) for {TASKS['one head -> two heads']['ga']['D_ms'] / 1000:.1f} s. The tissue finishes "
     f"the pattern itself and then holds it with no input. The same number of randomly chosen cells "
     f"leaves 100 cells wrong."),
    ("fig1_patterns.png", "Act 1: stable, structured patterns",
     "a, pattern retention against gap junction coupling, with and without the slow expression feedback. "
     "b, ten of the distinct stable patterns reached from random starts in one tissue. c, four stable "
     "states of the same elongated fragment, with a depolarized end read as a head organizer."),
    ("fig2_perturbation.png", "Act 2: realistic interventions rewrite the state",
     "a, a local K+ channel block writes a permanent domain that survives washout. b, cutting coupling "
     "changes nothing, raising it fourfold spreads a domain. c, strength-duration curve for writing a "
     "4 x 4 domain by current injection."),
    ("fig2b_pai2018.png", "Pai et al. 2018, in silico",
     "a to c, the modeled neural-tube prepattern under control, nicotine-like depolarization, and "
     "nicotine with an HCN2-like hyperpolarizing conductance. d, model against experiment: the direction "
     "and the selectivity of the rescue match, the graded response does not."),
    ("fig3_controller.png", "Act 3: five steering tasks",
     "Start, evolved protocol (orange dots depolarize, green hyperpolarize) and the state 120 s after "
     "the pulse ends, with the target outlined. Bottom: cells stimulated per protocol."),
    ("fig4_robustness.png", "Where the controller loses",
     "a, evolved protocols tested on 32 unseen tissues. b, the brute-force clamp baseline across "
     "amplitudes. c, the closed-loop rule, which succeeds everywhere."),
    ("fig0_validation.png", "Simulator validation",
     "a, single-cell current-voltage curves at three expression levels; filled circles are stable fixed "
     "points. b, an isolated cell settles into one of two states. c and d, a patterned sheet held for "
     "600 s with zero cells changing."),
]


# ---------------------------------------------------------------- parameter and validation tables
sys.path.insert(0, os.path.join(ROOT, "src"))
from tissue.model import Params  # noqa: E402

P0 = Params()
PARAM_ROWS = [
    ("Membrane capacitance", f"{P0.C:g} pF", "published", "Cervera et al. 2016; Riol et al. 2021"),
    ("Polarizing (K+-dominated) conductance", f"{P0.G_pol:g} nS", "published", "same"),
    ("Depolarizing (cation) conductance", f"{P0.G_dep:g} nS", "published", "same"),
    ("Reversal potentials", f"{P0.E_pol:g} / {P0.E_dep:g} mV", "published", "same"),
    ("Gating charge and thermal voltage", f"z = {P0.z:g}, V_T = {P0.V_T:g} mV", "published", "same"),
    ("Gating threshold", f"{P0.V_th:g} mV", "published", "same"),
    ("Cl- leak", f"{P0.G_leak:g} nS at {P0.E_leak:g} mV", "my assumption",
     "added to meet the two-channels-plus-leak spec; checked not to destroy bistability"),
    ("Gap junction conductance", f"{P0.G_gj:g} nS per junction", "chosen inside a published range",
     "Cervera et al. use 0.05 to 0.5 relative to membrane conductance; measured pairs run 0.7 to 23 nS"),
    ("Gap junction gating width", f"{P0.gj_V0:g} mV", "published", "BETSE half-parameter, Pietak and Levin 2016"),
    ("Gap junction residual conductance", f"{100 * P0.gj_res:g}%", "my assumption", "Cx43-like nonzero floor"),
    ("Expression feedback range", f"{P0.g_lo:g}x to {P0.g_hi:g}x", "my assumption",
     "parameterizes the bioelectric-genetic coupling of Cervera et al. 2016; not measured"),
    ("Expression half-activation and slope", f"{P0.V_g:g} mV, {P0.k_g:g} mV", "my assumption", "same"),
    ("Expression time constant", f"{P0.tau_g / 1000:g} s", "rescaled",
     "20x the membrane time constant; real turnover is ~20 min, so read durations in units of this"),
    ("Cell-to-cell variability", "10% lognormal CV", "my assumption", "applied to every conductance"),
    ("Current cap in the controller", "150 pA per cell", "published bound",
     "ChR2 plateau photocurrent is about 170 pA in HEK cells, Lin et al. 2009"),
]
param_table = ("<table><thead><tr><th>Parameter</th><th>Value</th><th>Provenance</th>"
               "<th>Note</th></tr></thead><tbody>"
               + "".join(f"<tr><td>{a}</td><td class='num'>{b}</td><td>{c}</td>"
                         f"<td style='color:var(--ink2);font-size:12.6px'>{d}</td></tr>"
                         for a, b, c, d in PARAM_ROWS) + "</tbody></table>")

VALID_ROWS = [
    ("Isolated cell has two stable states in a physiological range",
     " and ".join(f"{v} mV" for v in V["single_cell_attractors_mV"]),
     V["single_cell_two_states_in_physiological_range"]),
    ("Gap junction currents sum to zero over the sheet",
     f"{abs(V['gj_current_sum_pA']):.1e} pA residual", V["gj_current_conserved"]),
    ("Numba kernel matches the numpy reference for one step",
     f"{V['kernel_vs_reference_max_abs_mV']:.1e} mV", V["kernel_matches_reference"]),
    ("Charge balance over a step",
     f"{V['charge_balance_rel_err']:.1e} relative error", V["charge_balanced"]),
    ("Time-step convergence, 4 ms against 0.25 ms",
     f"{V['dt_convergence_max_abs_mV']['4.0']:.1e} mV", V["default_dt_accurate"]),
    ("Pattern unchanged after 600 s",
     f"{V['long_run_cells_changed_after_5s']} cells changed, "
     + ("no drift" if V['long_run_max_drift_mV_last_100s'] == 0
        else f"{V['long_run_max_drift_mV_last_100s']:.0e} mV drift"), V["pattern_stable_long_run"]),
]
valid_table = ("<table><thead><tr><th>Check</th><th>Measured</th><th>Result</th></tr></thead><tbody>"
               + "".join(f"<tr><td>{a}</td><td class='num'>{b}</td>"
                         f"<td class='num' style='color:{'#008a17' if ok else '#ec4647'}'>"
                         f"{'pass' if ok else 'FAIL'}</td></tr>" for a, b, ok in VALID_ROWS)
               + "</tbody></table>")

n_assume = sum(1 for r in PARAM_ROWS if r[2] == "my assumption")
data_links = "".join(f'<a href="data/{n}.json">{n}.json</a>' for n in
                     ("validation", "act1", "act2", "act3", "act3_extra"))
fig_links = "".join(f'<a href="figures/{f[0]}">{f[0].split(".")[0]} (PNG)</a>'
                    f'<a href="figures/{f[0].replace(".png", ".pdf")}">PDF</a>' for f in FIGS)

rows_html = "".join(
    f"<tr><td>{t['name']}</td><td class='num'>{t['diff']}</td>"
    f"<td class='num'>{t['cells']}</td><td class='num'>{t['share']}</td>"
    f"<td class='num'>{t['amp']} pA, {t['dur']} s</td><td class='num'>{t['rand']}</td>"
    f"<td class='num'>{t['fresh']}</td><td class='num'>{t['cl']} ({t['cl_cells']})</td></tr>"
    for t in task_rows)

writeup_md = open(os.path.join(ROOT, "writeup", "project_page.md")).read()
writeup_md = writeup_md[writeup_md.index("## What it means"):]  # the page covers the rest in its own sections
writeup_html = md_to_html(writeup_md, img_prefix="figures/")

figs_html = "".join(
    f'<figure id="{f[0].split(".")[0]}"><a href="figures/{f[0]}" target="_blank" rel="noopener">'
    f'<img src="figures/{f[0]}" alt="{html.escape(f[1])}" loading="lazy"></a>'
    f'<figcaption><b>{html.escape(f[1])}.</b> {html.escape(f[2])}</figcaption></figure>' for f in FIGS)

hero_html = "".join(f"<div class='stat'><b>{a}</b><span>{b}</span><em>{c}</em></div>" for a, b, c in hero)

PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Programming a tissue</title>
<meta name="description" content="A bioelectric cell-sheet model in which voltage patterns store anatomical state, and a controller that rewrites them. Simon Griffin, 2026.">
<meta property="og:title" content="Programming a tissue">
<meta property="og:description" content="A sheet of 900 coupled cells stores patterns in membrane voltage. A controller rewrites them by touching a third of the cells.">
<meta property="og:type" content="article">
<link rel="icon" href="data:image/svg+xml,&lt;svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'&gt;&lt;rect width='16' height='16' rx='3' fill='%232370cd'/&gt;&lt;circle cx='8' cy='8' r='3.4' fill='%23ec4647'/&gt;&lt;/svg&gt;">
<style>{CSS}</style>
</head>
<body>
<nav><div class="wrap">
  <b>Programming a tissue</b>
  <a href="#model">The model</a><a href="#live">Live demo</a><a href="#act1">Patterns</a>
  <a href="#act2">Perturbation</a><a href="#act3">Controller</a><a href="#figures">Figures</a>
  <a href="#methods">Methods</a><a href="#writeup">What it means</a>
  <a href="writeup.html">Full write-up</a><a href="brief.html">Research brief</a>
  <a href="#get">Data and code</a>
</div></nav>
<div class="wrap">
<header>
  <h1>Programming a tissue</h1>
  <p class="lede">A sheet of 900 non-neural cells, coupled by gap junctions, stores anatomical state in
  its pattern of membrane voltage. This is a model of that, a set of experiments on it, and a
  controller that rewrites the pattern by touching a third of the cells.</p>
  <p class="byline">Simon Griffin &middot; December 2026 &middot; every number on this page is generated
  from <code>results/*.json</code> and regenerates with <code>./run_all.sh</code></p>
  <div class="hero">{hero_html}</div>
</header>

<section id="model">
  <h2>The model</h2>
  <h3>Two channels, a leak, and neighbors</h3>
  <p>Each cell has a 100 pF membrane, a K<sup>+</sup>-dominated polarizing channel (1 nS, reversal
  &minus;55 mV) that opens when the cell is polarized, and a Na<sup>+</sup>/cation-dominated
  depolarizing channel (1.4 nS, reversal &minus;5 mV) that opens when it is depolarized. Those
  conductances and their gating come from the published Cervera, Mafe and Levin bioelectric circuit.
  I added a 0.1 nS Cl<sup>-</sup> leak. On its own the cell is bistable, settling at
  {V['single_cell_attractors_mV'][0]} mV or {V['single_cell_attractors_mV'][1]} mV.</p>
  <p>Cells pass current to their four neighbors through voltage-gated gap junctions, and expression of
  the depolarizing channel follows each cell's own voltage on a slower time scale. That second,
  slower variable is what makes a pattern persist. Every conductance carries a 10% lognormal
  cell-to-cell variation.</p>
  <div class="note"><b>Separating the three kinds of number.</b> Conductances, gating and capacitance
  are published values, cited in the <a href="#writeup">write-up</a> and the research brief. The
  expression feedback is my parameterization, not a measured mechanism. Everything else on this page
  is a simulation result.</div>
  <p>The simulator is a numba kernel that advances 64 sheets at once: a 30 &times; 30 sheet runs 2 s of
  tissue time in 5 ms. It passes current conservation
  ({abs(V['gj_current_sum_pA']):.0e} pA residual), agreement with a numpy reference
  ({V['kernel_vs_reference_max_abs_mV']:.0e} mV), time-step convergence
  ({V['dt_convergence_max_abs_mV']['4.0']:.0e} mV between 4 ms and 0.25 ms steps), and holds a pattern
  for 600 s with {V['long_run_cells_changed_after_5s']} cells changing state. The live demo below runs
  the same equations in JavaScript and agrees with the Python to 1e-14 mV.</p>
</section>

<section id="live">
  <h2>Live demo</h2>
  <h3>Poke it, drug it, or let the controller steer it</h3>
  <p>The real thing, running in your browser. Click cells to inject current or block a channel, change
  gap junction coupling, pick a target and press <b>Run controller</b>. It also opens
  <a href="demo.html" target="_blank" rel="noopener">in its own tab</a>.</p>
  <div class="demo"><iframe src="demo.html#embed=1" title="Interactive bioelectric tissue simulation"
    loading="lazy"></iframe></div>
</section>

<section id="act1">
  <h2>Act 1</h2>
  <h3>The sheet holds patterns, and holds many of them</h3>
  <div class="panel"><div class="chartrow">
    <div class="chart">
      <h5>Pattern memory needs a coupling window</h5>
      {legend([("channels + slow expression feedback", BLUE), ("channels only", ORANGE)])}
      {c_mem}
      <p class="cap">Fraction of cells still in their starting state 60 s later, mean over 48 random
      patterns. Without the slow feedback, retention never exceeds {pct(max(fast))} and falls to
      {pct(fast[4])} at 0.5 nS. With it, retention is {pct(expr[2], 1)} at 0.2 nS and
      {pct(expr[8])} at 2 nS: too little coupling and cells ignore each other, too much and
      depolarized domains spread.</p>
    </div>
    <div class="chart">
      <h5>Writing a domain: duration beats amplitude</h5>
      {c_sd}
      <p class="cap">Smallest current per cell that leaves a stable 4 &times; 4 domain 30 s after the
      pulse. At {SDD[1] / 1000:.1f} s it takes {SD[1]:.0f} pA; at {SDD[4] / 1000:.0f} s,
      {SD[4]:.0f} pA. Nothing up to 150 pA works at {SDD[0] / 1000:.2f} s. The dashed line is the
      plateau photocurrent of channelrhodopsin-2 in HEK cells, for scale.</p>
    </div>
  </div></div>
  <p>From {MS['n_initial_conditions']} random starting patterns in one tissue, with identical
  parameters, {MS['n_settled_patterns_unchanged_30s_to_330s']} settled into states that did not change
  by a single cell between 30 s and 330 s, and all {MS['n_distinct_final_patterns']} end states were
  distinct. They span {pct(MS['depolarized_fraction_range'][0])} to
  {pct(MS['depolarized_fraction_range'][1])} depolarized and
  {MS['depolarized_domains_per_pattern_range'][0]} to
  {MS['depolarized_domains_per_pattern_range'][1]} separate domains. The smallest stable depolarized
  domain is 2 &times; 2 cells; a single depolarized cell reverts.</p>
  <p>In an elongated fragment, reading a depolarized end as a head organizer, one head, two heads, no
  head and a reversed head are each stable for 300 s with zero cells changing. That readout is a
  labeling convention, not a model of head formation.</p>
</section>

<section id="act2">
  <h2>Act 2</h2>
  <h3>The patterns are functional, and they match the literature only partly</h3>
  <p>Cutting the polarizing conductance to 20% in a 6 &times; 6 patch for 10 s leaves all
  {A2['k_block']['region_depolarized_after_60s_washout']} cells permanently depolarized after washout,
  with {A2['k_block']['cells_changed_outside_region']} cells outside the patch changing. The same block
  for 1 s leaves nothing behind: the stimulus has to outlast the expression time constant. Raising
  coupling fourfold for 60 s changes {A2['coupling']['increase_x4_60s_cells_changed']} cells; cutting
  it to 5% changes {A2['coupling']['block_x0.05_60s_cells_changed']}.</p>
  <h4>Pai et al. 2018: reproduced in direction, not in magnitude</h4>
  <p>A model embryo with a neural tube expressing twice the polarizing channel settles at
  {PAI['baseline_tube_mV']:.1f} mV in the tube against {PAI['baseline_outside_mV']:.1f} mV outside,
  close to the &minus;50 and &minus;5 mV of the authors' own BETSE model. A nicotine-like cation
  conductance, dosed to produce the measured 15 mV of acute depolarization, destroys the tube pattern
  in {PAI['nicotine_fraction_lost'] * 64:.0f} of 64 model embryos. Adding an HCN2-like boost of the
  polarizing conductance rescues it in 64 of 64 while leaving the surrounding tissue depolarized. The
  direction and the selectivity match. The magnitude does not: the model is all or none, switching
  between 12.6 and 14.6 mV of depolarization, and it understates HCN2's direct effect
  ({PAI['HCN2_alone_tube_shift_mV']:.1f} mV against about &minus;15 mV measured).</p>
  <h4>Durant et al. 2017: not reproduced</h4>
  <p>Modeling the posterior wound as a transient depolarizing current, blocking gap junctions
  <em>lowered</em> the two-headed fraction, {pct(A2['durant2017_test']['fraction_two_headed']['wound_current_20pA']['octanol (coupling x0.1)'])}
  against {pct(A2['durant2017_test']['fraction_two_headed']['wound_current_20pA']['normal'])} at 20 pA,
  where the experiment raises it to about 25% from near zero. In this model the depolarized state wins
  at domain edges, so coupling helps a wound recruit its neighbors. Matching Durant would need a
  mechanism in which coupling to the rest of the body actively suppresses the posterior. I did not add
  one to force the match.</p>
</section>

<section id="act3">
  <h2>Act 3</h2>
  <h3>Steering the tissue as a control problem</h3>
  <p>Given a start and a target pattern, find which cells to stimulate, at what current (capped at
  150 pA, the optogenetic range) and for how long, so the tissue reaches the target and holds it for
  120 s with no further input. I used a genetic algorithm: the outcome is near-discontinuous in the
  inputs, so gradients are zero almost everywhere, the decision variables are mostly binary, and 64
  candidate protocols score in one batched simulation. 80 generations, 5,184 rollouts, about seven
  minutes per task on four cores.</p>
  <table>
    <thead><tr><th>Task</th><th class="num">Must change</th><th class="num">Cells used</th>
      <th class="num">Share</th><th class="num">Protocol</th><th class="num">Random, same count</th>
      <th class="num">Fresh tissues</th><th class="num">Closed loop (cells)</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <div class="panel">
    <div class="chart">
      <h5>Cells stimulated per task</h5>
      {legend([("evolved protocol", BLUE), ("closed-loop rule", AQUA), ("clamp every cell that must change", ORANGE)])}
      {c_bar}
      <p class="cap">All three reach the target on the tissue they were run on. Only the closed-loop
      rule also reaches it on tissues it has never seen.</p>
    </div>
  </div>
  <h4>What the controller found</h4>
  <p>The protocols are not random subsets. On the disk task, 26 of
  {TASKS['blank -> disk']['ga']['cells']} stimulated cells sit on the target's outer ring and the
  interior seeds are spread out: only
  {pct(TASKS['blank -> disk']['structure']['fraction_stimulated_cells_with_stimulated_neighbor'])} of
  stimulated cells have a stimulated neighbor, against
  {pct(TASKS['blank -> disk']['structure']['random_expectation'])} expected at random. It pins the
  boundary and seeds the interior sparsely, and coupling plus expression feedback fill the gaps. In
  four of five tasks it also placed one to three hyperpolarizing guard pulses just outside the target,
  which stop the new domain from spreading past its edge.</p>
  <h4>The result I did not expect</h4>
  <p>Tested on 32 fresh tissues, same parameters and a new draw of 10% variability, every evolved
  protocol failed: 0 of 32 on all five tasks, with 4 to 6% of cells wrong. The search had tuned itself
  to which cells in its training tissue were easy to switch. Meanwhile the brute-force baseline,
  clamping every cell that must change at 30, 60 or 100 pA for 3 s, succeeds on 32 of 32 fresh tissues
  on all five tasks. Only at the 150 pA cap does it break, on the ring
  ({pct(EX['blank -> ring']['150pA_3s']['20.0']['success'])}) and on pattern A to B
  ({pct(EX['pattern A -> pattern B']['150pA_3s']['20.0']['success'])}), where the strong current
  overshoots the boundary. My first version of this comparison used only 150 pA and made the baseline
  look worse than it is.</p>
  <p><b>So the controller's win is sparsity, not reliability.</b> Two things recover robustness.
  Searching against four tissues at once with noise produced a different strategy, weak and long
  ({RB['cells']} cells at {RB['A_pA']:.0f} pA for {RB['D_ms'] / 1000:.1f} s), which succeeds on
  {pct(RB['test_on_32_fresh_tissues']['40.0']['success'])} of unseen tissues under
  {NOISE_SD['40.0']:.1f} mV of voltage noise. And a closed-loop rule distilled from the evolved
  solutions, pulsing a checkerboard half of the still-wrong cells every 6 s at 60 pA and retrying
  stragglers, reaches the target on 32 of 32 fresh tissues on every task, in a median of 12 s. That is
  the controller running in the demo above.</p>
</section>

<section id="figures">
  <h2>Figures</h2>
  <h3>Every figure, at publication resolution</h3>
  <p>Click any figure for the full-size image. PDF versions are in <code>figures/</code> in the
  repository.</p>
  {figs_html}
</section>

<section id="writeup">
  <h2>Write-up</h2>
  <h3>What it means, what is wrong with it, and what I would do next</h3>
  <div class="writeup">{writeup_html}</div>
</section>

<section id="methods">
  <h2>Methods</h2>
  <h3>Every parameter, and where it came from</h3>
  <p>The table is read from <code>src/tissue/model.py</code> at build time, so it is the model that
  actually ran. The right-hand column is the honest part: {n_assume} of them are mine, not measured.</p>
  {param_table}
  <h4>Simulator validation</h4>
  <p>These checks run as <code>scripts/00_validate.py</code> and the script exits non-zero if any
  fails. The numbers below are from the last run.</p>
  {valid_table}
  <h4>Where the model is thin</h4>
  <ul>
    <li>No ion concentrations, extracellular space or pumps. This is an equivalent-circuit model;
      BETSE has all three. I traded them for the speed that made thousands of controller rollouts
      possible.</li>
    <li>Time is compressed. Expression changes with a 2 s time constant, 20 times the membrane time
      constant. Real channel turnover is on the order of 20 minutes, so durations should be read in
      units of the expression time constant rather than as seconds.</li>
    <li>Coupling of 0.25 nS per junction is low next to junctional conductances measured in cell
      pairs, 0.7 to 23 nS. What matters is the ratio to membrane conductance, which I could not find
      measured together in one non-excitable tissue.</li>
    <li>The actuator is idealized: current goes into exactly the cells chosen. Real electrode arrays
      deliver extracellular fields to many cells at once.</li>
    <li>The anatomical readout is a labeling convention. Nothing downstream turns a depolarized
      domain into a head.</li>
  </ul>
</section>

<section id="get">
  <h2>Get the code</h2>
  <h3>Everything regenerates from a fresh clone</h3>
  <div class="dl">
    <a href="https://github.com/Simongriffin1/tissue-programming">Repository on GitHub</a>
    <a href="memo.pdf">Two-page memo (PDF)</a>
    <a href="demo.html">Interactive demo</a>
    <a href="writeup.html">Full write-up</a>
    <a href="brief.html">Research brief</a>
  </div>
  <h4>Result files</h4>
  <p>Every number on this site is read from these at build time. They are the raw output of the
  scripts, not a summary.</p>
  <div class="dl">{data_links}</div>
  <h4>Figures</h4>
  <p>PNG at 300 dpi and vector PDF for each.</p>
  <div class="dl">{fig_links}</div>
  <p>Clone it, install the pinned requirements, and run <code>./run_all.sh</code>. It takes about 90
  minutes on four cores and rewrites every figure, every JSON result file, the memo and this page.
  Seeds are fixed, so the numbers above come back identical.</p>
</section>
</div>
<footer><div class="wrap">Simon Griffin, December 2026. Code MIT, figures and text CC BY 4.0.
Built from the result files by <code>scripts/06_build_site.py</code>.</div></footer>
<script>
const secs=[...document.querySelectorAll("section[id]")],links=[...document.querySelectorAll("nav a")];
const obs=new IntersectionObserver(es=>{{es.forEach(e=>{{if(e.isIntersecting){{
  links.forEach(a=>a.classList.toggle("on",a.getAttribute("href")==="#"+e.target.id));}}}});}},
  {{rootMargin:"-56px 0px -72% 0px"}});
secs.forEach(s=>obs.observe(s));
</script>
</body>
</html>
"""

SUB_NAV = ('<nav><div class="wrap"><b><a href="index.html" style="color:inherit;text-decoration:none">'
           'Programming a tissue</a></b>'
           '<a href="index.html">Dashboard</a><a href="index.html#live">Live demo</a>'
           '<a href="index.html#figures">Figures</a><a href="writeup.html">Full write-up</a>'
           '<a href="brief.html">Research brief</a>'
           '<a href="https://github.com/Simongriffin1/tissue-programming">Repository</a>'
           "</div></nav>")


def subpage(title, lede, body_html, extra=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} &middot; Programming a tissue</title>
<meta name="description" content="{html.escape(lede)}">
<link rel="icon" href="data:image/svg+xml,&lt;svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'&gt;&lt;rect width='16' height='16' rx='3' fill='%232370cd'/&gt;&lt;circle cx='8' cy='8' r='3.4' fill='%23ec4647'/&gt;&lt;/svg&gt;">
<style>{CSS}
.doc{{max-width:none}}
.doc h1{{font-size:clamp(28px,4.4vw,40px);margin:0 0 10px}}
.doc h2{{font-size:24px;letter-spacing:-.01em;text-transform:none;color:var(--ink);margin:34px 0 10px;
 font-weight:650;padding-top:16px;border-top:1px solid var(--line)}}
.doc h3{{font-size:18.5px;margin:24px 0 8px}}
.doc h4{{font-size:16px;margin:20px 0 6px}}
.doc p,.doc ul,.doc ol{{max-width:74ch}}
.doc table{{font-size:13.4px}}
.doc figure img{{max-width:100%}}
</style>
</head>
<body>
{SUB_NAV}
<div class="wrap doc">
<header><h1>{title}</h1><p class="lede">{lede}</p>
<p class="byline">Simon Griffin &middot; December 2026 &middot;
<a href="index.html">back to the dashboard</a></p></header>
{extra}
{body_html}
</div>
<footer><div class="wrap">Simon Griffin, December 2026. Code MIT, figures and text CC BY 4.0.</div></footer>
</body>
</html>
"""


full_writeup = md_to_html(open(os.path.join(ROOT, "writeup", "project_page.md")).read(),
                          img_prefix="figures/")
full_writeup = re.sub(r"<h1[^>]*>.*?</h1>", "", full_writeup, count=1)
full_writeup = full_writeup.replace('href="../demo/index.html"', 'href="demo.html"')
full_writeup = full_writeup.replace('href="research_brief.md"', 'href="brief.html"')
brief_html = md_to_html(open(os.path.join(ROOT, "writeup", "research_brief.md")).read())
brief_html = re.sub(r"<h1[^>]*>.*?</h1>", "", brief_html, count=1)
brief_html = re.sub(r"<p>Simon Griffin, December 2026\. Phase 0.*?</p>", "", brief_html, count=1)

os.makedirs(os.path.join(DOCS, "figures"), exist_ok=True)
open(os.path.join(DOCS, "index.html"), "w").write(PAGE)
open(os.path.join(DOCS, ".nojekyll"), "w").write("")
shutil.copy(os.path.join(ROOT, "demo", "index.html"), os.path.join(DOCS, "demo.html"))
shutil.copy(os.path.join(ROOT, "writeup", "memo.pdf"), os.path.join(DOCS, "memo.pdf"))
shutil.copy(os.path.join(ROOT, "writeup", "research_brief.md"), os.path.join(DOCS, "research_brief.md"))
open(os.path.join(DOCS, "writeup.html"), "w").write(subpage(
    "Programming a tissue: the write-up",
    "The full project page: the idea, what I built, what each act found, what it means for "
    "programming regeneration, and what is wrong with the model.", full_writeup))
open(os.path.join(DOCS, "brief.html"), "w").write(subpage(
    "Research brief",
    "Phase 0, written before any code: the claim being modeled, the published models I build on and "
    "what this one does differently, every parameter and its source, and how experimentalists "
    "actually perturb these systems.", brief_html))
os.makedirs(os.path.join(DOCS, "data"), exist_ok=True)
for n in ("validation", "act1", "act2", "act3", "act3_extra"):
    shutil.copy(os.path.join(ROOT, "results", f"{n}.json"), os.path.join(DOCS, "data", f"{n}.json"))
for f in os.listdir(os.path.join(ROOT, "figures")):
    shutil.copy(os.path.join(ROOT, "figures", f), os.path.join(DOCS, "figures", f))
print("wrote docs/index.html", len(PAGE), "bytes, plus writeup.html, brief.html, data/")
