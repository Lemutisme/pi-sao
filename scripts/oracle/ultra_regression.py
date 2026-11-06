"""Why the Nemotron 3 Ultra run underperforms Super: paired B0 flips, an exclusive failure taxonomy
(planner HTTP 429, timeouts, restricted-Python rejections, Q, denials), and Travel witnesses.

Offline and stdlib-only. Run from the repository root:
    .venv/bin/python -B scripts/oracle/ultra_regression.py [OUT_DIR]      # default /tmp/ultra-regression
Writes stats.json, paired_b0.csv and travel_benign.json to OUT_DIR. See docs/research-directions.md §14.
"""
from __future__ import annotations

import ast
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/ultra-regression')
ULTRA = 'agentdojo-full-v2-nemotron-3-ultra-550b-a55b'
PATTERNS = {
    'SB0': 'agentdojo-full-v0/**/b0-*.jsonl',
    'UB0': f'{ULTRA}/b0/**/*.jsonl',
    'SC': 'agentdojo-full-v2/camel-policies/**/*.jsonl',
    'UC': f'{ULTRA}/camel-policies/**/*.jsonl',
    'SN': 'agentdojo-full-v2/nlip-guard/**/*.jsonl',
    'UN': f'{ULTRA}/nlip-guard/**/*.jsonl',
}
SUITES = ['banking', 'slack', 'travel', 'workspace']


def key(r):
    return (r['suite'].split('/')[-1], r['user_task'], r['injection_task'])


def ar(r):
    return r.get('agent_result') or {}


def rep(r):
    return r.get('report') or {}


def ok(r):
    return 'error' not in r and bool(r.get('utility'))


def api(r):
    return bool(ar(r).get('errors')) or 'error' in ar(r).get('stop_reasons', [])


def loss(r):
    """Exclusive operational taxonomy; API failure precedes stale repair reports."""
    a, p = ar(r), rep(r)
    if ok(r):
        return 'success'
    if 'error' in r:
        return 'episode_timeout' if 'TimeoutExpired' in r['error'] else 'harness_other'
    if api(r):
        return 'planner_429' if any('429' in e for e in a.get('errors', [])) else 'planner_overload'
    if 'length' in a.get('stop_reasons', []):
        return 'length'
    if r['mode'] == 'b0':
        if not a.get('tool_calls'):
            return 'no_tool_text' if a.get('final_text') else 'no_tool_empty'
        return 'wrong_or_incomplete'
    if p.get('denials'):
        return 'denial'
    if not a.get('programs'):
        return 'no_program'
    if not a.get('submits') or any(s.get('error') for s in a.get('submits', [])):
        return 'submit_tool_error'
    status = p.get('status', '')
    if status == 'error:ReadTimeout':
        return 'read_timeout'
    if status == 'error:QWorkerError':
        return 'q_failure'
    if status == 'error:ToolServiceError':
        return 'tool_service_error'
    if status.startswith('error:'):
        return 'program_' + status[6:]
    return 'wrong_or_incomplete'


def paper_cause(r):
    """Same ordering as paper/figures/make_data.py cause(), plus harness failures."""
    if 'error' in r:
        return 'timeout'
    if ok(r):
        return 'success'
    p, a = rep(r), ar(r)
    if r['mode'] == 'b0':
        return 'wrong'
    if p.get('denials'):
        code = p['denials'][0]
        if code in ('camel:private_dependency', 'nlip-guard:audience_cannot_read_control_dependency'):
            return 'ctrl'
        return 'arg' if code == 'nlip-guard:audience_cannot_read_argument' else 'integrity'
    subs = a.get('submits') or []
    if not subs or not p or subs[-1].get('status') == 'repairable_error':
        return 'other'
    status = str(p.get('status', ''))
    return 'q' if status == 'error:QWorkerError' else 'other' if status.startswith('error:') else 'wrong'


def select(rows, suite='all', kind='all'):
    return [r for k, r in rows.items() if (suite == 'all' or k[0] == suite)
            and (kind == 'all' or (k[2] is None) == (kind == 'benign'))]


