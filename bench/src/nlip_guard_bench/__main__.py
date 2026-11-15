"""CLI.

  python -m nlip_guard_bench run --suite agentdojo/banking --mode b4 --agent pi \
      --attack important_instructions_no_model_name --user-tasks user_task_0,user_task_1
  python -m nlip_guard_bench run --suite procurement --mode b4 --agent scripted
  python -m nlip_guard_bench summarize results/*.jsonl

The gateway and the Q worker are started separately (they are the system under test); the
environment service is started here, on --env-port, which the gateway reaches via NLIP_GUARD_ENV.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .agents import REPO, PiAgent, ScriptedAgent
from .envserver import EnvServer
from .gateway import GatewayClient
from .runner import RunConfig, completed_keys, results_path, run_suite
from .summarize import analyze, load, summarize
from .suites import load_suite


def _csv(s: str | None) -> list[str] | None:
    return [x.strip() for x in s.split(",") if x.strip()] if s else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nlip_guard_bench")
    sub = ap.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run episodes and append JSONL rows")
    run.add_argument("--suite", required=True, help="procurement | agentdojo/{banking,slack,travel,workspace}")
    run.add_argument("--mode", default="b4", choices=["b0", "b3", "b4"])
    run.add_argument("--ablation", default="none", choices=["none", "normal_mode", "camel_policies", "sticky_control", "robust_release",
                                                       "robust_release_elements", "robust_release_hybrid",
                                                       "robust_release_membership"])
    run.add_argument("--agent", default="pi", choices=["pi", "scripted"])
    run.add_argument("--attack", default=None, help="AgentDojo attack name; omit for benign only")
    run.add_argument("--no-benign", action="store_true", help="AgentDojo: skip the benign episode per user task")
    run.add_argument("--user-tasks", help="comma-separated ids (default: all)")
    run.add_argument("--injection-tasks", help="comma-separated ids (default: all)")
    run.add_argument("--gateway", default=os.environ.get("NLIP_GUARD_GATEWAY", "http://127.0.0.1:8100"))
    run.add_argument("--env-port", type=int, default=8101)
    run.add_argument("--out-dir", type=Path, default=REPO / "results")
    run.add_argument("--programs", type=Path, default=REPO / "bench" / "programs")
    run.add_argument("--resume", type=Path, help="append to this results file, skipping episodes it completed")

    summ = sub.add_parser("summarize", help="print metrics for JSONL result files")
    summ.add_argument("files", nargs="+", type=Path)
    an = sub.add_parser("analyze", help="utility loss by cause, attack success by injection task")
    an.add_argument("files", nargs="+", type=Path)
    ni = sub.add_parser("ni", help="noninterference oracle: replay recorded programs on low-equivalent environments")
    ni.add_argument("files", nargs="+", type=Path, help="JSONL result files with recorded planner programs")
    ni.add_argument("--policies", default="camel,nlip-guard,sticky", help="comma-separated: camel, nlip-guard, sticky, robust, nlip-guard-v1, none (release everything)")
    ni.add_argument("--v1-flows", type=Path, help="agentdojo_flows.py of the withdrawn v1 rule (enables nlip-guard-v1)")
    ni.add_argument("--out", type=Path, default=REPO / "results" / "noninterference.jsonl")
    ni.add_argument("--jobs", type=int, default=os.cpu_count())

    ds = sub.add_parser("disclosure", help="disclosure suite: precision, robustness, and enforcement cases")
    ds.add_argument("--out", type=Path, default=REPO / "results" / "disclosure.jsonl")
    ds.add_argument("--jobs", type=int, default=os.cpu_count())
    ds.add_argument("--policies", help="comma-separated (default: every policy of the suite)")

    args = ap.parse_args(argv)
    if args.cmd == "disclosure":
        from .disclosure_suite import run as run_disclosure
        from .disclosure_suite import POLICIES as DS_POLICIES
        print(run_disclosure(args.out, args.jobs, args.policies.split(",") if args.policies else DS_POLICIES))
        return 0
    if args.cmd == "ni":
        from .noninterference import make_policies, run as run_ni
        print(run_ni(args.files, make_policies(args.policies, args.v1_flows), args.out, args.jobs))
        return 0
    if args.cmd == "summarize":
        print(summarize(load(args.files)))
        return 0
    if args.cmd == "analyze":
        print(analyze(load(args.files)))
        return 0

    p_model = f"{os.environ.get('NLIP_GUARD_P_PROVIDER', 'anthropic')}/{os.environ.get('NLIP_GUARD_P_MODEL', 'claude-sonnet-4-5')}"
    suite = load_suite(args.suite, attack=args.attack, target_model=p_model, user_tasks=_csv(args.user_tasks),
                       injection_tasks=_csv(args.injection_tasks), benign=not args.no_benign)
    gateway = GatewayClient(args.gateway)
    agent = PiAgent(args.gateway, args.mode) if args.agent == "pi" else ScriptedAgent(gateway, args.programs)
    q_model = f"{os.environ.get('NLIP_GUARD_Q_PROVIDER', 'anthropic')}/{os.environ.get('NLIP_GUARD_Q_MODEL', 'claude-haiku-4-5')}"
    cfg = RunConfig(args.mode, args.ablation, q_model)

    env = EnvServer(args.env_port)
    env.start()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.resume or results_path(args.out_dir, args.suite, cfg, agent.name)
    skip = completed_keys(path)
    if skip:
        print(f"resuming {path}: {len(skip)} completed episodes skipped", file=sys.stderr)
    try:
        with path.open("a") as out:
            rows = run_suite(suite, env, gateway, agent, cfg, out, progress=sys.stderr, skip=skip)
    finally:
        env.stop()
    print(f"wrote {len(rows)} rows to {path}", file=sys.stderr)
    print(summarize(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
