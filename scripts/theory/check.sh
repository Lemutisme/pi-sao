#!/usr/bin/env bash
# The bounded checks of the core calculus (USENIX Appendix A) that the paper reports, into results/theory/.
#   check-all:      the theorem for every rule, on random programs (calibration: each earlier rule violates)
#   lemmas-u{1,2,3}: the theorem, its error-sensitive form, and the proof's lemmas for the 11-27 rule, the full
#                   rule, and the full rule with one refinement more or less, on random programs and mutants of the
#                   seeds, in three universes (records each observer reads and a coalition; a closed audience the
#                   world decides and refusals of Q)
#   exhaustive-{three,pairs}: the same for every program of two small families (scripts/theory/exhaustive.py)
set -euo pipefail
cd "$(dirname "$0")/../.."
J=${JOBS:-48}
R=results/theory
mkdir -p $R
C="nice .venv/bin/python scripts/theory/calculus.py --jobs $J"
$C --programs ${N_ALL:-100000} --seed 20261128 --out $R/check-all.jsonl > $R/check-all.log
$C --lemmas --variants --rules audience,full --universe 1 --programs ${N_LEM:-50000} --mutants ${N_LEM:-50000} \
   --seed 1 --out $R/lemmas-u1.jsonl > $R/lemmas-u1.log
$C --lemmas --variants --rules audience,full --universe 2 --programs ${N_LEM2:-25000} --mutants ${N_LEM2:-25000} \
   --seed 2 --out $R/lemmas-u2.jsonl > $R/lemmas-u2.log
$C --lemmas --variants --rules audience,full --universe 3 --programs ${N_LEM2:-25000} --mutants ${N_LEM2:-25000} \
   --seed 3 --out $R/lemmas-u3.jsonl > $R/lemmas-u3.log
E="nice .venv/bin/python scripts/theory/exhaustive.py --jobs $J"
$E --family three --out $R/exhaustive-three.json > $R/exhaustive-three.log
$E --family pairs --out $R/exhaustive-pairs.json > $R/exhaustive-pairs.log
echo done
