import type { Manifest, Mode } from "../gateway-client.ts";

export interface TaskBinding {
	taskId: string;
	plannerToken: string; // task-scoped; the user's credential never reaches the planner
	version: number;
}

export interface GuardState {
	gatewayUrl: string;
	mode: Mode;
	profile: string;
	userToken?: string; // "dev:<user>" until OAuth; held by the extension, not the model
	task?: TaskBinding;
	manifest?: Manifest; // planner-facing stubs and authority schema from the gateway
}
