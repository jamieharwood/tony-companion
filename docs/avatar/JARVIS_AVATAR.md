# Jarvis avatar

Jarvis is the desk companion face on Arc. The canonical definition lives in `pi-client/tony_companion/ui/avatar_spec.py`. Renderers must read shape, colour, motion timings, and the default name from that spec. Do not hard-code Jarvis body, eye, glow, trail, or spark colours in `face.py`, `orb.py`, `scene.py`, or `hud.py`.

The reference silhouette is `docs/avatar/jarvis-reference.png`.

## Look

- Name: **Jarvis**
- Default theme: `AVATAR_THEME=purple`
- Shape: rounded teardrop / blob, traced as a 48-point contour
- Body: `#A97FFF` (`169, 127, 255`)
- Eyes: dark capsule eyes (`6, 6, 8`), matching the reference image
- Highlight, glow, trail, and spark colours come from the spec and the active theme
- Alert / error: keep the purple body and apply only a light tint (`ALERT_TINT`, 16%)

Teal remains available with `AVATAR_THEME=teal`. A fresh install with no `.env` uses Jarvis and purple.

## Motions

Default `ANIMATION_LEVEL=rich` (Pi 5). Use `pi3` on the current Pi 3 if the panel stutters. `calm` keeps smaller hops; `off` freezes travel.

| Motion | When | Timing |
| --- | --- | --- |
| Slide | Idle cycle | 4.8s–7.6s, 2.8s travel |
| Spin | Idle cycle | 10.2s–11.6s, 1.4s turn |
| Flip | Idle cycle | 13.6s–15.0s, 1.4s card flip |
| Orbit | Thinking | continuous bob / orbit |
| Speech pulse | Speaking | amplitude-driven pulse at 14 Hz |
| Happy flip | Mood becomes happy | 0.78s |
| Wake spin | Listening starts | 0.72s |

Idle also keeps breathe, hop, look, wink, double-blink, squint, and sway inside the 24s cycle.

## Previews

- `docs/avatar/jarvis-moves-sheet.png`
- `docs/avatar/jarvis-motion.gif`
- `docs/previews/` still holds the 800×480 desk screenshots
