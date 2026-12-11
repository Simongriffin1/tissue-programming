---
title: "Programming a tissue"
subtitle: "A bioelectric cell sheet that stores patterns in voltage, and a controller that rewrites them"
author: Simon Griffin
date: December 2026
---

# Programming a tissue

**Try it:** [interactive demo](../demo/index.html), one HTML file, runs offline.
**Code:** every number below comes from `results/*.json` and can be regenerated with `./run_all.sh`.

## The idea

Most cells are not neurons, but almost all of them hold a voltage across their membrane. In
non-excitable tissue that voltage does not spike. It sits at a resting value that differs from cell to
cell: quiescent, differentiated cells tend to be strongly polarized, while embryonic, stem and tumor
cells tend to sit closer to zero ([Levin 2014](https://pmc.ncbi.nlm.nih.gov/articles/PMC4244194)).
Neighboring cells share current through gap junctions, so a tissue has a spatial voltage map.

Michael Levin's lab and others have shown that this map is instructive, not just a side effect. Brief
gap junction blockade can leave planarian fragments that regrow two heads, generation after
generation, with no change to their genome
([Durant et al. 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5443973)). Depolarizing the frog
neural plate with nicotine disrupts brain patterning, and forcing it back toward its normal voltage
with the HCN2 channel rescues it
([Pai et al. 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC5843655)).

If anatomy is partly stored as a voltage pattern, then regeneration is partly a writing problem:
what is the smallest, most realistic input that moves a tissue from the pattern it has to the
pattern you want, and makes it stay there? That is a control problem, and I wanted to see what it
looks like in a model that is honest about the biology.

## What I built

A simulator of a 30 x 30 sheet of cells, a set of perturbation experiments, an evolutionary
controller, and a browser demo that runs the same equations.

**Each cell** has a 100 pF membrane and two voltage-gated channels with the conductances and gating
of the published Cervera, Mafe and Levin bioelectric circuit
([Cervera et al. 2016](https://www.nature.com/articles/srep35201);
[Riol et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8582473)): a K+-dominated polarizing
channel (1 nS, reversal -55 mV) that is open when the cell is polarized, and a Na+/cation-dominated
depolarizing channel (1.4 nS, reversal -5 mV) that is open when it is depolarized. I added a 0.1 nS
Cl- leak. On its own this circuit is bistable, with stable states at -51 and -8 mV.

**Cells are coupled** to their four neighbors by gap junctions whose conductance falls when the
voltage difference across them grows, with a 20% residual. The gating width, 15 mV, is BETSE's
([Pietak and Levin 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4933718)).

**Channel expression follows voltage.** Expression of the depolarizing channel rises in depolarized
cells and falls in polarized ones, on a slower time scale. This is the bioelectric-genetic feedback
Cervera and colleagues model, and I explain below why the sheet needs it.

**Cells are not identical.** Every conductance gets a lognormal multiplier with a 10% coefficient of
variation.

The simulator is a numba kernel that runs 64 sheets in parallel. A 30 x 30 sheet advances 2 s of
tissue time in 5 ms. It passes current conservation (gap junction currents sum to 2e-13 pA),
reference-implementation agreement (4e-15 mV), time-step convergence (1e-5 mV between 4 ms and
0.25 ms steps), and holds a pattern for 600 s with zero cells changing state. The browser version
matches the Python version to 1e-14 mV.

Three kinds of numbers appear below, and I try to keep them apart: **published values**, each with a
link, **my assumptions**, labeled as such, and **simulation results**, which is everything else.

## Act 1: the tissue holds patterns

![Act 1](../figures/fig1_patterns.png)

**The channel circuit alone does not hold patterns at realistic coupling.** I seeded 48 random
voltage patterns and asked what fraction of cells were still in their starting state after 60 s
(panel a). With channels only, retention falls from 92% at 0.05 nS of junction conductance to 68% at
the 0.5 nS used in the published model. Domains creep, shrink and merge.

**Adding slow, voltage-dependent expression of the depolarizing channel fixes this.** A depolarized
cell turns its own depolarizing channel up, so it stays depolarized after its neighbors stop pushing.
With that feedback, retention is 100% at 0.05 to 0.1 nS and 99.7% at 0.2 nS, then drops to 83% at
0.5 nS and 47% at 2 nS. So pattern memory needs a coupling window: too little and cells ignore each
other, too much and depolarized domains spread. I use 0.25 nS, inside the range Cervera et al. use
(0.05 to 0.5 relative to the membrane conductance).

**One tissue, many stable states.** From 256 random starting patterns in the same tissue, with the
same parameters, 213 settled into patterns that did not change by a single cell between 30 s and
330 s, and all 256 end states were distinct (panel b). They range from 15% to 63% depolarized and
from 1 to 21 separate domains. The smallest stable depolarized domain is 2 x 2 cells. A single
depolarized cell reverts.

**Different patterns can stand for different anatomies.** In planaria the anterior end is relatively
depolarized (Durant et al. 2017). In a 12 x 36 fragment I read a depolarized end as a "head". One
head, two heads, no head and a reversed head are all stable for 300 s with zero cells changing
(panel c). The readout is a label I chose, not a model of head formation.

## Act 2: the patterns are functional

![Act 2](../figures/fig2_perturbation.png)

**Blocking a K+ channel writes a new, permanent domain.** Cutting the polarizing conductance to 20%
in a 6 x 6 patch for 10 s depolarizes the patch. After washout, all 36 cells stay depolarized and no
cell outside the patch changes (panel a). The same block for 1 s leaves nothing behind: the block has
to last long enough for channel expression to follow the voltage.

**Gap junction coupling is an eraser, not a pen.** Cutting coupling to 5% for 60 s changes zero
cells, because the pattern is held cell by cell. Raising coupling fourfold for 60 s changes 33
cells, as the round domain spreads into a square and the depolarized fraction goes from 21% to 24%
(panel b).

**Writing a domain needs little current if you are patient.** I injected current into a 4 x 4 block
and found the smallest current that leaves a stable domain (panel c). At 0.25 s no current up to
150 pA works. At 0.5 s it takes 95 to 105 pA per cell. At 4 s or longer, 10 pA is enough. For scale,
channelrhodopsin-2 gives a steady photocurrent of roughly 170 pA in HEK cells
([Lin et al. 2009](https://pmc.ncbi.nlm.nih.gov/articles/PMC2717302)). Blocking gap junctions during
the pulse lowers the threshold by at most 10 pA at this coupling.

### Comparison with experiments

![Pai 2018 in silico](../figures/fig2b_pai2018.png)

**Pai et al. 2018, frog brain prepattern: reproduced in direction, not in magnitude.** I built a
24 x 36 "embryo" with a 6-cell-wide neural tube whose cells express twice the polarizing channel.
The tube settles at -52.5 mV and the surroundings at -8.1 mV, close to the -50 and -5 mV of the
authors' own model. I modeled nicotine as an extra ungated cation conductance and set its dose,
0.72 nS, so that the acute depolarization of the tube matches the measured 15 mV. At that dose the
tube pattern is lost in 64 of 64 model embryos. With an HCN2-like boost of the polarizing conductance
(1.5x in every cell) it is lost in 0 of 64, and the surroundings stay depolarized. The experiment
reports major brain defects in 55 to 60% of nicotine-treated embryos and about 6% with HCN2. So the
model gets the direction of both effects and the selectivity of the rescue, but it is all or none
where the biology is graded: the model's threshold sits between 12.6 and 14.6 mV of acute
depolarization, and 15 mV is just past it. It also understates HCN2's direct effect, giving -0.8 mV
in the tube where the experiment measured about -15 mV.

**Durant et al. 2017, octanol and two-headed planaria: not reproduced.** I modeled the posterior
wound as a transient depolarizing current, with and without gap junction block (coupling x0.1). At
20 pA, 98% of normally coupled fragments and 34% of blocked ones ended with two heads. At 15 pA, 14%
versus 0%. The experiment goes the other way: about 25% two-headed with octanol and essentially none
without. In this model coupling helps a wound recruit its neighbors into the depolarized state,
because the depolarized state wins at domain edges. Reproducing Durant would need a mechanism in
which coupling to the rest of the body actively suppresses the posterior, for example long-range
signaling or a polarized state that wins at edges. I did not add one just to get the match.

## Act 3: the controller

The task: given a start pattern and a target pattern, find a stimulation protocol (which cells, what
current, how long) that leaves the tissue in the target and keeps it there with no further input.
Each chosen cell gets depolarizing current if it should end up depolarized and hyperpolarizing
current if it should end up polarized, capped at 150 pA, for 0.5 to 8 s. Success is scored after
120 s of free running, and counts as success if at most 9 of the 900 cells are wrong.

**Why evolutionary search.** Each cell either crosses its switching threshold or it does not, so the
outcome is close to a step function of the inputs. Gradients through a bistable switch are zero
almost everywhere and enormous at the threshold. The decision variables are mostly binary, namely
which cells to touch. And the simulator is cheap enough to score a population of 64 protocols in one
batched call. A genetic algorithm with pruning and repair mutations, seeded with the brute-force
solution, fits that shape. Each task used 80 generations, 5,184 rollouts, about 7 minutes on 4 cores.

![Act 3](../figures/fig3_controller.png)

**Results on the tissue the controller was trained on.** On five tasks the evolved protocols reach
the target exactly and hold it for 120 s:

| Task | Cells that must change | Evolved protocol | Share of those cells | Random cells, same count |
|---|---|---|---|---|
| blank to disk | 156 | 51 cells, 150 pA, 7.0 s | 33% | 0 of 64 succeed |
| blank to ring | 272 | 111 cells, 149 pA, 6.8 s | 41% | 0 of 64 |
| one head to two heads | 210 | 66 cells, 150 pA, 3.1 s | 31% | 0 of 64 |
| two heads to one head | 210 | 92 cells, 150 pA, 8.0 s | 44% | 0 of 64 |
| pattern A to pattern B | 432 | 231 cells, 139 pA, 7.4 s | 53% | 0 of 64 |

Pattern A to B was still improving at generation 80, so 231 is an upper bound. Random subsets of the
cells that must change need roughly twice as many cells to succeed reliably: for the disk, 102 random
cells succeed in 63% of draws, against 51 chosen cells succeeding always.

**What the controller found.** The protocols are not random subsets. For the disk, 26 of 51
stimulated cells sit on the target's outermost ring and the rest are spread through the interior:
24% of stimulated cells have a stimulated neighbor, against 76% expected for random subsets of the
same size. The controller pins the boundary and seeds the interior sparsely, and coupling plus
expression feedback fill in the gaps. In 4 of 5 tasks it also placed 1 to 3 hyperpolarizing guard
pulses on cells just outside the target, which stop the new domain from spreading past its edge.

![Hero](../figures/fig5_hero.png)

### Where the controller loses

Here is the result I did not expect. I tested every evolved protocol on 32 fresh tissues with the
same parameters and a new draw of 10% cell-to-cell variability. **Success was 0 of 32 on every
task**, with 4 to 6% of cells left wrong. The search had tuned itself to which particular cells in
its training tissue were easy to switch, which is overfitting in the ordinary sense.

![Robustness](../figures/fig4_robustness.png)

And the brute-force baseline, run properly, is reliable. Clamping every cell that must change at 30,
60 or 100 pA for 3 s succeeds on 32 of 32 fresh tissues on all five tasks, with and without noise.
Only at the 150 pA cap does it break, on the ring (0 of 32) and on pattern A to B (7 of 32), where
the strong current overshoots and depolarization spreads past the target boundary. My first version
of this comparison used only 150 pA and made the baseline look worse than it is.

So the honest summary is: **the controller's win is sparsity, not reliability.** It reaches targets
with a third to a half of the cells, but only on the tissue it was tuned for.

Two things recover robustness:

1. **Train across tissues.** Searching against 4 tissues at once, with current noise, the controller
   picked a different strategy: 72 cells at 21 pA for 7.8 s, weak and long instead of strong and
   short. On 32 unseen tissues it succeeds 44% of the time without noise and 97% with noise of
   2.2 mV standard deviation. Noise helps because weak pulses leave cells close to threshold and
   fluctuations push the stragglers over.
2. **Close the loop.** The evolved protocols suggested a simple rule: every 6 s, pulse a checkerboard
   half of the cells that are still wrong at 60 pA for 3 s, and retry any cell that stays wrong. On
   all five tasks and all 32 fresh tissues, with and without noise, this reaches the target 32 of 32
   times, in a median of 12 s, touching 52 to 81% of the cells that must change. It uses more cells
   than the tuned open-loop protocols and fewer than brute force, and it needs no model of the
   specific tissue. This is the controller in the demo.

## What it means for programming regeneration

Inside this model, three things carry over to the real problem.

- **You do not have to set every cell.** When a tissue has memory and coupling, a third to a half of
  the cells that need to change is enough, if you pick them well. The rest follow their neighbors.
  Most of the information is in where you stimulate, not how hard.
- **Duration matters more than amplitude.** A state change sticks only if the stimulus lasts long
  enough for the slow variable, here channel expression, to follow the voltage. Pulses shorter than
  about a quarter of that time constant did nothing at any current I allowed, and at four times it,
  10 pA was enough.
- **Feedback beats foresight.** An open-loop protocol optimized for one tissue failed on every other
  tissue. A simple closed-loop rule that reads the voltage map and retries worked every time. For a
  real electrode array that means the read side, voltage imaging or recording, matters as much as
  the write side.

## Limitations

- **The memory mechanism is my assumption.** The channel conductances, gating and capacitance are
  published. The voltage-dependent expression feedback follows Cervera and colleagues' bioelectric-genetic
  coupling, but its parameters, an expression range of 0.3 to 2x with half-activation at -30 mV, are
  chosen, not measured. Without it the sheet does not hold patterns at realistic coupling, so a
  central result of Act 1 rests on a parameter choice I cannot cite.
- **Time is compressed.** Expression changes with a 2 s time constant here, 20 times the membrane
  time constant. Real channel turnover is on the order of 20 minutes (Cervera et al. 2016 use a
  degradation rate of 0.05 per minute). Durations should be read in units of that time constant, not
  as seconds.
- **No ion concentrations, no extracellular space, no pumps.** This is an equivalent-circuit model.
  BETSE has all of these; mine trades them for speed, which is what made thousands of controller
  rollouts possible.
- **The coupling I use, 0.25 nS per junction, is low** next to junctional conductances measured in
  cell pairs, 0.7 to 23 nS in
  [Bukauskas et al. 2002](https://pmc.ncbi.nlm.nih.gov/articles/PMC124537). What matters is coupling
  relative to membrane conductance, and I did not find paired measurements of both in the same
  non-excitable tissue.
- **One literature result matched in direction only, one not at all.** Pai 2018 is all or none in the
  model where the biology is graded. Durant 2017 goes the wrong way.
- **The depolarized state wins at domain edges.** That asymmetry follows from the published circuit
  plus my leak, and it shapes everything downstream: erasing a domain is harder than writing one, and
  coupling helps depolarization spread rather than containing it.
- **The actuator is idealized.** Current goes into exactly the cells chosen. Real electrode arrays
  deliver extracellular fields to many cells at once, and optogenetics needs both expression and
  patterned light.
- **"Anatomy" is a label.** Nothing downstream turns a depolarized domain into a head. The
  anatomical readout is a convention I defined, grounded only in the observation that the planarian
  anterior is relatively depolarized.

## What I would do with a real tissue and a real electrode array

1. **Measure the memory window.** Take a planarian fragment or a Xenopus explant, image voltage with
   a dye such as DiBAC4(3), apply a gap junction blocker at graded doses, and measure how long a
   locally induced voltage change persists. The model predicts a window: persistence should rise then
   fall as coupling increases. That is a two-day experiment and it would falsify or support the whole
   memory mechanism.
2. **Measure the strength-duration curve.** With an optogenetic actuator in a patch of cells, find
   the smallest light dose that leaves a persistent domain at several pulse lengths. If the curve
   flattens at long durations the way the model's does, that is evidence for a slow memory variable,
   and the flattening point estimates its time constant.
3. **Close the loop before optimizing.** Pair voltage imaging with patterned light or a
   microelectrode array and run the checkerboard-and-retry rule first. It needs no model of the
   tissue, and the number of cells it ends up touching is itself a measurement of how much the
   tissue completes on its own.
4. **Then learn the sparse protocol, on the real tissue.** Open-loop optimization against a simulator
   did not transfer even between simulated tissues. If sparse stimulation is worth having, the search
   has to run against the tissue in front of you, or against an ensemble wide enough to cover it.

## Sources

All parameter values and experimental numbers above are cited inline. The full source list, including
the published models I compared against and what this project does differently, is in the
[research brief](research_brief.md), written before any code.
