"""Builds the two-page PDF memo from results/*.json. Output: writeup/memo.pdf"""
import json
import os
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)

ROOT = os.path.join(os.path.dirname(__file__), "..")
A1 = json.load(open(os.path.join(ROOT, "results", "act1.json")))
A2 = json.load(open(os.path.join(ROOT, "results", "act2.json")))
A3 = json.load(open(os.path.join(ROOT, "results", "act3.json")))
EX = json.load(open(os.path.join(ROOT, "results", "act3_extra.json")))

INK = colors.HexColor("#191919")
INK2 = colors.HexColor("#5f5f5f")
RULE = colors.HexColor("#c9c4b8")
ACC = colors.HexColor("#1b64be")
ss = getSampleStyleSheet()


def S(name, **kw):
    base = dict(parent=ss["BodyText"], fontName="Helvetica", fontSize=8.3, leading=10.6,
                textColor=INK, spaceAfter=4, alignment=TA_JUSTIFY)
    base.update(kw)
    return ParagraphStyle(name, **base)


body = S("body")
small = S("small", fontSize=7.1, leading=8.8, textColor=INK2)
h1 = S("h1", fontName="Helvetica-Bold", fontSize=15, leading=17, spaceAfter=1, alignment=0)
sub = S("sub", fontSize=8.6, leading=11, textColor=INK2, spaceAfter=7, alignment=0)
h2 = S("h2", fontName="Helvetica-Bold", fontSize=9.2, leading=11, spaceBefore=7, spaceAfter=3,
       textColor=ACC, alignment=0)
bullet = S("bullet", leftIndent=9, bulletIndent=1, spaceAfter=2.5)

doc = BaseDocTemplate(os.path.join(ROOT, "writeup", "memo.pdf"), pagesize=LETTER,
                      leftMargin=0.62 * inch, rightMargin=0.62 * inch,
                      topMargin=0.5 * inch, bottomMargin=0.45 * inch,
                      title="Programming a tissue", author="Simon Griffin")
FW = doc.width
col_w = (FW - 0.22 * inch) / 2


def footer(canvas, d):
    canvas.saveState()
    canvas.setStrokeColor(RULE); canvas.setLineWidth(0.5)
    canvas.line(d.leftMargin, 0.42 * inch, d.leftMargin + FW, 0.42 * inch)
    canvas.setFont("Helvetica", 6.6); canvas.setFillColor(INK2)
    canvas.drawString(d.leftMargin, 0.3 * inch,
                      "Simon Griffin  .  December 2026  .  code, figures and the interactive demo are in the tissue-programming repository")
    canvas.drawRightString(d.leftMargin + FW, 0.3 * inch, f"page {d.page} of 2")
    canvas.restoreState()


