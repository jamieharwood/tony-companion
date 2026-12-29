# Tony Desk Companion

Jarvis is a desk-side voice companion: a Raspberry Pi with a Pimoroni HyperPixel 4.0″ touchscreen talks to a Docker voice bridge on the Storenator NAS. Speech goes to the assistant through a webhook routine; the spoken reply comes back over a callback, then the Pi animates a 30 FPS purple Jarvis avatar (or the Sci-Fi Orb) on the 800×480 panel. The canonical avatar definition is in [`docs/avatar/JARVIS_AVATAR.md`](docs/avatar/JARVIS_AVATAR.md).

This repository is public. Copy `.env.example` files to `.env` and keep real webhook secrets, Cloudflare Access tokens, and tunnel credentials out of git.

The displayed assistant name defaults to `Jarvis`. Set `ASSISTANT_NAME` on both the Pi client and the NAS bridge to rebrand user-visible strings without code edits. Package names, services, paths, and `TONY_*` env var prefixes stay unchanged.

Avatar and HUD colours default to the Jarvis purple look (`AVATAR_THEME=purple`, body `#A97FFF`). Set `AVATAR_THEME=teal` for the older teal HUD and coral face. Optional `AVATAR_ACCENT=#RRGGBB` overrides the idle/neutral accent; invalid hex values fall back to the theme accent. See [`docs/avatar/JARVIS_AVATAR.md`](docs/avatar/JARVIS_AVATAR.md) for the shape, colours, and motion spec.

## Architecture

```
 ┌──────────────────────────────┐         WebSocket PCM16 16 kHz          ┌─────────────────────────────┐
 │  Desk unit                   │ ───────────────────────────────────────▶ │  nas-bridge                 │
 │  Pi 3B + HyperPixel 4.0      │ ◀─────────────────────────────────────── │  Storenator or Store :3016  │
 │  Tony / Orb avatars          │   state + WAV + 30 Hz envelope + mood    │  faster-whisper + Piper     │
 │  Cyber Acoustics SP-2000     │                                          └──────────────┬──────────────┘
 └──────────────────────────────┘                                                         │
                                                                                          │ POST transcript
                                                                                          ▼
                                                                               Tony webhook routine
                                                                                          │
                                                                                          │ POST /api/reply
                                                                                          ▼
                                                                               nas-bridge synthesizes speech
```

1. The Pi captures 16 kHz mono PCM after a tap-to-talk or optional wake word and streams it to `nas-bridge`. Wake-word listening uses the same continuous `arecord` / PipeWire capture path as Talk, on a background thread, so the 30 FPS avatar loop is not blocked.
2. The bridge transcribes with `faster-whisper`, sets the avatar to `thinking`, and checks the local fast-path. Simple time/date questions, and optional read-only Home Assistant status queries, are answered immediately. Everything else is POSTed as `{"request_id","transcript","timestamp"}` to `TONY_WEBHOOK_URL` with `Authorization: Bearer <TONY_WEBHOOK_SECRET>` and `X-Hub-Signature-256`.
3. Tony’s routine POSTs `{"request_id","reply","mood"}` to `POST /api/reply`.
4. The bridge speaks the reply with Piper, builds a 30 Hz RMS envelope, and pushes audio to the Pi. Multi-sentence replies are split on sentence boundaries and streamed one chunk at a time so the first sentence can start while later sentences are still synthesizing. The Piper voice stays resident in memory (`PIPER_VOICE`, typically `en_GB-alba-medium` or `en_GB-alan-medium`).
5. The Pi queues streamed sentence chunks, plays them back-to-back, and keeps the avatar speaking until the final chunk finishes.

Cloudflare Tunnel publishes the bridge as `https://tony-voice.greenlarma.com` behind a Cloudflare Access service token.

## Repository layout

| Path | Role |
| --- | --- |
| `nas-bridge/` | Python 3.11 FastAPI bridge, Dockerfile, Compose files |
| `pi-client/` | Lightweight Pygame client, Pi setup scripts |
| `docs/avatar/` | Jarvis reference image, design spec, purple motion sheet and GIF |
| `docs/previews/` | 800×480 Jarvis/Orb screenshots |

## NAS bridge (Storenator)

The NAS Docker builder is the classic builder. The Dockerfile avoids BuildKit-only syntax such as `RUN --mount=type=cache`.

### Deploy

