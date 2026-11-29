#!/usr/bin/env bash
# Export an anonymized artifact for review: tracked code (without the handoff notes, the disclosure reports, and
# the sync script), the paper's number scripts, and the result directories the paper uses, with local paths and
# the academic endpoint replaced. Fails if any identifying string remains. Nothing is uploaded.
#   scripts/export-artifact.sh [OUT_DIR] [PAPER_DIR]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-/tmp/releaseguard-artifact}
PAPER=${2:-paper-usenix}
rm -rf "$OUT"; mkdir -p "$OUT/code" "$OUT/results"
# The SafeOSE submission has its own named materials and exporter.
git ls-files -- . ':(exclude)hackathon/**' ':(exclude)scripts/export-safeose.py' ':(exclude)scripts/make-safeose.sh' \
  | grep -v -E '^(docs/(HANDOFF\.md|disclosure)|docs/disclosure-camel\.md|scripts/sync-usenix-repo\.sh|scripts/export-artifact\.sh|paper)' \
  | rsync -a --files-from=- . "$OUT/code"
mkdir -p "$OUT/code/paper-usenix/figures" && cp "$PAPER"/figures/make_ni.py "$PAPER"/figures/make_data.py "$OUT/code/paper-usenix/figures/"
cp docs/ARTIFACT.md "$OUT/README.md"
(cd "$PAPER" && LC_ALL=C sha256sum figures/*.tex figures/data/*.dat) > "$OUT/figure-inputs.sha256"
# The result directories the paper reads (no stale, smoke, or debug runs).
for d in results/agentdojo-full-* results/agentdojo-record-* results/agentdojo-banking-filter-* results/selbench-* results/ni; do
  [ -e "$d" ] && rsync -a --exclude 'stale-*' "$d" "$OUT/results/"
done
mkdir -p "$OUT/results/theory"
cp results/theory/{check-all.summary,lemmas-u{1,2,3}.summary,exhaustive-three,exhaustive-pairs}.json "$OUT/results/theory/"
rm -rf "$OUT"/results/agentdojo-full-v1-aborted
.venv/bin/python - "$OUT" <<'PY'
import pathlib, sys
out = pathlib.Path(sys.argv[1])
subs = [("/home/duo/Projects/pi-sao", "/artifact"), ("/home/duo", "/home/user"),
        ("https://lumen.ncsa.illinois.edu/v1", "https://LUMEN_ENDPOINT/v1"), ("lumen.ncsa.illinois.edu", "LUMEN_ENDPOINT"),
        ("NCSA Lumen", "an academic endpoint"), ("NCSA", "an academic provider")]
n = 0
for f in out.rglob("*"):
    if not f.is_file() or f.suffix in (".db", ".sqlite", ".png", ".pdf", ".gz", ".zip"):
        continue  # binary files are checked below, never rewritten (a rewrite would change their offsets)
    try:
        text = f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    new = text
    for a, b in subs:
        new = new.replace(a, b)
    if new != text:
        f.write_text(new, encoding="utf-8")
        n += 1
print(f"rewrote {n} files")
PY
if grep -rIl -i -E "lemutisme|duo zhou|clausechow|uiuc|illinois|ncsa|/home/duo|yiwei" "$OUT" >/tmp/artifact-leaks.txt; then
  echo "identifying strings remain in:"; head -n 20 /tmp/artifact-leaks.txt; exit 1
fi
grep -a -rl -i -E "lemutisme|clausechow|/home/duo" "$OUT" >/tmp/artifact-leaks-bin.txt && { echo "in binary files:"; head /tmp/artifact-leaks-bin.txt; exit 1; }
ln -s ../results "$OUT/code/results"
du -sh "$OUT" "$OUT/code" "$OUT/results"
echo "exported to $OUT (nothing uploaded)"