doc.addPageTemplates([PageTemplate(
    id="two", frames=[Frame(doc.leftMargin, doc.bottomMargin, col_w, doc.height, id="l",
                            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
                      Frame(doc.leftMargin + col_w + 0.22 * inch, doc.bottomMargin, col_w, doc.height,
                            id="r", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
    onPage=footer)])

F = []
F.append(Paragraph("Programming a tissue", h1))
F.append(Paragraph("A bioelectric cell sheet that stores anatomical patterns in membrane voltage, "
                   "and a controller that rewrites them. Simon Griffin, December 2026.", sub))

F.append(Paragraph("The question", h2))
F.append(Paragraph(
    "Non-neural cells hold a resting membrane voltage and share current with their neighbors through "
    "gap junctions, so a tissue has a spatial voltage map. That map is instructive for anatomy: a 48 h "
    "gap junction block leaves about 25% of planarian fragments regenerating two heads, permanently and "
    "with no genomic change (Durant 2017), and depolarizing the frog neural plate disrupts brain "
    "patterning in 55 to 60% of embryos, which misexpressing the HCN2 channel rescues to about 6% "
    "(Pai 2018). If anatomy is partly written in voltage, regeneration is partly a writing problem. "
    "I asked what the smallest realistic input is that moves a tissue from the pattern it has to the "
    "pattern you want, and makes it stay there.", body))

F.append(Paragraph("The model", h2))
F.append(Paragraph(
    "A 30 x 30 sheet. Each cell: 100 pF membrane, a polarizing K+-dominated channel (1 nS, -55 mV) open "
    "when polarized, a depolarizing cation channel (1.4 nS, -5 mV) open when depolarized, both with the "
    "gating of the published Cervera / Mafe / Levin circuit, plus a 0.1 nS Cl- leak (my addition). The "
    "isolated cell is bistable at -51.4 and -7.9 mV. Voltage-gated gap junctions couple each cell to four "
    "neighbors (0.25 nS, 15 mV gating width). Expression of the depolarizing channel follows the cell's "
    "own voltage on a 20x slower time scale, which is my parameterization of the bioelectric-genetic "
    "feedback Cervera and colleagues model. Conductances carry 10% lognormal cell-to-cell variability. "
    "A numba kernel runs 64 sheets at once: 2 s of tissue time in 5 ms.", body))
F.append(Paragraph(
    "Validation: gap junction currents sum to 2e-13 pA, the kernel matches a numpy reference to 4e-15 mV, "
    "4 ms and 0.25 ms steps agree to 1e-5 mV, and a pattern is unchanged after 600 s. The browser demo "
    "runs the same equations and agrees to 1e-14 mV.", small))

F.append(Paragraph("Result 1: pattern memory needs a coupling window", h2))
wf = A1["memory_window"]
gl = A1["memory_window"]["G_gj_nS"]
F.append(Paragraph(
    f"With the fast channel circuit alone, pattern retention after 60 s falls from "
    f"{100 * wf['fast_circuit_only'][0][0]:.0f}% at {gl[0]} nS to {100 * wf['fast_circuit_only'][4][0]:.0f}% at "
    f"{gl[4]} nS: domains creep and merge. Adding the slow expression feedback gives "
    f"{100 * wf['with_expression_feedback'][2][0]:.1f}% retention at {gl[2]} nS, falling to "
    f"{100 * wf['with_expression_feedback'][8][0]:.0f}% at {gl[8]} nS. Too little coupling and cells ignore "
    f"each other; too much and depolarized domains spread. From 256 random starting patterns in one tissue, "
    f"{A1['multistability']['n_settled_patterns_unchanged_30s_to_330s']} settled into states that did not "
    f"change by a single cell between 30 s and 330 s, and all "
    f"{A1['multistability']['n_distinct_final_patterns']} end states were distinct, spanning 15 to 63% "
    f"depolarized and 1 to 21 domains. One head, two heads, no head and a reversed head are each stable for "
    f"300 s in the same fragment.", body))

F.append(Paragraph("Result 2: realistic perturbations rewrite the state", h2))
sd = A2["strength_duration"]["threshold_pA_per_cell"]["normal coupling"]
F.append(Paragraph(
    f"Cutting the polarizing conductance to 20% in a 6 x 6 patch for 10 s leaves all 36 cells permanently "
    f"depolarized after washout, with zero cells outside the patch changing. The same block for 1 s leaves "
    f"nothing: the stimulus has to outlast the expression time constant. Raising coupling fourfold for 60 s "
    f"changes {A2['coupling']['increase_x4_60s_cells_changed']} cells; cutting it to 5% changes none. "
    f"Writing a 4 x 4 domain by current injection needs {sd[1]:.0f} pA per cell at 0.5 s but only "
    f"{sd[4]:.0f} pA at 4 s, well inside the roughly 170 pA plateau photocurrent of channelrhodopsin-2 "
    f"(Lin 2009).", body))

F.append(Image(os.path.join(ROOT, "figures", "fig5_hero.png"), width=col_w, height=col_w * 1608 / 3077))
F.append(Paragraph(
    "The evolved protocol pulses 66 of the 210 cells that must change (orange dots), for 3.1 s. The tissue "
    "finishes the pattern on its own and then holds it with no input. The same number of randomly chosen "
    "cells leaves 100 cells wrong.", small))

F.append(Paragraph("Result 3: comparison with published experiments", h2))
pai = A2["pai2018"]
F.append(Paragraph(
    f"<b>Pai 2018, reproduced in direction.</b> A model embryo with a 6-cell neural tube expressing 2x the "
    f"polarizing channel settles at {pai['baseline_tube_mV']:.1f} mV in the tube and "
    f"{pai['baseline_outside_mV']:.1f} mV outside, close to the -50 and -5 mV of the authors' own BETSE "
    f"model. A nicotine-like cation conductance dosed to give the measured 15 mV acute depolarization "
    f"destroys the tube pattern in 64 of 64 model embryos; adding an HCN2-like 1.5x boost of the polarizing "
    f"conductance rescues it in 64 of 64 while leaving the surrounding tissue depolarized. The direction and "
    f"the selectivity match. The magnitude does not: the model switches all-or-none between 12.6 and 14.6 mV "
    f"of depolarization, and it understates HCN2's direct effect (-0.8 mV against about -15 mV measured).", body))
F.append(Paragraph(
    "<b>Durant 2017, not reproduced.</b> Modeling the posterior wound as a transient depolarizing current, "
    "blocking gap junctions lowered the two-headed fraction (34% against 98% at 20 pA) where the experiment "
    "raises it. In this model the depolarized state wins at domain edges, so coupling helps a wound recruit "
    "neighbors. Matching Durant would need a mechanism in which coupling to the body actively suppresses the "
    "posterior. I did not add one to force the match.", body))

F.append(Paragraph("Result 4: the controller", h2))
F.append(Paragraph(
    "Given a start and a target pattern, find which cells to stimulate, at what current (capped at 150 pA, "
    "the optogenetic range) and for how long, so that the tissue reaches the target and holds it for 120 s "
    "with no further input. I used a genetic algorithm with pruning and repair mutations: the outcome is "
    "near-discontinuous in the inputs, so gradients are zero almost everywhere, the decision variables are "
    "mostly binary, and 64 candidate protocols score in one batched simulation. 80 generations, 5,184 "
    "rollouts, about 7 minutes per task on 4 cores.", body))

rows = [["Task", "Must\nchange", "Evolved protocol", "Share"]]
for name, T in A3["tasks"].items():
    g = T["ga"]
    rows.append([name.replace("->", "to"), str(T["differing_cells"]),
                 f"{g['cells']} cells, {g['A_pA']:.0f} pA, {g['D_ms'] / 1000:.1f} s",
                 f"{100 * g['fraction_of_differing_cells']:.0f}%"])
tb = Table(rows, colWidths=[col_w * 0.33, col_w * 0.13, col_w * 0.38, col_w * 0.13])
tb.setStyle(TableStyle([
    ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 6.8), ("FONT", (0, 1), (-1, -1), "Helvetica", 6.8),
    ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("LINEBELOW", (0, 0), (-1, 0), 0.6, RULE),
    ("LINEBELOW", (0, 1), (-1, -2), 0.25, colors.HexColor("#eae7e0")),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (-1, -1), "CENTER"),
    ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1)]))
