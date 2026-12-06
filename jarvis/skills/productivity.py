"""Skill produktivitas: catatan, tugas, pengingat, kalkulator, kata sandi."""

from __future__ import annotations

import ast
import math
import operator
import secrets
import string
import time
from datetime import datetime

from ..skills.base import Skill, SkillContext, no_args
from ..utils import fmt_datetime_id, parse_hhmm, next_time_epoch

# ---------------------------------------------------------------- kalkulator
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log10, "ln": math.log, "abs": abs, "round": round,
    "floor": math.floor, "ceil": math.ceil, "exp": math.exp,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Eksponen terlalu besar.")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        if node.keywords:
            raise ValueError("Argumen keyword tidak didukung.")
        return _FUNCS[node.func.id](*[_eval_node(a) for a in node.args])
    raise ValueError("Ekspresi tidak diizinkan.")


def calculate(ctx: SkillContext, expression: str) -> str:
    expr = (
        expression.lower()
        .replace("×", "*").replace("x", "*").replace("÷", "/")
        .replace("^", "**").replace(",", ".")
        .strip()
    )
    if len(expr) > 200:
        return "Ekspresi terlalu panjang."
    try:
        tree = ast.parse(expr, mode="eval")
        value = _eval_node(tree)
    except ZeroDivisionError:
        return "Error: pembagian dengan nol."
    except (SyntaxError, ValueError) as exc:
        return f"Tidak bisa menghitung '{expression}': {exc}"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{expression.strip()} = {value}"


# ---------------------------------------------------------------- catatan
def add_note(ctx: SkillContext, text: str, tags: str = "") -> str:
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    note = ctx.memory.add_note(text, tag_list)
    return f"Catatan #{note['id']} disimpan: {note['text']}"


def list_notes(ctx: SkillContext, query: str = "", limit: int = 10) -> str:
    notes = ctx.memory.notes(query or None, limit=limit)
    if not notes:
        return "Belum ada catatan" + (f" yang cocok dengan '{query}'." if query else ".")
    lines = ["Catatan tersimpan:"]
    for n in notes:
        tags = f" [{', '.join(n['tags'])}]" if n["tags"] else ""
        lines.append(f"#{n['id']} {n['text']}{tags}  ({n['created'][:10]})")
    return "\n".join(lines)


def delete_note(ctx: SkillContext, note_id: int) -> str:
    return f"Catatan #{note_id} dihapus." if ctx.memory.delete_note(int(note_id)) else \
        f"Catatan #{note_id} tidak ditemukan."


# ---------------------------------------------------------------- tugas
def add_todo(ctx: SkillContext, text: str) -> str:
    todo = ctx.memory.add_todo(text)
    return f"Tugas #{todo['id']} ditambahkan: {todo['text']}"


def list_todos(ctx: SkillContext) -> str:
    todos = ctx.memory.todos(only_open=True)
    if not todos:
        return "Tidak ada tugas terbuka. Bersih!"
    lines = ["Tugas yang belum selesai:"]
    for t in todos:
        lines.append(f"#{t['id']} {t['text']}")
    return "\n".join(lines)


def complete_todo(ctx: SkillContext, todo_id: int) -> str:
    return f"Tugas #{todo_id} ditandai selesai." if ctx.memory.complete_todo(int(todo_id)) else \
        f"Tugas #{todo_id} tidak ditemukan."


def clear_todos(ctx: SkillContext) -> str:
    n = ctx.memory.clear_todos(only_done=True)
    return f"{n} tugas selesai dibersihkan."


# ---------------------------------------------------------------- pengingat
def set_reminder(ctx: SkillContext, text: str, minutes: float = 0, at_time: str = "") -> str:
    due: float | None = None
    if at_time:
        hhmm = parse_hhmm(at_time)
        if not hhmm:
            return f"Format waktu '{at_time}' tidak dikenali. Gunakan HH:MM."
        due = next_time_epoch(*hhmm)
    elif minutes and float(minutes) > 0:
        due = time.time() + float(minutes) * 60
    if due is None:
        due = time.time() + 5 * 60
    r = ctx.memory.add_reminder(text, due)
    when = fmt_datetime_id(datetime.fromtimestamp(due))
    return f"Pengingat #{r['id']} diset untuk {when}: {text}"


def list_reminders(ctx: SkillContext) -> str:
    items = ctx.memory.reminders()
    if not items:
        return "Tidak ada pengingat aktif."
    lines = ["Pengingat aktif:"]
    for r in sorted(items, key=lambda x: x["due"]):
        lines.append(f"#{r['id']} {fmt_datetime_id(datetime.fromtimestamp(r['due']))} — {r['text']}")
    return "\n".join(lines)


def cancel_reminder(ctx: SkillContext, reminder_id: int) -> str:
    return f"Pengingat #{reminder_id} dibatalkan." if ctx.memory.cancel_reminder(int(reminder_id)) else \
        f"Pengingat #{reminder_id} tidak ditemukan/aktif."


# ---------------------------------------------------------------- hiburan
JOKES = [
    "Kenapa programmer suka mode gelap? Karena cahaya menarik bug.",
    "Saya bilang ke komputer: 'Kamu butuh istirahat.' Sekarang dia tidur dan tidak mau bangun.",
    "Ada 10 tipe orang: yang mengerti biner dan yang tidak.",
    "Kenapa WiFi putus? Karena dia butuh ruang untuk dirinya sendiri.",
    "Saya tidak malas, saya sedang menghemat energi untuk tugas yang belum ada.",
    "Debugging: jadi detektif di rumah sendiri, tapi tersangkanya juga diri sendiri.",
]