```bash
cd nas-bridge
cp .env.example .env
# Edit .env: set TONY_WEBHOOK_URL and TONY_WEBHOOK_SECRET.
# Optionally set ASSISTANT_NAME (default Jarvis) for the debug console and messages.
# Leave BRIDGE_CALLBACK_TOKEN empty or set a long random value.
docker compose up -d --build
curl -fsS http://127.0.0.1:3016/health
```

Compose publishes `3016:3016`, loads `.env`, mounts `./data/models` at `/app/models`, and health-checks `GET /health`.

Startup preloads Whisper and Piper when `PRELOAD_MODELS=true` (the default), so the first utterance does not pay a cold-start delay. The container downloads `tiny.en` (int8 CPU, greedy `beam_size=1`) and the configured British Piper voice (`en_GB-alan-medium` by default; `en_GB-alba-medium` is supported via `PIPER_VOICE`) into the models volume. Container logs include per-turn `stt_ms`, `tts_ms`, and `fastpath=true/false`.

Open `http://192.168.86.101:3016/` for the dark debug console: connection counts, recent turns, and a **Test Spoken Turn** box that posts a transcript without a microphone.

### Bridge identity and webhook

| Variable | Default | Notes |
| --- | --- | --- |
| `ASSISTANT_NAME` | `Jarvis` | User-visible name in the debug console title, prompts, and timeout/error messages |
| `TONY_WEBHOOK_URL` | _(required)_ | Outbound webhook URL that receives `{"request_id","transcript","timestamp"}` |
| `TONY_WEBHOOK_SECRET` | _(required)_ | Shared secret sent as `Authorization: Bearer …` and used for `X-Hub-Signature-256` |

### STT / TTS environment

| Variable | Default | Notes |
| --- | --- | --- |
| `WHISPER_MODEL` | `tiny.en` | faster-whisper model size or local path |
| `WHISPER_DEVICE` | `cpu` | `cpu`, `cuda`, or `auto` |
| `WHISPER_COMPUTE_TYPE` | `int8` | Use `float16` on NVIDIA GPU |
| `WHISPER_BEAM_SIZE` | `1` | `1` is greedy decoding |
| `WHISPER_CPU_THREADS` | `0` | Passed to `WhisperModel(..., cpu_threads=...)`. `0` lets CTranslate2 pick |
| `PRELOAD_MODELS` | `true` | Warm Whisper and Piper during FastAPI lifespan |
| `PIPER_VOICE` | `en_GB-alan-medium` | Piper voice id `<lang>_<REGION>-<speaker>-<quality>`. The Hugging Face download path is derived from this name. Keep `en_GB-alba-medium` if that is the desk voice already in use |
| `PIPER_VOICE_BASE_URL` | _(unset)_ | Optional mirror or custom directory URL for `<voice>.onnx` and `<voice>.onnx.json` |
| `LOCAL_FASTPATH_ENABLED` | `true` | Answer unambiguous time/date (and optional HA) queries without the webhook |
| `LOCAL_TIMEZONE` | `Europe/London` | IANA timezone used for local time and date replies |
| `HA_URL` | _(unset)_ | Optional Home Assistant base URL for read-only fast-path lookups |
| `HA_TOKEN` | _(unset)_ | Optional long-lived Home Assistant token. Lookups use `GET /api/states/<entity>` only |
| `HA_STATUS_ENTITY` | _(unset)_ | Optional entity for “what’s the status” / house status questions |
| `HA_BATTERY_ENTITY` | _(unset)_ | Optional entity for battery questions |
| `HA_TEMPERATURE_ENTITY` | _(unset)_ | Optional entity for temperature questions |

### Store (faster Linux host)

`tony-voice` can also run on **Store**, a 16-thread Ryzen 7 5700X3D Linux PC with an optional RTX 4060. Keep port **3016**. Point the Pi (`TONY_WS_URL`) and Cloudflare Tunnel at Store instead of the NAS.

CPU on Store:

```bash
cd nas-bridge
cp .env.example .env
# Edit webhook secrets. Set WHISPER_CPU_THREADS=16 to use all 5700X3D threads.
docker compose -f docker-compose.yml -f docker-compose.store.yml up -d --build
curl -fsS http://127.0.0.1:3016/health
```

`docker-compose.store.yml` keeps `tiny.en` / int8 / greedy decoding, preloads models, and defaults `WHISPER_CPU_THREADS` to `16` when that variable is unset.

Optional RTX 4060 (NVIDIA Container Toolkit required):

