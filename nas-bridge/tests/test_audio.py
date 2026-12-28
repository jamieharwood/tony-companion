from app.audio import (
    decode_wav_bytes,
    pcm16_from_wav_bytes,
    rms_envelope,
    sine_pcm16,
    wav_bytes_from_pcm16,
)


def test_envelope_is_normalized_and_thirty_hz():
    pcm = sine_pcm16(1.0, sample_rate=16000, freq=180.0, amplitude=0.5)
    envelope = rms_envelope(pcm, 16000, hz=30)
    assert 28 <= len(envelope) <= 32
    assert max(envelope) == 1.0
    assert min(envelope) >= 0.0
    assert all(0.0 <= value <= 1.0 for value in envelope)


def test_wav_roundtrip_and_resample():
    pcm = sine_pcm16(0.25, sample_rate=22050)
    wav = wav_bytes_from_pcm16(pcm, 22050)
    decoded, rate, channels = decode_wav_bytes(wav)
    assert rate == 22050
    assert channels == 1
    assert len(decoded) == len(pcm)
    resampled, new_rate, _ = pcm16_from_wav_bytes(wav)
    assert new_rate == 16000
    assert len(resampled) > 0
