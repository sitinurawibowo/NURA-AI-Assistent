# NURA — Asisten AI Personal (gaya JARVIS)

Asisten AI untuk Windows yang bisa diajak **bicara**, mengendalikan komputer,
mencari file, cek cuaca/berita, mencatat, memasang pengingat, dan menjalankan
banyak tugas lain — dengan suara khas asisten pribadi.

NURA dirancang **tetap berguna tanpa API key**: jika tidak ada LLM, ia memakai
mesin aturan lokal untuk perintah umum. Sambungkan OpenAI (atau Ollama lokal)
untuk percakapan bebas yang jauh lebih pintar.

---

## Fitur

| Kategori | Kemampuan |
|---|---|
| **Suara** | Text-to-Speech **neural Bahasa Indonesia** (edge-tts, butuh internet) dengan fallback SAPI5 offline, Speech-to-Text (Google, butuh internet), mode percakapan hands-free |
| **Sistem** | Buka/tutup aplikasi, atur volume, kontrol media, screenshot, clipboard, kunci layar, shutdown/restart/sleep, tampilkan desktop |
| **File** | Cari file, lihat folder, baca file teks, tulis file (dengan konfirmasi), file besar, kapasitas disk |
| **Web** | Pencarian DuckDuckGo, cuaca (wttr.in), berita (Google News RSS), Wikipedia, buka URL |
| **Produktivitas** | Catatan, daftar tugas, pengingat/ alarm, kalkulator aman, kata sandi acak, ingat fakta pribadi |
| **Keamanan (defensif)** | Audit Defender/firewall/update, port lokal, startup apps, cek kekuatan kata sandi, tips |
| **Memori** | Riwayat percakapan + catatan/tugas/pengingat/fakta tersimpan permanen (JSON) |
| **Otak** | OpenAI-compatible (OpenAI, Groq, OpenRouter, LM Studio), Ollama lokal, atau mode offline |
| **GUI desktop** | HUD bergaya J.A.R.V.I.S. (CustomTkinter + Canvas): arc reactor animasi, radar, telemetri, waveform, boot sequence, mode online/offline, chat gaya terminal, mikrofon, daftar skill |
| **Web dashboard + API** | REST API (FastAPI) + dashboard browser untuk chat dan melihat data |
| **Telegram** | Bot resmi Bot API (long polling), hanya chat ID yang diizinkan |
| **WhatsApp** | WhatsApp Cloud API resmi Meta (webhook), bukan WhatsApp Web ilegal |
| **Rumah pintar** | Home Assistant: lampu, AC, saklar, tirai, scene, status sensor |

---

## Mulai Cepat

### 1. Instalasi (sekali saja)

```bat
setup.bat
```

Atau manual:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Jalankan

```bat
run.bat                 :: mode teks
run.bat --voice         :: mode suara (mikrofon + TTS)
run.bat --wake          :: hands-free, tunggu kata kunci "nura"
run.bat --gui           :: GUI desktop
run.bat --api           :: REST API + dashboard web
run.bat --telegram      :: bot Telegram (headless)
run.bat --whatsapp      :: API + webhook WhatsApp
```

Atau langsung:

```bat
python main.py
python main.py --voice
python main.py --gui
python main.py --api
python main.py --telegram
python main.py --once "cuaca di Bandung"
python main.py --check
```

### 3. (Opsional) sambungkan otak LLM

**A. Penyedia OpenAI-compatible**

Pilihan di dialog `HUBUNGKAN AI ONLINE`: OpenAI, Claude, DeepSeek, dan
Custom untuk provider/model lain yang mendukung API OpenAI-compatible.
Salin `.env.example` menjadi `.env`, lalu isi:

```env
OPENAI_API_KEY=
# OPENAI_BASE_URL=https://api.openai.com/v1
# NURA_MODEL=gpt-4o-mini
```

**B. Ollama (gratis, jalan lokal)**

