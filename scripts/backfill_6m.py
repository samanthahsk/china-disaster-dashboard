#!/usr/bin/env python3
"""One-time 6-month historical backfill for configured HK/international outlets + USGS.

Uses intitle: Google News RSS queries (when:180d) to bypass the 100-item recent cap
and USGS FDSNWS 6-month GeoJSON API (M5.0+, Mainland China bounding box).
Decodes Google News URLs to direct publisher URLs and enriches generic China regions.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_news as fn  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))

# Map outlet domains -> configured source entries
EN_OUTLETS = [
    ("cnn.com", "cnn"),
    ("bbc.com", "bbc_search"),
    ("bbc.co.uk", "bbc_search"),
    ("apnews.com", "ap"),
    ("reuters.com", "reuters"),
    ("theguardian.com", "guardian_china"),
    ("aljazeera.com", "aljazeera"),
    ("scmp.com", "scmp_china"),
]

ZH_OUTLETS = [
    ("rthk.hk", "rthk_zh"),
    ("news.mingpao.com", "mingpao"),
    ("hk01.com", "hk01"),
    ("news.now.com", "now_news"),
    ("stheadline.com", "stheadline"),
    ("on.cc", "oncc"),
    ("am730.com.hk", "am730"),
    ("bbc.com/zhongwen", "bbc_zh"),
]

EN_QUERIES = [
    'China (intitle:earthquake OR intitle:quake) when:180d',
    'China (intitle:flood OR intitle:flooding OR intitle:rainstorm) when:180d',
    'China (intitle:typhoon OR intitle:cyclone OR intitle:landslide OR intitle:mudslide) when:180d',
    'China (intitle:wildfire OR intitle:drought OR intitle:blizzard OR intitle:heatwave) when:180d',
    '(Gansu OR Sichuan OR Yunnan OR Guizhou OR Jiangxi OR Guangzhou OR Shaanxi OR Tianjin OR Tibet OR Xinjiang OR Chongqing) (intitle:earthquake OR intitle:flood OR intitle:typhoon OR intitle:landslide) when:180d',
]

ZH_QUERIES = [
    '(中國 OR 內地 OR 甘肅 OR 四川 OR 西藏 OR 新疆 OR 雲南 OR 貴州 OR 江西 OR 廣州 OR 陝西 OR 天津) intitle:地震 when:180d',
    '(中國 OR 內地 OR 廣東 OR 廣州 OR 江西 OR 雲南 OR 貴州 OR 陝西 OR 天津 OR 四川 OR 浙江 OR 福建) (intitle:暴雨 OR intitle:水災 OR intitle:洪水 OR intitle:洪災) when:180d',
    '(中國 OR 內地 OR 廣東 OR 廣州 OR 浙江 OR 福建 OR 海南 OR 江西) intitle:颱風 when:180d',
    '(中國 OR 內地 OR 雲南 OR 貴州 OR 四川 OR 重慶 OR 江西 OR 陝西 OR 西藏 OR 甘肅) (intitle:泥石流 OR intitle:山體滑坡 OR intitle:山泥傾瀉 OR intitle:山火 OR intitle:暴雪 OR intitle:雪災 OR intitle:旱災) when:180d',
]


def match_source_by_domain(url_or_name: str, is_zh: bool, src_map: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    low = url_or_name.lower()
    if is_zh:
        if "zhongwen" in low or "bbc 中文" in low:
            return src_map.get("bbc_zh")
        if "香港電台" in low or "rthk" in low:
            return src_map.get("rthk_zh")
        if "明報" in low or "mingpao" in low:
            return src_map.get("mingpao")
        if "香港01" in low or "hk01" in low:
            return src_map.get("hk01")
        if "now" in low:
            return src_map.get("now_news")
        if "星島" in low or "stheadline" in low:
            return src_map.get("stheadline")
        if "東網" in low or "on.cc" in low:
            return src_map.get("oncc")
        if "am730" in low:
            return src_map.get("am730")
        if "南華早報" in low or "scmp" in low:
            return src_map.get("scmp_china")
        return None
    if "cnn" in low:
        return src_map.get("cnn")
    if "bbc" in low:
        return src_map.get("bbc_search")
    if "associated press" in low or "ap news" in low or "apnews" in low:
        return src_map.get("ap")
    if "reuters" in low:
        return src_map.get("reuters")
    if "the guardian" in low or "theguardian" in low:
        return src_map.get("guardian_china")
    if "al jazeera" in low or "aljazeera" in low:
        return src_map.get("aljazeera")
    if "south china morning post" in low or "scmp" in low:
        return src_map.get("scmp_china")
    if "rthk" in low:
        return src_map.get("rthk_en")
    return None


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    max_age = dt.timedelta(days=185)
    src_map = {s["id"]: s for s in CFG["sources"]}
    existing = fn.load_existing()
    merged: dict[str, dict[str, Any]] = {
        a["id"]: a for a in existing.get("articles", []) if "id" in a
    }
    added = 0

    def upsert(item_title: str, item_summary: str, item_link: str, pub_dt: dt.datetime, source: dict[str, Any], ext_id: str = "", severity_override: str = "") -> None:
        nonlocal added
        if now - pub_dt > max_age:
            return
        classified = fn.classify_article(item_title, item_summary, source, CFG)
        if not classified:
            return
        if severity_override:
            classified["severity"] = severity_override
        aid = (
            hashlib.sha1(f"{source['id']}|{ext_id}".encode("utf-8")).hexdigest()[:16]
            if ext_id
            else fn.article_id(classified["title"], source["id"], item_link)
        )
        if aid in merged:
            return
        merged[aid] = {
            "id": aid,
            "title": classified["title"],
            "summary": classified["summary"],
            "url": item_link,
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
        added += 1

    # 1. USGS 6-month M5.0+ earthquakes (Mainland China bbox)
    start_date = (now - dt.timedelta(days=185)).strftime("%Y-%m-%d")
    usgs_url = (
        f"https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson"
        f"&starttime={start_date}&minmagnitude=5.0"
        f"&minlatitude=18&maxlatitude=54&minlongitude=73&maxlongitude=135"
    )
    usgs_src = src_map["usgs_eq"]
    u_data = json.loads(urllib.request.urlopen(usgs_url, timeout=15).read().decode("utf-8"))
    for feat in u_data.get("features", []):
        props = feat.get("properties", {})
        place = props.get("place") or ""
        if "china" not in place.lower():
            continue
        if "south china sea" in place.lower() or "east china sea" in place.lower():
            continue
        title = props.get("title") or ""
        link = props.get("url") or ""
        ts_ms = props.get("time")
        pub_dt = dt.datetime.fromtimestamp(ts_ms / 1000.0, tz=dt.timezone.utc) if ts_ms else now
        mag = float(props.get("mag") or 0)
        sev = "high" if mag >= 6.0 else ("medium" if mag >= 5.2 else "normal")
        upsert(title, f"USGS official event: {place} (M{mag})", link, pub_dt, usgs_src, severity_override=sev)
    print(f"After USGS 6m: +{added} new")

    # 2. Broad Google News intitle: queries filtered strictly to our configured major outlets
    # Also run targeted site:intitle queries for CNN/AP/Reuters/HK01/RTHK/SCMP/Now/MingPao
    queries: list[tuple[str, str, str, str, bool, str | None]] = []
    for q in EN_QUERIES:
        queries.append((q, "en-US", "US", "US:en", False, None))
    for q in ZH_QUERIES:
        queries.append((q, "zh-HK", "HK", "HK:zh-Hant", True, None))

    # Targeted site+intitle queries so high-volume outlets don't get crowded out
    for site, sid in [
        ("cnn.com", "cnn"),
        ("apnews.com", "ap"),
        ("reuters.com", "reuters"),
        ("theguardian.com", "guardian_china"),
        ("scmp.com", "scmp_china"),
        ("bbc.com", "bbc_search"),
    ]:
        queries.append((f"site:{site} China (intitle:earthquake OR intitle:flood OR intitle:typhoon OR intitle:landslide OR intitle:mudslide) when:180d", "en-US", "US", "US:en", False, sid))

    for site, sid in [
        ("rthk.hk", "rthk_zh"),
        ("hk01.com", "hk01"),
        ("news.now.com", "now_news"),
        ("news.mingpao.com", "mingpao"),
        ("stheadline.com", "stheadline"),
        ("on.cc", "oncc"),
        ("am730.com.hk", "am730"),
    ]:
        queries.append((f"site:{site} (中國 OR 內地 OR 江西 OR 廣州 OR 雲南 OR 貴州 OR 陝西 OR 天津 OR 甘肅 OR 四川 OR 西藏 OR 廣東) (intitle:地震 OR intitle:暴雨 OR intitle:水災 OR intitle:洪水 OR intitle:颱風 OR intitle:泥石流 OR intitle:山泥傾瀉) when:180d", "zh-HK", "HK", "HK:zh-Hant", True, sid))

    for q, hl, gl, ceid, is_zh, forced_sid in queries:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": hl, "gl": gl, "ceid": ceid})
        try:
            xml_bytes = fn.fetch_xml(url, timeout=15)
            items = fn.parse_feed_items(xml_bytes, "gnews_zh" if is_zh else "gnews_en")
            before = added
            for it in items:
                if forced_sid:
                    src = src_map.get(forced_sid)
                else:
                    src = match_source_by_domain(it.get("publisher") or it["title"], is_zh, src_map)
                if not src:
                    continue
                pub_dt = fn.parse_date(it["published_raw"]) or now
                # Create a Google-news typed shallow copy so title suffix stripping runs cleanly
                src_copy = dict(src)
                src_copy["type"] = "gnews_zh" if is_zh else "gnews_en"
                upsert(it["title"], it["summary"], it["link"], pub_dt, src_copy)
            print(f"[OK] {forced_sid or ('ZH' if is_zh else 'EN'):14s} fetched={len(items):3d} +{added-before:2d} | {q[:52]}")
        except Exception as e:
            print(f"[ERR] {forced_sid or q[:30]}: {e}")
        time.sleep(0.8)

    # Deduplicate & sort
    seen_norm: set[str] = set()
    final_list: list[dict[str, Any]] = []
    for art in sorted(merged.values(), key=lambda a: fn.parse_date(a.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True):
        pub_dt = fn.parse_date(art.get("published_at"))
        if pub_dt and (now - pub_dt > max_age):
            continue
        norm_key = f"{art['source_short'].lower()}|{fn.normalize_title(art['title'])}"
        if norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        final_list.append(art)
        if len(final_list) >= int(CFG.get("max_articles", 1200)):
            break

    # Decode Google News URLs (polite delay, up to 200 links)
    dec_attempts = dec_ok = 0
    for art in final_list:
        u = art.get("url", "")
        if not fn.GNEWS_HOST_RE.match(u):
            continue
        if dec_attempts >= 200:
            break
        dec_attempts += 1
        direct = fn.decode_gnews_url(u)
        if direct != u:
            art["url"] = direct
            dec_ok += 1
        time.sleep(0.4)
    print(f"\nDecoded {dec_ok}/{dec_attempts} Google News URL(s).")

    # Enrich generic 'Mainland China' news articles via URL slug + body
    en_attempts = en_ok = 0
    for art in final_list:
        if en_attempts >= 80:
            break
        if art.get("group") == "official":
            continue
        if art.get("region") != "中國內地 Mainland China":
            continue
        if art.get("region_checked"):
            continue
        en_attempts += 1
        updated = fn.enrich_region_from_article(art, CFG)
        art["region_checked"] = True
        if updated:
            en_ok += 1
        time.sleep(0.35)
    print(f"Enriched province for {en_ok}/{en_attempts} generic China article(s).")

    # Save news.json & priority.xml
    category_meta = {k: {"label_zh": v["label_zh"], "label_en": v["label_en"]} for k, v in CFG["categories"].items()}
    priority_meta = [{"id": p["id"], "label": p["label"], "label_en": p.get("label_en", p["label"])} for p in CFG.get("priority_regions", [])]
    sources_status = existing.get("sources", [])

    output = {
        "meta": {
            "updated_at": now.isoformat(),
            "updated_hkt": now.astimezone(fn.HKT).strftime("%Y-%m-%d %H:%M HKT"),
            "lookback_window": "180d backfill",
            "total_articles": len(final_list),
            "priority_articles": sum(1 for a in final_list if a.get("is_priority")),
            "new_in_run": added,
            "sources_total": len(sources_status),
            "sources_ok": sum(1 for s in sources_status if s.get("status") == "ok"),
        },
        "priority_regions": priority_meta,
        "categories": category_meta,
        "sources": sources_status,
        "articles": final_list,
    }
    fn.OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    fn.write_priority_rss(final_list, priority_meta, category_meta, now)

    print(f"\nBACKFILL COMPLETE: {len(final_list)} total articles ({output['meta']['priority_articles']} priority)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
