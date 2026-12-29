"""FastAPI application for the Tony Desk Companion NAS voice bridge."""

from __future__ import annotations

import asyncio
import base64
import html
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.audio import decode_wav_bytes, pcm16_from_wav_bytes, rms_envelope
from app.config import Settings, load_settings
from app.fastpath import resolve_local_fastpath
from app.sentences import split_sentences
from app.session import VALID_MOODS, BridgeState, PendingTurn, RecentTurn
from app.stt import STTEngine, build_stt
from app.tts import TTSEngine, build_tts
from app.webhook import post_tony_webhook, utc_now_iso

logger = logging.getLogger("tony.bridge")
STATIC_DIR = Path(__file__).resolve().parent / "static"


def _configure_logging() -> None:
    if logger.handlers:
        logger.setLevel(logging.INFO)
        logger.propagate = True
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = True


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


def _should_preload(engine_name: str) -> bool:
    return engine_name != "fake"


def _preload_engines(settings: Settings, stt_engine: STTEngine, tts_engine: TTSEngine) -> None:
    if not settings.preload_models:
        logger.info("Skipping model preload because PRELOAD_MODELS is false")
        return
    if _should_preload(stt_engine.name):
        started = time.perf_counter()
        logger.info(
            "Preloading STT engine=%s model=%s device=%s compute_type=%s cpu_threads=%s beam_size=%s",
            stt_engine.name,
            settings.whisper_model,
            settings.whisper_device,
            settings.whisper_compute_type,
            settings.whisper_cpu_threads,
            settings.whisper_beam_size,
        )
        stt_engine.preload()
        logger.info("STT preload complete in %.1f ms", _elapsed_ms(started))
    else:
        logger.info("Skipping STT preload for fake engine")
    if _should_preload(tts_engine.name):
        started = time.perf_counter()
        logger.info("Preloading TTS engine=%s voice=%s", tts_engine.name, settings.piper_voice)
        tts_engine.preload()
        logger.info("TTS preload complete in %.1f ms", _elapsed_ms(started))
    else:
        logger.info("Skipping TTS preload for fake engine")


