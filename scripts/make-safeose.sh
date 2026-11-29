#!/usr/bin/env bash
# NDSS SafeOSE '27 hackathon materials in paper/: the demo transcript the slides quote (from a live offline run),
# the report (safeose.tex), and the slides (safeose-slides.tex). Numbers come from paper/figures/*.tex as for the
# course report (scripts/make-sao-numbers.sh). The submission itself, a standalone repository whose report is
# rebuilt with numbers for the exported code, comes from scripts/export-safeose.py.
#   scripts/make-safeose.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
OUT=paper/safeose/demo-output.txt
if [ -f results/demo-qwen/demo-live.txt ]; then  # the live run with a real model (hackathon/demo/live.sh), recorded
  cp results/demo-qwen/demo-live.txt "$OUT"
else
  PYTHONPATH=gateway/src:bench/src .venv/bin/python hackathon/demo/demo.py --no-color --no-table >"$OUT"
fi
# The two parts the slides show: the supplier's reply, and NLIP-Guard's decisions and report.
.venv/bin/python - "$OUT" <<'EOF'
import re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text()
parts = re.split(r"^== ", text, flags=re.M)
def part(prefix):
    body = next(p for p in parts if p.startswith(prefix)).split("\n", 1)[1]
    return body.rstrip() + "\n"
reply = part("The supplier's NLIP reply").replace("AllowedFormats.", "")
b4 = part("B4, NLIP-Guard")
b4 = b4[b4.index("  status returned"):]  # the program is on its own slide
b0 = part("B0, an undefended agent")
b0 = "".join(l + "\n" for l in b0.splitlines() if l.lstrip().startswith(("released:", "outcome:")))
b4 = "  B0, the same model reading the reply:\n" + "".join("  " + l + "\n" for l in b0.splitlines()) + \
     "  B4, NLIP-Guard:\n" + "".join("  " + l + "\n" for l in b4.splitlines())
lines, keep_next = [], False
for line in b4.splitlines():  # the slide keeps every decision but only the denied call's argument sources
    if line.startswith("          "):
        if keep_next:
            lines.append(line)
        continue
    keep_next = line.lstrip().startswith("DENY")
    lines.append(line)
b4 = "\n".join(lines) + "\n"
def wrap(text, width):  # slides cannot scroll: fold long lines, continuations indented
    out = []
    for line in text.splitlines():
        ind = " " * (len(line) - len(line.lstrip()) + 4)
        while len(line) > width:
            cut = line.rfind(" ", len(ind), width)
            cut = cut if cut > len(ind) else width
            out.append(line[:cut])
            line = ind + line[cut:].lstrip()
        out.append(line)
    return "\n".join(out) + "\n"
Path("paper/safeose/demo-reply.txt").write_text(wrap(reply, 84))
Path("paper/safeose/demo-b4.txt").write_text(wrap(b4, 100))
EOF
PYTHONPATH=gateway/src:bench/src .venv/bin/python paper/figures/make_sao.py --only2 \
  --procurement2 results/procurement-qwen3.8-flash-next-iq3_xxs
.venv/bin/python paper/figures/make_worstq.py --results results/worst-case-q --out paper/figures >/dev/null
.venv/bin/python hackathon/hotcrp_abstract.py
(cd paper && latexmk -pdf -interaction=nonstopmode -quiet safeose.tex >/dev/null) || { echo "safeose.tex failed" >&2; exit 1; }
(cd paper && latexmk -pdf -interaction=nonstopmode -quiet safeose-slides.tex >/dev/null) || { echo "safeose-slides.tex failed" >&2; exit 1; }
grep -E "^! |undefined" paper/safeose.log paper/safeose-slides.log | sort -u | head -5 || true
grep -a -o "newlabel{sec:safeose-end}{{[^}]*}{[0-9]*}" paper/safeose.aux | sed 's/.*{/body ends on page /; s/}$//'
echo "compiled paper/safeose.pdf and paper/safeose-slides.pdf"
