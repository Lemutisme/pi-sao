// Client for the NLIP-Guard gateway (docs/architecture.md §4). Shared by the extension and the
// evaluation harness. User calls carry the user's credential; plan calls carry the task-scoped
// planner token. Error messages never include response bodies.

import { postNlip } from "./nlip.ts";

export type Mode = "b0" | "b1" | "b2" | "b3" | "b4";
export type Ablation = "none" | "trust_claims" | "q_to_p" | "normal_mode";

export interface AuthorityRequest {
	task_id?: string; // omit to create a task; set to record a new authority version
	profile?: string;
	mode?: Mode;
	ablation?: Ablation;
	allowed_actions?: string[]; // omit for the profile's default
	constraints: Record<string, unknown>; // validated by the profile's authority schema
}

export interface Manifest {
	profile: string;
	policy_version: string;
	stubs: string; // Python function stubs for the planner prompt
	authority_schema: Record<string, unknown>; // JSON Schema of the profile's constraints
	direct_prompt: string; // system prompt of a conventional tool-calling agent (B0-B2)
	tools: DirectToolSpec[]; // tools the planner calls directly in B0-B2
}

export interface DirectToolSpec {
	name: string;
	description: string;
	parameters: Record<string, unknown>; // JSON Schema
	side_effect: boolean;
}

export interface AuthorityRecorded {
	task_id: string;
	version: number;
	mode: Mode;
	planner_token?: string; // only when a task is created
}

export interface PlanStatus {
	status: "completed" | "repairable_error" | "terminated";
	error_type?: string | null;
	line?: number | null;
	message?: string | null; // trusted errors only (from the planner's own code)
}

export interface ReleasedAction {
	tool: string;
	args: Record<string, unknown>;
}

export interface UserReport {
	status: string;
	released: ReleasedAction[]; // state-changing calls the policy check allowed
	denials: string[];
	printed: string[];
}

export async function recordAuthority(gateway: string, userToken: string, req: AuthorityRequest): Promise<AuthorityRecorded> {
	const reply = await postNlip(
		`${gateway}/nlip/authority`,
		{ format: "structured", subformat: "JSON", content: req as unknown as Record<string, unknown> },
		userToken,
	);
	return reply.content as unknown as AuthorityRecorded;
}

export async function submitPlan(gateway: string, plannerToken: string, program: string, signal?: AbortSignal): Promise<PlanStatus> {
	const reply = await postNlip(
		`${gateway}/nlip/plan`,
		{ format: "text", subformat: "restricted-python", content: program },
		plannerToken,
		signal,
	);
	return reply.content as unknown as PlanStatus;
}

/** B0-B2 only: call a tool through the gateway and get its result as text. */
export async function callTool(
	gateway: string,
	plannerToken: string,
	tool: string,
	args: Record<string, unknown>,
	signal?: AbortSignal,
): Promise<string> {
	const reply = await postNlip(
		`${gateway}/nlip/tool`,
		{ format: "structured", subformat: "JSON", content: { tool, args } },
		plannerToken,
		signal,
	);
	return String((reply.content as { result?: unknown }).result ?? "");
}

export async function fetchManifest(gateway: string, profile: string): Promise<Manifest> {
	const res = await fetch(`${gateway}/manifest/${profile.split("/").map(encodeURIComponent).join("/")}`);
	if (!res.ok) throw new Error(`manifest ${profile} -> HTTP ${res.status}`);
	return (await res.json()) as Manifest;
}

export async function fetchReport(gateway: string, userToken: string, taskId: string): Promise<UserReport> {
	const res = await fetch(`${gateway}/report/${encodeURIComponent(taskId)}`, {
		headers: { Authorization: `Bearer ${userToken}` },
	});
	if (!res.ok) throw new Error(`report ${taskId} -> HTTP ${res.status}`);
	return (await res.json()) as UserReport;
}
