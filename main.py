"""Entry point NURA.

Contoh:
    python main.py                 # mode teks
    python main.py --voice         # mode suara (mikrofon + TTS)
    python main.py --wake          # hands-free: tunggu kata kunci "nura"
    python main.py --gui           # GUI desktop (Tkinter)
    python main.py --api           # REST API + dashboard web
    python main.py --telegram      # bot Telegram (headless)
    python main.py --whatsapp      # API + webhook WhatsApp
    python main.py --once "cuaca di Jakarta"
    python main.py --check
"""

from __future__ import annotations

import argparse
import sys
import threading


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nura",
        description="NURA - asisten AI personal bergaya JARVIS.",
    )
    p.add_argument("--config", help="Path ke config.yaml (default: ./config.yaml)")
    p.add_argument("--voice", action="store_true", help="Mulai dalam mode suara")
    p.add_argument("--wake", action="store_true",
                   help="Mode hands-free: tunggu kata kunci (mis. 'nura') lalu dengarkan perintah")
    p.add_argument("--no-voice", action="store_true", help="Matikan TTS & STT sepenuhnya")
    p.add_argument("--no-tts", action="store_true", help="Matikan suara NURA (tetap bisa input suara)")
    p.add_argument("--provider", choices=["auto", "openai", "ollama", "offline"],
                   help="Paksa provider otak")
    p.add_argument("--once", metavar="PERINTAH", help="Jalankan satu perintah lalu keluar")
    p.add_argument("--check", action="store_true", help="Tampilkan status lalu keluar")

    # Antarmuka & integrasi
    p.add_argument("--gui", action="store_true", help="Jalankan GUI desktop (Tkinter)")
    p.add_argument("--api", action="store_true", help="Jalankan REST API + dashboard web")
    p.add_argument("--api-host", help="Override host API (default dari config.yaml)")
    p.add_argument("--api-port", type=int, help="Override port API")
    p.add_argument("--telegram", action="store_true",
                   help="Jalankan bot Telegram (headless); kombinasikan dengan --gui/--api")
    p.add_argument("--whatsapp", action="store_true",
                   help="Aktifkan WhatsApp Cloud API lewat server webhook (implikasi --api)")
    p.add_argument("--version", action="version", version="NURA 1.1.0")
    return p


def _start_api_thread(assistant) -> threading.Thread:
    import uvicorn

    from jarvis.server import create_app

    api = assistant.config.integrations.api
    config = uvicorn.Config(
        create_app(assistant), host=api.host, port=api.port, log_level="info"
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    thread = threading.Thread(target=server.run, name="nura-api", daemon=True)
    thread.start()
    print(f"NURA API + dashboard: http://{api.host}:{api.port}")
    return thread


def _start_telegram(assistant) -> threading.Thread | None:
    from jarvis.integrations.telegram import TelegramBot

    bot = TelegramBot(
        assistant.config.integrations.telegram,
        assistant,
        log=lambda msg: print(f"[telegram] {msg}"),
    )
    if not bot.configured:
        print("Telegram belum aktif. Isi TELEGRAM_BOT_TOKEN dan "
              "integrations.telegram.enabled: true.")
        return None
    assistant.start()
    thread = threading.Thread(target=bot.run_polling, name="nura-telegram", daemon=True)
    thread.start()
    print("Telegram bot berjalan.")
    return thread


def main(argv: list[str] | None = None) -> int:
    _utf8()
    args = build_parser().parse_args(argv)

    from jarvis.config import load_config

    config = load_config(args.config)
    if args.no_voice:
        config.voice.enabled = False
        config.voice.tts_enabled = False
        config.voice.stt_enabled = False
    if args.no_tts:
        config.voice.tts_enabled = False
    if args.wake and not args.no_voice:
        config.voice.require_wake_word = True
        args.voice = True
    if args.provider:
        config.llm.provider = args.provider
    if args.api_host:
        config.integrations.api.host = args.api_host
    if args.api_port:
        config.integrations.api.port = args.api_port
    if args.whatsapp:
        config.integrations.whatsapp.enabled = True
        args.api = True

    from jarvis.assistant import Assistant

    assistant = Assistant(config)

    if args.check:
        st = assistant.status()
        ok, mic = assistant.stt.available()
        print("NURA status:")
        for k, v in st.items():
            print(f"  {k:<9}: {v}")
        print(f"  mikrofon : {mic if ok else 'tidak tersedia'}")
        print(f"  data     : {config.data_dir}")
        integ = config.integrations
        print(f"  telegram : {'aktif' if integ.telegram.enabled else 'nonaktif'}")
        print(f"  whatsapp : {'aktif' if integ.whatsapp.enabled else 'nonaktif'}")
        print(f"  rumah    : {'aktif' if integ.homeassistant.enabled else 'nonaktif'}")
        print(f"  api      : http://{integ.api.host}:{integ.api.port}")
        return 0

    if args.once:
        print(assistant.handle(args.once))
        assistant.shutdown()
        return 0

    # --- GUI desktop -------------------------------------------------
    if args.gui:
        if args.api:
            try:
                _start_api_thread(assistant)
            except Exception as exc:  # noqa: BLE001
                print(f"API tidak bisa dimulai: {exc}")
        if args.telegram:
            _start_telegram(assistant)
        try:
            from jarvis.ui.gui import run_gui
        except Exception as exc:  # noqa: BLE001
            print(f"GUI tidak bisa dimuat: {exc}")
            print("Pastikan tkinter tersedia, atau jalankan mode teks: run.bat")
            assistant.shutdown()
            return 1

        run_gui(assistant)
        return 0

    # --- API / dashboard saja ---------------------------------------
    if args.api:
        if args.telegram:
            _start_telegram(assistant)
        try:
            from jarvis.server import run_api
        except Exception as exc:  # noqa: BLE001
            print(f"API tidak bisa dimuat: {exc}")
            print("Install dependensi: pip install fastapi uvicorn")
            assistant.shutdown()
            return 1

        assistant.start()
        try:
            run_api(assistant)
        except KeyboardInterrupt:
            pass
        finally:
            assistant.shutdown()
        return 0

    # --- Telegram saja (headless) -----------------------------------
    if args.telegram:
        thread = _start_telegram(assistant)
        if thread is None:
            assistant.shutdown()
            return 1
        print("Tekan Ctrl+C untuk berhenti.")
        try:
            thread.join()
        except KeyboardInterrupt:
            print("\nBerhenti.")
        finally:
            assistant.shutdown()
        return 0

    # --- CLI teks/suara (default) -----------------------------------
    from jarvis.ui.cli import run

    run(assistant, voice=args.voice)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
