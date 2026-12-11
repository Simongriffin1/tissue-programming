# Research brief: programming a bioelectric tissue

Simon Griffin, December 2026. Phase 0 of the "Programming a tissue" project. Written before any code.

## 1. The claim being modeled

Non-neural cells hold a resting membrane voltage (Vmem), share it with neighbors through gap junctions, and the resulting spatial Vmem pattern is instructive for anatomy. Quiescent, differentiated cells tend to be strongly polarized and embryonic, stem and tumor cells tend to be depolarized ([Levin 2014, MBoC](https://pmc.ncbi.nlm.nih.gov/articles/PMC4244194)). Representative numbers: MCF-7 cancer cells sit near -9 mV in G1, while non-tumorigenic MCF-10A cells sit between -40 and -58 mV ([Yang & Brackenbury 2013](https://pmc.ncbi.nlm.nih.gov/articles/PMC3713347)).

Three experimental results make the "patterns are functional" claim concrete:

- **Planarian polarity is stored bioelectrically and can be rewritten.** A 48 h soak in the gap junction blocker 1-octanol (127 uM) made about 25% of 593 cut fragments regenerate two heads. Those two-headed worms stayed two-headed through repeated recuts in plain water (100%, N=100), with no further drug. About 72% looked normal but carried a second depolarized region in the tail ("cryptic" worms) and gave two-headed regenerates 23% of the time when recut. A hyperpolarizing H,K-ATPase inhibitor reset 34% of two-headed worms back to one head ([Durant et al. 2017, Biophys J](https://pmc.ncbi.nlm.nih.gov/articles/PMC5443973)).
- **Frog brain prepattern.** In the Xenopus neural plate a hyperpolarized neural tube (about -50 mV in the model vs about -5 mV elsewhere) precedes brain patterning. Nicotine depolarizes it by about 15 mV and causes major brain defects in about 55-60% of embryos (vs 6-7% controls). Misexpressing the hyperpolarizing channel HCN2 restores the prepattern and cuts defects to about 6% ([Pai et al. 2018, Nat Commun](https://pmc.ncbi.nlm.nih.gov/articles/PMC5843655)).
- **Optogenetic normalization.** Hyperpolarizing optogenetic tools (ChR2-D156A, Arch) cut KRAS-induced tumor-like structures in Xenopus by about 31-32% and normalized existing ones in 31% more embryos ([Chernet et al. 2016, Oncotarget](https://pmc.ncbi.nlm.nih.gov/articles/PMC4991402)).

## 2. Published computational models I build on

| Model | What it does | Relevance |
|---|---|---|
| BETSE ([Pietak & Levin 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4933718)) | Full electrodiffusion of Na+, K+, Cl-, Ca2+, H+, pumps, gap junctions, extracellular space | Gold standard for realism. Slow: a GA study reports about 50 min per BETSE run ([bioRxiv 2022.10.23.513361](https://www.biorxiv.org/content/10.1101/2022.10.23.513361v1.full.pdf)), too slow for thousands of controller rollouts |
| Cervera, Mafe, Levin family ([Cervera et al. 2016 Sci Rep](https://www.nature.com/articles/srep35201); [Riol et al. 2021 Cancers](https://pmc.ncbi.nlm.nih.gov/articles/PMC8582473)) | Equivalent-circuit model: a polarizing and a depolarizing voltage-gated channel per cell make an isolated cell bistable; voltage-gated gap junctions couple cells | **My parameter base.** Published values: C = 100 pF, G_pol = 1 nS, G_dep = 1-1.4 nS, E_pol = -55 mV, E_dep = -5 mV, gating charge z = 3, V_T = 27 mV, V_th = -27 mV; gap junction max conductance 0.5 x G_pol with bell-shaped voltage gating width V0 = 27 mV. Stable isolated-cell states near -50 mV and -10 mV |
| [Cervera, Levin & Mafe 2023, BBA Gen Subj](https://doi.org/10.1016/j.bbagen.2023.130440) | Restoring a target pattern by changing channel transcription, blocking channels, or changing external ions | Closest prior work on "correcting" patterns; interventions are hand-designed, not searched |
| BEN networks ([Manicka & Levin 2019 Sci Rep](https://pmc.ncbi.nlm.nih.gov/articles/PMC6901451)) | Trained Na/K/gap junction networks with backprop-through-time and a genetic algorithm to compute logic gates and detect patterns | Shows bioelectric networks are trainable; optimizes the network itself, not interventions on a fixed tissue |
| GA over BETSE parameters ([bioRxiv 2022](https://www.biorxiv.org/content/10.1101/2022.10.23.513361v1.full.pdf)) | Searched 33 channel and gap junction parameters to produce target patterns (bullseye, smiley, memory) | Designs a tissue's genome-like parameters, not a sparse external intervention |
| `bioelectrics` package ([PyPI, v0.3.0, Oct 2026](https://pypi.org/project/bioelectrics/)) | PyTorch simulator with gradient-based inverse design of drug/light interventions that leave a persistent pattern | Very close in spirit; it does not advertise sparsity or minimal-intervention search, robustness analysis, or a comparison to baselines |

**What this project does differently.** (1) It fixes the tissue and searches over interventions a real experimenter could deliver (which cells, how much current, how long), with an explicit cost on how many cells are touched. (2) It requires the target to persist after stimulation stops, so success means the tissue's own dynamics hold the new state. (3) It measures the controller against naive baselines and under noise and cell-to-cell variability. (4) It runs fast enough (vectorized numpy, many tissues per batch) to do thousands of rollouts on a laptop, and the same model runs live in a browser.

## 3. Parameter values and where they come from

- **Cell capacitance 100 pF, channel conductances ~1 nS, tau = C/G = 100 ms:** Cervera/Riol model values above. 100 pF at 1 uF/cm^2 corresponds to about 10^4 um^2 of membrane, a cell roughly 50 um across.
- **Gap junction conductance:** measured junctional conductance between cell pairs ranges about 0.7-23 nS for Cx45/Cx43 pairs, with Cx45 homotypic pairs near 8-9 nS ([Bukauskas et al. 2002, PNAS](https://pmc.ncbi.nlm.nih.gov/articles/PMC124537)). The Cervera model uses 0.5 nS. I treat coupling as a swept parameter and report which part of the measured range supports patterns.
- **Gap junction voltage gating:** conductance falls as the transjunctional voltage grows and keeps a residual floor ([Bukauskas et al. 2002](https://pmc.ncbi.nlm.nih.gov/articles/PMC124537); bell-shaped form in [Riol et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8582473)). BETSE uses a 15 mV gating half-parameter ([Pietak & Levin 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4933718)); Cervera uses V0 = 27 mV.
- **Actuator magnitudes:** ChR2 in HEK cells gives a peak photocurrent of about 731 pA and a plateau of about 23% of peak, so roughly 170 pA ([Lin et al. 2009, Biophys J](https://pmc.ncbi.nlm.nih.gov/articles/PMC2717302)). I cap per-cell injected current at 150 pA so every controller solution is deliverable optogenetically.

## 4. How experimentalists perturb these systems

From [Adams & Levin 2012/13, Cell Tissue Res](https://pmc.ncbi.nlm.nih.gov/articles/PMC3869965) plus the papers above:

- **Channel misexpression:** hyperpolarizing (Kir2.1, Kv1.5, HCN2) or depolarizing (NaV1.2, EXP-1) channels injected as mRNA. Model equivalent: change G_pol or G_dep in a region.
- **Drugs:** ivermectin opens introduced GlyCl channels; nicotine depolarizes via nAChR; SCH-28080 inhibits H,K-ATPase. Model equivalent: global or regional conductance changes.
- **Gap junction blockers:** octanol, heptanol. Model equivalent: scale all G_gj down for a time window.
- **Optogenetics:** channelrhodopsins (depolarize) and Arch / ChR2-D156A (used to hyperpolarize in Chernet 2016). Model equivalent: per-cell current injection, bounded at about 150 pA.
- **Ionophores:** non-targeted ion carriers that shift Vmem tissue-wide. Model equivalent: global shift of reversal potentials.

## 5. Modeling choices (my assumptions, stated up front)

1. **Equivalent-circuit model, not electrodiffusion.** Ion concentrations are fixed, so reversal potentials are constants. This is the Cervera simplification. It is acceptable for the questions here (pattern stability, switching, control) because those depend on the shape of the current-voltage curve, and the published model already reproduces bistability. It is not acceptable for predicting absolute concentrations or slow drift, and I will say so.
2. **Channels as lumped polarizing and depolarizing conductances.** I label them K+-dominated (inward-rectifier-like, open when polarized) and Na+/cation-dominated (open when depolarized). The published effective reversal potentials (-55 and -5 mV) are lumped values, not pure Nernst potentials.
3. **A small Cl- leak** is added (my assumption, about 10% of G_pol) to satisfy the "two channels plus leak" spec. I check that it does not destroy bistability.
4. **Anatomical readout is symbolic.** I map depolarized domains to "head/organizer" regions, following the depolarized-anterior finding in planaria (Durant 2017). Real anatomy requires downstream gene networks not modeled here.
5. **Time scale.** Membrane dynamics here settle in about a second. Real bioelectric pattern changes involve slower channel expression changes (hours). Durations are therefore model durations, not predictions of experimental protocol times.

## 6. Literature result to reproduce in silico

Target: **Durant et al. 2017.** A transient gap junction block during regeneration leaves a permanent, second depolarized domain that persists after the drug is gone, and a hyperpolarizing treatment can reset it, with stochastic outcomes. The model has the needed ingredients (bistable cells, coupling that normalizes small patches, isolated cells that latch). I will report how close the in silico outcome fractions get, and I do not expect them to match the experimental 25%/72%, since the model has no planarian geometry or gene network.

Secondary target if time allows: **Pai et al. 2018.** Global depolarization erases a hyperpolarized prepattern region; adding a hyperpolarizing conductance in that region restores it.
