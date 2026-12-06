"""Antarmuka terminal NURA berbasis Rich."""

from __future__ import annotations

import sys
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text

from ..assistant import Assistant
from ..utils import truncate

EXAMPLES = [
    "buka notepad",
    "cuaca di Bandung",
    "cari file laporan",
    "ingatkan saya minum air dalam 10 menit",
    "catat ide: bikin aplikasi kasir",
    "audit keamanan",
    "siapa itu Albert Einstein",
    "hitung (12+8)*3/2",
    "status rumah",
]


def _banner(console: Console, assistant: Assistant) -> None:
    st = assistant.status()
    ok, mic = assistant.stt.available()
    mic_text = "siap" if ok else ("nonaktif" if not assistant.stt.enabled else "tidak tersedia")
    body = Text()
    body.append(f"{st['name']}", style="bold cyan")
    body.append("  ·  personal AI assistant\n", style="dim")
    body.append("Otak    : ", style="dim")
    body.append(st["provider"] + "\n", style="white")
    body.append("Suara   : ", style="dim")
    body.append(("aktif" if st["voice"] == "on" else "nonaktif") + "  ", style="white")
    body.append(st.get("tts", "") + "\n", style="dim")
    body.append("Mikrofon: ", style="dim")
    body.append(mic_text + "\n", style="white")
    body.append("Memori  : ", style="dim")
    body.append(st["memory"] + "\n", style="white")
    body.append("Ketik /help untuk perintah, atau ajak saya bicara.", style="italic dim")
    console.print(Panel(body, border_style="cyan", title="[bold cyan]NURA[/bold cyan]", subtitle="v1.1"))


def _help(console: Console) -> None:
    cmds = Table(title="Perintah", show_header=True, header_style="bold cyan", box=None)
    cmds.add_column("Perintah", style="green", width=16)
    cmds.add_column("Fungsi")
    for cmd, desc in [
        ("/help", "Tampilkan bantuan ini"),
        ("/voice [on|off]", "Nyalakan/matikan suara NURA"),
        ("/listen", "Dengarkan sekali lewat mikrofon"),
        ("/wake [on|off]", "Mode hands-free dengan kata kunci"),
        ("/text", "Pindah ke mode teks"),
        ("/skills", "Daftar semua kemampuan"),
        ("/notes", "Lihat catatan"),
        ("/todos", "Lihat tugas"),
        ("/reminders", "Lihat pengingat"),
        ("/status", "Status sistem & memori"),
        ("/provider [x]", "Ganti otak: auto/openai/ollama/offline"),
        ("/reset", "Hapus riwayat percakapan"),
        ("/clear", "Bersihkan layar"),
        ("/quit", "Keluar"),
    ]:
        cmds.add_row(cmd, desc)
    console.print(cmds)
    console.print("\n[bold]Contoh ucapan:[/bold]")
    for ex in EXAMPLES:
        console.print(f"  • {ex}", style="dim")


def _skills(console: Console, assistant: Assistant) -> None:
    for category, skills in assistant.registry.grouped().items():
        table = Table(title=f"Skill · {category}", box=None, show_header=False, title_style="bold cyan")
        table.add_column("Nama", style="green", width=22)
        table.add_column("Deskripsi")
        for s in skills:
            flag = " [red](perlu konfirmasi)[/red]" if s.dangerous else ""
            table.add_row(s.name, s.description + flag)
        console.print(table)


def _run_skill(console: Console, assistant: Assistant, name: str, **args: Any) -> None:
    result = assistant.registry.execute(name, args, assistant.ctx)
    console.print(Panel(truncate(result, 4000), border_style="blue", title=name))


