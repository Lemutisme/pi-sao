"""The HotCRP abstract field: the report's abstract (paper/safeose/abstract.tex) as plain text, with the numbers
filled in from the generated macros, so that the form always matches the PDF. Run by scripts/make-safeose.sh."""
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "paper/safeose/abstract.tex").read_text().split("\\begin{abstract}\n", 1)[1].split("\\end{abstract}")[0]
nums: dict[str, str] = {}
for f in ("paper/figures/numbers.tex", "paper/figures/sao_numbers.tex", "paper/figures/worstq_numbers.tex"):
    nums |= dict(re.findall(r"\\newcommand\{\\(d\w+)\}\{([^}]*)\}", (ROOT / f).read_text()))
text = re.sub(r"\\(d[A-Za-z]+)(\{\})?", lambda m: nums[m.group(1)], body)
for a, b in (("\\sys{}", "NLIP-Guard"), ("\\texttt{authenticated-user}", '"authenticated-user"'), ("``", '"'),
             ("''", '"'), ("\\$", "$"), ("{,}", ",")):
    text = text.replace(a, b)
if "\\" in text or "{" in text:
    sys.exit(f"unconverted LaTeX in the abstract: {text}")
out = ROOT / "hackathon/hotcrp-abstract.txt"
out.write_text(textwrap.fill(" ".join(text.split()), 110) + "\n")
print(f"{out.relative_to(ROOT)}: {len(text.split())} words")