def create_app(
    settings: Settings | None = None,
    stt: STTEngine | None = None,
    tts: TTSEngine | None = None,
    webhook_poster=None,
) -> FastAPI:
    _configure_logging()
    settings = settings or load_settings()
    stt_engine = stt or build_stt(settings)
    tts_engine = tts or build_tts(settings)
    poster = webhook_poster or post_tony_webhook
    state = BridgeState(recent_limit=settings.recent_turns_limit)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await asyncio.to_thread(_preload_engines, settings, stt_engine, tts_engine)
        yield

    app = FastAPI(
        title=f"{settings.assistant_name} Desk Companion Bridge",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.stt = stt_engine
    app.state.tts = tts_engine
    app.state.bridge = state
    app.state.webhook_poster = poster

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "pi_clients": state.client_count,
            "stt_engine": stt_engine.name,
            "tts_engine": tts_engine.name,
            "whisper_model": settings.whisper_model,
            "whisper_device": settings.whisper_device,
            "whisper_compute_type": settings.whisper_compute_type,
            "whisper_beam_size": settings.whisper_beam_size,
            "whisper_cpu_threads": settings.whisper_cpu_threads,
            "preload_models": settings.preload_models,
            "piper_voice": settings.piper_voice,
            "pending_turns": len(state.pending),
            "local_fastpath_enabled": settings.local_fastpath_enabled,
            "local_timezone": settings.local_timezone,
        }

    @app.get("/")
    async def index() -> HTMLResponse:
        page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        page = page.replace("{{ASSISTANT_NAME}}", html.escape(settings.assistant_name))
        return HTMLResponse(page)

    @app.get("/api/turns")
    async def recent_turns() -> dict[str, Any]:
        return {"turns": state.recent_payload(), "pi_clients": state.client_count}

    @app.post("/api/utterance")
    async def http_utterance(request: Request) -> JSONResponse:
        content_type = request.headers.get("content-type", "")
        transcript = ""
        pcm = b""
        sample_rate = 16000
        if "application/json" in content_type:
            payload = await request.json()
            transcript = str(payload.get("transcript") or "").strip()
            if not transcript:
                raise HTTPException(status_code=400, detail="transcript is required")
        elif "multipart/form-data" in content_type:
            form = await request.form()
            upload = form.get("file") or form.get("audio") or form.get("wav")
            if upload is None:
                raise HTTPException(status_code=400, detail="WAV file is required")
            data = await upload.read()
            pcm, sample_rate, _channels = pcm16_from_wav_bytes(data)
        else:
            data = await request.body()
            if not data:
                raise HTTPException(status_code=400, detail="Provide JSON transcript or WAV audio")
            if data[:4] == b"RIFF":
                pcm, sample_rate, _channels = pcm16_from_wav_bytes(data)
            else:
                try:
                    payload = json.loads(data.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise HTTPException(status_code=400, detail="Unsupported utterance payload") from exc
                transcript = str(payload.get("transcript") or "").strip()
                if not transcript:
                    raise HTTPException(status_code=400, detail="transcript is required")

        result = await run_turn(
            pcm=pcm,
            sample_rate=sample_rate,
            transcript=transcript,
            source="http",
            websocket=None,
        )
        return JSONResponse(result)

    @app.post("/api/reply")
    async def http_reply(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> JSONResponse:
        _require_callback_auth(settings, authorization)
        payload = await request.json()
        request_id = str(payload.get("request_id") or "").strip()
        reply = str(payload.get("reply") or "").strip()
        mood = str(payload.get("mood") or "neutral").strip().lower()
        if not request_id:
            raise HTTPException(status_code=400, detail="request_id is required")
        if not reply:
            raise HTTPException(status_code=400, detail="reply is required")
        if mood not in VALID_MOODS:
            raise HTTPException(status_code=400, detail="mood must be neutral|happy|thinking|alert")

        pending = state.pending.get(request_id)
        if pending is not None and not pending.future.done():
            pending.future.set_result({"reply": reply, "mood": mood, "request_id": request_id})
            return JSONResponse({"status": "matched", "request_id": request_id})

        tts_started = time.perf_counter()
        await broadcast({"type": "state", "state": "speaking", "mood": mood})
        await stream_reply(None, request_id, reply, mood)
        tts_ms = _elapsed_ms(tts_started)
        logger.info(
            "turn timing request_id=%s source=reply stt_ms=0.0 tts_ms=%.1f total_ms=%.1f fastpath=false",
            request_id,
            tts_ms,
            tts_ms,
        )
        state.remember(
            RecentTurn(
                request_id=request_id,
                transcript="",
                reply=reply,
                mood=mood,
                status="broadcast",
            )
        )
        return JSONResponse({"status": "broadcast", "request_id": request_id, "clients": state.client_count})

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        state.clients.add(websocket)
        await websocket.send_json({"type": "state", "state": "idle"})
        buffer = bytearray()
        recording = False
        try:
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    break
                if "bytes" in message and message["bytes"] is not None:
                    if recording:
                        buffer.extend(message["bytes"])
                    continue
                text = message.get("text")
                if not text:
                    continue
                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "state", "state": "error", "message": "invalid json"})
                    continue
                kind = str(payload.get("type") or "")
                if kind == "ping":
                    await websocket.send_json({"type": "pong"})
                elif kind == "start_utterance":
                    recording = True
                    buffer = bytearray()
                    await websocket.send_json({"type": "state", "state": "listening"})
                elif kind == "cancel":
                    recording = False
                    buffer = bytearray()
                    await websocket.send_json({"type": "state", "state": "idle"})
                elif kind == "end_utterance":
                    recording = False
                    pcm = bytes(buffer)
                    buffer = bytearray()
                    await run_turn(
                        pcm=pcm,
                        sample_rate=16000,
                        transcript="",
                        source="ws",
                        websocket=websocket,
                    )
                else:
                    await websocket.send_json(
                        {"type": "state", "state": "error", "message": f"unknown message {kind}"}
                    )
        except WebSocketDisconnect:
            pass
        finally:
            state.clients.discard(websocket)

    async def run_turn(
        pcm: bytes,
        sample_rate: int,
        transcript: str,
        source: str,
        websocket: WebSocket | None,
    ) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        turn_started = time.perf_counter()
        stt_ms = 0.0
        tts_ms = 0.0
        fastpath = False
        await emit_state(websocket, "thinking")
        try:
            if not transcript:
                if not pcm:
                    raise ValueError("No audio captured")
                stt_started = time.perf_counter()
                transcript = await asyncio.to_thread(stt_engine.transcribe, pcm, sample_rate)
                stt_ms = _elapsed_ms(stt_started)
            transcript = (transcript or "").strip()
            if not transcript:
                raise ValueError("Could not transcribe speech")

            if websocket is not None:
                await websocket.send_json(
                    {"type": "transcript", "request_id": request_id, "text": transcript}
                )

            local = await resolve_local_fastpath(settings, transcript)
            if local is not None:
                fastpath = True
                reply_text = local.reply
                mood = local.mood
                state.remember(
                    RecentTurn(
                        request_id=request_id,
                        transcript=transcript,
                        reply=reply_text,
                        mood=mood,
                        status="fastpath",
                    )
                )
            else:
                loop = asyncio.get_running_loop()
                future: asyncio.Future = loop.create_future()
                pending = PendingTurn(
                    request_id=request_id,
                    transcript=transcript,
                    future=future,
                    source=source,
                )
                state.pending[request_id] = pending
                state.remember(RecentTurn(request_id=request_id, transcript=transcript, status="waiting"))

                webhook_response = await poster(settings, request_id, transcript)
                if webhook_response is not None and webhook_response.status_code >= 400:
                    raise RuntimeError(
                        f"{settings.assistant_name} webhook returned HTTP {webhook_response.status_code}"
                    )

                try:
                    reply_payload = await asyncio.wait_for(future, timeout=settings.reply_timeout_seconds)
                except asyncio.TimeoutError as exc:
                    raise TimeoutError(
                        f"Timed out waiting for {settings.assistant_name}'s reply"
                    ) from exc

                reply_text = str(reply_payload["reply"])
                mood = str(reply_payload.get("mood") or "neutral")

            tts_started = time.perf_counter()
            await emit_state(websocket, "speaking", mood=mood)
            await stream_reply(websocket, request_id, reply_text, mood)
            tts_ms = _elapsed_ms(tts_started)
            state.update_turn(request_id, reply=reply_text, mood=mood, status="complete")
            await emit_state(websocket, "idle")
            logger.info(
                "turn timing request_id=%s source=%s stt_ms=%.1f tts_ms=%.1f total_ms=%.1f fastpath=%s",
                request_id,
                source,
                stt_ms,
                tts_ms,
                _elapsed_ms(turn_started),
                "true" if fastpath else "false",
            )
            return {
                "request_id": request_id,
                "transcript": transcript,
                "reply": reply_text,
                "mood": mood,
                "timestamp": utc_now_iso(),
                "stt_ms": round(stt_ms, 1),
                "tts_ms": round(tts_ms, 1),
                "fastpath": fastpath,
            }
        except Exception as exc:  # noqa: BLE001 — surface any turn failure to the Pi
            logger.exception("Turn failed")
            state.update_turn(request_id, status="error")
            await emit_state(websocket, "error", message=str(exc))
            await emit_state(websocket, "idle")
            if websocket is None:
                raise HTTPException(status_code=504 if isinstance(exc, TimeoutError) else 500, detail=str(exc)) from exc
            return {"request_id": request_id, "error": str(exc)}
        finally:
            state.pending.pop(request_id, None)

    async def synthesize_reply(request_id: str, reply: str, mood: str) -> dict[str, Any]:
        wav_bytes, sample_rate = await asyncio.to_thread(tts_engine.synthesize, reply)
        pcm, wav_rate, _channels = decode_wav_bytes(wav_bytes)
        envelope = rms_envelope(pcm, wav_rate)
        return {
            "type": "reply",
            "request_id": request_id,
            "text": reply,
            "mood": mood,
            "sample_rate": wav_rate or sample_rate,
            "envelope": envelope,
            "audio_b64": base64.b64encode(wav_bytes).decode("ascii"),
        }

    async def stream_reply(
        websocket: WebSocket | None,
        request_id: str,
        reply: str,
        mood: str,
    ) -> None:
        sentences = split_sentences(reply)
        if len(sentences) <= 1:
            message = await synthesize_reply(request_id, reply, mood)
            await deliver(websocket, message)
            return
        total = len(sentences)
        for index, sentence in enumerate(sentences):
            message = await synthesize_reply(request_id, sentence, mood)
            message["reply_text"] = reply
            message["chunk_index"] = index
            message["chunk_count"] = total
            message["final"] = index == total - 1
            await deliver(websocket, message)

    async def emit_state(
        websocket: WebSocket | None,
        new_state: str,
        message: str | None = None,
        mood: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {"type": "state", "state": new_state}
        if message:
            payload["message"] = message
        if mood:
            payload["mood"] = mood
        if websocket is not None:
            await websocket.send_json(payload)
        else:
            await broadcast(payload)

    async def deliver(websocket: WebSocket | None, payload: dict[str, Any]) -> None:
        if websocket is not None:
            await websocket.send_json(payload)
        else:
            await broadcast(payload)

    async def broadcast(payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for client in list(state.clients):
            try:
                await client.send_json(payload)
            except Exception:  # noqa: BLE001
                stale.append(client)
        for client in stale:
            state.clients.discard(client)

    return app


def _require_callback_auth(settings: Settings, authorization: str | None) -> None:
    if not settings.callback_auth_required:
        return
    expected = f"Bearer {settings.bridge_callback_token}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="Invalid callback token")


app = create_app()
