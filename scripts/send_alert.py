#!/usr/bin/env python3
"""Instant email alert sender for newly detected priority-region articles.

Reads docs/data/news.json and scripts/alert_state.json.
Sends an immediate HTML alert email when any priority-region article
(published within the last 72 hours) has not been alerted before.

Pure Python 3 standard library. Skips gracefully (exit 0) if SMTP secrets
are not configured. Use --dry-run to test filtering locally.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "docs" / "data" / "news.json"
STATE_PATH = ROOT / "scripts" / "alert_state.json"

HKT = dt.timezone(dt.timedelta(hours=8))
MAX_ALERT_AGE_HOURS = 72
MAX_STATE_IDS = 500


def load_state() -> list[str]:
    if not STATE_PATH.exists():
        return []
    try:
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        ids = raw.get("alerted_ids", [])
        return [str(i) for i in ids if i]
    except Exception:
        return []


def save_state(ids: list[str]) -> None:
    deduped = list(dict.fromkeys(ids))[-MAX_STATE_IDS:]
    STATE_PATH.write_text(
        json.dumps({"alerted_ids": deduped}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_iso(raw: str | None) -> dt.datetime | None:
    if not raw:
        return None
    try:
        parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except Exception:
        return None


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    alert_to = (os.environ.get("ALERT_TO", "").strip() or os.environ.get("DIGEST_TO", "").strip())
    dashboard_url = os.environ.get("DASHBOARD_URL", "").strip()

    if not DATA_PATH.exists():
        print("No data file found; skipping alert check.")
        return 0

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    cats = data.get("categories", {})
    alerted_ids = load_state()
    alerted_set = set(alerted_ids)

    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(hours=MAX_ALERT_AGE_HOURS)

    pending: list[tuple[dt.datetime, dict]] = []
    for art in data.get("articles", []):
        if not art.get("is_priority"):
            continue
        aid = str(art.get("id", ""))
        if not aid or aid in alerted_set:
            continue
        pub = parse_iso(art.get("published_at"))
        if not pub or pub < cutoff:
            continue
        pending.append((pub, art))

    if not pending:
        print("No new priority-region articles to alert.")
        return 0

    pending.sort(key=lambda pair: pair[0], reverse=True)

    # Collect distinct priority region labels for the email subject
    hit_regions = list(
        dict.fromkeys(
            lbl
            for _, art in pending
            for lbl in (art.get("priority_labels") or [])
        )
    )
    region_str = "／".join(hit_regions) if hit_regions else "重點地區"
    subject = f"【緊急重點災情】{region_str} 新增 {len(pending)} 則天然災害報導"

    if dry_run:
        print(f"[DRY RUN] Would send alert: {subject}")
        for pub, art in pending:
            print(f"  - [{art.get('source_short')}] {pub.astimezone(HKT).strftime('%Y-%m-%d %H:%M')} | {art.get('title')}")
        return 0

    if not all([smtp_host, smtp_user, smtp_pass, alert_to]):
        print(
            f"Found {len(pending)} new priority article(s) ({region_str}), "
            "but SMTP secrets (SMTP_HOST/SMTP_USER/SMTP_PASS/DIGEST_TO or ALERT_TO) are not configured yet; skipping send."
        )
        return 0

    cards = []
    for pub, art in pending:
        cat_zh = cats.get(art.get("category", ""), {}).get("label_zh", art.get("category", ""))
        pub_hkt = pub.astimezone(HKT).strftime("%Y-%m-%d %H:%M HKT")
        pr_txt = " / ".join(art.get("priority_labels") or [])
        summary_html = (
            f"<p style='margin:6px 0 0 0;font-size:13px;color:#52514d;line-height:1.5;'>{html.escape(art['summary'])}</p>"
            if art.get("summary")
            else ""
        )
        cards.append(
            f"<div style='padding:14px 16px;border:1px solid #e1ddd2;border-left:4px solid #991b1b;border-radius:4px;margin-bottom:12px;background:#ffffff;'>"
            f"<div style='font-size:12px;margin-bottom:6px;'>"
            f"<span style='display:inline-block;background:#991b1b;color:#ffffff;font-weight:700;padding:2px 7px;border-radius:3px;margin-right:6px;'>重點 · {html.escape(pr_txt)}</span>"
            f"<span style='display:inline-block;background:#efece4;color:#161618;font-weight:600;padding:2px 7px;border-radius:3px;margin-right:6px;'>{html.escape(cat_zh)}</span>"
            f"<span style='color:#78756e;'>{html.escape(art.get('source_name', ''))} · {pub_hkt}</span>"
            f"</div>"
            f"<div style='font-size:15px;font-weight:700;line-height:1.4;'>"
            f"<a href='{html.escape(art.get('url', ''))}' style='color:#161618;text-decoration:none;'>{html.escape(art.get('title', ''))}</a>"
            f"</div>"
            f"{summary_html}"
            f"<div style='margin-top:8px;font-size:12px;'>"
            f"<a href='{html.escape(art.get('url', ''))}' style='color:#991b1b;text-decoration:underline;'>打開原文連結 →</a>"
            f"</div>"
            f"</div>"
        )

    dash_html = (
        f"<p style='margin:16px 0 0 0;font-size:13px;'><a href='{html.escape(dashboard_url)}' style='display:inline-block;background:#161618;color:#ffffff;text-decoration:none;padding:8px 16px;border-radius:4px;'>打開完整互動 Dashboard →</a></p>"
        if dashboard_url
        else ""
    )

    body_html = f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'Noto Sans TC',Arial,sans-serif;color:#161618;background:#f6f4ee;padding:24px;">
      <div style="max-width:720px;margin:0 auto;">
        <div style="background:#991b1b;color:#ffffff;padding:16px 20px;border-radius:6px 6px 0 0;">
          <div style="font-size:11px;letter-spacing:0.1em;opacity:0.9;margin-bottom:4px;">PRIORITY REGION INSTANT ALERT</div>
          <h2 style="margin:0;font-size:20px;">重點關注省份即時災情通知</h2>
        </div>
        <div style="background:#faf9f6;border:1px solid #e1ddd2;border-top:none;padding:20px;border-radius:0 0 6px 6px;">
          <p style="margin:0 0 14px 0;font-size:14px;color:#52514d;">
            系統剛剛偵測到 <strong>{html.escape(region_str)}</strong> 有 <strong>{len(pending)}</strong> 則新增天然災害相關報導：
          </p>
          {''.join(cards)}
          {dash_html}
          <p style="margin:18px 0 0 0;font-size:11.5px;color:#78756e;">
            此通知由 GitHub Actions 每小時監察排程自動發出，已發送項目不會重複通知。
          </p>
        </div>
      </div>
    </div>
    """

    recipients = [r.strip() for r in alert_to.split(",") if r.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())

    # Mark alerted only AFTER successful send
    for _, art in pending:
        alerted_ids.append(str(art["id"]))
    save_state(alerted_ids)

    print(f"Sent instant alert email ({len(pending)} articles, {region_str}) to {len(recipients)} recipient(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