```bash
docker compose \
  -f docker-compose.yml \
  -f docker-compose.store.yml \
  -f docker-compose.store-gpu.yml \
  up -d --build
```

The GPU override builds `Dockerfile.gpu` (CUDA 12 + cuDNN runtime), sets `WHISPER_DEVICE=cuda` and `WHISPER_COMPUTE_TYPE=float16`, and requests the NVIDIA GPU with Compose `gpus: all`. Keep using the classic CPU `Dockerfile` on Storenator.

On Ubuntu hosts that run **snap Docker**, Compose `gpus: all` fails with an NVIDIA CDI prestart hook error (`invoking the NVIDIA Container Runtime Hook directly ... is not supported`). Use the snap GPU override instead; it sets `runtime: nvidia` plus `NVIDIA_VISIBLE_DEVICES` / `NVIDIA_DRIVER_CAPABILITIES`, and mounts the host timezone database read-only because the CUDA image does not ship tzdata:

```bash
docker compose \
  -f docker-compose.yml \
  -f docker-compose.store.yml \
  -f docker-compose.store-gpu-snap.yml \
  up -d --build
```

### HTTP helpers

- `GET /health` — status, Pi WebSocket count, STT/TTS engines
- `POST /api/utterance` — WAV upload or JSON `{"transcript":"..."}`
- `POST /api/reply` — Tony callback; optional `Authorization: Bearer <BRIDGE_CALLBACK_TOKEN>`
- `WS /ws` — `start_utterance`, binary PCM chunks, `end_utterance`, `cancel`, `ping`

If a callback `request_id` is unknown or `"broadcast"`, the reply is sent to every connected Pi.

## Cloudflare Tunnel

Point a public hostname at the NAS port:

1. In Cloudflare Zero Trust, create a tunnel (or reuse the Storenator tunnel).
2. Add public hostname `tony-voice.greenlarma.com` → `http://192.168.86.101:3016`.
3. Protect the hostname with Cloudflare Access.
4. Create an Access **service token**. Put the client id/secret in `pi-client/.env` as `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET`.
5. Set `TONY_WS_URL=wss://tony-voice.greenlarma.com/ws` on the Pi.

Keep the tunnel token and Access secrets off this repo.

## Raspberry Pi 3B + HyperPixel 4.0

Hardware:

- Raspberry Pi 3 Model B v1.2 (1 GB RAM)
- Pimoroni HyperPixel 4.0″ Touch, 800×480, occupying the 40-pin header
- Cyber Acoustics CA Essential **SP-2000** speakerphone (USB-C audio **or** Bluetooth 5.0, advertised as `CA Essential SP`)

Raspberry Pi OS Bookworm:

```bash
# Clone this repository, then:
cd tony-companion/pi-client
sudo ./scripts/setup-pi.sh
sudo reboot
```

`setup-pi.sh`:

- Adds `dtoverlay=vc4-kms-dpi-hyperpixel4` to `/boot/firmware/config.txt`
- Installs `python3-pygame`, PipeWire, WirePlumber, BlueZ Bluetooth SPA, `libportaudio2`, `alsa-utils`
- Creates a venv and installs `tony-companion.service`

The HyperPixel 4.0 KMSDRM mode is natively **480×800 portrait**. `DISPLAY_ROTATION=auto` (the default) rotates the 800×480 UI by 90° when the native width is smaller than the height, and remaps Goodix touch coordinates with the inverse transform. Override with `0`, `90`, `180`, or `270` if the panel is mounted differently.

After reboot, edit `pi-client/.env` (copied from `.env.example`) and start. A fresh install already uses `ASSISTANT_NAME=Jarvis` and `AVATAR_THEME=purple`. Set those values if the HUD should show a different name or the optional teal look:

```bash
sudo systemctl start tony-companion.service
```

Desktop preview without Pi hardware:

```bash
cd pi-client
python3 -m tony_companion --windowed --demo
```

### Touchscreen