FACTS = [
    "Madu tidak pernah basi; madu berusia 3.000 tahun masih bisa dimakan.",
    "Gurita punya tiga jantung dan darah berwarna biru.",
    "Satu hari di Venus lebih lama daripada satu tahun di Venus.",
    "Komputer pertama ENIAC beratnya sekitar 27 ton.",
    "Petir bisa lebih panas dari permukaan Matahari.",
    "Lebah bisa mengenali wajah manusia.",
    "Ada lebih banyak kemungkinan permainan catur daripada atom di alam semesta.",
]


def tell_joke(ctx: SkillContext) -> str:
    return secrets.choice(JOKES)


def random_fact(ctx: SkillContext) -> str:
    return secrets.choice(FACTS)


# ---------------------------------------------------------------- keamanan pw
def generate_password(ctx: SkillContext, length: int = 16, symbols: bool = True) -> str:
    length = max(8, min(int(length), 128))
    alphabet = string.ascii_letters + string.digits + ("!@#$%^&*()-_=+[]{}" if symbols else "")
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw)
                and (not symbols or any(c in "!@#$%^&*()-_=+[]{}" for c in pw))):
            return f"Kata sandi acak ({length} karakter):\n{pw}"


# ---------------------------------------------------------------- profil
def remember_fact(ctx: SkillContext, key: str, value: str) -> str:
    ctx.memory.remember(key.strip(), value.strip())
    return f"Baik, saya ingat: {key} = {value}."


def recall_facts(ctx: SkillContext, key: str = "") -> str:
    if key:
        v = ctx.memory.recall(key.strip())
        return f"{key}: {v}" if v is not None else f"Saya belum menyimpan '{key}'."
    data = ctx.memory.recall()
    if not data:
        return "Belum ada fakta pribadi yang saya simpan."
    return "Yang saya ingat:\n" + "\n".join(f"• {k}: {v}" for k, v in data.items())


def register(registry) -> None:
    registry.register(Skill(
        "calculate", "Hitung ekspresi matematika dengan aman.",
        {"type": "object", "properties": {
            "expression": {"type": "string", "description": "mis. (12+8)*3/2"},
        }, "required": ["expression"]},
        calculate, category="produktivitas",
    ))
    registry.register(Skill(
        "add_note", "Simpan catatan.",
        {"type": "object", "properties": {
            "text": {"type": "string"}, "tags": {"type": "string", "default": ""},
        }, "required": ["text"]},
        add_note, category="produktivitas",
    ))
    registry.register(Skill(
        "list_notes", "Lihat catatan tersimpan.",
        {"type": "object", "properties": {
            "query": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 10},
        }, "required": []},
        list_notes, category="produktivitas",
    ))
    registry.register(Skill(
        "delete_note", "Hapus catatan berdasarkan ID.",
        {"type": "object", "properties": {"note_id": {"type": "integer"}}, "required": ["note_id"]},
        delete_note, dangerous=True, category="produktivitas",
    ))
    registry.register(Skill(
        "add_todo", "Tambah tugas ke daftar tugas.",
        {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
        add_todo, category="produktivitas",
    ))
    registry.register(Skill(
        "list_todos", "Lihat tugas yang belum selesai.", no_args(),
        list_todos, category="produktivitas",
    ))
    registry.register(Skill(
        "complete_todo", "Tandai tugas selesai.",
        {"type": "object", "properties": {"todo_id": {"type": "integer"}}, "required": ["todo_id"]},
        complete_todo, category="produktivitas",
    ))
    registry.register(Skill(
        "clear_todos", "Bersihkan tugas yang sudah selesai.", no_args(),
        clear_todos, category="produktivitas",
    ))
    registry.register(Skill(
        "set_reminder", "Pasang pengingat pada waktu/minutes tertentu.",
        {"type": "object", "properties": {
            "text": {"type": "string"},
            "minutes": {"type": "number", "description": "Berapa menit dari sekarang", "default": 0},
            "at_time": {"type": "string", "description": "Jam HH:MM", "default": ""},
        }, "required": ["text"]},
        set_reminder, category="produktivitas",
    ))
    registry.register(Skill(
        "list_reminders", "Lihat pengingat aktif.", no_args(),
        list_reminders, category="produktivitas",
    ))
    registry.register(Skill(
        "cancel_reminder", "Batalkan pengingat.",
        {"type": "object", "properties": {"reminder_id": {"type": "integer"}}, "required": ["reminder_id"]},
        cancel_reminder, category="produktivitas",
    ))
    registry.register(Skill(
        "tell_joke", "Ceritakan lelucon singkat.", no_args(),
        tell_joke, category="hiburan",
    ))
    registry.register(Skill(
        "random_fact", "Berikan fakta menarik.", no_args(),
        random_fact, category="hiburan",
    ))
    registry.register(Skill(
        "generate_password", "Buat kata sandi acak yang kuat.",
        {"type": "object", "properties": {
            "length": {"type": "integer", "default": 16},
            "symbols": {"type": "boolean", "default": True},
        }, "required": []},
        generate_password, category="produktivitas",
    ))
    registry.register(Skill(
        "remember_fact", "Simpan fakta pribadi tentang pengguna.",
        {"type": "object", "properties": {
            "key": {"type": "string"}, "value": {"type": "string"},
        }, "required": ["key", "value"]},
        remember_fact, category="produktivitas",
    ))
    registry.register(Skill(
        "recall_facts", "Ingat kembali fakta yang disimpan.",
        {"type": "object", "properties": {"key": {"type": "string", "default": ""}}, "required": []},
        recall_facts, category="produktivitas",
    ))