def _handle_command(console: Console, assistant: Assistant, state: dict, line: str) -> bool:
    """Return False jika harus keluar."""
    parts = line.strip().split()
    cmd = parts[0].lower()
    arg = " ".join(parts[1:]).strip().lower()

    if cmd in ("/quit", "/exit", "/q"):
        return False
    if cmd == "/help":
        _help(console)
    elif cmd == "/voice":
        if arg in ("on", "1", "true", "nyala"):
            assistant.tts.enabled = True
        elif arg in ("off", "0", "false", "mati"):
            assistant.tts.enabled = False
        else:
            assistant.tts.enabled = not assistant.tts.enabled
        console.print(f"Suara NURA: {'aktif' if assistant.tts.enabled else 'nonaktif'}")
    elif cmd in ("/listen", "/mic"):
        state["voice"] = True
        state["wake_once"] = True
        console.print("[cyan]Mendengarkan sekali...[/cyan]")
    elif cmd == "/wake":
        if arg in ("on", "1", "true", "nyala"):
            state["wake"] = True
            state["voice"] = True
        elif arg in ("off", "0", "false", "mati"):
            state["wake"] = False
        else:
            state["wake"] = not state["wake"]
        if state["wake"]:
            state["voice"] = True
        console.print(f"Mode kata kunci ('{assistant.config.voice.wake_word}'): "
                      f"{'aktif' if state['wake'] else 'nonaktif'}")
    elif cmd == "/text":
        state["voice"] = False
        console.print("Mode teks.")
    elif cmd == "/skills":
        _skills(console, assistant)
    elif cmd == "/notes":
        _run_skill(console, assistant, "list_notes", limit=20)
    elif cmd == "/todos":
        _run_skill(console, assistant, "list_todos")
    elif cmd == "/reminders":
        _run_skill(console, assistant, "list_reminders")
    elif cmd == "/status":
        st = assistant.status()
        console.print(Panel("\n".join(f"{k:<9}: {v}" for k, v in st.items()), title="Status", border_style="blue"))
    elif cmd == "/provider":
        if arg in ("auto", "openai", "ollama", "offline"):
            assistant.brain.refresh_provider(arg)
            console.print(f"Provider sekarang: {assistant.brain.status()}")
        else:
            console.print(f"Provider: {assistant.brain.status()} (pakai: /provider auto|openai|ollama|offline)")
    elif cmd == "/reset":
        n = assistant.memory.clear_history()
        console.print(f"Riwayat dihapus ({n} pesan).")
    elif cmd == "/clear":
        console.clear()
    else:
        console.print(f"Perintah '{cmd}' tidak dikenal. Ketik /help.")
    return True


def run(assistant: Assistant, voice: bool = False) -> None:
    console = Console()
    assistant.notifier = lambda text: console.print(
        Panel(text, title="[yellow]NURA[/yellow]", border_style="yellow")
    )
    assistant.log_handler = lambda msg: console.print(f"[dim]{msg}[/dim]")

    _banner(console, assistant)
    assistant.start()

    state = {"voice": bool(voice and assistant.stt.enabled), "wake": assistant.config.voice.require_wake_word}
    if voice and not assistant.stt.enabled:
        console.print("[yellow]STT tidak aktif; memakai mode teks.[/yellow]")

    try:
        while True:
            text = ""
            if state["voice"] and state["wake"]:
                console.print("[cyan]Menunggu kata kunci...[/cyan]")
                try:
                    wake = assistant.wait_for_wake_word()
                except RuntimeError as exc:
                    console.print(f"[red]{exc}[/red]")
                    console.print("[yellow]Beralih ke mode teks.[/yellow]")
                    state["voice"] = False
                    continue
                if not wake:
                    continue
                console.print("[green]Kata kunci terdeteksi.[/green]")
                state["wake_once"] = True

            if state["voice"]:
                if state.get("wake_once"):
                    state["wake_once"] = False
                else:
                    console.print("[cyan]Mendengarkan... (bicara sekarang)[/cyan]")
                try:
                    heard = assistant.listen_once()
                except RuntimeError as exc:
                    console.print(f"[red]{exc}[/red]")
                    console.print("[yellow]Beralih ke mode teks.[/yellow]")
                    state["voice"] = False
                    continue
                if not heard:
                    continue
                text = heard
                console.print(f"[bold green]Kamu:[/bold green] {text}")
            else:
                try:
                    text = Prompt.ask("[bold green]Kamu[/bold green]")
                except (EOFError, KeyboardInterrupt):
                    console.print()
                    break

            text = (text or "").strip()
            if not text:
                continue
            if text.startswith("/"):
                if not _handle_command(console, assistant, state, text):
                    break
                continue

            reply = assistant.handle(text)
            console.print(Panel(Markdown(reply), title="[bold cyan]NURA[/bold cyan]", border_style="cyan"))
            assistant.speak(reply)
    except KeyboardInterrupt:
        console.print("\n[dim]Sampai jumpa.[/dim]")
    finally:
        assistant.shutdown()
