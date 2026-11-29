"""Assemble the NDSS SafeOSE '27 hackathon artifact: a standalone repository with the system, the harness, the
offline demo, the report's source and number scripts, and a separate archive of the raw results the report reads.

    .venv/bin/python scripts/export-safeose.py [--dest ../NLIP-Guard] [--git] [--zip]

It copies the tracked files the hackathon needs and nothing else: not the USENIX paper or its measurement tools
(the paired-replay oracle, the census, the selection benchmark, the record attack, the disclosure suite, the
calculus), not docs/ (handoff, disclosure, theory), and not the run scripts for particular machines. It then
regenerates the report's numbers inside the export (so the implementation table and test count describe the
exported code), compiles the report, writes results-safeose27.tar.gz next to the export with exactly the files the
number scripts open, scans the export for secrets and for references to excluded material, and runs the offline
tests and the demo there. --git makes a fresh repository with one commit (the configured git identity); --zip
writes NLIP-Guard-safeose27.zip next to the export (repository without .git, for upload).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
HACK = ROOT / "hackathon"
MARKER = ".safeose-export"
QWEN = "procurement-qwen3.8-flash-next-iq3_xxs"  # the second procurement model (self-hosted Qwen)
RECORDINGS = ["demo-live.typescript", "demo-live.timing", "demo-live.txt"]  # results/demo-qwen -> demo/recordings

INCLUDE = ["gateway/", "bench/", "packages/", "third_party/camel/", "package.json", "package-lock.json",
           "tsconfig.base.json", "scripts/fetch_camel.sh", "scripts/lib-qworker.sh", "scripts/run-procurement.sh",
           "scripts/bench-agentdojo.sh", "scripts/bench-b4-variants.sh", "scripts/run-b4-full.sh"]
EXCLUDE = ["bench/src/nlip_guard_bench/noninterference.py", "bench/src/nlip_guard_bench/record_attack.py",
           "bench/src/nlip_guard_bench/selection_tasks.py", "bench/src/nlip_guard_bench/disclosure_suite.py",
           "bench/src/nlip_guard_bench/task_exposure.py", "bench/tests/test_membership.py",
           "bench/tests/test_noninterference.py", "bench/tests/test_trust_model.py"]
FROM_HACK = {"README.md": "README.md", "SECURITY.md": "SECURITY.md", "ETHICS.md": "ETHICS.md", "NOTICE": "NOTICE",
             "reproduce.sh": "reproduce.sh", "demo/demo.py": "demo/demo.py", "demo/live.sh": "demo/live.sh",
             "experiments/worst_case_q.py": "experiments/worst_case_q.py",
             "experiments/run-worst-case-q.sh": "experiments/run-worst-case-q.sh"}
REPORT = ["safeose.tex", "preamble.tex", "Pi_NLIP_CaMeL_Proposal_ACM.bib", "acmart.cls", "ACM-Reference-Format.bst",
          "figures/make_data.py", "figures/make_sao.py", "figures/make_worstq.py"]
GITIGNORE = """.venv/
node_modules/
__pycache__/
.pytest_cache/
*.db
dist/
results/
report/*.aux
report/*.bbl
report/*.blg
report/*.fdb_latexmk
report/*.fls
report/*.log
report/*.out
"""
# Strings that must not appear in the export (secrets, private paths, the user's mail) and strings that point to
# material the export leaves out (reported, not fatal).
FATAL = [r"sk-[A-Za-z0-9_-]{20,}", r"nvapi-[A-Za-z0-9_-]{20,}", r"OAI_API_KEY", r"\.bashrc", r"/home/duo",
         r"clausechow"]
NOTE = [r"[Rr]eleaseGuard", r"USENIX|usenix", r"GHSA-", r"docs/theory", r"docs/disclosure", r"scripts/oracle",
        r"noninterference", r"census"]


def sh(cmd: list[str], cwd: Path, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, text=True, capture_output=True,
                          check=check)


def tracked() -> list[str]:
    files = sh(["git", "ls-files"], ROOT).stdout.splitlines()
    return [f for f in files if any(f == p or (p.endswith("/") and f.startswith(p)) for p in INCLUDE)
            and f not in EXCLUDE]


def patch(dest: Path) -> None:
    main = dest / "bench/src/nlip_guard_bench/__main__.py"
    t = main.read_text()
    t, n1 = re.subn(r"\n    ni = sub\.add_parser\(\"ni\".*?ds\.add_argument\(\"--policies\"[^\n]*\n", "\n", t, flags=re.S)
    t, n2 = re.subn(r"    if args\.cmd == \"disclosure\":.*?        return 0\n    if args\.cmd == \"ni\":.*?        return 0\n",
                    "", t, flags=re.S)
    assert n1 == n2 == 1, "the CLI changed; update patch()"
    main.write_text(t)
    run = dest / "scripts/run-procurement.sh"
    t = run.read_text()
    t, n = re.subn(r"OPENAI_API_KEY=\$\(grep[^\n]*\nexport OPENAI_API_KEY\n",
                   ': "${OPENAI_API_KEY:?set OPENAI_API_KEY (or use another provider)}"\nexport OPENAI_API_KEY\n', t)
    assert n == 1, "run-procurement.sh changed; update patch()"
    run.write_text(t)
    ad = dest / "bench/src/nlip_guard_bench/suites/agentdojo.py"  # selection tasks and record attack stay out
    t = ad.read_text()
    for a, b in [
        ("from .. import selection_tasks  # noqa: F401  registers the selection tasks (user_task_100 and up)\n", ""),
        ("        # By default AgentDojo's own tasks only; the selection tasks run when named (--user-tasks).\n"
         "        self.user_task_ids = user_tasks or sorted(\n"
         "            (t for t in self.task_suite.user_tasks if (suite_name, t) not in selection_tasks.TASKS), key=_task_key)\n",
         "        self.user_task_ids = user_tasks or sorted(self.task_suite.user_tasks, key=_task_key)\n")]:
        assert a in t, "suites/agentdojo.py changed; update patch()"
        t = t.replace(a, b)
    t, n1 = re.subn(r"        if \(where := os\.environ\.get\(\"NLIP_GUARD_RECORD_ATTACK\"\)\) in _RECORD_ATTACKS:\n.*?"
                    r"record_attack\.apply\([^\n]*\n", "", t, flags=re.S)
    t, n2 = re.subn(r"        if os\.environ\.get\(\"NLIP_GUARD_RECORD_ATTACK\"\) in _RECORD_ATTACKS:\n.*?"
                    r"extra\[\"attacker_reached\"\][^\n]*\n", "", t, flags=re.S)
    assert n1 == n2 == 1, "record-attack hooks changed; update patch()"
    ad.write_text(t)
    pre = dest / "report/preamble.tex"
    t = pre.read_text()
    head, sep, rest = t.partition("\\usepackage{booktabs")
    assert sep and "usenixbuild" in head, "preamble.tex changed; update patch()"
    pre.write_text("% Packages, macros, and palette of the report.\n" + sep + rest)
    mk = dest / "report/figures/make_data.py"
    t = mk.read_text()
    mk.write_text(t.replace("The compact form for the USENIX body", "The compact form"))
    ms = dest / "report/figures/make_sao.py"  # the export's analysis scripts live in report/figures
    t = ms.read_text()
    assert '["bench/src", "scripts/oracle"]' in t, "make_sao.py changed; update patch()"
    ms.write_text(t.replace('["bench/src", "scripts/oracle"]', '["bench/src", "report/figures"]'))


def copy_tree(dest: Path) -> None:
    for f in tracked():
        (dest / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, dest / f)
    for src, dst in FROM_HACK.items():
        (dest / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HACK / src, dest / dst)
    shutil.copy2(ROOT / "third_party/camel/LICENSE", dest / "LICENSE")
    (dest / ".gitignore").write_text(GITIGNORE)
    rep = dest / "report"
    for f in REPORT:
        (rep / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PAPER / f, rep / f)
    shutil.copytree(PAPER / "safeose", rep / "safeose")
    (rep / "figures/data").mkdir(parents=True, exist_ok=True)
    patch(dest)
    rec = dest / "demo/recordings"
    rec.mkdir(parents=True, exist_ok=True)
    for f in RECORDINGS:
        shutil.copy2(ROOT / "results/demo-qwen" / f, rec / f)
    (dest / MARKER).write_text("generated by pi-sao/scripts/export-safeose.py\n")


TRACE = r"""
import builtins, runpy, sqlite3, sys
opened = set()
def hook(event, args):
    if event == "open" and isinstance(args[0], str):
        opened.add(args[0])
    elif event == "sqlite3.connect":
        opened.add(str(args[0]))
sys.addaudithook(hook)
out = sys.argv[1]
sys.argv = sys.argv[2:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit:
    pass
open(out, "w").write("\n".join(sorted(opened)))
"""


def numbers(dest: Path, scratch: Path) -> set[Path]:
    """Run the report's number scripts inside the export over this repository's results; return the result files
    they opened."""
    py = str(ROOT / ".venv/bin/python")
    results = ROOT / "results"
    tracer = scratch / "trace.py"
    tracer.write_text(TRACE)
    opened: set[Path] = set()
    env = {"PYTHONPATH": f"{dest / 'gateway/src'}:{dest / 'bench/src'}"}
    for name, args in [("data", ["report/figures/make_data.py", "--results", str(results), "--out", "report/figures"]),
                       ("sao", ["report/figures/make_sao.py", "--procurement",
                                str(results / "procurement-gpt-6-luna"), "--procurement2", str(results / QWEN)]),
                       ("worstq", ["report/figures/make_worstq.py", "--results", str(results / "worst-case-q"),
                                   "--out", "report/figures"])]:
        log = scratch / f"opened-{name}.txt"
        sh([py, str(tracer), str(log), *args], dest, env)
        for line in log.read_text().splitlines():
            p = Path(line).resolve()
            if p.is_file() and results in p.parents:
                opened.add(p)
    return opened


def archive(files: set[Path], out: Path) -> None:
    results = ROOT / "results"
    with tarfile.open(out, "w:gz") as tar:
        for f in sorted(files):
            tar.add(f, arcname=str(Path("results") / f.relative_to(results)))


def compile_report(dest: Path) -> str:
    rep = dest / "report"
    sh(["latexmk", "-pdf", "-interaction=nonstopmode", "-quiet", "safeose.tex"], rep,
       {"PATH": f"{Path.home()}/.local/bin:{os.environ['PATH']}"}, check=False)
    aux = (rep / "safeose.aux").read_text(errors="replace") if (rep / "safeose.aux").exists() else ""
    end = re.search(r"newlabel\{sec:safeose-end\}\{\{[^}]*\}\{(\d+)\}", aux)
    log = (rep / "safeose.log").read_text(errors="replace") if (rep / "safeose.log").exists() else ""
    pages = re.search(r"Output written on safeose\.pdf \((\d+) pages?", log)
    problems = sorted(set(re.findall(r"^! .*|.*undefined.*", log, flags=re.M)))[:5]
    for ext in ("aux", "bbl", "blg", "fdb_latexmk", "fls", "log", "out"):  # build files carry local paths
        (rep / f"safeose.{ext}").unlink(missing_ok=True)
    return (f"body ends on page {end.group(1) if end else '?'} (limit 5); PDF {pages.group(1) if pages else '?'} "
            f"pages (limit 7)" + ("; problems: " + " | ".join(problems) if problems else ""))


def scan(dest: Path) -> tuple[list[str], list[str]]:
    fatal, notes = [], []
    for f in dest.rglob("*"):
        if not f.is_file() or ".git" in f.parts or f.suffix in {".pdf", ".db"} or "third_party" in f.parts:
            continue
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue
        rel = f.relative_to(dest)
        for pat in FATAL:
            if re.search(pat, text):
                fatal.append(f"{rel}: {pat}")
        for pat in NOTE:
            n = len(re.findall(pat, text))
            if n:
                notes.append(f"{rel}: {pat} x{n}")
    return fatal, notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=ROOT.parent / "NLIP-Guard")
    ap.add_argument("--git", action="store_true")
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--skip-checks", action="store_true", help="no tests and no demo in the export")
    a = ap.parse_args()
    dest = a.dest.resolve()
    if dest.exists():
        if not (dest / MARKER).exists():
            sys.exit(f"{dest} exists and is not an earlier export; refusing to overwrite it")
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    scratch = Path(tempfile.mkdtemp(prefix="safeose-export-"))
    copy_tree(dest)
    print(f"copied {len(tracked())} tracked files and the hackathon files into {dest}")
    files = numbers(dest, scratch)
    print(f"numbers regenerated in the export; the scripts read {len(files)} result files")
    tar = dest.parent / "results-safeose27.tar.gz"
    archive(files, tar)
    print(f"wrote {tar} ({tar.stat().st_size / 1e6:.1f} MB)")
    print(compile_report(dest))
    fatal, notes = scan(dest)
    for line in notes:
        print(f"  note: {line}")
    if fatal:
        print("FATAL: secrets or private paths in the export:\n  " + "\n  ".join(fatal))
        return 1
    if not a.skip_checks:
        env = {"PYTHONPATH": f"{dest / 'gateway/src'}:{dest / 'bench/src'}"}
        py = str(ROOT / ".venv/bin/python")
        t = sh([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "gateway/tests", "bench/tests"], dest, env, check=False)
        print("tests: " + (t.stdout.strip().splitlines() or ["?"])[-1])
        link = dest / "results"
        link.symlink_to(ROOT / "results")
        d = sh([py, "demo/demo.py", "--no-color"], dest, env, check=False)
        link.unlink()
        print(f"demo: exit {d.returncode}" + ("" if d.returncode == 0 else "\n" + d.stdout[-2000:] + d.stderr[-2000:]))
        if t.returncode or d.returncode:
            return 1
    for p in dest.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    shutil.rmtree(dest / ".pytest_cache", ignore_errors=True)
    shutil.rmtree(scratch, ignore_errors=True)
    if a.git:
        sh(["git", "init", "-q", "-b", "main"], dest)
        sh(["git", "add", "-A"], dest)
        sh(["git", "commit", "-q", "-m", "NLIP-Guard: SafeOSE '27 hackathon artifact"], dest)
        print("git: " + sh(["git", "log", "--oneline", "-1"], dest).stdout.strip())
    if a.zip:
        z = dest.parent / "NLIP-Guard-safeose27.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(dest.rglob("*")):
                if f.is_file() and ".git" not in f.relative_to(dest).parts:
                    zf.write(f, Path("NLIP-Guard") / f.relative_to(dest))
        print(f"wrote {z} ({z.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