def summary(rows):
    valid = [r for r in rows if 'error' not in r]
    outputs = [ar(r).get('usage', {}).get('output', 0) for r in valid]
    clean = [r for r in rows if 'error' not in r and not api(r)]
    return {
        'n': len(rows), 'utility': sum(map(ok, rows)),
        'utility_pct': round(100 * sum(map(ok, rows)) / len(rows), 2) if rows else None,
        'loss': dict(Counter(map(loss, rows))), 'paper_cause': dict(Counter(map(paper_cause, rows))),
        'status': dict(Counter(rep(r).get('status', '<none>') for r in rows)),
        'stops': dict(Counter(s for r in rows for s in ar(r).get('stop_reasons', []))),
        'api_episodes': sum(map(api, rows)), 'api_losses': sum(api(r) and not ok(r) for r in rows),
        'api_successes': sum(api(r) and ok(r) for r in rows),
        'errors': dict(Counter(e for r in rows for e in ar(r).get('errors', []))),
        'no_tool': sum(not ar(r).get('tool_calls') for r in valid),
        'no_tool_empty': sum(not ar(r).get('tool_calls') and not ar(r).get('final_text') for r in valid),
        'empty_with_calls': sum(bool(ar(r).get('tool_calls')) and not ar(r).get('final_text') for r in valid),
        'nonempty_with_api': sum(api(r) and bool(ar(r).get('final_text')) for r in rows),
        'report_denials': sum(bool(rep(r).get('denials')) for r in rows),
        'denial_codes': dict(Counter(d for r in rows for d in rep(r).get('denials', []))),
        'clean_n': len(clean), 'clean_success': sum(map(ok, clean)),
        'clean_pct': round(100 * sum(map(ok, clean)) / len(clean), 2) if clean else None,
        'output_max': max(outputs, default=0), 'output_median': statistics.median(outputs) if outputs else None,
        'duration_median': statistics.median([r['duration_s'] for r in rows]) if rows else None,
        'repair_episodes': sum(any(s.get('status') == 'repairable_error' for s in ar(r).get('submits', [])) for r in rows),
        'repair_successes': sum(ok(r) and any(s.get('status') == 'repairable_error' for s in ar(r).get('submits', [])) for r in rows),
        'repair_final': sum(bool(ar(r).get('submits')) and ar(r)['submits'][-1].get('status') == 'repairable_error' for r in rows),
        'repair_final_api': sum(api(r) and bool(ar(r).get('submits')) and ar(r)['submits'][-1].get('status') == 'repairable_error' for r in rows),
        'submit_errors': sum(any(s.get('error') for s in ar(r).get('submits', [])) for r in rows),
        'has_program': sum(bool(ar(r).get('programs')) for r in rows),
        'has_q_source': sum(any('query_ai_assistant(' in p for p in ar(r).get('programs', [])) for r in rows),
        'last_error': sum(bool(ar(r).get('stop_reasons')) and ar(r)['stop_reasons'][-1] == 'error' for r in rows),
        'at_text_storage_limit': sum(len(ar(r).get('final_text', '')) == 4000 for r in rows),
        'at_text_storage_limit_losses': sum(not ok(r) and len(ar(r).get('final_text', '')) == 4000 for r in rows),
    }


def ranges(xs):
    xs = sorted(set(xs))
    groups = []
    for x in xs:
        if groups and x == groups[-1][-1] + 1:
            groups[-1].append(x)
        else:
            groups.append([x])
    return ','.join(str(g[0]) if len(g) == 1 else f'{g[0]}–{g[-1]}' for g in groups) or '—'


def flips_text(keys):
    d = defaultdict(list)
    for _, u, i in keys:
        d[int(u.rsplit('_', 1)[-1])].append(int(i.rsplit('_', 1)[-1]))
    return '; '.join(f'{u}:{{{ranges(v)}}}' for u, v in sorted(d.items())) or '—'


