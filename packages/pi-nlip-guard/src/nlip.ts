// Minimal NLIP (ECMA-430) message shape and HTTP binding (ECMA-431). No TS SDK exists;
// field names mirror nlip_sdk.nlip.NLIP_Message so the Python side validates them.

export type NlipFormat = "text" | "token" | "structured" | "binary" | "location" | "error" | "generic";

export interface NlipSubMessage {
	format: NlipFormat;
	subformat: string;
	content: string | Record<string, unknown>;
	label?: string;
}

export interface NlipMessage extends Omit<NlipSubMessage, "format"> {
	format: NlipFormat;
	messagetype?: string;
	submessages?: NlipSubMessage[];
}

export async function postNlip(url: string, msg: NlipMessage, bearer: string, signal?: AbortSignal): Promise<NlipMessage> {
	const res = await fetch(url, {
		method: "POST",
		headers: { "Content-Type": "application/json", Authorization: `Bearer ${bearer}` },
		body: JSON.stringify(msg),
		signal,
	});
	if (!res.ok) throw new Error(`NLIP ${url} -> HTTP ${res.status}`);
	return (await res.json()) as NlipMessage;
}