F.append(tb)
F.append(Spacer(1, 4))
dsk = A3["tasks"]["blank -> disk"]
F.append(Paragraph(
    f"All five reach the target exactly on the tissue they were optimized for, using 31 to 53% of the cells "
    f"that must change. The same number of randomly chosen cells succeeds in 0 of 64 draws on every task; "
    f"random choice needs about twice as many cells. The solutions are structured: on the disk, 26 of 51 "
    f"stimulated cells sit on the target's outer ring and the interior seeds are spread out "
    f"({100 * dsk['structure']['fraction_stimulated_cells_with_stimulated_neighbor']:.0f}% have a stimulated "
    f"neighbor against {100 * dsk['structure']['random_expectation']:.0f}% expected at random). In 4 of 5 "
    f"tasks the search also placed 1 to 3 hyperpolarizing guard pulses just outside the target, which stop "
    f"the new domain from spreading past its edge.", body))

F.append(Paragraph("Result 5: minimal protocols do not transfer", h2))
rb = A3["robust_search"]
F.append(Paragraph(
    f"Tested on 32 fresh tissues (same parameters, new 10% variability), every evolved protocol failed: 0 of "
    f"32 on all five tasks, 4 to 6% of cells wrong. The search had tuned itself to which cells in its "
    f"training tissue were easy to switch. Meanwhile the brute-force baseline, clamping every cell that must "
    f"change at 30, 60 or 100 pA for 3 s, succeeds on 32 of 32 fresh tissues on all five tasks, with and "
    f"without noise. Only at the 150 pA cap does it break (0 of 32 on the ring), where the strong current "
    f"overshoots the boundary. So the controller's advantage is sparsity, not reliability.", body))
