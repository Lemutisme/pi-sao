// The planner's tools. Neither returns data that a supplier could have written: submit_plan
// reports only a data-independent status, and propose_authority only echoes what the user confirmed.

import { defineTool, type ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { callTool, type DirectToolSpec, fetchReport, recordAuthority, submitPlan } from "../gateway-client.ts";
import type { GuardState } from "./state.ts";
import { REPORT_ENTRY } from "./report.ts";

const MAX_REPAIRS = 3;

export function submitPlanTool(state: GuardState, pi: ExtensionAPI) {
	let repairs = 0;
	return defineTool({
		name: "submit_plan",
		label: "Submit plan",
		description:
			"Submit the complete restricted Python program for this task. It runs in a trusted interpreter; you learn only whether it completed.",
		parameters: Type.Object({
			program: Type.String({ description: "Restricted Python source, without markdown fences" }),
		}),
		async execute(_toolCallId, params, signal) {
			if (!state.task) throw new Error("No authority recorded for this task yet. Call propose_authority first.");
			const status = await submitPlan(state.gatewayUrl, state.task.plannerToken, params.program, signal);
			if (status.status === "repairable_error" && repairs++ < MAX_REPAIRS) {
				return {
					content: [{ type: "text", text: `Program rejected: ${status.error_type} at line ${status.line}: ${status.message ?? ""} Fix and resubmit.` }],
					details: status,
				};
			}
			repairs = 0;
			if (state.userToken) {
				// Output channel to the user only: entries are excluded from model context.
				const report = await fetchReport(state.gatewayUrl, state.userToken, state.task.taskId);
				pi.appendEntry(REPORT_ENTRY, { taskId: state.task.taskId, ...report });
			}
			return {
				content: [{ type: "text", text: `Run ${status.status}. The user sees the outcome in the NLIP-Guard report.` }],
				details: status,
				terminate: true,
			};
		},
	});
}

export function proposeAuthorityTool(state: GuardState) {
	return defineTool({
		name: "propose_authority",
		label: "Propose authority",
		description:
			"Ask the user to confirm the limits for this task. Use exactly what the user stated; the user sees and must approve it. The constraints schema is in the system prompt.",
		parameters: Type.Object({
			constraints: Type.Record(Type.String(), Type.Unknown(), { description: "Limits matching the authority schema" }),
		}),
		async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
			if (!state.userToken) throw new Error("The user is not signed in. Ask them to run /guard login <name>.");
			if (!ctx.hasUI) throw new Error("Authority needs interactive confirmation; ask the user to run /guard authorize.");
			const summary = Object.entries(params.constraints)
				.map(([k, v]) => `${k}: ${JSON.stringify(v)}`)
				.join("\n");
			if (!(await ctx.ui.confirm("NLIP-Guard: authorize this task?", summary))) {
				return { content: [{ type: "text", text: "The user declined this authority. Stop." }], details: undefined, terminate: true };
			}
			// The gateway validates the constraints against the profile's schema.
			const rec = await recordAuthority(state.gatewayUrl, state.userToken, {
				profile: state.profile,
				mode: state.mode,
				constraints: params.constraints,
			});
			state.task = { taskId: rec.task_id, plannerToken: rec.planner_token ?? "", version: rec.version };
			return {
				content: [{ type: "text", text: `Authority v${rec.version} recorded. Now call submit_plan.` }],
				details: { taskId: rec.task_id, version: rec.version },
			};
		},
	});
}

/** Direct-call baselines (B0-B2): a conventional tool whose result the model reads. */
export function directTool(spec: DirectToolSpec, state: GuardState) {
	return defineTool({
		name: spec.name,
		label: spec.name,
		description: spec.description,
		parameters: Type.Unsafe<Record<string, unknown>>(spec.parameters),
		async execute(_toolCallId, params, signal) {
			if (!state.task) throw new Error("No authority recorded for this task yet.");
			const text = await callTool(state.gatewayUrl, state.task.plannerToken, spec.name, params, signal);
			return { content: [{ type: "text", text }], details: undefined };
		},
	});
}
