#!/usr/bin/env bash
# Regenerates every result and figure from scratch. About 1.5 hours on a 4-core laptop.
# Set GENS=20 for a quick (less optimized) pass of the controller search.
set -euo pipefail
cd "$(dirname "$0")"
python scripts/00_validate.py
python scripts/01_act1_patterns.py
python scripts/02_act2_perturbations.py
python scripts/03_act3_controller.py
python scripts/03b_baselines_extra.py
python scripts/04_figures_act3.py
python scripts/05_memo.py
python scripts/06_build_site.py
echo "All figures are in figures/, all numbers in results/."
