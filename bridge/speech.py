"""16 kHz microphone -> Silero VAD -> SenseVoice. TTS returns 24 kHz PCM."""
import asyncio
import base64
import io
import os
import shutil
import wave
from pathlib import Path
from contextlib import aclosing
from threading import Lock

import numpy as np
import parselmouth
from parselmouth.praat import call
import sherpa_onnx as sherpa
from google.genai import types
from commands import SIGNATURE
from voice_worker import cosy_reference
from local_voice import ENGINES, PRESETS, LocalVoice

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"

# Authorized built-in voice presets and formant shaping per character.
CHARACTER_VOICES = {
    "naiwa": {
        "gemini": "Puck",
        "qwen": "vivian",
        "pitch": (286.0, 153.0),
        "formant": 0.84,
        "env_gemini": "NAIWA_VOICE_NAIWA",
        "env_qwen": "NAIWA_QWEN_VOICE_NAIWA",
    },
    "whale": {
        "gemini": "Aoede",
        "qwen": "serena",
        "pitch": (248.0, 132.0),
        "formant": 0.92,
        "env_gemini": "NAIWA_VOICE_WHALE",
        "env_qwen": "NAIWA_QWEN_VOICE_WHALE",
    },
    "dragon": {
        "gemini": "Kore",
        "qwen": "sohee",
        "pitch": (268.0, 142.0),
        "formant": 0.88,
        "env_gemini": "NAIWA_VOICE_DRAGON",
        "env_qwen": "NAIWA_QWEN_VOICE_DRAGON",
    },
}


def voice_profile(character: str = "naiwa") -> dict:
    """Resolve an independent, authorized voice profile for the given character."""
    key = character if character in CHARACTER_VOICES else "naiwa"
    base = CHARACTER_VOICES[key]
    gemini = os.getenv(base["env_gemini"], "").strip()
    if not gemini and key == "naiwa":
        gemini = os.getenv("NAIWA_VOICE", "").strip()
    qwen = os.getenv(base["env_qwen"], "").strip().lower()
    if qwen not in PRESETS:
        if key == "naiwa":
            legacy_qwen = os.getenv("NAIWA_QWEN_VOICE", "").strip().lower()
            qwen = legacy_qwen if legacy_qwen in PRESETS else base["qwen"]
        else:
            qwen = base["qwen"]
    return {
        "character": key,
        "gemini": gemini or base["gemini"],
        "qwen": qwen,
        "pitch": base["pitch"],
        "formant": base["formant"],
    }


class Endpoint:
    def __init__(self):
        cfg = sherpa.VadModelConfig()
        cfg.silero_vad.model = str(MODELS / "silero_vad.onnx")
        cfg.silero_vad.min_silence_duration = 0.52
        cfg.silero_vad.min_speech_duration = 0.22
        cfg.silero_vad.max_speech_duration = 20
        self.vad = sherpa.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)

    def accept(self, pcm: bytes):
        if not pcm or len(pcm) % 2 or len(pcm) > 64000:
            return False, []
        vad = self.vad
        active = vad.is_speech_detected()
        vad.accept_waveform(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
        segments = []
        while not vad.empty():
            segments.append(np.array(vad.front.samples, dtype=np.float32))
            vad.pop()
        return not active and vad.is_speech_detected(), segments


class Recognizer:
    def __init__(self):
        self.lock = Lock()
        self.model = sherpa.OfflineRecognizer.from_sense_voice(
            model=str(MODELS / "model.int8.onnx"), tokens=str(MODELS / "tokens.txt"),
            num_threads=4, language="auto", use_itn=True,
        )

    def recognize(self, samples) -> str:
        with self.lock:
            stream = self.model.create_stream()
            stream.accept_waveform(16000, samples)
            self.model.decode_stream(stream)
            return stream.result.text.strip()


async def windows_speech(text: str) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        shutil.which("pwsh.exe") or "powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(ROOT / "windows_voice.ps1"),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        creationflags=0x08000000,
    )
    try:
        pcm, _ = await asyncio.wait_for(proc.communicate(base64.b64encode(text.encode()) + b"\n"), 18)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode or not pcm:
        raise RuntimeError("Windows speech failed")
    return pcm


