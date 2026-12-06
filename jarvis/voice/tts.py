"""Text-to-Speech untuk NURA.

Urutan mesin suara:

  1. **edge-tts** (neural, suara Indonesia natural: ``id-ID-GadisNeural`` /
     ``id-ID-ArdiNeural``). Butuh internet. Audio MP3 didekode oleh ffmpeg
     lalu diputar lewat sounddevice.
  2. **SAPI5 / pyttsx3** (offline). Memilih voice Indonesia bila terpasang.
     Jika Windows hanya punya voice Inggris, NURA tetap berbunyi tetapi
     dengan aksen Inggris — status akan menandainya.
  3. SAPI COM langsung sebagai cadangan terakhir.

Semua pembicaraan berjalan di thread terpisah supaya UI tidak membeku.
Audio hasil edge-tts di-cache di ``data/tts_cache`` agar kalimat yang sama
tidak perlu diunduh ulang.
"""

from __future__ import annotations

import asyncio
import hashlib
import queue
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path
from typing import Any

from ..config import ROOT, VoiceConfig
from ..utils import strip_markdown

CACHE_DIR = ROOT / "data" / "tts_cache"
CACHE_LIMIT = 300

EDGE_ID_VOICES = ("id-ID-GadisNeural", "id-ID-ArdiNeural")
EDGE_EN_VOICES = ("en-US-AriaNeural", "en-US-GuyNeural")

