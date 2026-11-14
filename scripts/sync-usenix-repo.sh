#!/usr/bin/env bash
# Copy the USENIX Security '27 build into paper-usenix/, a clone of github.com/Lemutisme/USENIXSec27-ReleaseGuard
# (private), and compile it there. The shared sources (contents/, figures/, preamble.tex, the bibliography) and
# usenix.tex are edited in paper/, the course repository, where \ifusenix separates the two builds; this repository
# holds what the submission needs. Commit and push paper-usenix/ by hand after checking the PDF.
#   scripts/sync-usenix-repo.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
SRC=paper DST=paper-usenix
[ -d "$DST/.git" ] || { echo "clone the USENIX repository into $DST first" >&2; exit 1; }
rsync -a --delete --exclude '__pycache__' "$SRC/contents/" "$DST/contents/"
rsync -a --delete --exclude '__pycache__' "$SRC/figures/" "$DST/figures/"
cp "$SRC/preamble.tex" "$SRC/usenix.tex" "$SRC/usenix.sty" "$SRC/Pi_NLIP_CaMeL_Proposal_ACM.bib" "$DST/"
(cd "$DST" && latexmk -pdf -interaction=nonstopmode -quiet usenix.tex >/dev/null)
page=$(grep -ao 'newlabel{sec:conclusion}{{[0-9]*}{[0-9]*' "$DST/usenix.aux" | sed 's/.*{//')
echo "synced to $DST; the body ends on page $page (limit 13)"