_voice_lock = Lock()


def local_character(samples, tone, *, character="naiwa"):
    profile = voice_profile(character)
    bright_hz, body_hz = profile["pitch"]
    formant = profile["formant"]
    # Shorten SAPI's long punctuation gaps without cutting syllables.
    active = np.flatnonzero(np.abs(samples.astype(np.int32)) > 180)
    if not active.size:
        return samples
    start = max(0, active[0] - 960)
    chunks = []
    for idx in np.flatnonzero(np.diff(active) > 8400):
        end = active[idx] + 3000
        start_next = active[idx + 1] - 2400
        chunks.append(samples[start:end])
        start = start_next
    chunks.append(samples[start:active[-1] + 1200])
    trimmed = np.concatenate(chunks).astype(np.float64) / 32768
    if trimmed.size < 3600:
        return trimmed
    # Keep a round, low resonance beneath the excitable upper register.
    # Praat has shared state. Run on a worker and serialize its calls.
    with _voice_lock:
        sound = parselmouth.Sound(trimmed, sampling_frequency=24000)

        def layer(median):
            return call(sound, "Change gender", 85., 480., formant, median, 1.15, .98).values[0]

        try:
            bright = layer(bright_hz * tone)
            body = layer(body_hz * tone)
            mixed = np.tanh((bright + .36 * body) * 1.85)
            if np.isfinite(mixed).all() and np.max(np.abs(mixed)) > .01:
                return mixed * .82
        except (parselmouth.PraatError, ValueError):
            pass
    return trimmed


def voice_tone(text):
    if text.startswith(("别担心", "抱抱", "辛苦", "没关系", "晚安", "别难过")):
        return .93
    if text.startswith(("太棒", "恭喜", "好耶", "哈哈", "嘿嘿")):
        return 1.07
    return 1.


def character_voice(pcm: bytes, *, windows=False, emphatic=False, tone=1., character="naiwa") -> bytes:
    """Shape the character's timbre, then add a subtle rhythmic accent."""
    samples = np.frombuffer(pcm, dtype="<i2")
    if samples.size < 240:
        return pcm
    if windows:
        samples = local_character(samples, tone, character=character) * 32767
    speed = (1. + (tone - 1.) * .4) if windows else 1.10 * tone
    t = np.arange(0, samples.size, speed)
    # Smooth time warp. Return to the original timing at every phrase boundary.
    beats = 5 if emphatic else max(1, round(samples.size / 11000))
    phase = 2 * np.pi * beats / samples.size
    t += (0.085 if emphatic else 0.028) * np.sin(phase * t) / phase
    voiced = np.interp(t, np.arange(samples.size), samples)
    return np.clip(voiced, -32768, 32767).astype("<i2").tobytes()


