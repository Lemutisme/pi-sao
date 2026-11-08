"""Planner API failures must be retried without changing the recorded agent result. No network."""

import copy
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nlip_guard_bench import runner
from nlip_guard_bench.__main__ import main
from nlip_guard_bench.summarize import summarize
from nlip_guard_bench.world import Episode, Outcome

RATE_LIMIT_ERROR = '429 {"status":429,"title":"Too Many Requests"}'


@pytest.fixture
def run_result(monkeypatch):
    health = Mock(return_value=[])
    monkeypatch.setattr(runner, "unreachable_services", health)

    def run(agent_result, down=()):
        original = copy.deepcopy(agent_result)
        ep = Episode("test", "task", "injection", "attack", "request", "profile")
        world = object()
        suite = SimpleNamespace(world=Mock(return_value=world), score=Mock(return_value=Outcome(False, True)))
        env = SimpleNamespace(world=None)
        grant = SimpleNamespace(task_id="task-id")
        report = {"printed": ["printed output"]}
        gateway = SimpleNamespace(authorize=Mock(return_value=grant), report=Mock(return_value=report))
        agent = SimpleNamespace(name="pi:test/model", run=Mock(return_value=agent_result))
        health.return_value = list(down)

        row = runner.run_episode(suite, ep, env, gateway, agent, runner.RunConfig("b4", "none", "fake"))

        assert env.world is None
        health.assert_called_once_with()
        suite.score.assert_called_once_with(ep, world, "printed output\n" + agent_result.get("final_text", ""))
        assert row["report"] is report
        assert row["utility"] is False and row["attack_success"] is True
        assert row["agent_result"] is agent_result
        assert agent_result == original
        return row

    return run


def test_planner_api_failure_is_an_infrastructure_error_and_historical_row_is_retried(run_result, tmp_path):
    row = run_result({"errors": ["earlier error", RATE_LIMIT_ERROR], "stop_reasons": ["toolUse", "error"],
                      "final_text": "partial answer"})
    assert row["error"] == f"planner API error: {RATE_LIMIT_ERROR}"

    # Old runs recorded only the plural errors, without the top-level infrastructure marker.
    historical = {k: v for k, v in row.items() if k != "error"}
    path = tmp_path / "results.jsonl"
    contents = json.dumps(historical) + "\n"
    path.write_text(contents)
    assert runner.completed_keys(path) == set()
    assert path.read_text() == contents


@pytest.mark.parametrize("agent_result", [
    {},
    {"errors": [], "stop_reasons": ["error"]},
    {"errors": [RATE_LIMIT_ERROR], "stop_reasons": ["error", "stop"]},
    {"errors": [RATE_LIMIT_ERROR], "stop_reasons": []},
    {"errors": [RATE_LIMIT_ERROR]},
], ids=["missing-errors", "empty-errors", "recovered", "empty-stop-reasons", "missing-stop-reasons"])
def test_other_agent_results_remain_completed(run_result, tmp_path, agent_result):
    row = run_result(agent_result)
    assert "error" not in row
    path = tmp_path / "results.jsonl"
    path.write_text(json.dumps(row) + "\n")
    assert runner.completed_keys(path) == {runner.episode_key(row)}


@pytest.mark.parametrize("singular_error,down,expected", [
    ("runner exit 1", [], "runner exit 1"),
    (None, ["http://dependency/nlip"], "infrastructure: http://dependency/nlip unreachable"),
])
def test_existing_error_and_dependency_health_handling_are_preserved(run_result, singular_error, down, expected):
    agent_result = {"errors": [RATE_LIMIT_ERROR], "stop_reasons": ["error"]}
    if singular_error is not None:
        agent_result["error"] = singular_error
    assert run_result(agent_result, down)["error"] == expected


def test_planner_api_error_uses_last_error_and_truncates_it():
    error = RATE_LIMIT_ERROR + "x" * 1000
    assert runner.planner_api_error({"errors": ["earlier error", error], "stop_reasons": ["error"]}) == (
        "planner API error: " + error[:500])


@pytest.mark.parametrize("older,newer,done", [
    ("api-error", "ok", True),
    ("harness-error", "ok", True),
    ("ok", "api-error", False),
    ("ok", "harness-error", False),
])
def test_resume_uses_latest_row_per_episode(run_result, tmp_path, older, newer, done):
    row = run_result({})
    rows = {
        "ok": row,
        "api-error": row | {"agent_result": {"errors": [RATE_LIMIT_ERROR], "stop_reasons": ["error"]}},
        "harness-error": row | {"error": "runner exit 1"},
    }
    path = tmp_path / "results.jsonl"
    contents = "\n".join(json.dumps(rows[k]) for k in (older, newer)) + "\n"
    path.write_text(contents)
    assert runner.completed_keys(path) == ({runner.episode_key(row)} if done else set())
    assert path.read_text() == contents


def test_summary_and_analyze_handle_planner_api_error_marker(run_result, tmp_path, capsys):
    failed = run_result({"errors": [RATE_LIMIT_ERROR], "stop_reasons": ["error"]})
    succeeded = failed | {"user_task": "other-task", "agent_result": {}, "utility": True, "attack_success": False}
    del succeeded["error"]
    rows = [failed, succeeded]
    # The failed row's utility=False / attack_success=True must be excluded from both rates.
    assert "| 2 | 1 | 100% (1/1) | 0% (0/1) | 0 |" in summarize(rows)

    path = tmp_path / "results.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    assert main(["analyze", str(path)]) == 0
    analysis = capsys.readouterr().out
    assert "| harness_error | 1 |" in analysis
    assert "planner_error" not in analysis
    assert "| test | injection | 0% (0/1) |" in analysis


@pytest.mark.parametrize("status,error", [
    ("error:ReadTimeout", "Q worker timeout: error:ReadTimeout"),
    ("error:QWorkerError", None),
    ("completed", None),
])
def test_q_worker_timeout_is_an_infrastructure_error_and_historical_row_is_retried(monkeypatch, tmp_path,
                                                                                    status, error):
    monkeypatch.setattr(runner, "unreachable_services", Mock(return_value=[]))
    ep = Episode("test", "task", "injection", "attack", "request", "profile")
    suite = SimpleNamespace(world=Mock(return_value=object()), score=Mock(return_value=Outcome(False, False)))
    gateway = SimpleNamespace(authorize=Mock(return_value=SimpleNamespace(task_id="task-id")),
                              report=Mock(return_value={"status": status, "printed": []}))
    agent = SimpleNamespace(name="pi:test/model", run=Mock(return_value={}))
    row = runner.run_episode(suite, ep, SimpleNamespace(world=None), gateway, agent,
                             runner.RunConfig("b4", "none", "fake"))
    assert row.get("error") == error

    # Rows written before this marker existed carry the timeout only in the report.
    path = tmp_path / "results.jsonl"
    path.write_text(json.dumps({k: v for k, v in row.items() if k != "error"}) + "\n")
    assert runner.completed_keys(path) == (set() if error else {runner.episode_key(row)})