- Tap the avatar or **Talk** to start recording. With `WAKE_WORD_ENABLED=true`, saying the wake phrase also starts the same turn. Silence auto-stops via RMS VAD (`VAD_SILENCE_MS`, default `1400`); tap again to send immediately.
- Wake-word detection is ignored while recording, waiting for a reply, speaking (including streamed TTS chunks), and for a short cooldown after playback so Tony does not trigger himself.
- `AVATAR_FPS` defaults to `30` so the current Pi 3 stays cool and audio/touch stay snappy. After the Pi 5 swap, `AVATAR_FPS=60` is a good match for the richer motion.
- Top-right pill switches **Jarvis** / **Orb** with a short crossfade and remembers the choice. The face-style pill label is `ASSISTANT_NAME` (default **Jarvis**). The default face style is the purple `#A97FFF` blob from [`docs/avatar/JARVIS_AVATAR.md`](docs/avatar/JARVIS_AVATAR.md), with lively motion: idle left-to-right slides and sway, periodic spins and flips, a wake/listen spin, thinking orbits, speech-timed pulses, and a happy bounce/flip. `ANIMATION_LEVEL=rich` is the default for the Pi 5 and adds motion trails plus spark accents. Until Arc moves off the Pi 3, set `ANIMATION_LEVEL=pi3` if the panel stutters; that keeps the same tricks without the extra effects. `calm` keeps smaller hops and tilts; `off` freezes travel and keeps blinks.
- `AVATAR_THEME=purple` is the default and paints idle/neutral glows, the orb, the face body, and HUD accents purple (`#A97FFF`). `AVATAR_THEME=teal` keeps the optional teal HUD and coral face. Listening, thinking, speaking, alert, and error colours stay distinct. `AVATAR_ACCENT=#RRGGBB` overrides the idle accent; a bad hex value is ignored.
- Top-left pill mutes the mic (`Mic on` / `Mic muted`). The status dot uses the theme accent when the bridge WebSocket is up.
- Bottom **Mute** sits beside **Talk**. It mutes the speaker with `wpctl set-mute @DEFAULT_AUDIO_SINK@`, stops any playing reply, and skips incoming audio while still showing Tony’s caption. The button reads **Muted** with a coral highlight while the speaker is muted.
- The bottom caption bar shows the transcript and Tony’s reply.

## SP-2000 audio: USB (recommended) and Bluetooth

The client auto-detects devices in this order:

1. USB `SP-2000` / `CA Essential` capture and playback
2. Bluetooth HFP device named `CA Essential SP`
3. System default, with `sounddevice` and `arecord`/`aplay` fallbacks

### USB mode (always-on desk)

USB is the better default for a desk that stays powered:

1. Plug a USB-A to USB-C cable from a Pi 3B USB-A port into the SP-2000.
2. Press the speakerphone source button until it is in **USB** mode.
3. Leave the unit on USB power. The Pi keeps a wired 16 kHz path and avoids Bluetooth radio contention with Wi-Fi.

No pairing script is required. Confirm the device with `arecord -l` / `aplay -l`; you should see an `SP-2000` or `CA Essential` USB card.

### Bluetooth mode

Use wireless mode when the cable is in the way:

1. Toggle the SP-2000 source button to **Bluetooth** and enter pairing (the unit advertises as `CA Essential SP`).
2. Pair from the Pi:

```bash
sudo ./scripts/pair-bluetooth.sh
# or: sudo ./scripts/pair-bluetooth.sh CA Essential SP
# or: sudo ./scripts/pair-bluetooth.sh AA:BB:CC:DD:EE:FF
```

The script scans for `CA Essential SP` by default, pairs/trusts/connects, selects the HFP profile with `wpctl`/`pactl`, and installs a reconnect unit.

If USB is later plugged in and switched to USB, the client prefers USB on the next device refresh.

## Wake word (optional)

The Pi 3 image in this project uses Python 3.13, where `tflite-runtime` is unavailable. Install ONNX inference and openWakeWord without its default TFLite dependency:

```bash
cd pi-client
.venv/bin/pip install onnxruntime
.venv/bin/pip install openwakeword --no-deps
.venv/bin/python -c "import openwakeword; openwakeword.utils.download_models()"
```

Then in `pi-client/.env`:

```bash
WAKE_WORD_ENABLED=true
WAKE_WORD_MODEL=hey_jarvis
# or a custom model:
# WAKE_WORD_MODEL=/home/pi/models/hey_tony.onnx
WAKE_WORD_THRESHOLD=0.5
WAKE_WORD_INFERENCE_FRAMES=1
AUDIO_INPUT_DEVICE=pipewire
```

The listener loads models with `inference_framework='onnx'`, captures continuous 16 kHz mono PCM, and scores 80 ms (1280-sample) frames off the UI thread. Set `WAKE_WORD_INFERENCE_FRAMES=2` if the Pi 3 needs less CPU. Leave `WAKE_WORD_ENABLED=false` to keep tap-to-talk only.

