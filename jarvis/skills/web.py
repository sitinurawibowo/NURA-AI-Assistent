"""Skill web: pencarian, cuaca, berita, Wikipedia, buka URL."""

from __future__ import annotations

import html
import base64
import re
import urllib.parse
import webbrowser
import xml.etree.ElementTree as ET

import requests

from ..skills.base import Skill, SkillContext
from ..utils import truncate

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
TIMEOUT = 10
HEADERS = {"User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"}


def _get(url: str, **kwargs):
    kwargs.setdefault("timeout", TIMEOUT)
    kwargs.setdefault("headers", HEADERS)
    return requests.get(url, **kwargs)


def _strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


def _ddg_search(query: str, limit: int) -> list[tuple[str, str, str]]:
    res = requests.post(
        "https://html.duckduckgo.com/html/",
        data={"q": query},
        headers={"User-Agent": UA},
        timeout=6,
    )
    res.raise_for_status()
    pattern = re.compile(
        r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'(?:<a[^>]+class="result__snippet"[^>]*>(.*?)</a>)?',
        re.S,
    )
    results = []
    for href, title, snippet in pattern.findall(res.text):
        url = html.unescape(href)
        if "uddg=" in url:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            url = qs.get("uddg", [url])[0]
        results.append((_strip_tags(title), url, _strip_tags(snippet or "")))
        if len(results) >= limit:
            break
    return results


def _decode_bing_url(url: str) -> str:
    """Bing membungkus URL hasil dengan /ck/a?...&u=a1<base64>."""
    if "bing.com/ck/a" not in url:
        return url
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        u = qs.get("u", [""])[0]
        if u.startswith("a1"):
            raw = u[2:]
            raw += "=" * (-len(raw) % 4)
            decoded = base64.urlsafe_b64decode(raw).decode("utf-8", "replace")
            if decoded.startswith(("http://", "https://")):
                return decoded
    except (ValueError, KeyError):
        pass
    return url


def _bing_search(query: str, limit: int) -> list[tuple[str, str, str]]:
    res = requests.get(
        "https://www.bing.com/search",
        params={"q": query, "setlang": "id", "setmkt": "id-ID"},
        headers=HEADERS,
        timeout=8,
    )
    res.raise_for_status()
    results = []
    for block in re.findall(r'<li class="b_algo".*?</li>', res.text, re.S):
        m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        url = _decode_bing_url(html.unescape(m.group(1)))
        title = _strip_tags(m.group(2))
        sn = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        snippet = _strip_tags(sn.group(1)) if sn else ""
        if title and url.startswith("http") and "bing.com/ck/a" not in url:
            results.append((title, url, snippet))
        if len(results) >= limit:
            break
    return results


def _rank_results(results: list[tuple[str, str, str]], query: str) -> list[tuple[str, str, str]]:
    """Urutkan hasil berdasarkan berapa kata kunci yang benar-benar muncul."""
    tokens = [w for w in re.findall(r"\w+", query.lower()) if len(w) >= 3]
    if not tokens:
        return results
    seen: set[str] = set()
    ranked: list[tuple[int, tuple[str, str, str]]] = []
    for item in results:
        title, url, snippet = item
        if url in seen:
            continue
        seen.add(url)
        blob = f"{title} {snippet} {url}".lower()
        score = sum(1 for tok in tokens if tok in blob)
        ranked.append((score, item))
    ranked.sort(key=lambda x: -x[0])
    best = ranked[0][0] if ranked else 0
    if best > 0:
        ranked = [r for r in ranked if r[0] > 0]
    return [item for _, item in ranked]


def _query_variants(query: str) -> list[str]:
    """Bing cenderung mengutamakan kata pertama; coba beberapa urutan."""
    words = [w for w in query.split() if w]
    variants = [query]
    if len(words) > 1:
        longest = max(words, key=len)
        idx = words.index(longest)
        rest = words[:idx] + words[idx + 1:]
        # kata paling spesifik dulu, lalu sisanya dibalik
        alt = " ".join([longest] + list(reversed(rest)))
        if alt.lower() != query.lower():
            variants.append(alt)
    return variants[:2]


def web_search(ctx: SkillContext, query: str, limit: int = 5) -> str:
    limit = max(1, min(limit, 8))
    results: list[tuple[str, str, str]] = []

    for engine in (_bing_search, _ddg_search):
        collected: list[tuple[str, str, str]] = []
        for q in _query_variants(query):
            try:
                collected.extend(engine(q, limit * 2))
            except requests.RequestException:
                continue
        if collected:
            results = _rank_results(collected, query)[:limit]
            break

    if not results:
        q = urllib.parse.quote(query)
        return (
            f"Mesin pencari tidak bisa dihubungi dari jaringan ini (kemungkinan SSL/proxy).\n"
            f"Buka manual:\n"
            f"• Google: https://www.google.com/search?q={q}\n"
            f"• Bing: https://www.bing.com/search?q={q}\n"
            f"Atau minta saya: 'buka website google.com'."
        )

    lines = [f"Hasil pencarian untuk '{query}':"]
    for i, (title, url, snippet) in enumerate(results, 1):
        lines.append(f"{i}. {title}\n   {url}\n   {truncate(snippet, 160)}")
    return "\n".join(lines)


