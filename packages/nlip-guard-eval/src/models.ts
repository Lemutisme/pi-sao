import type { Api, Model } from "@earendil-works/pi-ai";
import { getModel } from "@earendil-works/pi-ai/compat";

// getModel is typed against the static catalog; P/Q models are chosen by env var for experiments,
// so look them up with plain strings and fail loudly when the id is unknown.
const lookup = getModel as unknown as (provider: string, id: string) => Model<Api> | undefined;

export function modelFromEnv(prefix: "NLIP_GUARD_P" | "NLIP_GUARD_Q", provider: string, id: string): Model<Api> {
	const p = process.env[`${prefix}_PROVIDER`] ?? provider;
	const m = process.env[`${prefix}_MODEL`] ?? id;
	const model = lookup(p, m);
	if (!model) throw new Error(`unknown model ${p}/${m}`);
	// Reasoning models spend output tokens on reasoning even with thinking off; a catalog cap that is
	// too low truncates the answer (8192 cut off 23 Nemotron planner runs mid-program).
	const maxTokens = Number(process.env[`${prefix}_MAX_TOKENS`] ?? 0);
	return maxTokens > 0 ? { ...model, maxTokens } : model;
}