1. Install [Ollama](https://ollama.com)
2. `ollama pull llama3.1`
3. Jalankan `run.bat` — NURA otomatis mendeteksi Ollama di `http://localhost:11434`.

Paksa pilihan provider:

```bat
python main.py --provider openai
python main.py --provider ollama
python main.py --provider offline
```

---

## Contoh Perintah

```
buka chrome
tutup spotify
volume 40
lagu berikutnya
screenshot
status sistem
cari file laporan di D:\Kerja
isi folder Documents
baca file catatan.txt
cuaca di Bandung
berita tentang teknologi
siapa itu Albert Einstein
cari di internet harga laptop 2026
catat ide: aplikasi kasir sederhana
tambah tugas belajar Python
ingatkan saya minum air dalam 10 menit
ingatkan saya telepon ibu jam 19:00
hitung (12+8)*3/2
audit keamanan
daftar port
tips keamanan wifi
status rumah
nyalakan lampu ruang tamu
matikan lampu kamar
atur kecerahan lampu ruang tamu 40
atur suhu ac kamar 24
jalankan scene malam
```

Perintah di terminal:

| Perintah | Fungsi |
|---|---|
| `/help` | Bantuan & contoh |
| `/voice on` / `/voice off` | Nyalakan/matikan suara NURA |
| `/listen` | Dengarkan sekali lewat mikrofon |
| `/wake on\|off` | Mode hands-free dengan kata kunci |
| `/skills` | Daftar semua skill |
| `/notes` `/todos` `/reminders` | Lihat data tersimpan |
| `/status` | Status sistem & memori |
| `/provider auto\|openai\|ollama\|offline` | Ganti otak |
| `/reset` | Hapus riwayat percakapan |
| `/quit` | Keluar |

---

## GUI Desktop

```bat
run.bat --gui
```

Jendela NURA memakai antarmuka **HUD bergaya J.A.R.V.I.S.** (CustomTkinter + Canvas
animasi) dengan:

- **Boot sequence holografik** saat aplikasi dibuka.
- **Arc reactor animasi**: cincin berputar, tick ring, partikel orbit, dan inti berdenyut.
- **Radar sweep** dengan jejak sapuan dan sinyal, serta **garis pemindai** di bawah header.
- **Telemetri sistem** CPU / RAM / disk berupa bar bersegmen.
- **Waveform suara** yang naik saat NURA berpikir atau sedang berbicara.
- **Communication log** gaya terminal dengan efek mengetik, timestamp, dan tag warna.
- Chip status **NET / MODE / LLM / VOICE** + jam dan uptime real-time.
- **Panel kiri**: mode online, tombol `HUBUNGKAN AI ONLINE`, dan quick command.
- **Panel kanan**: radar, link status (mode, brain, voice, memori, integrasi).
- Tombol **MIC** (STT sekali tekan), **VOICE ON/OFF**, dan **HENTIKAN SUARA**.
- Panel **skill** yang menandai aksi berbahaya dengan ⚠ dan dialog konfirmasi HUD.

### Mode Online / Offline

Tombol besar **MODE** di panel kiri mengatur cara NURA bekerja:

| | **ONLINE** | **OFFLINE** |
|---|---|---|
| Jaringan | dipakai untuk cuaca, berita, pencarian, STT | tidak butuh internet |
| Otak | LLM (OpenAI-compatible / Ollama) bila tersedia | mesin aturan lokal |
| Suara | edge-tts neural Indonesia | SAPI5 Windows |
| STT | Google Speech | nonaktif |

Saat online ditekan, NURA memeriksa koneksi internet. Jika ada internet tetapi belum
ada kredensial LLM, NURA tetap bisa cuaca/berita/pencarian dan suara neural; klik
**HUBUNGKAN AI ONLINE** untuk memilih **Provider**, lalu menyesuaikan **Base URL,
Model, API Key** (daftar Base URL dan model ikut berubah otomatis). Untuk
Cloudflare Workers AI, ganti `{account_id}` dengan Account ID Anda. Nilai disimpan ke `.env` lokal (`OPENAI_API_KEY`, `OPENAI_BASE_URL`,
`NURA_MODEL`, atau `NURA_OLLAMA_URL` / `NURA_OLLAMA_MODEL`). Status online/offline
terakhir diingat di `data/ui_state.json`. Tanpa internet, GUI otomatis mundur ke
mode offline.

> API key hanya tersimpan lokal di `.env`. Jangan commit atau bagikan file itu.
> Ollama tidak butuh API key: jalankan `ollama serve` dan model lokal seperti `llama3.1`.

GUI memakai `customtkinter` (terpasang lewat `requirements.txt`). Jika belum ada:
`pip install customtkinter`. Semua proses berat berjalan di thread terpisah, jadi
jendela tidak membeku.

---

## Web Dashboard + REST API

```bat
run.bat --api
```

Buka **http://127.0.0.1:8765** di browser. Dashboard berisi:

- Chat langsung ke NURA.
- Status otak, suara, memori, dan integrasi.
- Tab catatan, tugas, pengingat, dan daftar skill.
- **Tab Audio** — atur bahasa audio, voice TTS, mesin suara, kecepatan,
  volume, mikrofon, wake word, serta tombol *Tes suara*.
- **Tab API Key** — semua kredensial dalam satu halaman: LLM (preset OpenAI,
  Claude, DeepSeek, atau Custom), Ollama, Telegram, WhatsApp, Home Assistant,
  dan API key server NURA. Nilai rahasia yang tersimpan hanya ditampilkan
  sebagai hint.
- Perintah cepat (status sistem, cuaca, berita, audit keamanan, status rumah).

Pengaturan audio dan API key langsung diterapkan tanpa restart (kecuali host/port
server API) dan disimpan ke `.env`. Konfigurasi yang sama tetap tersedia lewat
endpoint REST di bawah atau langsung di `.env`. Di GUI desktop, tombol
**PENGATURAN** membuka halaman Audio ini otomatis (server API dinyalakan bila
belum berjalan).

Endpoint utama:

| Method | Path | Fungsi |
|---|---|---|
| `GET` | `/health` | Cek server hidup |
| `GET` | `/api/status` | Status NURA |
| `GET` | `/api/data` | Catatan, tugas, pengingat, fakta |
| `GET` | `/api/skills` | Daftar skill per kategori |
| `GET` | `/api/settings` | Snapshot pengaturan audio & kunci (rahasia disamarkan) |
| `POST` | `/api/settings/audio` | Simpan bahasa/voice/TTS/mikrofon |
| `POST` | `/api/settings/audio/test` | Putar contoh suara |
| `POST` | `/api/settings/keys` | Simpan API key & konfigurasi integrasi |
| `POST` | `/api/settings/llm/test` | Uji koneksi API key/model ke provider LLM |
| `POST` | `/api/chat` | `{"text": "..."}` → `{"reply": "..."}` |
| `POST` | `/api/skill` | `{"name": "...", "args": {...}}` |

**Keamanan API:**

- Default hanya `127.0.0.1` (tidak terbuka ke jaringan).
- Isi `NURA_API_KEY` / `integrations.api.api_key` untuk mewajibkan header
  `X-API-Key` pada semua `/api/*`.
- Jangan memakai `--api-host 0.0.0.0` tanpa API key dan firewall.
- Aksi berbahaya lewat API tetap ditolak otomatis karena tidak ada konfirmasi
  interaktif (kecuali Anda mengubah `security.confirm_destructive`).

Contoh dengan `curl`:

```bat
curl -X POST http://127.0.0.1:8765/api/chat ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: RAHASIA" ^
  -d "{\"text\":\"cuaca di Bandung\"}"
```

---

## Bot Telegram

1. Buat bot lewat **@BotFather** → salin token.
2. Isi `.env`:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_CHAT_IDS=123456789
```

3. Aktifkan di `config.yaml`:

```yaml
integrations:
  telegram:
    enabled: true
```

4. Jalankan:

```bat
run.bat --telegram
```

Kirim `/start` ke bot untuk melihat **chat ID** Anda, lalu masukkan ID itu ke
`TELEGRAM_ALLOWED_CHAT_IDS` (atau `config.yaml`) dan restart.

Perintah bot: pesan biasa (dijawab NURA), `/status`, `/reset`, `/help`.
Hanya chat ID yang diizinkan yang dilayani. Token disimpan di `.env`.

> Catatan: bot Telegram berjalan lewat internet. Jangan bagikan token. Jika
> token bocor, revoke lewat BotFather.

---

## WhatsApp Cloud API (resmi Meta)

NURA memakai **WhatsApp Cloud API** resmi, bukan WhatsApp Web atau library
tidak resmi. Artinya:

- Tidak ada penyadapan, scraping, atau pengiriman massal.
- Anda perlu akun **Meta for Developers**, nomor WhatsApp Business, dan
  webhook HTTPS publik (mis. lewat Cloudflare Tunnel / ngrok).

Langkah singkat:

1. Buat app di [developers.facebook.com](https://developers.facebook.com) →
   tambahkan produk **WhatsApp**.
2. Salin **Access Token** dan **Phone Number ID**.
3. Isi `.env`:

```env
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=1234567890
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_APP_SECRET=
WHATSAPP_ALLOWED_NUMBERS=6281234567890
```

4. Jalankan server webhook:

```bat
run.bat --whatsapp
```

5. Di dashboard Meta, set **Callback URL** ke:

```
https://DOMAIN-ANDA/webhook/whatsapp
```

dan **Verify Token** sama dengan `WHATSAPP_VERIFY_TOKEN`.

6. Saat ada pesan masuk, NURA membalas lewat Cloud API. Nomor di luar
   `WHATSAPP_ALLOWED_NUMBERS` akan ditolak.

> `app_secret` dipakai untuk memvalidasi `X-Hub-Signature-256`. Sangat
> disarankan diisi. Server webhook default hanya `127.0.0.1`; untuk produksi,
> taruh di belakang reverse proxy HTTPS, bukan membuka port langsung.

---

## Home Assistant (rumah pintar)

NURA bisa menyalakan lampu, mengatur AC, membuka tirai, dan menjalankan scene
lewat **REST API resmi Home Assistant**.

1. Di Home Assistant: **Profile → Security → Long-Lived Access Tokens** →
   **Create Token**.
2. Isi `.env`:

```env
HA_BASE_URL=http://homeassistant.local:8123
HA_TOKEN=
```

3. Aktifkan di `config.yaml`:

```yaml
integrations:
  homeassistant:
    enabled: true
    allow_lock_control: false   # kunci pintu default TIDAK diizinkan
```

4. Coba:

```bat
python main.py --once "status rumah"
python main.py --once "nyalakan lampu ruang tamu"
python main.py --once "atur suhu ac kamar 24"
python main.py --once "jalankan scene malam"
```

Skill yang tersedia:

| Skill | Fungsi |
|---|---|
| `ha_status` | Ringkasan entitas, lampu menyala, AC, scene |
| `ha_list_entities` | Daftar entitas (bisa filter domain) |
| `ha_control` | `on` / `off` / `toggle` berdasarkan nama |
| `ha_set_brightness` | Kecerahan lampu 0–100% |
| `ha_set_temperature` | Suhu target AC/thermostat |
| `ha_set_cover` | Posisi pintu/tirai/gerbang 0–100% |
| `ha_scene` | Jalankan scene |
| `ha_call_service` | Panggil service generik (mahir) |

Pencocokan nama bersifat fleksibel: "lampu ruang tamu" akan mencocokkan
`light.ruang_tamu` atau friendly name yang mirip. Kontrol `lock` dan
`alarm_control_panel` dinonaktifkan kecuali `allow_lock_control: true`, dan
tetap meminta konfirmasi.

---

## Struktur Proyek

```
D:\NURA
├── main.py                  # entry point CLI/GUI/API/Telegram
├── config.yaml              # konfigurasi utama
├── .env                     # rahasia (API key) — tidak di-commit
├── requirements.txt
├── setup.bat / run.bat
├── jarvis/
│   ├── assistant.py         # orkestrator + penjadwal pengingat
│   ├── brain.py             # LLM (OpenAI/Ollama) + fallback offline
│   ├── offline.py           # mesin aturan lokal (termasuk perintah rumah)
│   ├── memory.py            # riwayat, catatan, tugas, pengingat
│   ├── security.py          # allowlist, blokir perintah, proteksi path
│   ├── config.py            # loader config + .env
│   ├── server.py            # FastAPI: REST API, dashboard, webhook WhatsApp
│   ├── utils.py
│   ├── integrations/
│   │   ├── telegram.py      # bot Telegram (long polling)
│   │   ├── whatsapp.py      # WhatsApp Cloud API
│   │   └── homeassistant.py # klien Home Assistant + pencocokan entitas
│   ├── voice/
│   │   ├── tts.py           # edge-tts neural + SAPI5 offline
│   │   └── stt.py           # sounddevice + SpeechRecognition
│   ├── skills/
│   │   ├── system.py        # aplikasi, volume, media, daya
│   │   ├── files.py         # file & folder
│   │   ├── web.py           # cari, cuaca, berita, wiki
│   │   ├── productivity.py  # catatan, tugas, pengingat, kalkulator
│   │   ├── security_audit.py# keamanan defensif
│   │   └── home.py          # lampu, AC, saklar, tirai, scene (Home Assistant)
│   └── ui/
│       ├── cli.py           # tampilan terminal (Rich)
│       ├── gui.py           # GUI desktop HUD bergaya J.A.R.V.I.S.
│       └── dashboard.html   # dashboard web
├── data/                    # memori & screenshot (dibuat otomatis)
└── tests/test_smoke.py
```

---

## Menambah Skill Baru

Buat fungsi dengan parameter `ctx` lalu daftarkan:

```python
# jarvis/skills/cuaca_custom.py
from .base import Skill, SkillContext, no_args

def say_hello(ctx: SkillContext, nama: str = "Bos") -> str:
    return f"Halo {nama}, ini skill baru!"

def register(registry):
    registry.register(Skill(
        name="say_hello",
        description="Menyapa pengguna dari skill kustom.",
        parameters={"type": "object", "properties": {
            "nama": {"type": "string", "default": "Bos"},
        }, "required": []},
        func=say_hello,
        category="kustom",
    ))
```

Lalu panggil `register(registry)` di `jarvis/skills/__init__.py` (tambahkan modul ke
tuple `for module in (...)`). Skill otomatis tersedia untuk LLM **dan** mesin offline.

---

## Suara

NURA punya dua mesin TTS dan memilih otomatis:

| Urutan | Mesin | Kualitas | Butuh |
|---|---|---|---|
| 1 | **edge-tts** neural (`id-ID-GadisNeural` / `id-ID-ArdiNeural`) | natural, seperti asisten modern | internet + `ffmpeg` |
| 2 | **SAPI5** Windows (pyttsx3) | offline, tergantung voice terpasang | voice Indonesia di Windows |
| 3 | SAPI COM langsung | cadangan terakhir | — |

Default `voice.tts_engine: auto` = coba edge-tts dulu, lalu SAPI. Jika internet
putus, NURA otomatis pindah ke SAPI tanpa error. Audio edge-tts di-cache di
`data/tts_cache`, jadi kalimat berulang tidak diunduh lagi.

Pengaturan di `config.yaml`:

```yaml
voice:
  tts_engine: auto          # auto | edge | sapi
  tts_voice: id-ID-GadisNeural   # id-ID-ArdiNeural untuk suara pria
  tts_rate: 180             # 180 = normal; >180 lebih cepat
  tts_volume: 1.0
```

Atau lewat `.env`: `NURA_TTS_ENGINE=auto`, `NURA_TTS_VOICE=id-ID-GadisNeural`.

**Ingin sepenuhnya offline?** Pasang voice Indonesia di Windows:
**Settings → Time & Language → Speech → Add voices → Indonesian**, lalu set
`tts_engine: sapi`. Tanpa voice Indonesia, SAPI akan berbicara dengan aksen
Inggris — status NURA menandainya dengan peringatan.

Catatan:

- **STT** memakai Google Web Speech (butuh internet). Tanpa internet, gunakan mode teks.
- Mikrofon tidak perlu PyAudio; NURA memakai `sounddevice`.
- Deteksi suara memakai **WebRTC VAD** (`webrtcvad-wheels`) sehingga tahan
  terhadap noise mikrofon laptop. Kalau paket itu tidak ada, NURA otomatis
  memakai ambang energi adaptif sebagai cadangan.
- Di GUI: klik **MIC**, tunggu aba-aba “SILAKAN BICARA SEKARANG”, lalu bicara.
  Rekaman berhenti sendiri setelah jeda; tombol **STOP ●** bisa diklik untuk
  langsung mengirim rekaman bila NURA belum berhenti.
- Mikrofon salah? Isi `voice.input_device` di `config.yaml` dengan index atau
  potongan nama (contoh `"High Definition"`), atau set env `NURA_MIC_DEVICE`.
- Cek mesin suara aktif: `python main.py --check` (baris `tts`).

---

## Keamanan & Etika

NURA dibuat untuk **membantu**, bukan menyerang.

- **Tidak ada fitur "hacking"** (eksploitasi, mencuri akun/kredensial, malware,
  menyerang jaringan orang lain). Permintaan seperti itu ditolak.
- Modul keamanan hanya **defensif** dan **lokal**: audit PC sendiri, port yang
  terbuka, status Defender/firewall, startup apps, kekuatan kata sandi.
- Aplikasi yang boleh dibuka dibatasi **allowlist** di `config.yaml`.
- Aksi berbahaya (shutdown, tutup aplikasi, tulis file, kunci layar) meminta
  **konfirmasi** `y/N`.
- Penulisan file ke folder sistem (`C:\Windows`, `Program Files`, dll) diblokir.
- API key disimpan di `.env`, bukan di kode.
- **Telegram** hanya melayani chat ID di allowlist.
- **WhatsApp** hanya melayani nomor di allowlist dan memvalidasi signature webhook.
- **Home Assistant** memakai token resmi; kontrol kunci/alarm default dimatikan.
- **Web API** default `127.0.0.1`; isi `NURA_API_KEY` sebelum membukanya ke jaringan.
- Jangan pernah membuka dashboard/API ke internet tanpa HTTPS, API key, dan firewall.

Gunakan hanya pada perangkat dan jaringan yang **Anda miliki/berwenang**.

---

## Troubleshooting

| Masalah | Solusi |
|---|---|
| Suara tidak keluar | Pastikan volume Windows tidak mute; coba `/voice on`; install voice Indonesia di Settings |
| Mikrofon tidak terdeteksi | Cek izin mikrofon Windows; jalankan `python main.py --check` |
| STT error "butuh internet" | Google Speech butuh koneksi; gunakan mode teks |
| "LLM tidak bisa dihubungi" | Cek API key/kuota, atau jalankan Ollama; NURA otomatis fallback offline |
| Ollama tidak terdeteksi | Pastikan `ollama serve` jalan, model sudah `ollama pull` |
| PowerShell error | Jalankan terminal sebagai user biasa (bukan restricted); pastikan PowerShell tersedia |
| `sounddevice` error | Install ulang `pip install sounddevice`; cek device audio |
| GUI tidak muncul | Pastikan `tkinter` ada: `python -c "import tkinter"`; jalankan dari desktop, bukan service |
| API port dipakai | Ganti `NURA_API_PORT` / `--api-port` |
| Dashboard minta API key | Isi kolom API key di dashboard, atau kosongkan `NURA_API_KEY` |
| Telegram tidak menjawab | Cek token, `enabled: true`, dan chat ID di allowlist |
| WhatsApp webhook 403 | `WHATSAPP_VERIFY_TOKEN` harus sama dengan di dashboard Meta; isi `WHATSAPP_APP_SECRET` untuk signature |
| Home Assistant 401 | Buat ulang Long-Lived Access Token dan isi `HA_TOKEN` |
| Perangkat HA tidak ditemukan | Cek nama di `daftar perangkat rumah`; gunakan friendly name atau entity_id |

---

## Lisensi

MIT — bebas dipakai dan dimodifikasi untuk keperluan pribadi.
