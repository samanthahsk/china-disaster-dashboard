#!/usr/bin/env python3
"""Optional daily HTML email digest sender for GitHub Actions.

Reads docs/data/news.json and sends articles published in the last 24 hours.
If SMTP secrets are not configured, exits cleanly with code 0.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "docs" / "data" / "news.json"
HKT = dt.timezone(dt.timedelta(hours=8))


def main() -> int:
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    digest_to = os.environ.get("DIGEST_TO", "").strip()
    dashboard_url = os.environ.get("DASHBOARD_URL", "").strip()

    if not all([smtp_host, smtp_user, smtp_pass, digest_to]):
        print("SMTP secrets not configured; skipping daily email digest.")
        return 0

    if not DATA_PATH.exists():
        print("No data file found; skipping.")
        return 0

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    cats = data.get("categories", {})
    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(hours=24)

    recent = []
    for art in data.get("articles", []):
        try:
            pub = dt.datetime.fromisoformat(art["published_at"].replace("Z", "+00:00"))
        except Exception:
            continue
        if pub >= cutoff:
            recent.append((pub, art))

    if not recent:
        print("No new articles in the past 24 hours; skipping email.")
        return 0

    recent.sort(key=lambda pair: (bool(pair[1].get("is_priority")), pair[0]), reverse=True)
    priority_count = sum(1 for _, a in recent if a.get("is_priority"))
    today_hkt = now.astimezone(HKT).strftime("%Y-%m-%d")

    rows = []
    for pub, art in recent:
        cat_zh = cats.get(art["category"], {}).get("label_zh", art["category"])
        pub_hkt = pub.astimezone(HKT).strftime("%m-%d %H:%M")
        pr_badge = ""
        if art.get("is_priority"):
            pr_txt = html.escape("/".join(art.get("priority_labels", [])))
            pr_badge = f"<span style='display:inline-block;background:#fef2f2;color:#991b1b;font-size:11px;font-weight:700;padding:1px 6px;border-radius:3px;margin-right:6px;'>重點·{pr_txt}</span>"
        rows.append(
            f"<tr>"
            f"<td style='padding:8px;border-bottom:1px solid #e4e2dc;white-space:nowrap;'>{html.escape(art['source_name'])}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e4e2dc;'>{pr_badge}<a href='{html.escape(art['url'])}' style='color:#18181b;text-decoration:none;font-weight:600;'>{html.escape(art['title'])}</a></td>"
            f"<td style='padding:8px;border-bottom:1px solid #e4e2dc;white-space:nowrap;'>{html.escape(cat_zh)}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e4e2dc;white-space:nowrap;'>{html.escape(art['region'].split()[0])}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e4e2dc;white-space:nowrap;color:#52525b;'>{pub_hkt}</td>"
            f"</tr>"
        )

    link_html = (
        f"<p><a href='{html.escape(dashboard_url)}' style='color:#b91c1c;'>打開完整互動 Dashboard →</a></p>"
        if dashboard_url
        else ""
    )

    body_html = f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'Noto Sans TC',Arial,sans-serif;color:#18181b;background:#f7f6f2;padding:24px;">
      <div style="max-width:760px;margin:0 auto;background:#ffffff;border:1px solid #e4e2dc;padding:24px;">
        <h2 style="margin:0 0 8px 0;">中國內地天然災害傳媒監察日報</h2>
        <p style="margin:0 0 16px 0;color:#52525b;">日期：{today_hkt}（過去 24 小時新增 <strong>{len(recent)}</strong> 則，其中重點省份 <strong>{priority_count}</strong> 則）</p>
        {link_html}
        <table style="border-collapse:collapse;width:100%;font-size:13px;">
          <thead>
            <tr style="background:#f7f6f2;text-align:left;">
              <th style="padding:8px;border-bottom:2px solid #18181b;">來源</th>
              <th style="padding:8px;border-bottom:2px solid #18181b;">標題</th>
              <th style="padding:8px;border-bottom:2px solid #18181b;">災種</th>
              <th style="padding:8px;border-bottom:2px solid #18181b;">地區</th>
              <th style="padding:8px;border-bottom:2px solid #18181b;">時間 (HKT)</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows)}
          </tbody>
        </table>
      </div>
    </div>
    """

    recipients = [r.strip() for r in digest_to.split(",") if r.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[災情監察日報] {today_hkt} - 共 {len(recent)} 則中國內地天然災害報導"
    msg["From"] = smtp_user
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_user, recipients, msg.as_string())

    print(f"Sent digest email with {len(recent)} articles to {len(recipients)} recipient(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