class Speaker:
    def __init__(self, client):
        self.client = client
        self.provider = os.getenv("NAIWA_TTS", "gemini").lower()
        self.gpu = LocalVoice()
        self.preset = os.getenv("NAIWA_QWEN_VOICE", "vivian").lower()
        if self.preset not in PRESETS:
            self.preset = "vivian"
        self.speed = 1.0
        self.on_fallback = None

        if self.provider == "gemini" and client is None:
            self.provider = "windows"

    async def neural(self, text, *, strict=False, character="naiwa"):
        engine, speed = self.provider, self.speed
        profile = voice_profile(character)
        preset = self.preset if character == "naiwa" else profile["qwen"]
        started = False
        try:
            if engine == "cosy":
                preset = character
                if character != "naiwa":
                    # Missing optional assets should not crash the shared warm worker.
                    await asyncio.to_thread(cosy_reference, character)
            async with aclosing(self.gpu.chunks(engine, text, preset)) as stream:
                async for chunk in stream:
                    started = True
                    if speed != 1.0:
                        samples = np.frombuffer(chunk, dtype="<i2")
                        chunk = np.interp(np.arange(0, len(samples), speed),
                                          np.arange(len(samples)), samples).astype("<i2").tobytes()
                    yield chunk
        except Exception as exc:
            if strict or started:
                raise
            if self.on_fallback:
                self.on_fallback(engine)
            print(f"Local TTS fallback to Windows ({type(exc).__name__})", flush=True)
            pcm = await windows_speech(text)
            yield await asyncio.to_thread(character_voice, pcm, windows=True, tone=voice_tone(text), character=character)

    async def synthesize(self, text: str, *, local: bool = False, character: str = "naiwa") -> bytes:
        if self.provider == "off":
            return b""
        profile = voice_profile(character)
        if character == "naiwa" and text.endswith(SIGNATURE):
            clip = ROOT.parent / "app/src/main/assets/naiwa-gaga.wav"
            if clip.is_file():
                phrase = strip_wav_header(clip.read_bytes())
                intro = text.removesuffix(SIGNATURE).rstrip("，,。 ")
                if not intro:
                    return phrase
                prefix = await self.synthesize(intro, local=local, character=character)
                return prepare_pcm_for_playback(prefix) + phrase
        if self.provider in ENGINES:
            return b"".join([chunk async for chunk in self.neural(text, character=character)])
        emphatic = character == "naiwa" and SIGNATURE in text
        spoken = text
        tone = voice_tone(text)
        if not local and self.provider == "gemini" and self.client:
            try:
                voice = types.PrebuiltVoiceConfig(voice_name=profile["gemini"])
                async with asyncio.timeout(12):
                    result = await self.client.aio.models.generate_content(
                        model=os.getenv("NAIWA_TTS_MODEL", "gemini-3.8-flash-tts"),
                        contents=spoken,
                        config=types.GenerateContentConfig(
                            response_modalities=["AUDIO"],
                            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=voice)),
                        ),
                    )
                audio = b"".join(p.inline_data.data for p in result.candidates[0].content.parts
                                 if p.inline_data and p.inline_data.data)
                audio = strip_wav_header(audio)
                if audio:
                    return character_voice(audio, emphatic=emphatic, tone=tone, character=character)
            except Exception as exc:
                print(f"TTS fallback to Windows ({type(exc).__name__}, {getattr(exc, 'code', '-')})", flush=True)
        pcm = await windows_speech(spoken)
        return await asyncio.to_thread(character_voice, pcm, windows=True, emphatic=emphatic, tone=tone, character=character)


def strip_wav_header(pcm: bytes) -> bytes:
    """Decode complete 24 kHz WAVs, ignoring non-audio chunks even after data."""
    if not pcm.startswith(b"RIFF") or pcm[8:12] != b"WAVE":
        return pcm
    # Gemini may split a file across parts or return multiple complete files.
    # The RIFF size includes trailing C2PA metadata. Only decode the data chunk.
    parts = []
    offset = 0
    while offset < len(pcm):
        if pcm[offset:offset + 4] != b"RIFF" or pcm[offset + 8:offset + 12] != b"WAVE":
            raise ValueError("Invalid WAV boundary")
        size = int.from_bytes(pcm[offset + 4:offset + 8], "little")
        end = offset + 8 + size
        if end > len(pcm):
            raise ValueError("Truncated WAV")
        with wave.open(io.BytesIO(pcm[offset:end]), "rb") as source:
            if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 24000):
                raise ValueError("Expected 24 kHz mono PCM16")
            frames = source.readframes(source.getnframes())
            if len(frames) != source.getnframes() * 2:
                raise ValueError("Truncated audio data")
            parts.append(frames)
        offset = end + size % 2
    return b"".join(parts)


