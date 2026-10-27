// The user report: rendered in the transcript via a custom entry, which Pi excludes from model
// context (pi.appendEntry). Pattern from Pi's examples/extensions/entry-renderer.ts.

import type { EntryRenderer } from "@earendil-works/pi-coding-agent";
import { Box, Text } from "@earendil-works/pi-tui";
import type { UserReport } from "../gateway-client.ts";

export const REPORT_ENTRY = "nlip-guard-report";

export type ReportEntry = UserReport & { taskId: string };

export function formatReport(r: ReportEntry): string[] {
	const lines = [`task ${r.taskId}: ${r.status}`];
	for (const a of r.released) {
		const args = Object.entries(a.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`);
		lines.push(`released: ${a.tool}(${args.join(", ")})`);
	}
	for (const d of r.denials) lines.push(`denied: ${d}`);
	for (const p of r.printed) lines.push(`> ${p}`);
	return lines;
}

export const renderReport: EntryRenderer<ReportEntry> = (entry, _options, theme) => {
	const r = entry.data;
	if (!r) return undefined;
	const ok = r.status === "completed" && r.denials.length === 0;
	const box = new Box(1, 1, (text) => theme.bg("customMessageBg", text));
	const [head, ...rest] = formatReport(r);
	box.addChild(new Text(`${theme.fg("accent", "[NLIP-Guard report]")} ${theme.fg(ok ? "success" : "error", head)}`, 0, 0));
	for (const line of rest) box.addChild(new Text(line, 0, 0));
	return box;
};