SAPI_ID_TAGS = (
    "id-id", "indonesia", "indonesian", "bahasa", "andika", "gadis", "ardi",
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class TextToSpeech:
    def __init__(self, config: VoiceConfig):
        self.config = config
        self.enabled = bool(config.enabled and config.tts_enabled)
        self._queue: queue.Queue[Any] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._engine = None
        self._backend: str | None = None
        self._sapi = None
        self.last_error: str | None = None

        self._stop_flag = threading.Event()
        self._speaking = threading.Event()
        self._edge_dead_until = 0.0
        self._voice_info: dict[str, Any] = {
            "engine": "-", "voice": "-", "lang": "-", "indonesian": None,
        }

    # ------------------------------------------------------------------
    def _ensure_worker(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._worker, name="nura-tts", daemon=True)
        self._thread.start()

    def speak(self, text: str, block: bool = False) -> None:
        if not self.enabled or not text or not text.strip():
            return
        clean = strip_markdown(text)[:1200]
        if not clean:
            return
        self._stop_flag.clear()
        self._ensure_worker()
        done = threading.Event() if block else None
        self._queue.put((clean, done))
        if done is not None:
            done.wait(timeout=120)

    def stop(self) -> None:
        """Hentikan ucapan yang sedang berjalan dan sisa antrean."""
        self._stop_flag.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:  # noqa: BLE001
            pass
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:  # noqa: BLE001
                pass

    def shutdown(self) -> None:
        self._queue.put(None)

    def refresh(self) -> None:
        """Terapkan perubahan konfigurasi (bahasa/voice/engine) tanpa restart."""
        self.enabled = bool(self.config.enabled and self.config.tts_enabled)
        self._edge_dead_until = 0.0

    def warm(self) -> None:
        """Pemanasan di latar belakang: hangatkan koneksi edge-tts.

        Panggilan edge-tts pertama dalam satu proses bisa lambat (~5 detik)
        karena handshake jaringan. Dengan menyiapkan satu permintaan kecil
        saat startup, balasan suara pertama terasa jauh lebih cepat. Tidak
        memutar audio dan tidak menandai edge mati bila gagal (mis. offline).
        """
        if not self.enabled:
            return
        wanted = (self.config.tts_engine or "auto").lower()
        if wanted not in ("auto", "edge"):
            return

        def run() -> None:
            try:
                ffmpeg = shutil.which("ffmpeg")
                if not ffmpeg:
                    return
                voice = self._edge_voice()
                rate = self._edge_rate()
                text = "Halo Bos, NURA siap membantu."
                key = hashlib.sha1(
                    f"{voice}|{rate}|{text}".encode("utf-8")
                ).hexdigest()[:24]
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                wav_path = CACHE_DIR / f"{key}.wav"
                self._stream_edge(
                    text, voice, rate, ffmpeg, wav_path, silent=True
                )
                self._prune_cache()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=run, name="nura-tts-warm", daemon=True).start()

    def is_speaking(self) -> bool:
        """True selama audio sedang diputar (untuk animasi GUI)."""
        return self._speaking.is_set()

    # ------------------------------------------------------------------
    def describe(self) -> dict[str, Any]:
        """Ringkasan mesin suara untuk status CLI/GUI/API."""
        if not self.enabled:
            return {
                "label": "nonaktif", "engine": "-", "voice": "-",
                "lang": "-", "indonesian": None, "warning": "",
            }

        backend = self._backend
        if backend == "edge":
            info = dict(self._voice_info)
        elif backend in ("pyttsx3", "sapi"):
            info = dict(self._voice_info)
        else:
            # Belum pernah bicara: tampilkan rencana mesin suara.
            if (self.config.tts_engine or "auto").lower() == "sapi":
                info = {"engine": "sapi", "voice": "otomatis", "lang": "-",
                        "indonesian": None}
            else:
                voice = self._edge_voice()
                info = {
                    "engine": "edge", "voice": voice,
                    "lang": "id-ID" if voice.lower().startswith("id-") else "en-US",
                    "indonesian": voice.lower().startswith("id-"),
                }

        voice = str(info.get("voice", "-"))
        short = voice.split(" - ")[0].strip()
        for prefix in ("Microsoft ",):
            if short.startswith(prefix):
                short = short[len(prefix):]
        short = short.replace(" Desktop", "").replace("Neural", "").strip()

        if info.get("engine") == "edge":
            parts = voice.split("-")
            if len(parts) >= 3:
                lang = f"{parts[0]}-{parts[1]}"
                name = voice.split("-", 2)[2]
                for suffix in ("Neural", "Multilingual"):
                    name = name.replace(suffix, "")
                label = f"Edge · {name.strip()} ({lang})"
            else:
                label = f"Edge · {short}"
        elif info.get("engine") in ("sapi", "pyttsx3"):
            lang = str(info.get("lang", "-"))
            label = f"SAPI · {short}"
            if lang and lang != "-":
                label += f" ({lang})"
        else:
            label = str(info.get("engine", "-"))

        warning = ""
        if info.get("indonesian") is False:
            warning = (
                "Voice Indonesia belum terpasang di Windows; suara memakai "
                "voice Inggris. Pasang bahasa Indonesia (Speech) atau "
                "gunakan edge-tts (butuh internet)."
            )
        return {
            "label": label,
            "engine": info.get("engine", "-"),
            "voice": voice,
            "lang": info.get("lang", "-"),
            "indonesian": info.get("indonesian"),
            "warning": warning,
        }

    # ------------------------------------------------------------------
    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                break
            text, done = item
            try:
                if not self._stop_flag.is_set():
                    self._speak_blocking(text)
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
            finally:
                if done is not None:
                    done.set()

    # ------------------------------------------------------------------
    # Pemilihan voice
    def _edge_voice(self) -> str:
        configured = (self.config.tts_voice or "").strip()
        if configured and "neural" in configured.lower():
            return configured
        if configured and configured.lower().startswith(("id-", "en-")):
            return configured
        if str(self.config.language).lower().startswith("id"):
            return EDGE_ID_VOICES[0]
        return EDGE_EN_VOICES[0]

    def _edge_rate(self) -> str:
        # SAPI rate 180 ≈ kecepatan normal → edge 0%.
        pct = int(round((self.config.tts_rate - 180) * 100 / 180))
        return f"{_clamp(pct, -50, 50):+d}%"

    @staticmethod
    def _find_indonesian_voice(voices: list[Any]) -> Any | None:
        for v in voices:
            blob = " ".join(str(x) for x in (
                getattr(v, "id", ""), getattr(v, "name", ""),
                getattr(v, "languages", ""),
            )).lower()
            if any(tag in blob for tag in SAPI_ID_TAGS):
                return v
        return None

    # ------------------------------------------------------------------
    # Edge neural TTS
    def _speak_edge(self, text: str) -> None:
        import edge_tts

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg tidak ditemukan di PATH")

        voice = self._edge_voice()
        rate = self._edge_rate()
        key = hashlib.sha1(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:24]
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        wav_path = CACHE_DIR / f"{key}.wav"

        if wav_path.exists():
            self._play_wav(wav_path)
        else:
            # Streaming: audio mulai diputar begitu potongan pertama tiba,
            # tanpa menunggu seluruh kalimat selesai diunduh.
            self._stream_edge(text, voice, rate, ffmpeg, wav_path)
            self._prune_cache()

        if self._stop_flag.is_set():
            return

        self._backend = "edge"
        self._voice_info = {
            "engine": "edge",
            "voice": voice,
            "lang": "id-ID" if voice.lower().startswith("id-") else "en-US",
            "indonesian": voice.lower().startswith("id-"),
        }

    @staticmethod
    def _scale_pcm(pcm: bytes, factor: float) -> bytes:
        import numpy as np

        data = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) * factor
        return np.clip(data, -32768, 32767).astype(np.int16).tobytes()

    def _play_wav(self, path: Path) -> None:
        import numpy as np
        import sounddevice as sd

        with wave.open(str(path), "rb") as wf:
            rate_hz = wf.getframerate()
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            frames = wf.readframes(wf.getnframes())

        if width != 2:
            raise RuntimeError(f"format WAV tidak didukung (sampwidth={width})")

        data = np.frombuffer(frames, dtype=np.int16)
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1).astype(np.int16)

        volume = _clamp(float(self.config.tts_volume), 0.0, 2.0)
        if volume != 1.0:
            data = np.clip(
                data.astype(np.float32) * volume, -32768, 32767
            ).astype(np.int16)

        if self._stop_flag.is_set():
            return

        sd.play(data, rate_hz)
        sd.wait()

    def _stream_edge(
        self, text: str, voice: str, rate: str, ffmpeg: str, wav_path: Path,
        silent: bool = False,
    ) -> None:
        """Putar audio sambil mengunduh; simpan ke cache setelah selesai.

        ``silent=True`` hanya mengunduh dan menyimpan cache tanpa memutar.
        Dipakai untuk pemanasan koneksi edge-tts saat startup.
        """
        import edge_tts

        sample_rate = 24000
        proc = subprocess.Popen(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error",
                "-f", "mp3", "-i", "pipe:0",
                "-f", "s16le", "-acodec", "pcm_s16le",
                "-ar", str(sample_rate), "-ac", "1", "pipe:1",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

        errors: list[Exception] = []

        def pump() -> None:
            async def run() -> None:
                communicate = edge_tts.Communicate(
                    text, voice, rate=rate,
                    connect_timeout=6, receive_timeout=30,
                )
                async for chunk in communicate.stream():
                    if self._stop_flag.is_set():
                        break
                    if chunk.get("type") == "audio" and chunk.get("data"):
                        try:
                            proc.stdin.write(chunk["data"])
                            proc.stdin.flush()
                        except Exception:  # noqa: BLE001
                            break

            try:
                asyncio.run(run())
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                try:
                    proc.stdin.close()
                except Exception:  # noqa: BLE001
                    pass

        thread = threading.Thread(target=pump, daemon=True)
        thread.start()

        collected = bytearray()
        played = 0
        volume = _clamp(float(self.config.tts_volume), 0.0, 2.0)
        from contextlib import ExitStack

        try:
            with ExitStack() as stack:
                stream = None
                if not silent:
                    import sounddevice as sd

                    stream = stack.enter_context(
                        sd.RawOutputStream(
                            samplerate=sample_rate, channels=1, dtype="int16"
                        )
                    )
                while True:
                    if self._stop_flag.is_set():
                        break
                    data = proc.stdout.read(4096)
                    if not data:
                        break
                    collected += data
                    played += len(data)
                    if stream is not None:
                        if volume != 1.0:
                            data = self._scale_pcm(data, volume)
                        stream.write(data)
        finally:
            try:
                proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass
            thread.join(timeout=2)
            try:
                proc.wait(timeout=2)
            except Exception:  # noqa: BLE001
                proc.kill()

        if self._stop_flag.is_set():
            return
        if errors and not played:
            raise errors[0]
        if not played:
            raise RuntimeError("audio edge-tts kosong")
        self._write_wav(wav_path, bytes(collected), sample_rate)

    @staticmethod
    def _write_wav(path: Path, pcm: bytes, sample_rate: int) -> None:
        tmp = path.with_name(path.name + ".part")
        try:
            with wave.open(str(tmp), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm)
            tmp.replace(path)
        except Exception:  # noqa: BLE001
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _prune_cache() -> None:
        try:
            files = sorted(
                CACHE_DIR.glob("*.wav"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for old in files[CACHE_LIMIT:]:
                old.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    # SAPI5 / pyttsx3
    def _init_pyttsx3(self):
        import pyttsx3

        engine = pyttsx3.init()
        engine.setProperty("rate", self.config.tts_rate)
        engine.setProperty("volume", _clamp(float(self.config.tts_volume), 0.0, 1.0))

        try:
            voices = list(engine.getProperty("voices") or [])
            chosen = self._find_indonesian_voice(voices)
            if chosen is None and voices:
                chosen = voices[0]
            if chosen is not None:
                engine.setProperty("voice", chosen.id)
                langs = getattr(chosen, "languages", []) or []
                lang = "-"
                if langs:
                    first = langs[0]
                    lang = first.decode("utf-8", "ignore") if isinstance(first, bytes) else str(first)
                self._voice_info = {
                    "engine": "sapi",
                    "voice": getattr(chosen, "name", "SAPI"),
                    "lang": lang,
                    "indonesian": self._find_indonesian_voice([chosen]) is not None,
                }
        except Exception:  # noqa: BLE001
            pass
        return engine

    def _speak_blocking(self, text: str) -> None:
        self._speaking.set()
        try:
            self._speak_with_fallback(text)
        finally:
            self._speaking.clear()

    def _speak_with_fallback(self, text: str) -> None:
        wanted = (self.config.tts_engine or "auto").lower()
        use_edge = wanted in ("auto", "edge") and time.time() >= self._edge_dead_until

        if use_edge:
            try:
                self._speak_edge(text)
                return
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"edge-tts gagal: {exc}"
                # Jangan ulangi percobaan jaringan di setiap kalimat.
                self._edge_dead_until = time.time() + 300

        self._speak_sapi(text)

    def _speak_sapi(self, text: str) -> None:
        if self._backend not in ("pyttsx3", "sapi"):
            try:
                self._engine = self._init_pyttsx3()
                self._backend = "pyttsx3"
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"pyttsx3 tidak tersedia ({exc}); memakai SAPI."
                self._backend = "sapi"

        if self._backend == "pyttsx3":
            try:
                self._engine.say(text)
                self._engine.runAndWait()
                return
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"pyttsx3 gagal ({exc}); beralih ke SAPI."
                self._backend = "sapi"

        self._speak_sapi_raw(text)

    def _speak_sapi_raw(self, text: str) -> None:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            voice.Rate = int(_clamp((self.config.tts_rate - 180) / 20, -10, 10))
            voice.Volume = int(_clamp(float(self.config.tts_volume) * 100, 0, 100))

            indonesian = None
            try:
                tokens = list(voice.GetVoices())
                for token in tokens:
                    desc = str(token.GetDescription()).lower()
                    if any(tag in desc for tag in SAPI_ID_TAGS):
                        voice.Voice = token
                        indonesian = True
                        break
                if indonesian is None and tokens:
                    desc = str(tokens[0].GetDescription())
                    self._voice_info = {
                        "engine": "sapi", "voice": desc, "lang": "en-US",
                        "indonesian": False,
                    }
                elif indonesian:
                    self._voice_info = {
                        "engine": "sapi", "voice": str(voice.Voice.GetDescription()),
                        "lang": "id-ID", "indonesian": True,
                    }
            except Exception:  # noqa: BLE001
                pass

            self._backend = "sapi"
            voice.Speak(text)
        finally:
            try:
                pythoncom.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass
