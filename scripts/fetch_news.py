#!/usr/bin/env python3
"""Fetch public RSS/Atom feeds for Mainland China natural disaster coverage.

Pure Python 3 standard library (zero pip dependencies).
Outputs structured JSON to docs/data/news.json for the GitHub Pages dashboard.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "scripts" / "config.json"
DATA_DIR = ROOT / "docs" / "data"
OUTPUT_PATH = DATA_DIR / "news.json"
PRIORITY_RSS_PATH = DATA_DIR / "priority.xml"
DASHBOARD_DEFAULT_URL = "https://samanthahsk.github.io/china-disaster-dashboard/"

HKT = dt.timezone(dt.timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (compatible; ChinaDisasterMonitor/1.0; "
    "+https://github.com/)"
)

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
GNEWS_SUFFIX_RE = re.compile(r"\s+-\s+[^-]{1,40}$")
PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff]+")


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    unescaped = html.unescape(text)
    stripped = TAG_RE.sub(" ", unescaped)
    return WS_RE.sub(" ", html.unescape(stripped)).strip()


def normalize_title(title: str) -> str:
    base = GNEWS_SUFFIX_RE.sub("", title.strip())
    return PUNCT_RE.sub("", base.lower())


def article_id(title: str, source_id: str, url: str) -> str:
    norm = normalize_title(title)
    key = f"{source_id}|{norm}" if norm else f"{source_id}|{url}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def parse_date(raw: str | None) -> dt.datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        parsed = email.utils.parsedate_to_datetime(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except Exception:
        pass
    iso = raw.replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except Exception:
        return None


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def build_source_url(source: dict[str, Any], lookback: str) -> str:
    stype = source["type"]
    if stype in ("rss", "usgs_atom"):
        return source["url"]
    site = source["site"]
    if stype == "gnews_en":
        q = (
            f"site:{site} "
            "(China OR Gansu OR Sichuan OR Yunnan OR Guizhou OR Jiangxi OR Guangzhou OR Shaanxi OR Tianjin OR Tibet OR Xinjiang OR Guangdong OR Qinghai) "
            "(earthquake OR flood OR typhoon OR cyclone OR landslide OR mudslide OR drought OR wildfire OR blizzard OR heatwave OR disaster) "
            f"when:{lookback}"
        )
        return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"}
        )
    if stype == "gnews_zh":
        q = (
            f"site:{site} "
            "(中國 OR 內地 OR 江西 OR 廣東 OR 雲南 OR 貴州 OR 陝西 OR 天津 OR 甘肅 OR 四川 OR 西藏 OR 新疆) "
            "(地震 OR 水災 OR 洪水 OR 暴雨 OR 颱風 OR 山泥傾瀉 OR 泥石流 OR 旱災 OR 山火 OR 雪災) "
            f"when:{lookback}"
        )
        return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": q, "hl": "zh-HK", "gl": "HK", "ceid": "HK:zh-Hant"}
        )
    raise ValueError(f"Unsupported source type: {stype}")


GNEWS_HOST_RE = re.compile(r"^https?://news\.google\.com/rss/articles/", re.I)
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def decode_gnews_url(source_url: str, timeout: int = 10) -> str:
    """Resolve a Google News RSS redirect URL to the publisher's direct article URL.

    Uses Google's DotsSplashUi batchexecute endpoint (pure stdlib). Falls back to
    source_url on any error, rate limit, or unexpected response.
    """
    if not GNEWS_HOST_RE.match(source_url or ""):
        return source_url
    try:
        parsed = urllib.parse.urlparse(source_url)
        parts = parsed.path.split("/")
        if "articles" not in parts:
            return source_url
        idx = parts.index("articles")
        if idx + 1 >= len(parts) or not parts[idx + 1]:
            return source_url
        art_id = parts[idx + 1]

        page_url = f"https://news.google.com/rss/articles/{art_id}"
        page_req = urllib.request.Request(
            page_url,
            headers={
                "User-Agent": BROWSER_UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(page_req, timeout=timeout) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")

        sg_m = re.search(r'data-n-a-sg="([^"]+)"', page_html)
        ts_m = re.search(r'data-n-a-ts="([^"]+)"', page_html)
        if not sg_m or not ts_m:
            return source_url
        sg, ts = sg_m.group(1), ts_m.group(1)

        inner_req = [
            "garturlreq",
            [
                ["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0,
            ],
            art_id,
            int(ts),
            sg,
        ]
        payload = [[["Fbv4je", json.dumps(inner_req), None, "generic"]]]
        body = urllib.parse.urlencode({"f.req": json.dumps(payload)}).encode("utf-8")
        rpc_req = urllib.request.Request(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "User-Agent": BROWSER_UA,
            },
            method="POST",
        )
        with urllib.request.urlopen(rpc_req, timeout=timeout) as resp:
            rpc_text = resp.read().decode("utf-8", errors="ignore")

        for line in rpc_text.splitlines():
            if "garturlres" not in line:
                continue
            outer = json.loads(line)
            inner = json.loads(outer[0][2])
            if isinstance(inner, list) and len(inner) >= 2 and isinstance(inner[1], str):
                candidate = inner[1].strip()
                if candidate.startswith(("https://", "http://")):
                    return candidate
    except Exception:
        return source_url
    return source_url


def fetch_xml(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    # Strip UTF-8 BOM if present (e.g. GDACS)
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data


NON_ARTICLE_PATH_RE = re.compile(
    r"(/topics?/|/tags?/|/sections?/|/categor(y|ies)/|/collection/|/hub/|/series/)",
    re.I,
)
YEAR_SEGMENT_RE = re.compile(r"/20\d{2}/")


def is_non_article_url(url: str) -> bool:
    """Return True for media topic/tag/section hub pages or bare homepages."""
    if not url or GNEWS_HOST_RE.match(url):
        return False
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    if path in ("", "/"):
        return True
    if NON_ARTICLE_PATH_RE.search(path):
        return True
    # Guardian news/opinion articles always carry a /YYYY/ path segment; topic pages do not.
    if "theguardian.com" in host and not YEAR_SEGMENT_RE.search(path):
        return True
    return False


NOISE_BLOCK_RE = re.compile(
    r"<(script|style|noscript|nav|footer|aside|header|svg|form)[^>]*>.*?</\1>",
    re.I | re.S,
)
ARTICLE_BLOCK_RE = re.compile(r"<(article|main)[^>]*>(.*?)</\1>", re.I | re.S)
P_TAG_RE = re.compile(r"<p[^>]*>(.*?)</p>", re.I | re.S)
META_DESC_RE = re.compile(
    r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)["\']',
    re.I,
)
META_DESC_REV_RE = re.compile(
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property=["\']og:description["\']|name=["\']description["\'])',
    re.I,
)


def extract_article_text(page_html: str) -> tuple[str, str]:
    """Return (meta_description, main_body_text) stripped of nav/footer/scripts."""
    meta_parts: list[str] = []
    for m in META_DESC_RE.finditer(page_html):
        meta_parts.append(clean_html(m.group(1)))
    if not meta_parts:
        for m in META_DESC_REV_RE.finditer(page_html):
            meta_parts.append(clean_html(m.group(1)))
    meta_desc = " ".join(dict.fromkeys(p for p in meta_parts if p))

    cleaned = NOISE_BLOCK_RE.sub(" ", page_html)
    # Prefer <article>/<main> block; fallback to all <p> tags
    block_match = ARTICLE_BLOCK_RE.search(cleaned)
    scoped = block_match.group(2) if block_match else cleaned
    paragraphs = [clean_html(m.group(1)) for m in P_TAG_RE.finditer(scoped)]
    paragraphs = [p for p in paragraphs if len(p) >= 20]
    body_text = " ".join(paragraphs) if paragraphs else clean_html(scoped)
    return meta_desc[:1000], body_text[:12000]


def count_kw_matches(kw: str, text: str) -> int:
    kw_low = kw.lower()
    if CJK_RE.search(kw_low):
        return text.count(kw_low)
    return len(re.findall(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", text))


def enrich_region_from_article(art: dict[str, Any], cfg: dict[str, Any], timeout: int = 8) -> bool:
    """Try to resolve generic 'Mainland China' region using URL slug + article body.

    Returns True if the article's region (or priority tags) was updated.
    """
    url = art.get("url", "")
    slug_low = ""
    if url and not GNEWS_HOST_RE.match(url):
        parsed = urllib.parse.urlparse(url)
        slug_low = urllib.parse.unquote(parsed.path).replace("-", " ").replace("_", " ").replace("/", " ").lower()

    meta_desc = ""
    body_text = ""
    if url and url.startswith(("http://", "https://")) and not GNEWS_HOST_RE.match(url):
        lower_u = url.lower()
        if not lower_u.endswith((".pdf", ".mp3", ".mp4")):
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": BROWSER_UA,
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    },
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    if "html" in ctype or not ctype:
                        raw_html = resp.read(600_000).decode("utf-8", errors="ignore")
                        meta_desc, body_text = extract_article_text(raw_html)
            except Exception:
                pass

    meta_low = sanitize_region_text(meta_desc)
    body_safe = sanitize_region_text(body_text)
    lead_low = body_safe[:1800]
    rest_low = body_safe[1800:]

    if not any([slug_low, meta_low, lead_low, rest_low]):
        return False

    scores: list[tuple[int, str, str]] = []
    for region_label, kws in cfg["regions"].items():
        if region_label == "中國內地 Mainland China":
            continue
        score = 0
        best_kw = ""
        best_kw_hits = 0
        for kw in kws:
            s_hits = min(count_kw_matches(kw, slug_low), 2) if slug_low else 0
            m_hits = min(count_kw_matches(kw, meta_low), 2) if meta_low else 0
            l_hits = min(count_kw_matches(kw, lead_low), 5) if lead_low else 0
            r_hits = min(count_kw_matches(kw, rest_low), 4) if rest_low else 0
            kw_score = s_hits * 3 + m_hits * 3 + l_hits * 2 + r_hits * 1
            if kw_score > 0:
                score += kw_score
                if kw_score > best_kw_hits:
                    best_kw_hits = kw_score
                    best_kw = kw
        # Require meaningful mention (slug/meta/lead hit, or >= 2 body hits)
        if score >= 2:
            scores.append((score, region_label, best_kw))

    if not scores:
        return False

    scores.sort(key=lambda x: x[0], reverse=True)
    top_score = scores[0][0]
    # Keep top province plus a runner-up only if it has substantial presence (>= 40% of top score and >= 4)
    chosen = [scores[0]]
    if len(scores) > 1 and scores[1][0] >= max(4, top_score * 0.4):
        chosen.append(scores[1])

    art["region"] = chosen[0][1]
    art["regions"] = [c[1] for c in chosen]
    if not art.get("summary") and meta_desc:
        art["summary"] = meta_desc[:257].rstrip() + ("..." if len(meta_desc) > 260 else "")

    kws = list(art.get("keywords") or [])
    for _, _, kw in chosen:
        if kw and kw not in kws:
            kws.append(kw)
    art["keywords"] = kws[:6]

    # Re-evaluate priority focus regions only among the chosen disaster regions
    chosen_region_labels = {c[1] for c in chosen}
    priority_ids: list[str] = []
    priority_labels: list[str] = []
    for pr in cfg.get("priority_regions", []):
        pr_label = pr["label"]
        pr_en = pr.get("label_en", "")
        if any(pr_label in rl or (pr_en and pr_en.lower() in rl.lower()) for rl in chosen_region_labels):
            priority_ids.append(pr["id"])
            priority_labels.append(pr_label)
    art["is_priority"] = len(priority_ids) > 0
    art["priority_ids"] = priority_ids
    art["priority_labels"] = priority_labels
    return True


def parse_feed_items(xml_bytes: bytes, source_type: str) -> list[dict[str, str]]:
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, str]] = []
    root_name = local_name(root.tag)

    if root_name == "feed" or source_type == "usgs_atom":
        for entry in root:
            if local_name(entry.tag) != "entry":
                continue
            title = link = summary = pub = ""
            for child in entry:
                cn = local_name(child.tag)
                if cn == "title" and child.text:
                    title = child.text
                elif cn == "link":
                    href = child.attrib.get("href", "")
                    rel = child.attrib.get("rel", "alternate")
                    if href and (not link or rel == "alternate"):
                        link = href
                elif cn in ("summary", "content") and not summary and child.text:
                    summary = child.text
                elif cn in ("updated", "published") and not pub and child.text:
                    pub = child.text
            if title and link:
                items.append(
                    {
                        "title": clean_html(title),
                        "link": link.strip(),
                        "summary": clean_html(summary),
                        "published_raw": pub,
                        "publisher": "",
                    }
                )
        return items

    for elem in root.iter():
        if local_name(elem.tag) != "item":
            continue
        title = link = summary = pub = publisher = ""
        for child in elem:
            cn = local_name(child.tag)
            if cn == "title" and child.text:
                title = child.text
            elif cn == "link" and child.text:
                link = child.text
            elif cn in ("description", "summary", "encoded") and not summary and child.text:
                summary = child.text
            elif cn in ("pubdate", "date", "updated") and not pub and child.text:
                pub = child.text
            elif cn == "source" and child.text:
                publisher = child.text.strip()
        if title and link:
            items.append(
                {
                    "title": clean_html(title),
                    "link": link.strip(),
                    "summary": clean_html(summary),
                    "published_raw": pub,
                    "publisher": publisher,
                }
            )
    return items


CJK_RE = re.compile(r"[\u4e00-\u9fff]")

NON_PLACE_PHRASES = (
    "喜馬拉雅山西",
    "喜马拉雅山西",
    "考上海關",
    "考上海关",
)

CLAUSE_PUNCT_RE = re.compile(r"[｜︱│|；;。！？!?]+")
AID_ORIGIN_ZH_RE = re.compile(
    r"(馳援|驰援|跨省支援|跨省馳援|跨省|搶險人員|抢险人员|"
    r"救援隊|救援队|醫療隊|医疗队|消防隊|消防队|突擊隊|突击队|志願隊|志愿队|"
    r"綠色通道|绿色通道|愛心物資|爱心物资|物資.*運抵|物资.*运抵|運抵|运抵|"
    r"捐款|捐贈|捐赠|籌款|筹款|募捐|募資|支援災區|支援灾区|"
    r"發往|发往|送往|飛往|飞往|奔赴|趕赴|赶赴|派出|派員|派员|增援)"
)
AID_ORIGIN_EN_RE = re.compile(
    r"\b(?:sends?|sent|sending|dispatches?|dispatched|airlifts?|donates?|donated)\s+"
    r"(?:aid|relief|supplies|rescuers|teams?|money|funds?)\b|"
    r"\b(?:relief supplies|rescue team|rescuers)\s+from\b",
    re.I,
)


def sanitize_region_text(text: str) -> str:
    cleaned = text.lower()
    for phrase in NON_PLACE_PHRASES:
        cleaned = cleaned.replace(phrase.lower(), "")
    return cleaned


def kw_matches(kw: str, text: str) -> bool:
    kw_low = kw.lower()
    if CJK_RE.search(kw_low):
        return kw_low in text
    return re.search(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", text) is not None


def kw_first_pos(kw: str, text: str) -> int:
    kw_low = kw.lower()
    if CJK_RE.search(kw_low):
        return text.find(kw_low)
    m = re.search(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", text)
    return m.start() if m else -1


def filter_aid_origin_clauses(text: str, cfg: dict[str, Any]) -> str:
    """Drop cross-province relief/aid/logistics clauses when non-aid clauses already name a province."""
    raw_clauses: list[str] = []
    for part in CLAUSE_PUNCT_RE.split(text):
        part = part.strip()
        if not part:
            continue
        if CJK_RE.search(part):
            raw_clauses.extend(seg.strip() for seg in re.split(r"\s+", part) if seg.strip())
        else:
            raw_clauses.append(part)
    if len(raw_clauses) <= 1:
        return text

    kept: list[str] = []
    for clause in raw_clauses:
        if AID_ORIGIN_ZH_RE.search(clause) or AID_ORIGIN_EN_RE.search(clause):
            continue
        kept.append(clause)

    if not kept or len(kept) == len(raw_clauses):
        return text

    kept_text = " ".join(kept)
    has_specific = any(
        region_label != "中國內地 Mainland China"
        and any(kw_matches(kw, kept_text) for kw in kws)
        for region_label, kws in cfg["regions"].items()
    )
    return kept_text if has_specific else text


def classify_article(
    title: str,
    summary: str,
    source: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any] | None:
    title_low = title.lower()
    full_text = f"{title} {summary}".lower()

    # Check exclusion phrases against title
    for phrase in cfg.get("exclude_phrases", []):
        if phrase.lower() in title_low:
            return None

    # Special USGS/GDACS safeguard: avoid offshore non-Mainland entries like South China Sea or Taiwan
    if source["group"] == "official":
        if "taiwan" in title_low or "south china sea" in title_low or "east china sea" in title_low:
            return None

    # Match disaster keywords in title first (GDACS/official feeds may keep details in summary)
    disaster_text = full_text if source["group"] == "official" else title_low

    # Region matching (check title first for general media; fallback to full text only if China-scoped feed)
    region_text = title_low if source.get("need_china_filter", True) else full_text
    # Prevent cross-boundary CJK false matches & ignore cross-province aid/relief clauses
    region_text_safe = filter_aid_origin_clauses(sanitize_region_text(region_text), cfg)

    region_hits: list[tuple[int, str, list[str]]] = []
    for region_label, kws in cfg["regions"].items():
        hits = [kw for kw in kws if kw_matches(kw, region_text_safe)]
        if hits:
            first_pos = min(kw_first_pos(kw, region_text_safe) for kw in hits)
            region_hits.append((first_pos, region_label, hits[:2]))

    # Drop generic "Mainland China" whenever at least one specific province matched
    specific_hits = [h for h in region_hits if h[1] != "中國內地 Mainland China"]
    if specific_hits:
        region_hits = specific_hits
    region_hits.sort(key=lambda x: x[0])

    matched_regions: list[str] = [h[1] for h in region_hits]
    matched_region_kws: list[str] = []
    for _, _, hkws in region_hits:
        matched_region_kws.extend(hkws)

    if source.get("need_china_filter", True) and not matched_regions:
        return None

    # Category & disaster keyword matching
    categories_matched: list[str] = []
    matched_disaster_kws: list[str] = []
    if source["type"] == "usgs_atom":
        categories_matched.append("earthquake")
        matched_disaster_kws.append("USGS M4.5+")
    else:
        for cat_key, cat_info in cfg["categories"].items():
            hits = [kw for kw in cat_info["keywords"] if kw_matches(kw, disaster_text)]
            if hits:
                categories_matched.append(cat_key)
                matched_disaster_kws.extend(hits[:3])

    if not categories_matched:
        return None

    # For Google News RSS, strip trailing " - CNN" style suffix if redundant in display
    clean_title = title
    if source["type"].startswith("gnews_"):
        clean_title = GNEWS_SUFFIX_RE.sub("", title).strip() or title

    # Avoid Google News duplicate summary that simply echoes title
    clean_summary = summary
    if source["type"].startswith("gnews_"):
        norm_s = PUNCT_RE.sub("", clean_summary.lower())
        norm_t = PUNCT_RE.sub("", clean_title.lower())
        if not norm_s or norm_s.startswith(norm_t[:25]):
            clean_summary = ""
    if len(clean_summary) > 260:
        clean_summary = clean_summary[:257].rstrip() + "..."

    # Prefer specific category over "other"
    primary_cat = next((c for c in categories_matched if c != "other"), categories_matched[0])
    primary_region = matched_regions[0] if matched_regions else "中國內地 Mainland China"

    # Extract GDACS severity if present
    severity = "normal"
    if source["id"] == "gdacs":
        if title_low.startswith("red ") or kw_matches("alertlevel: red", full_text) or kw_matches("red alert", full_text):
            severity = "high"
        elif title_low.startswith("orange ") or kw_matches("alertlevel: orange", full_text) or kw_matches("orange alert", full_text):
            severity = "medium"
    elif source["id"] == "usgs_eq":
        mag_match = re.search(r"\bm\s*(\d+(?:\.\d+)?)", title_low)
        if mag_match:
            mag = float(mag_match.group(1))
            if mag >= 6.0:
                severity = "high"
            elif mag >= 5.2:
                severity = "medium"

    dedup_kws = list(dict.fromkeys(matched_disaster_kws + matched_region_kws))[:6]

    # Priority focus regions check strictly on sanitized, aid-clause-filtered region_text_safe
    priority_ids: list[str] = []
    priority_labels: list[str] = []
    for pr in cfg.get("priority_regions", []):
        if any(kw_matches(kw, region_text_safe) for kw in pr["keywords"]):
            priority_ids.append(pr["id"])
            priority_labels.append(pr["label"])
            parent_label = f"{pr['label']} {pr.get('label_en', '')}".strip()
            if parent_label in cfg["regions"] and parent_label not in matched_regions:
                if matched_regions == ["中國內地 Mainland China"]:
                    matched_regions = [parent_label]
                    primary_region = parent_label
                else:
                    matched_regions.append(parent_label)


    return {
        "title": clean_title,
        "summary": clean_summary,
        "category": primary_cat,
        "categories": categories_matched,
        "region": primary_region,
        "regions": matched_regions[:3] if matched_regions else [primary_region],
        "keywords": dedup_kws,
        "severity": severity,
        "is_priority": len(priority_ids) > 0,
        "priority_ids": priority_ids,
        "priority_labels": priority_labels,
    }


def load_existing() -> dict[str, Any]:
    if not OUTPUT_PATH.exists():
        return {"articles": []}
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"articles": []}


def main() -> int:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    lookback = os.environ.get("LOOKBACK_WINDOW", cfg.get("default_lookback", "7d")).strip() or "7d"
    now = dt.datetime.now(dt.timezone.utc)
    max_age = dt.timedelta(days=int(cfg.get("max_age_days", 90)))
    max_articles = int(cfg.get("max_articles", 600))

    existing_data = load_existing()
    merged: dict[str, dict[str, Any]] = {}
    for art in existing_data.get("articles", []):
        if "id" in art:
            merged[art["id"]] = art

    sources_status: list[dict[str, Any]] = []
    new_count = 0

    for source in cfg["sources"]:
        if not source.get("enabled", True):
            continue
        url = build_source_url(source, lookback)
        status_entry: dict[str, Any] = {
            "id": source["id"],
            "name": source["name"],
            "short": source["short"],
            "group": source["group"],
            "language": source["language"],
            "note": source.get("note", ""),
            "status": "ok",
            "fetched": 0,
            "matched": 0,
            "error": "",
            "checked_at": now.isoformat(),
        }
        try:
            xml_bytes = fetch_xml(url)
            if source["type"].startswith("gnews_"):
                time.sleep(0.6)
            raw_items = parse_feed_items(xml_bytes, source["type"])
            status_entry["fetched"] = len(raw_items)

            for item in raw_items:
                classified = classify_article(item["title"], item["summary"], source, cfg)
                if not classified:
                    continue
                pub_dt = parse_date(item["published_raw"]) or now
                if now - pub_dt > max_age:
                    continue
                aid = article_id(classified["title"], source["id"], item["link"])
                status_entry["matched"] += 1
                is_new = aid not in merged
                record = {
                    "id": aid,
                    "title": classified["title"],
                    "summary": classified["summary"],
                    "url": item["link"],
                    "source_id": source["id"],
                    "source_name": source["name"],
                    "source_short": source["short"],
                    "group": source["group"],
                    "language": source["language"],
                    "category": classified["category"],
                    "region": classified["region"],
                    "regions": classified["regions"],
                    "keywords": classified["keywords"],
                    "severity": classified["severity"],
                    "is_priority": classified["is_priority"],
                    "priority_ids": classified["priority_ids"],
                    "priority_labels": classified["priority_labels"],
                    "published_at": pub_dt.isoformat(),
                }
                if is_new:
                    merged[aid] = record
                    new_count += 1
                else:
                    # Refresh summary/priority metadata without clobbering body-enriched priority tags
                    if not merged[aid].get("summary") and record["summary"]:
                        merged[aid]["summary"] = record["summary"]
                    if not merged[aid].get("region_checked") or record["is_priority"]:
                        merged[aid]["is_priority"] = record["is_priority"]
                        merged[aid]["priority_ids"] = record["priority_ids"]
                        merged[aid]["priority_labels"] = record["priority_labels"]
        except Exception as exc:
            status_entry["status"] = "error"
            status_entry["error"] = str(exc)[:180]
            print(f"[WARN] {source['name']}: {exc}", file=sys.stderr)

        sources_status.append(status_entry)
        print(
            f"[{status_entry['status'].upper():5s}] {source['name']:24s} "
            f"fetched={status_entry['fetched']:3d} matched={status_entry['matched']:2d}"
        )

    # Deduplicate near-identical headlines from same outlet group when official + archive both match (e.g. BBC)
    final_list: list[dict[str, Any]] = []
    seen_norm: set[str] = set()
    sorted_all = sorted(
        merged.values(),
        key=lambda a: parse_date(a.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),
        reverse=True,
    )
    for art in sorted_all:
        pub_dt = parse_date(art.get("published_at"))
        if pub_dt and (now - pub_dt > max_age):
            continue
        norm_key = f"{art['source_short'].lower()}|{normalize_title(art['title'])}"
        if norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        final_list.append(art)
        if len(final_list) >= max_articles:
            break

    # Decode any remaining Google News RSS redirect URLs to direct publisher URLs (once per article)
    max_decode = int(os.environ.get("MAX_DECODE_PER_RUN", "60"))
    decoded_count = 0
    decode_attempts = 0
    for art in final_list:
        if decode_attempts >= max_decode:
            break
        u = art.get("url", "")
        if not GNEWS_HOST_RE.match(u):
            continue
        decode_attempts += 1
        direct = decode_gnews_url(u)
        if direct != u:
            art["url"] = direct
            decoded_count += 1
        time.sleep(0.5)
    if decode_attempts:
        print(f"Decoded {decoded_count}/{decode_attempts} Google News URL(s) to direct publisher links.")

    # Drop non-article topic/tag/section hub pages or newly excluded fluff titles
    exclude_low = [p.lower() for p in cfg.get("exclude_phrases", [])]
    hub_dropped = 0
    filtered_final: list[dict[str, Any]] = []
    for art in final_list:
        title_low = (art.get("title") or "").lower()
        if any(phrase in title_low for phrase in exclude_low):
            hub_dropped += 1
            print(f"  [DROP EXC] {art['source_short']:8s} | {art['title'][:55]}")
            continue
        if art.get("group") != "official" and is_non_article_url(art.get("url", "")):
            hub_dropped += 1
            print(f"  [DROP HUB] {art['source_short']:8s} | {art['title'][:55]} -> {art['url']}")
            continue
        filtered_final.append(art)
    final_list = filtered_final
    if hub_dropped:
        print(f"Dropped {hub_dropped} excluded/non-article item(s).")

    # Enrich generic 'Mainland China' news articles by checking URL slug + article body (once per article)
    max_enrich = int(os.environ.get("MAX_ENRICH_PER_RUN", "25"))
    enrich_attempts = 0
    enriched_count = 0
    for art in final_list:
        if enrich_attempts >= max_enrich:
            break
        if art.get("group") == "official":
            continue
        if art.get("region") != "中國內地 Mainland China":
            continue
        if art.get("region_checked"):
            continue
        enrich_attempts += 1
        updated = enrich_region_from_article(art, cfg)
        art["region_checked"] = True
        if updated:
            enriched_count += 1
            print(f"  [REGION] {art['source_short']:7s} -> {art['region']} | {art['title'][:55]}")
        time.sleep(0.4)
    if enrich_attempts:
        print(f"Enriched province for {enriched_count}/{enrich_attempts} generic China article(s).")

    # Build lightweight category & priority metadata for frontend
    category_meta = {
        k: {"label_zh": v["label_zh"], "label_en": v["label_en"]}
        for k, v in cfg["categories"].items()
    }
    priority_meta = [
        {"id": p["id"], "label": p["label"], "label_en": p.get("label_en", p["label"])}
        for p in cfg.get("priority_regions", [])
    ]

    output = {
        "meta": {
            "updated_at": now.isoformat(),
            "updated_hkt": now.astimezone(HKT).strftime("%Y-%m-%d %H:%M HKT"),
            "lookback_window": lookback,
            "total_articles": len(final_list),
            "priority_articles": sum(1 for a in final_list if a.get("is_priority")),
            "new_in_run": new_count,
            "sources_total": len(sources_status),
            "sources_ok": sum(1 for s in sources_status if s["status"] == "ok"),
        },
        "priority_regions": priority_meta,
        "categories": category_meta,
        "sources": sources_status,
        "articles": final_list,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    write_priority_rss(final_list, priority_meta, category_meta, now)
    print(f"\nSaved {len(final_list)} articles ({new_count} new) to {OUTPUT_PATH}")
    return 0


def write_priority_rss(
    articles: list[dict[str, Any]],
    priority_meta: list[dict[str, Any]],
    category_meta: dict[str, dict[str, str]],
    now: dt.datetime,
) -> None:
    """Write a valid RSS 2.0 feed containing only priority-region articles."""
    base_url = os.environ.get("DASHBOARD_URL", DASHBOARD_DEFAULT_URL).strip() or DASHBOARD_DEFAULT_URL
    if not base_url.endswith("/"):
        base_url += "/"
    self_url = f"{base_url}data/priority.xml"
    region_names = "、".join(p["label"] for p in priority_meta)

    rss = ET.Element("rss", {"version": "2.0", "xmlns:atom": "http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = f"中國內地天然災害重點監察（{region_names}）"
    ET.SubElement(channel, "link").text = base_url
    ET.SubElement(channel, "description").text = (
        f"每小時自動追蹤香港與國際主要傳媒及官方災害警報中涉及 {region_names} 的天然災害報導。"
    )
    ET.SubElement(channel, "language").text = "zh-HK"
    ET.SubElement(channel, "lastBuildDate").text = email.utils.format_datetime(now)
    ET.SubElement(
        channel,
        "atom:link",
        {"href": self_url, "rel": "self", "type": "application/rss+xml"},
    )

    priority_items = [a for a in articles if a.get("is_priority")]
    for art in priority_items[:100]:
        item = ET.SubElement(channel, "item")
        pr_labels = art.get("priority_labels") or []
        cat_zh = category_meta.get(art.get("category", ""), {}).get("label_zh", art.get("category", ""))
        prefix = f"[{'/'.join(pr_labels)}｜{art.get('source_short', '')}｜{cat_zh}] " if pr_labels else ""
        ET.SubElement(item, "title").text = f"{prefix}{art.get('title', '')}"
        ET.SubElement(item, "link").text = art.get("url", base_url)
        guid = ET.SubElement(item, "guid", {"isPermaLink": "false"})
        guid.text = art.get("id", art.get("url", ""))
        pub_dt = parse_date(art.get("published_at")) or now
        ET.SubElement(item, "pubDate").text = email.utils.format_datetime(pub_dt)
        desc_parts = [
            f"來源：{art.get('source_name', '')}",
            f"災種：{cat_zh}",
            f"重點地區：{'、'.join(pr_labels) or art.get('region', '')}",
        ]
        if art.get("summary"):
            desc_parts.append(art["summary"])
        ET.SubElement(item, "description").text = " ｜ ".join(desc_parts[:3]) + (
            f"\n{art['summary']}" if art.get("summary") else ""
        )
        ET.SubElement(item, "category").text = cat_zh
        for lbl in pr_labels:
            ET.SubElement(item, "category").text = lbl

    ET.indent(rss, space="  ")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"
    PRIORITY_RSS_PATH.write_text(xml_text, encoding="utf-8")
    print(f"Wrote priority RSS ({len(priority_items)} items) to {PRIORITY_RSS_PATH}")


if __name__ == "__main__":
    raise SystemExit(main())
