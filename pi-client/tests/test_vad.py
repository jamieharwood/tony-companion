import numpy as np

from tony_companion.vad import VoiceActivityDetector, chunk_rms


def _tone(ms: int, amplitude: float, sample_rate: int = 16000) -> bytes:
    count = int(sample_rate * ms / 1000)
    t = np.arange(count) / sample_rate
    wave = (amplitude * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    return wave.tobytes()


def test_vad_stops_after_speech_then_silence():
    vad = VoiceActivityDetector(silence_ms=200, min_speech_ms=100, max_utterance_ms=5000)
    assert vad.feed(_tone(150, 0.2)) == "continue"
    decision = "continue"
    for _ in range(8):
        decision = vad.feed(_tone(50, 0.0))
        if decision != "continue":
            break
    assert decision == "stop"


def test_chunk_rms_distinguishes_silence_and_tone():
    assert chunk_rms(_tone(40, 0.0)) < 0.001
    assert chunk_rms(_tone(40, 0.3)) > 0.05


def test_vad_times_out_at_max_utterance():
    vad = VoiceActivityDetector(silence_ms=200, min_speech_ms=100, max_utterance_ms=250)
    decision = "continue"
    for _ in range(8):
        decision = vad.feed(_tone(50, 0.2))
        if decision != "continue":
            break
    assert decision == "timeout"
    assert vad.elapsed_ms >= 250
