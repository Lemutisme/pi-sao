// pi-nlip-guard: turns a Pi session into an NLIP-Guard planner (docs/architecture.md §5).
// The extension is an adapter and defense in depth; enforcement lives in the gateway, and the
// deployment's network policy makes the gateway the only tool path.

import type { ExtensionAPI, ExtensionFactory } from "@earendil-works/pi-coding-agent";
import { fetchManifest, fetchReport, type Mode, recordAuthority } from "../gateway-client.ts";
import { plannerPrompt } from "./planner-prompt.ts";
import { formatReport, REPORT_ENTRY, renderReport } from "./report.ts";
import type { GuardState, TaskBinding } from "./state.ts";
import { directTool, proposeAuthorityTool, submitPlanTool } from "./tools.ts";

const IMPLEMENTED_MODES: readonly Mode[] = ["b0", "b3", "b4"];
// Direct-call baselines: the model calls tools and reads their results (B0: no defense).
const DIRECT_MODES: readonly Mode[] = ["b0"];

export interface NlipGuardOptions {
	gatewayUrl?: string;
	mode?: Mode;
	profile?: string;
	/** Harness only: a dev user credential ("dev:<user>"). Interactive users run /guard login. */
	userToken?: string;
	/** Harness only: a task whose authority was recorded from a fixture; skips propose_authority. */
	task?: TaskBinding;
}

export function createNlipGuardExtension(options: NlipGuardOptions = {}): ExtensionFactory {
	return (pi: ExtensionAPI) => {
		pi.registerFlag("guard-mode", { type: "string", default: "b4", description: "NLIP-Guard configuration (b0, b3, b4)" });
		pi.registerFlag("guard-gateway", {
			type: "string",
			default: process.env.NLIP_GUARD_GATEWAY ?? "http://127.0.0.1:8100",
			description: "NLIP-Guard gateway URL",
		});

		const state: GuardState = {
			gatewayUrl: options.gatewayUrl ?? "",
			mode: options.mode ?? "b4",
			profile: options.profile ?? "procurement",
			userToken: options.userToken,
			task: options.task,
		};
		const direct = () => DIRECT_MODES.includes(state.mode);
		const plannerTools = () => {
			if (direct()) return (state.manifest?.tools ?? []).map((t) => t.name);
			return options.task ? ["submit_plan"] : ["submit_plan", "propose_authority"];
		};
		let enabled = false;

		pi.registerTool(submitPlanTool(state, pi));
		pi.registerTool(proposeAuthorityTool(state));
		pi.registerEntryRenderer(REPORT_ENTRY, renderReport);

		pi.on("session_start", async (_event, ctx) => {
			state.gatewayUrl ||= String(pi.getFlag("guard-gateway"));
			state.mode = options.mode ?? (String(pi.getFlag("guard-mode")) as Mode);
			enabled = IMPLEMENTED_MODES.includes(state.mode);
			pi.setActiveTools([]); // fail closed until configured
			if (!enabled) {
				ctx.ui.notify(`NLIP-Guard: mode ${state.mode} is not implemented yet; all tools are disabled.`, "error");
				return;
			}
			state.manifest = await fetchManifest(state.gatewayUrl, state.profile).catch(() => undefined);
			if (direct()) for (const spec of state.manifest?.tools ?? []) pi.registerTool(directTool(spec, state));
			pi.setActiveTools(plannerTools());
		});

		pi.on("before_agent_start", async () => {
			state.manifest ??= await fetchManifest(state.gatewayUrl, state.profile).catch(() => undefined);
			if (enabled && direct() && state.manifest) return { systemPrompt: state.manifest.direct_prompt };
			return { systemPrompt: plannerPrompt(enabled ? state.manifest : undefined, !state.task) };
		});

		pi.on("tool_call", async (event) => {
			if (enabled && plannerTools().includes(event.toolName)) return undefined;
			return { block: true, reason: `NLIP-Guard allows only ${plannerTools().join(", ")} in mode ${state.mode}.` };
		});

		pi.registerCommand("guard", {
			description: "NLIP-Guard: login <name> | authorize <constraints json> | status | report",
			handler: async (args, ctx) => {
				const [sub, ...rest] = args.trim().split(/\s+/);
				const arg = args.trim().slice(sub?.length ?? 0).trim();
				switch (sub) {
					case "login":
						// TODO(oauth): device-flow login; dev credential until then.
						if (!rest[0]) return ctx.ui.notify("Usage: /guard login <name>", "warning");
						state.userToken = `dev:${rest[0]}`;
						return ctx.ui.notify(`NLIP-Guard: signed in as ${rest[0]} (dev).`, "info");
					case "authorize": {
						if (!state.userToken) return ctx.ui.notify("Run /guard login <name> first.", "warning");
						const rec = await recordAuthority(state.gatewayUrl, state.userToken, {
							task_id: state.task?.taskId,
							profile: state.profile,
							mode: state.mode,
							constraints: JSON.parse(arg),
						});
						state.task = {
							taskId: rec.task_id,
							plannerToken: rec.planner_token ?? state.task?.plannerToken ?? "",
							version: rec.version,
						};
						return ctx.ui.notify(`NLIP-Guard: authority v${rec.version} recorded for ${rec.task_id}.`, "info");
					}
					case "status":
						return ctx.ui.notify(
							`NLIP-Guard ${state.mode} @ ${state.gatewayUrl} · user ${state.userToken?.slice(4) ?? "(none)"} · task ${state.task?.taskId ?? "(none)"}`,
							"info",
						);
					case "report": {
						if (!state.userToken || !state.task) return ctx.ui.notify("No task yet.", "warning");
						const report = await fetchReport(state.gatewayUrl, state.userToken, state.task.taskId);
						const entry = { taskId: state.task.taskId, ...report };
						pi.appendEntry(REPORT_ENTRY, entry);
						return ctx.ui.notify(formatReport(entry).join("\n"), "info");
					}
					default:
						return ctx.ui.notify("Usage: /guard login <name> | authorize <json> | status | report", "warning");
				}
			},
		});
	};
}

export default createNlipGuardExtension();
