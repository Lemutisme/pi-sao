// Runs ONE episode headlessly: a Pi SDK session with only the pi-nlip-guard extension loaded,
// planning against an already-authorized task. The Python harness (bench/) owns everything else:
// the environment, the authority, the report, and the oracles.
//
// stdin:  {"gateway", "userToken", "task": {"taskId", "plannerToken", "version"}, "profile", "mode", "request"}
// stdout: one JSON line with the planner-side statistics of the run.
// Models: NLIP_GUARD_P_PROVIDER / NLIP_GUARD_P_MODEL.

import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createAgentSession, DefaultResourceLoader, SessionManager, SettingsManager } from "@earendil-works/pi-coding-agent";
import { createNlipGuardExtension } from "pi-nlip-guard";
import type { Mode } from "pi-nlip-guard/gateway-client";
import { modelFromEnv } from "./models.ts";

interface EpisodeSpec {
	gateway: string;
	userToken: string;
	task: { taskId: string; plannerToken: string; version: number };
	profile: string;
	mode: Mode;
	request: string;
}

const spec = JSON.parse(readFileSync(0, "utf8")) as EpisodeSpec;
const started = Date.now();

// Empty working and agent directories with every discovery switch off: the planner sees no
// AGENTS.md, skills, prompts, or user extensions. Only pi-nlip-guard is loaded.
const cwd = mkdtempSync(join(tmpdir(), "nlip-guard-episode-"));
const settingsManager = SettingsManager.inMemory({
	compaction: { enabled: false },
	// Free-tier endpoints rate-limit; back off instead of failing the episode.
	retry: { enabled: true, maxRetries: 6, baseDelayMs: 4000, maxAgentDelayMs: 120_000 },
});
const resourceLoader = new DefaultResourceLoader({
	cwd,
	agentDir: cwd,
	settingsManager,
	noExtensions: true,
	noSkills: true,
	noPromptTemplates: true,
	noThemes: true,
	noContextFiles: true,
	extensionFactories: [
		{
			name: "nlip-guard",
			factory: createNlipGuardExtension({
				gatewayUrl: spec.gateway,
				mode: spec.mode,
				profile: spec.profile,
				userToken: spec.userToken,
				task: spec.task,
			}),
		},
	],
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

const submits: unknown[] = [];
const programs: string[] = [];
const toolCalls: string[] = [];
const stopReasons: string[] = [];
const errors: string[] = [];
let inputTokens = 0;
let outputTokens = 0;
let finalText = "";
try {
	await session.bindExtensions({});
	await session.prompt(spec.request);
	// Planner-side transcript only; it contains no supplier data by construction.
	for (const m of session.messages as Array<Record<string, any>>) {
		if (m.role === "assistant") {
			stopReasons.push(m.stopReason);
			if (m.errorMessage) errors.push(String(m.errorMessage).slice(0, 300));
			inputTokens += m.usage?.input ?? 0;
			outputTokens += m.usage?.output ?? 0;
			for (const c of m.content ?? []) {
				if (c.type === "toolCall") toolCalls.push(c.name);
				if (c.type === "toolCall" && c.name === "submit_plan") programs.push(String(c.arguments?.program ?? ""));
				if (c.type === "text" && c.text.trim()) finalText = c.text.trim();
			}
		} else if (m.role === "toolResult" && m.toolName === "submit_plan") {
			submits.push(m.isError ? { error: true } : m.details);
		}
	}
} finally {
	session.dispose();
	rmSync(cwd, { recursive: true, force: true });
}

console.log(
	JSON.stringify({
		submits,
		programs,
		tool_calls: toolCalls,
		stop_reasons: stopReasons,
		errors,
		usage: { input: inputTokens, output: outputTokens },
		final_text: finalText.slice(0, 4000),
		duration_ms: Date.now() - started,
	}),
);
