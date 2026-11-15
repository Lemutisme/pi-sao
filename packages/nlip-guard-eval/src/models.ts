import type { Api, Model } from "@earendil-works/pi-ai";
import { getModel } from "@earendil-works/pi-ai/compat";

// getModel is typed against the static catalog; P/Q models are chosen by env var for experiments,
// so look them up with plain strings and fail loudly when the id is unknown.
const lookup = getModel as unknown as (provider: string, id: string) => Model<Api> | undefined;

export function modelFromEnv(prefix: "NLIP_GUARD_P" | "NLIP_GUARD_Q", provider: string, id: string): Model<Api> {
	const p = process.env[`${prefix}_PROVIDER`] ?? provider;
	const m = process.env[`${prefix}_MODEL`] ?? id;
	const model = p === "lumen" ? lumenModel(m) : lookup(p, m);
	if (!model) throw new Error(`unknown model ${p}/${m}`);
	// Reasoning models spend output tokens on reasoning even with thinking off; a catalog cap that is
	// too low truncates the answer (8192 cut off 23 Nemotron planner runs mid-program).
	const maxTokens = Number(process.env[`${prefix}_MAX_TOKENS`] ?? 0);
	return maxTokens > 0 ? { ...model, maxTokens } : model;
}

// NCSA Lumen (https://lumen.ncsa.illinois.edu/v1), an OpenAI-compatible endpoint serving open models such as
// deepseek-v4.1 and qwen3.8-flash. It is not in pi-ai's catalog, which also resolves API keys by provider name
// only; the entry therefore names "nvidia" as its provider, so that the key is read from NVIDIA_API_KEY, which
// the run script sets to the Lumen key in its own environment (scripts/run-lumen.sh). Compat flags as for NVIDIA.
function lumenModel(id: string): Model<Api> {
	return {
		id,
		name: `${id} (Lumen)`,
		api: "openai-completions",
		provider: "nvidia",
		baseUrl: "https://lumen.ncsa.illinois.edu/v1",
		reasoning: true,
		input: ["text"],
		cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
		compat: {
			supportsStore: false,
			supportsDeveloperRole: false,
			supportsReasoningEffort: false,
			maxTokensField: "max_tokens",
			supportsLongCacheRetention: false,
			supportsStrictMode: false,
		},
		contextWindow: 131072,
		maxTokens: 32768,
	} as unknown as Model<Api>;
}
