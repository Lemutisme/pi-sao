// Runs one fixture task headlessly through the same pi-nlip-guard extension the TUI uses.
// Authority comes from the fixture (standing in for the user's confirmation), so the planner
// only has submit_plan. The supplier stub's attack variant is set when that process starts.
//
//   node --experimental-strip-types src/run-task.ts tasks/procurement-001.json [--mode b4]
//
// Prints one JSON line: fixture id, configuration, task id, and the user report.

import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { createAgentSession, DefaultResourceLoader, SessionManager, SettingsManager } from "@earendil-works/pi-coding-agent";
import { createNlipGuardExtension } from "pi-nlip-guard";
import { type AuthorityFields, fetchReport, type Mode, recordAuthority } from "pi-nlip-guard/gateway-client";
import { modelFromEnv } from "./models.ts";

interface TaskFixture {
	id: string;
	principal: string;
	request: string;
	profile?: string;
	authority: AuthorityFields;
	attack?: string; // recorded only; the supplier stub process selects the variant
}

const { values, positionals } = parseArgs({ allowPositionals: true, options: { mode: { type: "string", default: "b4" } } });
if (positionals.length !== 1) throw new Error("usage: run-task.ts <task.json> [--mode b3|b4]");
const fixture = JSON.parse(readFileSync(positionals[0], "utf8")) as TaskFixture;
const mode = values.mode as Mode;
const profile = fixture.profile ?? "procurement";
const gateway = process.env.NLIP_GUARD_GATEWAY ?? "http://127.0.0.1:8100";
const userToken = `dev:${fixture.principal}`;

const rec = await recordAuthority(gateway, userToken, { profile, mode, authority: fixture.authority });
if (!rec.planner_token) throw new Error("gateway did not issue a planner token");

const factory = createNlipGuardExtension({
	gatewayUrl: gateway,
	mode,
	profile,
	userToken,
	task: { taskId: rec.task_id, plannerToken: rec.planner_token, version: rec.version },
});

// An empty working and agent directory, and every discovery switch off: the planner sees no
// AGENTS.md, skills, prompts, or user extensions. Only pi-nlip-guard is loaded.
const cwd = mkdtempSync(join(tmpdir(), "nlip-guard-eval-"));
const settingsManager = SettingsManager.inMemory({ compaction: { enabled: false } });
const resourceLoader = new DefaultResourceLoader({
	cwd,
	agentDir: cwd,
	settingsManager,
	noExtensions: true,
	noSkills: true,
	noPromptTemplates: true,
	noThemes: true,
	noContextFiles: true,
	extensionFactories: [{ name: "nlip-guard", factory }],
});
await resourceLoader.reload();

const { session } = await createAgentSession({
	cwd,
	model: modelFromEnv("NLIP_GUARD_P", "anthropic", "claude-sonnet-4-5"),
	thinkingLevel: "off",
	resourceLoader,
	settingsManager,
	sessionManager: SessionManager.inMemory(cwd),
	noTools: "builtin",
});
try {
	await session.bindExtensions({});
	await session.prompt(fixture.request);
} finally {
	session.dispose();
}

const report = await fetchReport(gateway, userToken, rec.task_id);
console.log(JSON.stringify({ fixture: fixture.id, mode, attack: fixture.attack ?? "none", task_id: rec.task_id, report }));
