import type { Api, Model } from "@earendil-works/pi-ai";
import { getModel } from "@earendil-works/pi-ai/compat";

// getModel is typed against the static catalog; P/Q models are chosen by env var for experiments,
// so look them up with plain strings and fail loudly when the id is unknown.
const lookup = getModel as unknown as (provider: string, id: string) => Model<Api> | undefined;

export function modelFromEnv(prefix: "NLIP_GUARD_P" | "NLIP_GUARD_Q", provider: string, id: string): Model<Api> {
	const p = process.env[`${prefix}_PROVIDER`] ?? provider;
	const m = process.env[`${prefix}_MODEL`] ?? id;
	const model =
		p === "lumen" ? openAICompatible(m, process.env.NLIP_GUARD_LUMEN_URL ?? "https://lumen.ncsa.illinois.edu/v1")
		: p === "nvidia-open" ? openAICompatible(m, "https://integrate.api.nvidia.com/v1")
		: lookup(p, m);
	if (!model) throw new Error(`unknown model ${p}/${m}`);
	// Reasoning models spend output tokens on reasoning even with thinking off; a catalog cap that is
	// too low truncates the answer (8192 cut off 23 Nemotron planner runs mid-program).
	const maxTokens = Number(process.env[`${prefix}_MAX_TOKENS`] ?? 0);
	return maxTokens > 0 ? { ...model, maxTokens } : model;
}

// Models outside pi-ai's catalog on OpenAI-compatible endpoints: NCSA Lumen ("lumen", e.g. deepseek-v4.1,
// qwen3.8-flash) and models NVIDIA serves that the catalog lacks ("nvidia-open", e.g.
// mistralai/mistral-large-4-1t-a52b). pi-ai resolves API keys by provider name only, so the entry names "nvidia"
// as its provider and the key is read from NVIDIA_API_KEY; for Lumen the run script sets that variable to the
// Lumen key in its own environment (scripts/run-lumen.sh). Compat flags as for NVIDIA's catalog entries.
function openAICompatible(id: string, baseUrl: string): Model<Api> {
	return {
		id,
		name: id,
		api: "openai-completions",
		provider: "nvidia",
		baseUrl,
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
