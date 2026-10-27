// Client for the NLIP-Guard gateway (docs/architecture.md §4). Shared by the extension and the
// evaluation harness. User calls carry the user's credential; plan calls carry the task-scoped
// planner token. Error messages never include response bodies.

import { postNlip } from "./nlip.ts";

export type Mode = "b0" | "b1" | "b2" | "b3" | "b4";
export type Ablation = "none" | "trust_claims" | "q_to_p" | "normal_mode";

export interface AuthorityFields {
	allowed_suppliers: string[];
	budget_cents: number;
	delivery_address: string;
	allowed_actions?: string[];
	allowed_recipients?: Record<string, string[]>;
}

export interface AuthorityRequest {
	task_id?: string; // omit to create a task; set to record a new authority version
	profile?: string;
	mode?: Mode;
	ablation?: Ablation;
	authority: AuthorityFields;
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

export async function fetchManifest(gateway: string, profile: string): Promise<string> {
	const res = await fetch(`${gateway}/manifest/${encodeURIComponent(profile)}`);
	if (!res.ok) throw new Error(`manifest ${profile} -> HTTP ${res.status}`);
	return ((await res.json()) as { stubs: string }).stubs;
}

export async function fetchReport(gateway: string, userToken: string, taskId: string): Promise<UserReport> {
	const res = await fetch(`${gateway}/report/${encodeURIComponent(taskId)}`, {
		headers: { Authorization: `Bearer ${userToken}` },
	});
	if (!res.ok) throw new Error(`report ${taskId} -> HTTP ${res.status}`);
	return (await res.json()) as UserReport;
}