F.append(Paragraph(
    f"Two fixes work. Searching against 4 tissues at once with noise produced a different strategy, weak and "
    f"long ({rb['cells']} cells at {rb['A_pA']:.0f} pA for {rb['D_ms'] / 1000:.1f} s), which succeeds on "
    f"{100 * rb['test_on_32_fresh_tissues']['40.0']['success']:.0f}% of unseen tissues under 2.2 mV of "
    f"voltage noise. And a closed-loop rule distilled from the evolved solutions, pulsing a checkerboard "
    f"half of the still-wrong cells every 6 s at 60 pA and retrying stragglers, reaches the target on 32 of "
    f"32 fresh tissues on every task, in a median of 12 s, touching 52 to 81% of the cells that must change, "
    f"with no model of the specific tissue.", body))

F.append(Paragraph("What transfers to a real tissue", h2))
for t in ("You do not have to set every cell. With memory and coupling, a third to a half of the cells "
          "that must change is enough if you pick them well.",
          "Duration matters more than amplitude. Pulses shorter than about a quarter of the slow "
          "variable's time constant did nothing at any current; four times it, 10 pA per cell sufficed.",
          "Feedback beats foresight. Open-loop optimization did not transfer even between simulated "
          "tissues. The read side of an electrode array matters as much as the write side."):
    F.append(Paragraph(t, bullet, bulletText="•"))

F.append(Paragraph("Limitations", h2))
F.append(Paragraph(
    "The channel conductances, gating and capacitance are published values. The expression feedback that "
    "makes patterns persist is my parameterization, not a measured mechanism, and Act 1 depends on it. "
    "Time is compressed: real channel turnover is on the order of 20 minutes, so durations should be read "
    "in units of the expression time constant. The model has no ion concentrations, extracellular space or "
    "pumps, which BETSE does have; I traded those for the speed that made thousands of controller rollouts "
    "possible. My coupling (0.25 nS per junction) is low against junctional conductances measured in cell "
    "pairs (0.7 to 23 nS, Bukauskas 2002); what matters is the ratio to membrane conductance, which I could "
    "not find measured together in one non-excitable tissue. The anatomical readout is a labeling "
    "convention, not a model of head formation.", body))

F.append(Paragraph("Next experiments", h2))
for t in ("Measure the memory window. Image voltage with DiBAC4(3) in a planarian fragment or Xenopus "
          "explant, apply a gap junction blocker at graded doses, and measure how long a locally induced "
          "voltage change persists. The model predicts persistence rises then falls with coupling.",
          "Measure the strength-duration curve with an optogenetic actuator in a patch. If it flattens at "
          "long pulses as the model's does, the flattening point estimates the memory time constant.",
          "Close the loop before optimizing. Pair voltage imaging with patterned light and run the "
          "checkerboard-and-retry rule. How few cells it ends up touching measures how much the tissue "
          "completes on its own.",
          "Then learn the sparse protocol against the real tissue, or an ensemble wide enough to cover it. "
          "Protocols optimized against one simulated tissue did not transfer to another."):
    F.append(Paragraph(t, bullet, bulletText="•"))

F.append(Spacer(1, 5))
F.append(Paragraph(
    "Sources. Durant et al. 2017, Biophys J 112:2231 (pmc.ncbi.nlm.nih.gov/articles/PMC5443973). "
    "Pai et al. 2018, Nat Commun 9:998 (PMC5843655). Levin 2014, MBoC 25:3835 (PMC4244194). "
    "Cervera et al. 2016, Sci Rep 6:35201. Riol et al. 2021, Cancers 13:5300 (PMC8582473). "
    "Pietak and Levin 2016, Front Bioeng Biotechnol 4:55 (PMC4933718). Lin et al. 2009, Biophys J 96:1803 "
    "(PMC2717302). Bukauskas et al. 2002, PNAS 99:7113 (PMC124537). Chernet et al. 2016, Oncotarget 7:19575 "
    "(PMC4991402). Adams and Levin 2012, Cell Tissue Res (PMC3869965). Manicka and Levin 2019, Sci Rep "
    "9:18612 (PMC6901451). Every number above is in results/*.json and regenerates with ./run_all.sh.",
    small))

doc.build(F)
print("wrote writeup/memo.pdf")