## Tests

```bash
python3 -m pip install -r nas-bridge/requirements-dev.txt -r pi-client/requirements-dev.txt
# Tests use fake STT/TTS and do not download Whisper or Piper models.
SDL_VIDEODRIVER=dummy python3 -m pytest
python3 pi-client/scripts/render_previews.py
```

Preview images are written to `docs/previews/` (`tony-idle.png`, `tony-muted.png`, `tony-listening.png`, `tony-thinking.png`, `tony-speaking.png`, `tony-moves-sheet.png`, `tony-lively-moves.gif`) and `/opt/cursor/artifacts/`.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| HyperPixel stays dark | Confirm `dtoverlay=vc4-kms-dpi-hyperpixel4` in `/boot/firmware/config.txt` and reboot. The panel uses every GPIO pin. |
| UI is sideways or touch misses | Leave `DISPLAY_ROTATION=auto` for the native 480×800 KMSDRM mode, or set `90`/`270` to match the mount. |
| No speakerphone audio | USB: source button on USB, cable in a Pi USB-A port. Bluetooth: rerun `pair-bluetooth.sh`, then `pactl list sinks`. |
| Choppy Bluetooth HFP | Switch the SP-2000 to USB. Pi 3B Wi-Fi and Bluetooth share a radio. |
| Bridge `/health` fails | `docker compose logs -f` in `nas-bridge/`. Confirm port 3016 is free. |
| Pi stays Offline | Check `TONY_WS_URL`, LAN route to the bridge host (`192.168.86.101` on Storenator, or Store), or Cloudflare Access headers on the public URL. |
| First spoken turn is slow | Confirm `PRELOAD_MODELS=true` and watch startup logs for `STT preload complete` / `TTS preload complete`. Compare later turns with `stt_ms`, `tts_ms`, and `fastpath`. |
| Time or date questions still wait on the webhook | Leave `LOCAL_FASTPATH_ENABLED=true` and ask a simple question such as “what time is it”. Ambiguous phrasing falls through to Tony. |
| Home Assistant fast-path never answers | Set both `HA_URL` and `HA_TOKEN`, plus the matching `HA_*_ENTITY`. Any HA error falls back to the webhook. |
| Store STT still CPU-bound | Set `WHISPER_CPU_THREADS=16`, or use the Store GPU Compose override with `WHISPER_DEVICE=cuda`. |
| Store GPU start fails on snap Docker | Compose `gpus: all` is unsupported with snap Docker. Use `docker-compose.store-gpu-snap.yml` (`runtime: nvidia`) instead of `docker-compose.store-gpu.yml`. |
| Bridge fails to start because `LOCAL_TIMEZONE` cannot be loaded | The GPU image needs tzdata or a read-only `/usr/share/zoneinfo` mount. If the timezone database is missing, the bridge logs a warning and falls back to UTC. |
| Piper preload 404 after changing `PIPER_VOICE` | Use a standard id such as `en_GB-alba-medium`. The download URL is derived from that name. Set `PIPER_VOICE_BASE_URL` only for a custom mirror. |
| Webhook never returns | Confirm Tony POSTs `/api/reply` with the same `request_id`. Watch the debug console pending turns. |
| `401` on `/api/reply` | `BRIDGE_CALLBACK_TOKEN` is set; send `Authorization: Bearer …`. |
| Wake word ignored | On Pi Python 3.13 install `onnxruntime` and `openwakeword --no-deps`, download models, set `WAKE_WORD_ENABLED=true`, and keep `AUDIO_INPUT_DEVICE=pipewire`. Leave wake word off to use tap-to-talk. Raise `WAKE_WORD_THRESHOLD` if Tony triggers itself; lower it if speech is missed. |
| Service dies with `status=11/SEGV` after recording | PipeWire + PortAudio can crash on `Pa_CloseStream`. Leave `AUDIO_CAPTURE_BACKEND=auto` so Linux capture uses `arecord -D pipewire` (or another named ALSA device) instead of a continuous `sounddevice.InputStream`. |
| Models re-download | Keep the `nas-bridge/data/models` volume mounted at `/app/models`. |

## Security notes

- Never commit `.env`, Access tokens, webhook secrets, or tunnel credentials.
- `.env.example` files contain placeholders only.
- Put the public hostname behind Cloudflare Access; the Pi authenticates with a service token.