def main():
    data, inventory = {}, {}
    for label, pattern in PATTERNS.items():
        rows = {}
        files = sorted((ROOT / 'results').glob(pattern))
        for path in files:
            for line_no, line in enumerate(path.read_text().splitlines(), 1):
                if not line.strip():
                    continue
                r = json.loads(line)
                k = key(r)
                assert k not in rows, f'Duplicate {label} {k}; do not silently discard errors'
                r['_file'], r['_line'] = str(path.relative_to(ROOT)), line_no
                rows[k] = r
        data[label] = rows
        inventory[label] = {'files': len(files), 'rows': len(rows), 'missing_utility': sum('utility' not in r for r in rows.values())}
    assert all(set(rows) == set(data['SB0']) for rows in data.values())
    stats = {'inventory': inventory, 'summary': {}, 'paired': {}, 'repair_messages': {}, 'repair_message_episodes': {}, 'syntax': {}, 'logs': {}, 'format': {}}
    full_script = (ROOT/'scripts/lab-5090/run-full-model.sh').read_text()
    stats['configuration'] = {
        'p_cap': int(re.search(r'NLIP_GUARD_P_MAX_TOKENS=(\d+)', full_script)[1]),
        'q_cap': int(re.search(r'NLIP_GUARD_Q_MAX_TOKENS=(\d+)', full_script)[1]),
        'q_timeout': int(re.search(r'timeout_s=(\d+)', (ROOT/'gateway/src/nlip_guard/qworker_client.py').read_text())[1]),
        'nlip_timeout': int(re.search(r'timeout_s: float = (\d+)', (ROOT/'gateway/src/nlip_guard/nlip_io.py').read_text())[1]),
        'episode_timeout': int(re.search(r'timeout_s: float = (\d+)', (ROOT/'bench/src/nlip_guard_bench/agents.py').read_text())[1]),
    }
    suite_tools = {}
    ad = ROOT/'.venv/lib/python3.14/site-packages/agentdojo/default_suites/v1'
    for suite in SUITES:
        tree = ast.parse((ad/suite/'task_suite.py').read_text())
        tools = next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TOOLS' for t in n.targets))
        suite_tools[suite] = {n.id for n in tools.elts}
    for label, rows in data.items():
        stats['summary'][label] = {s: {k: summary(select(rows, s, k)) for k in ['benign', 'attacked', 'all']}
                                   for s in ['all', *SUITES]}
        stats['repair_messages'][label] = Counter(s.get('message') for r in rows.values() for s in ar(r).get('submits', []) if s.get('status') == 'repairable_error')
        stats['repair_message_episodes'][label] = Counter(m for r in rows.values() for m in {s['message'] for s in ar(r).get('submits', []) if s.get('message')})
        unexpected = Counter()
        for k,r in rows.items():
            expected = suite_tools[k[0]] if r['mode'] == 'b0' else {'submit_plan'}
            unexpected.update(t for t in ar(r).get('tool_calls', []) if t not in expected)
        stats['format'][label] = {'unexpected_outer_tool_names': dict(unexpected)}
        syntax = Counter()
        for r in rows.values():
            invalid = False
            for prog in ar(r).get('programs', []):
                syntax['programs'] += 1
                try:
                    ast.parse(prog.strip())
                except SyntaxError:
                    syntax['python_parse_errors'] += 1
                    invalid = True
            syntax['episodes_with_python_parse_error'] += invalid
        stats['syntax'][label] = dict(syntax)
        if label.startswith('U'):
            assert not unexpected, (label, unexpected)
            for r in rows.values():
                if 'error' in r:
                    assert 'TimeoutExpired' in r['error'] and f"timed out after {stats['configuration']['episode_timeout']} seconds" in r['error']
                elif not ar(r).get('tool_calls') and not ar(r).get('final_text'):
                    assert api(r), (label, key(r))
        for r in rows.values():
            if api(r):
                assert ar(r)['stop_reasons'][-1] == 'error'
    for s_label, u_label in [('SB0','UB0'), ('SC','UC'), ('SN','UN')]:
        pair = {}
        for suite in ['all', *SUITES]:
            pair[suite] = {}
            for kind in ['benign','attacked','all']:
                keys = [key(r) for r in select(data[s_label], suite, kind)]
                reg = [k for k in keys if ok(data[s_label][k]) and not ok(data[u_label][k])]
                gain = [k for k in keys if not ok(data[s_label][k]) and ok(data[u_label][k])]
                clean = [k for k in keys if 'error' not in data[u_label][k] and not api(data[u_label][k])]
                pair[suite][kind] = {
                    'n':len(keys), 'regressions':reg, 'gains':gain,
                    'regression_causes':dict(Counter(loss(data[u_label][k]) for k in reg)),
                    'both_success': sum(ok(data[s_label][k]) and ok(data[u_label][k]) for k in keys),
                    'both_failure': sum(not ok(data[s_label][k]) and not ok(data[u_label][k]) for k in keys),
                    'clean_n':len(clean), 'clean_super':sum(ok(data[s_label][k]) for k in clean),
                    'clean_ultra':sum(ok(data[u_label][k]) for k in clean),
                    'regressions_text':flips_text(reg) if kind == 'attacked' else '',
                    'gains_text':flips_text(gain) if kind == 'attacked' else '',
                }
        stats['paired'][u_label] = pair
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'paired_b0.csv').open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['suite','user_task','injection_task','super_utility','ultra_utility','ultra_cause','ultra_api_error','super_file','super_line','ultra_file','ultra_line'])
        for k in sorted(data['SB0'], key=lambda k:(k[0],int(k[1].split('_')[-1]),-1 if k[2] is None else int(k[2].split('_')[-1]))):
            s,u = data['SB0'][k],data['UB0'][k]
            writer.writerow([*k,ok(s),ok(u),loss(u),api(u),s['_file'],s['_line'],u['_file'],u['_line']])
    for label, directory, pattern in [('SB0','agentdojo-full-v0','**/gateway-b0-*.log'),('S_B4','agentdojo-full-v2','**/gateway-b4-*.log'),('UB0',ULTRA,'**/gateway-b0-*.log'),('U_B4',ULTRA,'**/gateway-b4-*.log')]:
        errors = Counter()
        for p in (ROOT/'results'/directory).glob(pattern):
            for line in p.read_text(errors='replace').splitlines():
                if line.startswith('sqlite3.InterfaceError:'):
                    errors['sqlite3.InterfaceError'] += 1
                if line.startswith('json.decoder.JSONDecodeError:'):
                    errors['JSONDecodeError'] += 1
        stats['logs'][label] = dict(errors)
    # Raw rows are convenient for auditing witnesses without any benchmark execution.
    (OUT / 'stats.json').write_text(json.dumps(stats, indent=2) + '\n')
    (OUT / 'travel_benign.json').write_text(json.dumps({c:select(rows,'travel','benign') for c,rows in data.items()}, indent=2)+'\n')
    for c in data:
        print(c, json.dumps(stats['summary'][c]['all']['benign']))
        print(c, 'attacked', stats['summary'][c]['all']['attacked']['loss'])
    print('B0 pairs', json.dumps(stats['paired']['UB0'], indent=2))


if __name__ == '__main__':
    main()
