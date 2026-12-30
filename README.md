# 中國內地天然災害傳媒監察儀表板（GitHub Pages + GitHub Actions）

全免費、零伺服器、零 Power Automate 煩惱：用 **GitHub Actions 每小時自動抓新聞 → 更新 `docs/data/news.json` → GitHub Pages 自動呈現互動 Dashboard**。

## 監察來源（19 個，全部實測 HTTP 200）
- **外國主要傳媒**：BBC News (Asia / Archive)、BBC 中文 (繁體)、The Guardian (China)、CNN、AP News、Reuters、Al Jazeera
- **香港主要傳媒**：SCMP (China)、RTHK 大中華 (中/英)、明報、香港01、Now 新聞、星島頭條、東網 on.cc、AM730
- **官方災害警報（交叉核對）**：聯合國／歐盟 **GDACS**、美國地質調查所 **USGS M4.5+ Earthquakes**

## 主要功能
- **重點關注地區置頂追蹤**：預設重點標記 **江西、廣州、雲南、貴州、陝西、天津**（含主要下轄城市中英繁簡詞彙），可一鍵篩選個別或全部重點地區；每日 Email 日報亦會自動將重點報導排到最頂
- **自動每小時更新**（`.github/workflows/monitor.yml` 於每小時 `:15` UTC 執行）
- **自動解碼原文直連網址**：透過純 Python 標準庫自動將 Google News RSS 轉址連結還原為 CNN／AP／Reuters／Now／東網／AM730 等媒體原文 URL（每篇文章只解碼一次，失敗時自動保留原連結不中斷）
- **趨勢圖 & 災種／地區分佈**：點擊長條或項目直接交叉篩選
- **即時搜尋 & 多維篩選**：按外國／香港／官方警報、災種、地區、時間範圍、已標記 ★ 篩選
- **一鍵匯出 CSV**：UTF-8 with BOM，Excel / Microsoft Lists 直接打開唔會亂碼
- **一鍵產生日報摘要**：選擇目前篩選 / 過去 24 小時 / 過去 7 日 / 已標記 ★，直接貼入 Outlook / Teams
- **來源健康狀態面板**：一目了然邊個傳媒 RSS 正常、抓回同命中幾多則
- **可選：每日 09:00 HKT 自動寄 Email 日報**（設定 SMTP Secrets 先會啟用，冇設定會安全跳過）

## 部署到 GitHub（約 3 分鐘）

1. **建立新的 GitHub Repo**（例如 `china-disaster-dashboard`，Public Repo 可免費無限使用 GitHub Pages 同 GitHub Actions）。
2. **將成個資料夾 push 上去**：
   ```bash
   git init
   git add .
   git commit -m "feat: initial China disaster media monitor dashboard"
   git branch -M main
   git remote add origin https://github.com/<你的用戶名>/china-disaster-dashboard.git
   git push -u origin main
   ```
3. **開啟 GitHub Actions 寫入權限**：
   - Repo → **Settings** → **Actions** → **General** → **Workflow permissions**
   - 選擇 **`Read and write permissions`** → 按 **Save**。
4. **開啟 GitHub Pages**：
   - Repo → **Settings** → **Pages** → **Build and deployment**
   - Source：`Deploy from a branch`，Branch：`main` / **`/docs`** → 按 **Save**。
   - 約 1 分鐘後，你就會見到專屬網址：`https://<你的用戶名>.github.io/china-disaster-dashboard/`。

## 自訂設定（唔使改程式）
直接喺 GitHub 網頁編輯 `scripts/config.json`：
- **加減傳媒**：喺 `sources` 改 `"enabled": false` 或加新項目。
- **加減關鍵字 / 省份**：編輯 `categories`、`regions` 或 `exclude_phrases`。

## （可選）啟用每日 09:00 HKT Email 日報
Repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret** 新增：
- `SMTP_HOST`（例如 `smtp.gmail.com`）
- `SMTP_PORT`（例如 `587`）
- `SMTP_USER`（寄件帳號）
- `SMTP_PASS`（SMTP App Password）
- `DIGEST_TO`（收件人，多個用逗號分隔）
- `DASHBOARD_URL`（你個 GitHub Pages 網址）

## 合規提示
- BBC、The Guardian、SCMP、RTHK、GDACS、USGS 為官方公開 RSS/Atom；CNN、AP、Reuters、明報、HK01、Now、星島、東網、AM730 因無公開活躍 RSS，透過 Google News RSS 搜尋補位（僅供公開資訊監察與個人／研究參考，如需商業再發佈請改用官方授權新聞 API）。
