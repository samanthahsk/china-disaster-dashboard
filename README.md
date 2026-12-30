# 中國內地天然災害傳媒監察儀表板（GitHub Pages + GitHub Actions）

全免費、零伺服器、零 Power Automate 煩惱：用 **GitHub Actions 每小時自動抓新聞 → 更新 `docs/data/news.json` → GitHub Pages 自動呈現互動 Dashboard**。

## 監察來源（19 個，全部實測 HTTP 200）
- **外國主要傳媒**：BBC News (Asia / Archive)、BBC 中文 (繁體)、The Guardian (China)、CNN、AP News、Reuters、Al Jazeera
- **香港主要傳媒**：SCMP (China)、RTHK 大中華 (中/英)、明報、香港01、Now 新聞、星島頭條、東網 on.cc、AM730
- **官方災害警報（交叉核對）**：聯合國／歐盟 **GDACS**、美國地質調查所 **USGS M4.5+ Earthquakes**

## 主要功能
- **重點關注地區置頂追蹤**：預設重點標記 **江西、廣東、雲南、貴州、陝西、天津**（含主要下轄城市中英繁簡詞彙），可一鍵篩選個別或全部重點地區；每日 Email 日報亦會自動將重點報導排到最頂
- **自動每小時更新**（`.github/workflows/monitor.yml` 於每小時 `:15` UTC 執行）
- **自動解碼原文直連網址**：透過純 Python 標準庫自動將 Google News RSS 轉址連結還原為 CNN／AP／Reuters／Now／東網／AM730 等媒體原文 URL（每篇文章只解碼一次，失敗時自動保留原連結不中斷）
- **自動讀取內文識別省份**：若外國傳媒標題只寫「China／中國內地」，會自動讀 URL slug 及內文（`<meta description>` 與正文前段）識別具體省份（如甘肅、寧夏）並補回重點地區標記（每篇只讀一次）
- **趨勢圖 & 災種／地區分佈**：點擊長條或項目直接交叉篩選
- **即時搜尋 & 多維篩選**：按外國／香港／官方警報、災種、地區、時間範圍、已標記 ★ 篩選
- **一鍵匯出 CSV**：UTF-8 with BOM，Excel / Microsoft Lists 直接打開唔會亂碼
- **一鍵產生日報摘要**：選擇目前篩選 / 過去 24 小時 / 過去 7 日 / 已標記 ★，直接貼入 Outlook / Teams
- **來源健康狀態面板**：一目了然邊個傳媒 RSS 正常、抓回同命中幾多則
- **零密碼即時通知（GitHub Issue Email）**：每次每小時掃描一偵測到 **江西／廣東／雲南／貴州／陝西／天津** 有新報導（72 小時內），會自動用內建 `GITHUB_TOKEN` 開一張 **GitHub Issue** 並 `@mention` Repo 擁有者，GitHub 會自動即時寄 Email 通知（以 `scripts/alert_state.json` 去重，唔會重複寄）
- **重點省份專屬 RSS 訂閱（`docs/data/priority.xml`）**：零密碼，直接貼入 Outlook「RSS 訂閱」或任何 RSS 閱讀器：`https://samanthahsk.github.io/china-disaster-dashboard/data/priority.xml`
- **可選：每日 09:00 HKT 自動寄 Email 日報**（如需改用 SMTP 寄信才需設定 Secrets）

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

## 接收重點省份即時通知（零密碼）

### 方法 A：GitHub Issue 自動寄 Email（已預設啟用）
- 毋須任何密碼或 SMTP 設定！只要你喺 GitHub Repo 右上角撳 **Watch → All Activity**（或保持預設 `Participating and @mentions` 並確保 GitHub **Settings → Notifications** 有開啟 Email），一有重點地區新報導就會自動收到 Email。
- 睇完可以喺 Issue 按 **Close issue** 作為跟進紀錄。

### 方法 B：Outlook / RSS 閱讀器訂閱 `priority.xml`
- 訂閱網址：`https://samanthahsk.github.io/china-disaster-dashboard/data/priority.xml`
- Outlook：在「帳號／資料夾」中的 **RSS 摘要**（RSS Feeds）按右鍵 → **新增 RSS 摘要** → 貼上上面網址即可。

## （可選）改用自訂 SMTP 寄每日日報／警報
如日後想額外經自己 SMTP 寄信（非必需），可到 Repo → **Settings** → **Secrets and variables** → **Actions** 新增：
- `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `DIGEST_TO`（及可選 `ALERT_TO`）

## 嵌入 Microsoft SharePoint（`?embed=1` 精簡模式）
喺 SharePoint 頁面新增 **`Embed`（內嵌）** Web Part（建議用 One column 單欄區塊），貼入以下代碼：
```html
<iframe src="https://samanthahsk.github.io/china-disaster-dashboard/?embed=1" width="100%" height="1200" style="border:0;" loading="lazy"></iframe>
```
若 SharePoint 提示不允許內嵌外部網站，請由 Site Owner 到 **設定 ⚙️ → Site information → View all site settings → HTML Field Security**，新增允許網域：`samanthahsk.github.io`。

## 合規提示
- BBC、The Guardian、SCMP、RTHK、GDACS、USGS 為官方公開 RSS/Atom；CNN、AP、Reuters、明報、HK01、Now、星島、東網、AM730 因無公開活躍 RSS，透過 Google News RSS 搜尋補位（僅供公開資訊監察與個人／研究參考，如需商業再發佈請改用官方授權新聞 API）。
