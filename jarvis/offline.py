"""Mesin aturan offline: membuat NURA tetap berguna tanpa LLM/internet.

Ini bukan pengganti LLM. Tujuannya: perintah umum tetap jalan
saat API key belum diisi atau koneksi mati.

Catatan: teks yang dikirim ke skill (catatan, nama file, kata sandi, dll)
diambil dari kalimat ASLI (bukan versi lowercase) agar isinya tidak berubah.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime

from .config import Config
from .memory import Memory
from .skills.base import SkillContext, SkillRegistry
from .utils import parse_duration, parse_hhmm, normalize_text

SITE_ALIASES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "tiktok": "https://www.tiktok.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "gmail": "https://mail.google.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "netflix": "https://www.netflix.com",
    "tokopedia": "https://www.tokopedia.com",
    "shopee": "https://shopee.co.id",
    "whatsapp web": "https://web.whatsapp.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
}

HOME_OBJECTS = (
    r"\b(lampu|light|saklar|stopkontak|switch|ac|pendingin|klim|kipas|fan|"
    r"tv|televisi|speaker|pintu|gerbang|tirai|gorden|jendela|garasi|cover|"
    r"scene|suasana)\b"
)


class OfflineBrain:
    def __init__(self, config: Config, registry: SkillRegistry, memory: Memory,
                 ctx: SkillContext):
        self.config = config
        self.registry = registry
        self.memory = memory
        self.ctx = ctx

    def _run(self, skill: str, **args) -> str:
        return self.registry.execute(skill, args, self.ctx)

    # ------------------------------------------------------------------
    def reply(self, text: str) -> str | None:
        t = normalize_text(text)
        raw = (text or "").strip()
        if not t:
            return None

        checks = [
            self._greeting, self._thanks, self._identity, self._help,
            self._time, self._date,
            self._system, self._processes, self._disk,
            self._home,
            self._open_url, self._open_app,
            self._volume, self._media,
            self._close_app, self._window,
            self._screenshot, self._clipboard, self._lock, self._power,
            self._search_files, self._list_dir, self._read_file, self._large_files,
            self._weather, self._news, self._wiki, self._web_search,
            self._reminder, self._notes, self._todos,
            self._calc, self._joke, self._fact, self._password, self._strength,
            self._audit, self._ports, self._startup, self._tips,
            self._remember, self._recall,
        ]
        for check in checks:
            result = check(t, raw)
            if result is not None:
                return result
        return None

    # ------------------------------------------------------------------
    def _greeting(self, t: str, raw: str) -> str | None:
        if not re.match(r"^(hai|hi|halo|hallo|hello|hey|oi|assalam|selamat (pagi|siang|sore|malam)|pagi|siang|sore|malam)\b", t):
            return None
        hour = datetime.now().hour
        salam = "pagi" if 4 <= hour < 11 else "siang" if 11 <= hour < 15 else \
            "sore" if 15 <= hour < 19 else "malam"
        return f"Selamat {salam}, {self.config.assistant.user_name}. {self.config.assistant.name} siap membantu."

    def _thanks(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(terima kasih|makasih|thanks|thank you|thx)\b", t):
            return "Sama-sama. Ada lagi yang bisa saya bantu?"
        return None

    def _identity(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(siapa kamu|kamu siapa|nama kamu|who are you|what are you)\b", t):
            return (f"Saya {self.config.assistant.name}, asisten AI personal Anda di komputer ini. "
                    f"Saya bisa mengendalikan sistem, mencari file, cek cuaca/berita, mencatat, "
                    f"memasang pengingat, dan masih banyak lagi.")
        return None

    def _help(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(bantuan|help|apa yang bisa|kemampuan|fitur|bisa apa|perintah)\b", t):
            return (
                "Saya bisa:\n"
                "• Sistem: buka/tutup aplikasi, volume, media, screenshot, clipboard, kunci layar, shutdown/restart.\n"
                "• File: cari file, lihat folder, baca file, cek disk, temukan file besar.\n"
                "• Web: cari di internet, cuaca, berita, Wikipedia, buka website.\n"
                "• Produktivitas: catatan, tugas, pengingat, hitung, kata sandi acak, ingat fakta.\n"
                "• Keamanan defensif: audit keamanan, port lokal, startup apps, tips.\n"
                "Contoh: 'buka chrome', 'cuaca di Bandung', 'ingatkan saya minum air dalam 10 menit', "
                "'cari file laporan', 'audit keamanan'. Ketik /help untuk daftar perintah."
            )
        return None

    def _time(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(jam berapa|pukul berapa|what time|sekarang jam)\b", t):
            return f"Sekarang pukul {datetime.now():%H:%M}."
        return None

    def _date(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(tanggal berapa|hari apa|what date|tanggal hari ini|hari ini tanggal)\b", t):
            return self._run("get_datetime")
        return None

    def _system(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(baterai|battery)\b", t):
            return self._run("battery_status")
        if re.search(r"\b(status (sistem|komputer|pc|laptop)|kondisi (komputer|pc|laptop)|cpu|ram|memori|memory|suhu|uptime)\b", t):
            return self._run("system_status")
        return None

    def _processes(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(proses|process|paling berat|boros (ram|cpu))\b", t):
            sort = "cpu" if "cpu" in t else "memory"
            return self._run("list_processes", sort=sort)
        return None

    def _disk(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(kapasitas|sisa|ruang|penyimpanan)\b", t) and \
                re.search(r"\b(disk|drive|penyimpanan)\b", t):
            return self._run("disk_usage")
        return None

    def _home(self, t: str, raw: str) -> str | None:
        """Perintah Home Assistant (rumah pintar). Hanya jika relevan."""
        ha = self.config.integrations.homeassistant

        if re.search(r"\b(status|keadaan)\b.{0,15}\b(rumah|home assistant|ha)\b", t) or \
                re.search(r"\b(rumah pintar|smart home)\b", t):
            return self._run("ha_status")

        if re.search(r"\b(daftar|lihat|tampilkan)\b.{0,20}\b(perangkat|entitas)\b", t) and \
                re.search(r"\b(rumah|home assistant|ha)\b", t):
            domain = ""
            m = re.search(r"\bdomain\s+(\w+)\b", t)
            if m:
                domain = m.group(1)
            return self._run("ha_list_entities", domain=domain)
        if re.search(r"\bdaftar perangkat\b", t):
            return self._run("ha_list_entities")

        m = re.match(r"^(?:jalankan|aktifkan|nyalakan|pakai)\s+scene\s+(.+)$", raw, re.I)
        if m:
            return self._run("ha_scene", name=m.group(1).strip(" ?."))

        m = re.match(
            r"^(?:atur|set|ubah|naikkan|turunkan)?\s*(?:kecerahan|brightness)\s+"
            r"(.+?)\s*(?:jadi|ke|menjadi)?\s*(\d{1,3})\s*%?$",
            raw, re.I,
        )
        if m:
            return self._run("ha_set_brightness", target=m.group(1).strip(" ?."),
                             percent=int(m.group(2)))

        m = re.match(
            r"^(?:atur|set|ubah)?\s*(?:suhu|temperatur)\s+(.+?)\s*"
            r"(?:jadi|ke|menjadi)?\s*(\d{1,2}(?:[.,]\d)?)\s*(?:°|derajat)?\s*c?$",
            raw, re.I,
        )
        if m:
            return self._run("ha_set_temperature", target=m.group(1).strip(" ?."),
                             temperature=float(m.group(2).replace(",", ".")))

        m = re.match(r"^(nyalakan|hidupkan|turn on|matikan|padamkan|turn off|toggle)\s+(.+)$", raw, re.I)
        if m:
            obj = m.group(2).strip(" ?.")
            if re.search(HOME_OBJECTS, obj, re.I) or ha.enabled:
                word = m.group(1).lower()
                action = "on" if word in ("nyalakan", "hidupkan", "turn on") else \
                    "off" if word in ("matikan", "padamkan", "turn off") else "toggle"
                return self._run("ha_control", target=obj, action=action)

        m = re.match(r"^(buka|tutup|open|close)\s+(.+)$", raw, re.I)
        if m and re.search(r"\b(pintu|gerbang|tirai|gorden|jendela|garasi)\b", m.group(2), re.I):
            action = "on" if m.group(1).lower() in ("buka", "open") else "off"
            return self._run("ha_control", target=m.group(2).strip(" ?."), action=action)

        return None

    def _open_url(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(buka|open)\s+(website|situs|url|link)\s+(.+)$", raw, re.I)
        if m:
            return self._run("open_url", url=m.group(3).strip())
        m = re.match(r"^(buka|open)\s+(https?://\S+)$", raw, re.I)
        if m:
            return self._run("open_url", url=m.group(2))
        return None

    def _open_app(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(buka|open|jalankan|launch|start)\s+(.+)$", raw, re.I)
        if not m:
            return None
        app = re.sub(r"\b(aplikasi|app|program|untuk saya|dong|please)\b", "", m.group(2), flags=re.I).strip()
        if not app:
            return None
        low = app.lower()
        if low in SITE_ALIASES:
            return self._run("open_url", url=SITE_ALIASES[low])
        if re.match(r"^[\w\-]+(\.[\w\-]+)+", low):
            return self._run("open_url", url=app)
        return self._run("open_app", app=app)

    def _close_app(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(tutup|close|kill|hentikan|matikan)\s+(.+?)(\s+(aplikasi|app|program))?$", raw, re.I)
        if not m:
            return None
        name = m.group(2).strip()
        # "matikan komputer/laptop" ditangani oleh _power, bukan close_app
        if name.lower() in {"komputer", "pc", "laptop", "windows", "layar"}:
            return None
        return self._run("close_app", name=name)

    def _volume(self, t: str, raw: str) -> str | None:
        m = re.search(r"volume\s*(?:ke\s*)?(\d{1,3})", t)
        if m:
            return self._run("set_volume", level=int(m.group(1)))
        if re.search(r"\b(mute|bisu|senyap|matikan suara)\b", t):
            return self._run("volume_step", direction="mute")
        if re.search(r"\b(naikkan|besar|tambah|naik).{0,12}volume|volume.{0,12}(naik|besar|tambah)\b", t):
            return self._run("volume_step", direction="up")
        if re.search(r"\b(kecil|turun|kurangi|rendah).{0,12}volume|volume.{0,12}(kecil|turun|kurangi)\b", t):
            return self._run("volume_step", direction="down")
        return None

    def _media(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:putar|mainkan|play)\s+(?:lagu|musik)\s+(.+)$", raw, re.I)
        if m:
            q = urllib.parse.quote(m.group(1).strip())
            return self._run("open_url", url=f"https://www.youtube.com/results?search_query={q}")
        if re.search(r"\b(next|lagu berikut|berikutnya|skip)\b", t):
            return self._run("media_control", action="next")
        if re.search(r"\b(prev|previous|lagu sebelumnya|sebelumnya)\b", t):
            return self._run("media_control", action="prev")
        if re.search(r"\b(pause|jeda)\b", t):
            return self._run("media_control", action="pause")
        if re.search(r"^(play|putar|mainkan|nyalakan)\b", t) and \
                not re.search(r"\b(lampu|ac|tv|saklar|kipas)\b", t):
            return self._run("media_control", action="play")
        if re.search(r"\b(stop|berhenti|hentikan|matikan)\b.{0,15}\b(musik|lagu|audio|pemutar)\b", t) or \
                re.search(r"\b(musik|lagu)\b.{0,15}\b(berhenti|stop|matikan|hentikan)\b", t):
            return self._run("media_control", action="stop")
        return None

    def _window(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(tampilkan desktop|show desktop|minimize semua|minimalkan semua)\b", t):
            return self._run("window_action", action="show_desktop")
        return None

    def _screenshot(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(screenshot|tangkapan layar|capture layar|ss)\b", t):
            return self._run("screenshot")
        return None

    def _clipboard(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(salin|copy)\s+(.+?)\s+ke clipboard$", raw, re.I)
        if m:
            return self._run("clipboard", action="set", text=m.group(2))
        if re.search(r"\b(clipboard|isi clipboard|tempel|paste)\b", t):
            return self._run("clipboard", action="get")
        return None

    def _lock(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(kunci|lock)\s+(layar|komputer|pc|windows)\b", t) or t == "lock":
            return self._run("lock_screen")
        return None

    def _power(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(batal|batalkan|cancel)\b.{0,15}\b(shutdown|mati)\b", t):
            return self._run("power", action="cancel")
        if re.search(r"\b(shutdown|matikan|power off|mati(kan)?)\b.{0,15}\b(komputer|pc|laptop)\b", t) or \
                t in ("shutdown", "matikan komputer"):
            return self._run("power", action="shutdown")
        if re.search(r"\b(restart|reboot|ulang)\b.{0,15}\b(komputer|pc|laptop)\b", t):
            return self._run("power", action="restart")
        if re.search(r"\b(sleep|tidur|suspend)\b.{0,15}\b(komputer|pc|laptop)\b", t):
            return self._run("power", action="sleep")
        return None

    def _search_files(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:cari|search|temukan)\s+file\s+(.+?)(?:\s+di\s+(.+))?$", raw, re.I)
        if m:
            query = m.group(1).strip()
            path = (m.group(2) or "").strip()
            ext = ""
            me = re.search(r"\.(\w{1,5})$", query)
            if me:
                ext = me.group(1)
                query = query[: me.start()].strip()
            return self._run("search_files", query=query, path=path, extension=ext)
        return None

    def _list_dir(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:isi|lihat isi|list)\s+(?:folder|direktori|dir)\s+(.+)$", raw, re.I)
        if m:
            return self._run("list_directory", path=m.group(1).strip())
        return None

    def _read_file(self, t: str, raw: str) -> str | None:
        m = re.match(r"^baca(?: isi)? file\s+(.+)$", raw, re.I)
        if m:
            return self._run("read_text_file", path=m.group(1).strip())
        return None

    def _large_files(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(file besar|disk penuh|bersihkan disk|ruang habis)\b", t):
            return self._run("find_large_files")
        return None

    def _weather(self, t: str, raw: str) -> str | None:
        m = re.search(r"\bcuaca(?:\s+di)?\s+(.+)$", raw, re.I)
        if m:
            city = re.sub(r"\b(hari ini|sekarang|dong|ya)\b", "", m.group(1), flags=re.I).strip(" ?.")
            return self._run("get_weather", city=city or "Jakarta")
        if re.search(r"\bcuaca\b", t):
            return self._run("get_weather", city="Jakarta")
        return None

    def _news(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(berita|news)\b", t):
            m = re.search(r"\b(?:berita|news)(?:\s+tentang)?\s+(.+)$", raw, re.I)
            topic = m.group(1).strip(" ?.") if m else ""
            if topic.lower() in ("hari ini", "terbaru", "terkini"):
                topic = ""
            return self._run("get_news", topic=topic)
        return None

    def _wiki(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:siapa|apa)\s+(?:itu\s+)?(.+)$", raw, re.I)
        if m and not re.search(r"\b(jam|tanggal|kamu|nama|cuaca|berita|bisa)\b", t):
            return self._run("wikipedia", query=m.group(1).strip(" ?."))
        m = re.match(r"^wikipedia\s+(.+)$", raw, re.I)
        if m:
            return self._run("wikipedia", query=m.group(1).strip(" ?."))
        return None

    def _web_search(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:cari|search|google)\s+(?:di\s+(?:internet|google|web)\s+)?(.+)$", raw, re.I)
        if m and not re.search(r"\bfile\b", t):
            return self._run("web_search", query=m.group(1).strip(" ?."))
        return None

    def _reminder(self, t: str, raw: str) -> str | None:
        m = re.match(r"^ingatkan(?: saya)?(?: untuk)?\s+(.+?)\s+(?:jam|pukul)\s+(\d{1,2}[:.]\d{2}|\d{1,2})$", raw, re.I)
        if m:
            hhmm = parse_hhmm(m.group(2))
            return self._run("set_reminder", text=m.group(1).strip(),
                             at_time=f"{hhmm[0]:02d}:{hhmm[1]:02d}" if hhmm else "")
        m = re.match(r"^ingatkan(?: saya)?(?: untuk)?\s+(.+?)\s+dalam\s+(.+)$", raw, re.I)
        if m:
            seconds = parse_duration(m.group(2))
            if seconds:
                return self._run("set_reminder", text=m.group(1).strip(), minutes=seconds / 60)
        if re.search(r"\b(daftar|lihat|tampilkan)\b.{0,10}\bpengingat\b", t):
            return self._run("list_reminders")
        m = re.match(r"^(?:batal|batalkan|cancel)\s+pengingat\s+(\d+)$", raw, re.I)
        if m:
            return self._run("cancel_reminder", reminder_id=int(m.group(1)))
        return None

    def _notes(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:catat|note|simpan catatan|ingat bahwa|ingat)\s+(.+)$", raw, re.I)
        if m and not re.match(r"^(?:saya|aku)\b", m.group(1), re.I):
            return self._run("add_note", text=m.group(1).strip())
        if re.search(r"\b(lihat|daftar|tampilkan|buka)\b.{0,10}\bcatatan\b", t):
            return self._run("list_notes")
        m = re.match(r"^hapus catatan\s+(\d+)$", raw, re.I)
        if m:
            return self._run("delete_note", note_id=int(m.group(1)))
        return None

    def _todos(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:tambah|buat|add)\s+(?:tugas|todo)\s+(.+)$", raw, re.I)
        if m:
            return self._run("add_todo", text=m.group(1).strip())
        if re.search(r"\b(daftar|lihat|tampilkan)\b.{0,10}\b(tugas|todo)\b", t):
            return self._run("list_todos")
        m = re.match(r"^(?:selesai|selesaikan|done|selesai tugas)\s+(?:tugas\s+)?(\d+)$", raw, re.I)
        if m:
            return self._run("complete_todo", todo_id=int(m.group(1)))
        return None

    def _calc(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:hitung|berapa)\s+(.+)$", raw, re.I)
        if m and re.search(r"[\d]", m.group(1)):
            return self._run("calculate", expression=m.group(1).strip(" ?"))
        if re.fullmatch(r"[\d\s\+\-\*/%\(\)\.,]+", raw.strip()) and re.search(r"[\+\-\*/%]", raw):
            return self._run("calculate", expression=raw.strip())
        return None

    def _joke(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(lelucon|joke|lucu|humor|bercanda)\b", t):
            return self._run("tell_joke")
        return None

    def _fact(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(fakta|fact|tahukah kamu|menarik)\b", t):
            return self._run("random_fact")
        return None

    def _password(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(buat|bikin|generate)\b.{0,10}\b(kata sandi|password)\b", t):
            m = re.search(r"(\d{2,3})\s*(?:karakter|char)", t)
            return self._run("generate_password", length=int(m.group(1)) if m else 16)
        return None

    def _strength(self, t: str, raw: str) -> str | None:
        m = re.match(r"^cek\s+(?:kekuatan\s+)?(?:kata sandi|password)\s+(.+)$", raw, re.I)
        if m:
            return self._run("check_password_strength", password=m.group(1).strip())
        return None

    def _audit(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(audit|cek keamanan|security check|komputer aman|aman tidak)\b", t):
            return self._run("security_audit")
        return None

    def _ports(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(port|koneksi|listening)\b", t):
            return self._run("scan_local_ports")
        return None

    def _startup(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(startup|autostart|saat menyala)\b", t):
            return self._run("list_startup_apps")
        return None

    def _tips(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(tips|saran|advice)\b.{0,15}\b(keamanan|security|privasi)\b", t) or \
                re.search(r"\b(keamanan|security|privasi)\b.{0,15}\b(tips|saran)\b", t):
            topic = "wifi" if "wifi" in t else "privasi" if "privasi" in t else "umum"
            return self._run("security_tips", topic=topic)
        return None

    def _remember(self, t: str, raw: str) -> str | None:
        m = re.match(r"^(?:nama saya|namaku|panggil aku|panggil saya)\s+(.+)$", raw, re.I)
        if m:
            name = m.group(1).strip().title()
            return self._run("remember_fact", key="nama", value=name)
        m = re.match(r"^ingat(?: bahwa)?\s+(?:aku|saya)\s+(?:suka|hobi|tinggal di|kerja di)\s+(.+)$", raw, re.I)
        if m:
            return self._run("remember_fact", key="info", value=m.group(1).strip())
        return None

    def _recall(self, t: str, raw: str) -> str | None:
        if re.search(r"\b(apa yang kamu ingat|kamu ingat apa|fakta yang kamu simpan|ingatanku)\b", t):
            return self._run("recall_facts")
        return None
