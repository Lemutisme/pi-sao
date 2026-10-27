// A ResourceLoader with no discovery, adapted from Pi's examples/sdk/12-full-control.ts.
// Both P and Q use it: the default loader would pull AGENTS.md/CLAUDE.md, user extensions,
// skills and MCP servers from the cwd and ~/.pi, i.e. untrusted instructions and extra tools.

import { createExtensionRuntime, type ResourceLoader } from "@earendil-works/pi-coding-agent";

export function isolatedLoader(systemPrompt: string): ResourceLoader {
	return {
		getExtensions: () => ({ extensions: [], errors: [], runtime: createExtensionRuntime() }),
		getSkills: () => ({ skills: [], diagnostics: [] }),
		getPrompts: () => ({ prompts: [], diagnostics: [] }),
		getThemes: () => ({ themes: [], diagnostics: [] }),
		getAgentsFiles: () => ({ agentsFiles: [] }),
		getSystemPrompt: () => systemPrompt,
		getSystemPromptSource: () => undefined,
		getAppendSystemPrompt: () => [],
		getAppendSystemPromptSources: () => [],
		extendResources: () => {},
		reload: async () => {},
	};
}
