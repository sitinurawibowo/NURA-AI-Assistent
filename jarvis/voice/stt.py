"""Speech-to-Text untuk NURA.

Rekaman memakai sounddevice (tanpa PyAudio), lalu dikenali dengan
SpeechRecognition (Google Web Speech API, butuh internet).

Deteksi suara memakai **WebRTC VAD** (``webrtcvad``) supaya tahan terhadap
noise mikrofon laptop. Kalau modul itu tidak tersedia, dipakai ambang energi
adaptif sebagai cadangan. Statistik level disimpan di ``last_stats`` agar GUI
bisa menampilkan penyebab ketika suara tidak terdeteksi.
"""

from __future__ import annotations

import array
import math
import time
from typing import Any

from ..config import VoiceConfig


def _rms(data: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(data)
    if not samples:
        return 0.0
    mean_sq = sum(s * s for s in samples) / len(samples)
    return math.sqrt(mean_sq) / 32768.0


class SpeechToText:
    SAMPLE_RATE = 16000

    def __init__(self, config: VoiceConfig):
        self.config = config
        self.enabled = bool(config.enabled and config.stt_enabled)
        self._sd = None
        self._sr = None
        self._recognizer = None
        self._vad = None
        self.last_error: str | None = None
        self.last_stats: dict[str, Any] = {}

    # ------------------------------------------------------------------
    def _imports(self):
        if self._sd is None:
            import sounddevice as sd
            self._sd = sd
        if self._sr is None:
            import speech_recognition as sr
            self._sr = sr
            self._recognizer = sr.Recognizer()
        if self._vad is None:
            try:
                import webrtcvad
                self._vad = webrtcvad.Vad(2)
            except Exception:  # noqa: BLE001
                self._vad = False
        return self._sd, self._sr

    def _device(self, sd: Any) -> int | None:
        """Pilih mikrofon dari config (index atau potongan nama)."""
        want = (getattr(self.config, "input_device", "") or "").strip()
        if not want:
            return None
        if want.isdigit():
            return int(want)
        try:
            for index, device in enumerate(sd.query_devices()):
                if (
                    device.get("max_input_channels", 0) > 0
                    and want.lower() in str(device.get("name", "")).lower()
                ):
                    return index
        except Exception:  # noqa: BLE001
            pass
        return None

    def available(self) -> tuple[bool, str]:
        if not self.enabled:
            return False, "STT dimatikan di konfigurasi."
        try:
            sd, _ = self._imports()
            device = self._device(sd)
            info = sd.query_devices(device, kind="input") if device is not None \
                else sd.query_devices(kind="input")
            return True, f"Mikrofon: {info.get('name', '?')}"
        except Exception as exc:  # noqa: BLE001
            return False, f"Mikrofon/STT tidak tersedia: {exc}"

    @staticmethod
    def _threshold(noise: float, floor: float) -> float:
        """Ambang deteksi dari noise floor, dibatasi agar tidak keterlaluan."""
        value = max(floor, noise * 1.5, noise + 0.008)
        return min(value, 0.09)

    @staticmethod
    def _normalize(raw: bytes) -> bytes | None:
        """Validasi audio. Sengaja tidak dikuatkan: amplifikasi noise bisa
        membuat Google menghasilkan kata palsu."""
        samples = array.array("h")
        samples.frombytes(raw)
        if not samples:
            return None
        peak = max(max(samples), -min(samples))
        if peak < 600:          # < ~-35 dBFS: praktis tidak ada suara
            return None
        return raw

    # ------------------------------------------------------------------
    def listen(
        self, timeout: float | None = None,
        on_ready: Any = None,
        stop_event: Any = None,
    ) -> str | None:
        """Rekam sampai ada jeda, lalu transkripsi. None jika tidak ada suara.

        ``on_ready`` dipanggil setelah kalibrasi mikrofon selesai, tepat
        sebelum NURA mulai menunggu suara. ``stop_event`` (threading.Event)
        membuat perekaman bisa dihentikan manual dari GUI.
        """
        sd, sr = self._imports()
        rate = self.SAMPLE_RATE
        block_ms = 30
        block = int(rate * block_ms / 1000)
        timeout = float(timeout if timeout is not None else self.config.listen_timeout)
        silence_after = max(0.45, float(self.config.silence_duration))
        max_blocks = int(self.config.max_utterance * 1000 / block_ms)
        device = self._device(sd)
        vad = self._vad or None

        self.last_error = None
        self.last_stats = {}

        frames: list[bytes] = []
        peak = 0.0
        noise_ema = float(self.config.silence_threshold)
        speech_level = float(self.config.silence_threshold)
        speech_blocks = 0
        consecutive_speech = 0
        last_speech_at = 0.0
        speech_seen = False
        manual_stop = False

        try:
            device_name = sd.query_devices(device, kind="input").get("name", "default")
        except Exception:  # noqa: BLE001
            device_name = "default"

        try:
            with sd.RawInputStream(
                samplerate=rate, blocksize=block, dtype="int16", channels=1,
                device=device,
            ) as stream:
                # --- kalibrasi kebisingan latar (median, tahan terhadap bunyi sesaat)
                calib = sorted(_rms(stream.read(block)[0]) for _ in range(10))
                noise_ema = calib[len(calib) // 2]
                speech_level = self._threshold(noise_ema, self.config.silence_threshold)

                # baru mulai menghitung timeout setelah aba-aba diberikan
                if callable(on_ready):
                    try:
                        on_ready(device_name)
                    except Exception:  # noqa: BLE001
                        pass

                # Rekam sejak awal (tanpa menunggu onset) supaya suku kata
                # pertama tidak hilang, lalu berhenti setelah jeda bicara.
                start = time.time()
                while True:
                    data, _overflowed = stream.read(block)
                    raw_block = bytes(data)
                    level = _rms(raw_block)
                    frames.append(raw_block)
                    peak = max(peak, level)
                    elapsed = time.time() - start
                    manual_stop = bool(
                        stop_event is not None and stop_event.is_set()
                    )

                    if vad is not None:
                        try:
                            is_speech = bool(vad.is_speech(raw_block, rate))
                        except Exception:  # noqa: BLE001
                            is_speech = False
                        # gerbang energi tambahan: tolak klik/noise sangat pelan
                        is_speech = is_speech and level >= max(
                            self.config.silence_threshold, noise_ema * 1.25
                        )
                    else:
                        is_speech = level >= speech_level

                    if is_speech:
                        speech_blocks += 1
                        consecutive_speech += 1
                        last_speech_at = elapsed
                        if consecutive_speech >= 5:     # ±150 ms suara berturut
                            speech_seen = True
                    else:
                        consecutive_speech = 0
                        if not speech_seen:
                            # pelajari noise selama belum ada suara
                            noise_ema = noise_ema * 0.94 + level * 0.06
                            speech_level = self._threshold(
                                noise_ema, self.config.silence_threshold
                            )

                    if manual_stop:
                        break
                    if speech_seen and elapsed - last_speech_at >= silence_after:
                        break
                    if not speech_seen and elapsed >= max(timeout, 1.0):
                        break
                    if len(frames) >= max_blocks:
                        break
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
            raise RuntimeError(f"Gagal merekam suara: {exc}") from exc

        manual_stop = bool(stop_event is not None and stop_event.is_set())
        self.last_stats = {
            "noise": round(noise_ema, 4),
            "threshold": round(speech_level, 4),
            "peak": round(peak, 4),
            "speech_blocks": speech_blocks,
            "speech": bool(speech_seen),
            "vad": bool(vad),
            "seconds": round(len(frames) * block / rate, 2),
            "device": device_name,
        }

        if len(frames) * block / rate < 0.25:
            return None

        if not speech_seen:
            if not manual_stop and speech_blocks < 8:
                self.last_error = (
                    "Tidak ada suara jelas terdeteksi. Coba bicara lebih dekat "
                    "ke mikrofon, atau klik STOP setelah selesai bicara."
                )
                return None
            if peak < max(self.config.silence_threshold, noise_ema * 1.5):
                self.last_error = "Tidak ada suara jelas terdeteksi."
                return None

        raw = self._normalize(b"".join(frames))
        if raw is None:
            self.last_error = "Suara terlalu pelan untuk dikenali."
            return None

        audio = sr.AudioData(raw, rate, 2)
        try:
            text = self._recognizer.recognize_google(audio, language=self.config.language)
            return (text or "").strip() or None
        except sr.UnknownValueError:
            self.last_error = (
                "Suara tertangkap tetapi Google tidak mengenali kata-katanya. "
                "Coba bicara lebih dekat dan jelas."
            )
            return None
        except sr.RequestError as exc:
            self.last_error = "Layanan pengenal suara tidak bisa dihubungi (butuh internet)."
            raise RuntimeError(
                "Layanan pengenal suara tidak bisa dihubungi (butuh internet). "
                "Coba mode teks."
            ) from exc

    # ------------------------------------------------------------------
    def listen_for_wake_word(self, timeout: float = 4.0) -> str | None:
        text = self.listen(timeout=timeout)
        if not text:
            return None
        return text if self.config.wake_word.lower() in text.lower() else None

    def one_shot(self, prompt_sound: Any = None) -> str | None:
        return self.listen()
