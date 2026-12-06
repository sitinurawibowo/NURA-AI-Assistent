"""Uji asap (smoke test) untuk komponen inti NURA - tanpa suara/network."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.config import Config
from jarvis.memory import Memory
from jarvis.skills import build_registry
from jarvis.skills.base import SkillContext
from jarvis.offline import OfflineBrain


class NuraTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.llm.provider = "offline"
        self.cfg.paths.memory_file = str(Path(self.tmp.name) / "memory.json")
        self.cfg.paths.data_dir = self.tmp.name
        self.cfg.paths.screenshots_dir = str(Path(self.tmp.name) / "shots")
        self.memory = Memory(self.cfg.memory_file)
        self.registry = build_registry()
        self.ctx = SkillContext(
            config=self.cfg, memory=self.memory,
            speak=lambda _t: None, confirm=lambda _p: True, log=lambda _m: None,
        )
        self.offline = OfflineBrain(self.cfg, self.registry, self.memory, self.ctx)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_registry_has_core_skills(self) -> None:
        for name in ("get_datetime", "open_app", "web_search", "add_note",
                     "set_reminder", "security_audit", "calculate"):
            self.assertIsNotNone(self.registry.get(name), name)
        self.assertGreaterEqual(len(self.registry.names()), 25)

    def test_calculator(self) -> None:
        out = self.offline.reply("hitung (12+8)*3/2")
        self.assertIn("= 30", out)

    def test_time(self) -> None:
        self.assertIn("pukul", self.offline.reply("jam berapa?"))

    def test_notes(self) -> None:
        out = self.offline.reply("catat beli susu")
        self.assertIn("Catatan #1", out)
        self.assertIn("beli susu", self.offline.reply("lihat catatan"))

    def test_reminder(self) -> None:
        out = self.offline.reply("ingatkan saya minum air dalam 10 menit")
        self.assertIn("Pengingat #1", out)
        self.assertEqual(len(self.memory.reminders()), 1)

    def test_todo(self) -> None:
        self.offline.reply("tambah tugas belajar python")
        self.assertIn("belajar python", self.offline.reply("daftar tugas"))

    def test_memory_persist(self) -> None:
        self.memory.add_note("tes persistensi")
        reloaded = Memory(self.cfg.memory_file)
        self.assertEqual(len(reloaded.notes()), 1)

    def test_password(self) -> None:
        pw = self.registry.execute("generate_password", {"length": 20}, self.ctx)
        self.assertIn("20 karakter", pw)

    def test_system_status(self) -> None:
        out = self.registry.execute("system_status", {}, self.ctx)
        self.assertIn("CPU", out)
        self.assertIsNotNone(self.registry.get("llm_status"))

    def test_api_status_request_checks_provider_without_exposing_key(self) -> None:
        from unittest.mock import MagicMock, patch

        from jarvis.brain import Brain

        self.cfg.llm.provider = "openai"
        self.cfg.llm.base_url = "https://api.example.test/v1"
        self.cfg.llm.api_key = "dummy-unit-test-value"
        self.cfg.llm.model = "gpt-6-luna"
        response = MagicMock(status_code=200)
        response.json.return_value = {"data": [{"id": "gpt-6-luna"}]}
        brain = Brain(self.cfg, self.registry, self.memory, self.ctx)

        with patch("requests.get", return_value=response) as get:
            answer = brain.reply("tes API")

        self.assertIn("API terhubung", answer)
        self.assertNotIn(self.cfg.llm.api_key, answer)
        get.assert_called_once_with(
            "https://api.example.test/v1/models",
            headers={"Authorization": "Bearer dummy-unit-test-value"},
            timeout=8,
        )

        self.cfg.llm.base_url = "https://api.anthropic.com/v1"
        with patch("requests.get", return_value=response) as get:
            self.registry.execute("llm_status", {}, self.ctx)
        self.assertEqual(
            get.call_args.kwargs["headers"],
            {
                "x-api-key": "dummy-unit-test-value",
                "anthropic-version": "2023-06-01",
            },
        )

    def test_home_skills_present(self) -> None:
        for name in ("ha_status", "ha_control", "ha_list_entities",
                     "ha_set_brightness", "ha_set_temperature", "ha_scene"):
            self.assertIsNotNone(self.registry.get(name), name)

    def test_home_status_not_configured(self) -> None:
        out = self.offline.reply("status rumah")
        self.assertIn("Home Assistant", out)

    def test_offline_routing_home_before_close_app(self) -> None:
        # "matikan lampu" tidak boleh dianggap menutup aplikasi
        out = self.offline.reply("matikan lampu ruang tamu")
        self.assertIn("Home Assistant", out)

    def test_tts_defaults_to_indonesian_neural(self) -> None:
        from jarvis.voice.tts import TextToSpeech

        self.assertEqual(self.cfg.voice.tts_engine, "auto")
        self.assertTrue(self.cfg.voice.tts_voice.startswith("id-ID"))
        tts = TextToSpeech(self.cfg.voice)
        info = tts.describe()
        self.assertEqual(info["engine"], "edge")
        self.assertTrue(info["indonesian"])
        self.assertIn("id-ID", info["label"])
        tts.shutdown()

    def test_assistant_falls_back_when_openai_key_is_empty(self) -> None:
        from jarvis.assistant import Assistant

        self.cfg.llm.provider = "openai"
        self.cfg.llm.api_key = ""
        assistant = Assistant(self.cfg)
        self.assertEqual(assistant.brain.provider, "offline")
        assistant.shutdown()

    def test_openai_gpt6_uses_supported_tool_reasoning_setting(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch

        from jarvis.brain import Brain

        self.cfg.llm.model = "gpt-6-luna"
        brain = Brain(self.cfg, self.registry, self.memory, self.ctx)
        client = MagicMock()
        message = SimpleNamespace(content="Siap.", tool_calls=None)
        client.chat.completions.create.return_value.choices = [
            SimpleNamespace(message=message)
        ]
        brain._client = client
        fake_openai = SimpleNamespace(OpenAI=MagicMock())

        with patch.dict(sys.modules, {"openai": fake_openai}):
            self.assertEqual(brain._reply_openai("tes"), "Siap.")
            self.assertEqual(
                client.chat.completions.create.call_args.kwargs["reasoning_effort"],
                "none",
            )

            self.cfg.llm.model = "gpt-4o-mini"
            self.assertEqual(brain._reply_openai("tes"), "Siap.")
            self.assertNotIn(
                "reasoning_effort",
                client.chat.completions.create.call_args.kwargs,
            )

    def test_api_chat(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except Exception:  # noqa: BLE001
            self.skipTest("fastapi/httpx tidak tersedia")
        from jarvis.assistant import Assistant
        from jarvis.server import create_app

        assistant = Assistant(self.cfg)
        app = create_app(assistant)
        client = TestClient(app)
        res = client.post("/api/chat", json={"text": "hitung 2+2"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("4", res.json()["reply"])
        health = client.get("/health").json()
        self.assertTrue(health["ok"])

    def test_settings_audio_and_keys(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except Exception:  # noqa: BLE001
            self.skipTest("fastapi/httpx tidak tersedia")

        import jarvis.config as cfgmod
        import jarvis.server as servermod
        from jarvis.assistant import Assistant

        env_path = Path(self.tmp.name) / ".env"
        env_path.write_text("", encoding="utf-8")
        old_cfg_env = cfgmod.ENV_FILE
        old_srv_env = servermod.ENV_FILE
        cfgmod.ENV_FILE = env_path
        servermod.ENV_FILE = env_path
        try:
            assistant = Assistant(self.cfg)
            client = TestClient(servermod.create_app(assistant))

            res = client.get("/api/settings")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(
                res.json()["settings"]["audio"]["language"], "id-ID"
            )
            presets = res.json()["settings"]["llm_presets"]
            self.assertEqual(
                [p["label"] for p in presets],
                [
                    "OpenAI",
                    "Claude",
                    "DeepSeek",
                    "Custom · provider/model lain",
                ],
            )
            self.assertEqual(presets[-1]["id"], "custom")
            openai = next(
                p for p in presets if p["label"] == "OpenAI"
            )
            self.assertEqual(openai["base_url"], "https://api.openai.com/v1")
            self.assertIn("gpt-6-luna", openai["models"])
            claude = next(p for p in presets if p["label"] == "Claude")
            self.assertEqual(claude["base_url"], "https://api.anthropic.com/v1")
            self.assertIn("claude-sonnet-5-5", claude["models"])
            deepseek = next(p for p in presets if p["label"] == "DeepSeek")
            self.assertEqual(deepseek["base_url"], "https://api.deepseek.com")
            self.assertIn("deepseek-flash", deepseek["models"])

            res = client.post("/api/settings/audio", json={
                "language": "en-US",
                "tts_voice": "en-US-AriaNeural",
                "tts_engine": "sapi",
                "tts_rate": 200,
                "tts_volume": 0.8,
                "tts_enabled": False,
                "stt_enabled": True,
                "wake_word": "hello",
                "require_wake_word": True,
                "input_device": "mic test",
            })
            self.assertEqual(res.status_code, 200)
            self.assertEqual(self.cfg.voice.language, "en-US")
            self.assertFalse(assistant.tts.enabled)
            self.assertFalse(self.cfg.voice.tts_enabled)
            self.assertEqual(self.cfg.voice.tts_rate, 200)
            text = env_path.read_text(encoding="utf-8")
            self.assertIn("NURA_VOICE_LANGUAGE=en-US", text)
            self.assertIn("NURA_TTS_ENABLED=0", text)

            res = client.post("/api/settings/keys", json={
                "llm": {"provider": "offline", "api_key": "dummy-test-api-key"},
                "telegram": {
                    "enabled": True, "bot_token": "123:ABC",
                    "allowed_chat_ids": "1, 2",
                },
                "homeassistant": {"enabled": True, "token": "ha-token-xyz"},
                "api": {"host": "127.0.0.1", "port": 8765, "api_key": ""},
            })
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(self.cfg.llm.provider, "offline")
            self.assertEqual(self.cfg.llm.api_key, "dummy-test-api-key")
            self.assertEqual(
                self.cfg.integrations.telegram.allowed_chat_ids, ["1", "2"]
            )
            hints = body["settings"]["llm"]["api_key"]
            self.assertTrue(hints["set"])
            self.assertNotIn("dummy-test-api-key", str(body))
            text = env_path.read_text(encoding="utf-8")
            self.assertIn("OPENAI_API_KEY=dummy-test-api-key", text)
            self.assertIn("TELEGRAM_ENABLED=1", text)

            res = client.post("/api/settings/llm/test", json={"provider": "offline"})
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.json()["ok"])

            from unittest.mock import MagicMock, patch

            response = MagicMock(status_code=200)
            response.json.return_value = {
                "data": [{"id": "claude-sonnet-5-5"}],
            }
            with patch("requests.get", return_value=response) as get:
                res = client.post("/api/settings/llm/test", json={
                    "provider": "openai",
                    "base_url": "https://api.anthropic.com/v1",
                    "model": "claude-sonnet-5-5",
                    "api_key": "dummy-claude-test-value",
                })
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.json()["model_available"])
            self.assertEqual(
                get.call_args.kwargs["headers"],
                {
                    "x-api-key": "dummy-claude-test-value",
                    "anthropic-version": "2023-06-01",
                },
            )
        finally:
            cfgmod.ENV_FILE = old_cfg_env
            servermod.ENV_FILE = old_srv_env

    def test_whatsapp_webhook_verify(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except Exception:  # noqa: BLE001
            self.skipTest("fastapi/httpx tidak tersedia")
        from jarvis.assistant import Assistant
        from jarvis.server import create_app

        assistant = Assistant(self.cfg)
        client = TestClient(create_app(assistant))
        params = {
            "hub.mode": "subscribe",
            "hub.verify_token": self.cfg.integrations.whatsapp.verify_token,
            "hub.challenge": "12345",
        }
        res = client.get("/webhook/whatsapp", params=params)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.text, "12345")
        bad = dict(params, **{"hub.verify_token": "salah"})
        self.assertEqual(client.get("/webhook/whatsapp", params=bad).status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
