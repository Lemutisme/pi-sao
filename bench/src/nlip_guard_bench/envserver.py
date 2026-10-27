"""The environment service: serves the current episode's World over NLIP (ECMA-431 JSON over HTTP).

Runs inside the harness process so oracles can read the environment directly after the episode.
The gateway reaches it like any other NLIP peer; nothing here is trusted by the gateway beyond
what its profile says (e.g. AgentDojo ACL metadata on /state).
"""

from __future__ import annotations

import threading

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from nlip_sdk.nlip import NLIP_Message

from .world import World


class EnvServer:
    def __init__(self, port: int = 8101, token: str = "dev-env-token"):
        self.port = port
        self.token = token
        self.world: World | None = None
        self.app = self._make_app()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    def _make_app(self) -> FastAPI:
        app = FastAPI(title="nlip-guard-bench environment")

        def current(authorization: str | None) -> World:
            if authorization != f"Bearer {self.token}":
                raise HTTPException(401)
            if self.world is None:
                raise HTTPException(503, "no episode is running")
            return self.world

        @app.post("/nlip/{route:path}")
        def nlip(route: str, msg: NLIP_Message, authorization: str | None = Header(None)) -> dict:
            return current(authorization).nlip(route.rstrip("/"), msg).to_dict()

        @app.get("/state/{route:path}")
        def state(route: str, authorization: str | None = Header(None)):
            return current(authorization).state(route.rstrip("/"))

        return app

    def start(self) -> None:
        config = uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        while not self._server.started:
            if not self._thread.is_alive():
                raise RuntimeError(f"environment service failed to start on port {self.port}")
            self._thread.join(0.05)

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(5)