def get_weather(ctx: SkillContext, city: str = "Jakarta") -> str:
    city = city.strip() or "Jakarta"
    try:
        res = _get(f"https://wttr.in/{urllib.parse.quote(city)}", params={"format": "j1", "lang": "id"})
        res.raise_for_status()
        data = res.json()
    except (requests.RequestException, ValueError) as exc:
        return f"Gagal mengambil cuaca untuk '{city}': {exc}"

    try:
        cur = data["current_condition"][0]
        area = data.get("nearest_area", [{}])[0]
        place = ", ".join(
            x[0]["value"] for x in (
                area.get("areaName", []), area.get("country", [])
            ) if x
        ) or city
        desc = cur.get("lang_id", [{}])[0].get("value") or cur["weatherDesc"][0]["value"]
        return (
            f"Cuaca {place}: {desc}, suhu {cur['temp_C']}°C "
            f"(terasa {cur['FeelsLikeC']}°C), kelembapan {cur['humidity']}%, "
            f"angin {cur['windspeedKmph']} km/jam. "
            f"Prakiraan hari ini {data['weather'][0]['mintempC']}–{data['weather'][0]['maxtempC']}°C."
        )
    except (KeyError, IndexError, TypeError):
        return f"Data cuaca untuk '{city}' tidak bisa dibaca."


def get_news(ctx: SkillContext, topic: str = "", limit: int = 6) -> str:
    base = "https://news.google.com/rss"
    params = {"hl": "id", "gl": "ID", "ceid": "ID:id"}
    if topic.strip():
        base += "/search"
        params["q"] = topic.strip()
    try:
        res = _get(base, params=params)
        res.raise_for_status()
        root = ET.fromstring(res.content)
    except (requests.RequestException, ET.ParseError) as exc:
        return f"Gagal mengambil berita: {exc}"

    items = root.findall("./channel/item")[: max(1, min(limit, 10))]
    if not items:
        return "Tidak ada berita ditemukan."
    lines = [f"Berita {'tentang ' + topic if topic.strip() else 'terkini'}:"]
    for i, item in enumerate(items, 1):
        title = (item.findtext("title") or "").strip()
        source = item.find("source")
        src = f" — {source.text.strip()}" if source is not None and source.text else ""
        lines.append(f"{i}. {truncate(title, 160)}{src}")
    return "\n".join(lines)


def wikipedia(ctx: SkillContext, query: str, lang: str = "id") -> str:
    for code in ([lang] if lang else []) + ["id", "en"]:
        try:
            url = f"https://{code}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(query)}"
            res = _get(url)
            if res.status_code == 404:
                continue
            res.raise_for_status()
            data = res.json()
            extract = data.get("extract")
            if extract:
                title = data.get("title", query)
                return f"{title}:\n{truncate(extract, 1200)}"
        except (requests.RequestException, ValueError):
            continue
    return f"Tidak menemukan artikel Wikipedia untuk '{query}'."


def open_url(ctx: SkillContext, url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        if re.match(r"^[\w\-]+(\.[\w\-]+)+", url):
            url = "https://" + url
        else:
            url = "https://www.google.com/search?q=" + urllib.parse.quote(url)
    webbrowser.open(url)
    return f"Membuka {url}"


def register(registry) -> None:
    registry.register(Skill(
        "web_search", "Cari informasi terbaru di internet (DuckDuckGo).",
        {"type": "object", "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 5},
        }, "required": ["query"]},
        web_search, category="web",
    ))
    registry.register(Skill(
        "get_weather", "Info cuaca terkini untuk sebuah kota.",
        {"type": "object", "properties": {
            "city": {"type": "string", "description": "Nama kota, mis. Jakarta", "default": "Jakarta"},
        }, "required": []},
        get_weather, category="web",
    ))
    registry.register(Skill(
        "get_news", "Berita terkini, bisa difilter topik.",
        {"type": "object", "properties": {
            "topic": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 6},
        }, "required": []},
        get_news, category="web",
    ))
    registry.register(Skill(
        "wikipedia", "Ringkasan artikel Wikipedia tentang sesuatu/seseorang.",
        {"type": "object", "properties": {
            "query": {"type": "string"},
            "lang": {"type": "string", "default": "id"},
        }, "required": ["query"]},
        wikipedia, category="web",
    ))
    registry.register(Skill(
        "open_url", "Buka URL/website di browser.",
        {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]},
        open_url, category="web",
    ))
