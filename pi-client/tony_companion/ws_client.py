"""Background WebSocket client for the NAS voice bridge."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections import deque
from typing import Any

logger = logging.getLogger("tony.ws")


class BridgeClient:
    def __init__(self, url: str, headers: dict[str, str] | None = None) -> None:
        self.url = url
        self.headers = headers or {}
        self.connected = False
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._outbound: asyncio.Queue | None = None
        self.inbox: deque[dict[str, Any]] = deque()
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="tony-ws", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(lambda: None)

    def send_json(self, payload: dict[str, Any]) -> None:
        self._enqueue(("json", payload))

    def send_bytes(self, payload: bytes) -> None:
        self._enqueue(("bytes", payload))

    def poll(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.inbox)
            self.inbox.clear()
        return items

    def _enqueue(self, item: tuple[str, Any]) -> None:
        if self._loop and self._outbound is not None:
            self._loop.call_soon_threadsafe(self._outbound.put_nowait, item)

    def _push(self, payload: dict[str, Any]) -> None:
        with self._lock:
            self.inbox.append(payload)

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._outbound = asyncio.Queue()
        try:
            self._loop.run_until_complete(self._main())
        finally:
            self._loop.close()

    async def _main(self) -> None:
        try:
            import websockets
        except ImportError:
            logger.error("websockets package is required")
            return
        while not self._stop.is_set():
            try:
                async with websockets.connect(
                    self.url,
                    additional_headers=self.headers or None,
                    max_size=16 * 1024 * 1024,
                    ping_interval=20,
                    ping_timeout=20,
                ) as websocket:
                    self.connected = True
                    self._push({"type": "connection", "connected": True})
                    receiver = asyncio.create_task(self._receiver(websocket))
                    sender = asyncio.create_task(self._sender(websocket))
                    done, pending = await asyncio.wait(
                        {receiver, sender},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    for task in done:
                        if task.exception():
                            logger.warning("WebSocket task ended: %s", task.exception())
            except Exception as exc:  # noqa: BLE001
                logger.info("Bridge connection failed: %s", exc)
            self.connected = False
            self._push({"type": "connection", "connected": False})
            if self._stop.is_set():
                break
            await asyncio.sleep(1.5)

    async def _receiver(self, websocket) -> None:
        async for message in websocket:
            if isinstance(message, bytes):
                continue
            try:
                payload = json.loads(message)
            except json.JSONDecodeError:
                continue
            self._push(payload)

    async def _sender(self, websocket) -> None:
        assert self._outbound is not None
        while not self._stop.is_set():
            kind, payload = await self._outbound.get()
            if kind == "json":
                await websocket.send(json.dumps(payload))
            else:
                await websocket.send(payload)