def prepare_pcm_for_playback(
    pcm: bytes,
    sample_rate: int = 24000,
    fade_in_ms: int = 15,
    fade_out_ms: int = 25,
    tail_silence_ms: int = 60,
) -> bytes:
    """Strip any WAV header, apply cosine fade-in/fade-out, and pad trailing silence."""
    pcm = strip_wav_header(pcm)
    if len(pcm) % 2:
        pcm = pcm[:-1]
    if not pcm:
        return b""

    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    total = len(samples)

    fade_in = min(int(sample_rate * fade_in_ms / 1000), total // 2)
    if fade_in > 1:
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_in, dtype=np.float32)))
        samples[:fade_in] *= ramp

    fade_out = min(int(sample_rate * fade_out_ms / 1000), total - fade_in)
    if fade_out > 1:
        ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_out, dtype=np.float32)))
        samples[-fade_out:] *= ramp

    shaped = np.clip(np.rint(samples), -32768, 32767).astype("<i2").tobytes()
    tail_bytes = max(0, int(sample_rate * tail_silence_ms / 1000)) * 2
    return shaped + (b"\x00" * tail_bytes)


async def play_reply(audio, send):
    """Queue 100 ms ahead while keeping the turn interruptible through its tail."""
    if isinstance(audio, StreamingReply):
        return await audio.play(send)
    pcm = prepare_pcm_for_playback(audio)
    loop = asyncio.get_running_loop()
    start = loop.time()
    for pos in range(0, len(pcm), 4800):
        await asyncio.sleep(max(0, start + pos / 48000 - 0.1 - loop.time()))
        await send(pcm[pos:pos + 4800])
    await asyncio.sleep(max(0, start + len(pcm) / 48000 - loop.time()))


class StreamingReply:
    """Keep one playback clock and one pair of fades across inference chunks."""
    def __init__(self, first, stream):
        self.first = first
        self.stream = stream

    async def play(self, send):
        loop = asyncio.get_running_loop()
        end = loop.time()
        envelope = LivePcm()

        async def queue(pcm):
            nonlocal end
            end = max(end, loop.time())
            for pos in range(0, len(pcm), 4800):
                frame = pcm[pos:pos + 4800]
                await asyncio.sleep(max(0, end - 0.1 - loop.time()))
                await send(frame)
                end += len(frame) / 48000

        await queue(envelope.feed(self.first))
        try:
            async for chunk in self.stream:
                await queue(envelope.feed(chunk))
        except Exception:
            await queue(envelope.finish())
            raise
        else:
            await queue(envelope.finish())
            await asyncio.sleep(max(0, end - loop.time()))


class LivePcm:
    """Keep PCM16 samples intact across Live packet boundaries."""

    def __init__(self):
        self.pending = b""
        self.last_sample = None

    def feed(self, data: bytes, *, final=False) -> bytes:
        raw = self.pending + data
        # The fade helper limits the attack to half of the available samples.
        if self.last_sample is None and len(raw) < 1440 and not final:
            self.pending = raw
            return b""
        size = len(raw) & ~1
        self.pending = raw[size:]
        raw = raw[:size]
        if self.last_sample is None:
            raw = prepare_pcm_for_playback(raw, fade_out_ms=0, tail_silence_ms=0)
        if raw:
            self.last_sample = int.from_bytes(raw[-2:], "little", signed=True)
        return raw

    def finish(self) -> bytes:
        raw = self.feed(b"", final=True)
        if self.last_sample is not None:
            raw += make_tail_ramp(self.last_sample)
        self.pending = b""
        self.last_sample = None
        return raw


def make_tail_ramp(
    last_sample: int,
    sample_rate: int = 24000,
    ramp_ms: int = 15,
    tail_silence_ms: int = 50,
) -> bytes:
    """Generate a smooth decay from last_sample to zero plus trailing silence."""
    ramp_len = max(2, int(sample_rate * ramp_ms / 1000))
    tail_bytes = max(0, int(sample_rate * tail_silence_ms / 1000)) * 2
    if last_sample == 0:
        return b"\x00" * tail_bytes
    ramp = float(last_sample) * 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, ramp_len, dtype=np.float32)))
    return np.clip(np.rint(ramp), -32768, 32767).astype("<i2").tobytes() + (b"\x00" * tail_bytes)
