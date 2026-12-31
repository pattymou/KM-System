# KM 功能驗收與接續狀態

更新／實測核對：2026-12-31。**2026-12-31 Owner 真人驗收 PASS，正式凍結本輪多模態效能優化與原圖證據／原文檢視器 UX 成果，並建立最新永久保護基準（Web `592fdd69dea3aa514994d352efd444e562412a8f`＋Worker `3d6e407200ea5d9e20725d5430e11988585742dd`＋前端 `2e821b54b910866a3d26c274273859dc5b7ad07d`；新增第 10 組受保護映像 `km-protected/km-da40-web:permanent-mmvis-592fdd69` 與 2 組永久遠端 Git 標籤，完整保留既 9 組永久備份、HTML／JS、設定、零外傳政策與回退配套）。Owner 實測 CAM2301 多模態完整回答 32 秒（較原 78 秒改善約 59%）、第 8／9 頁原始圖片卡片正常呈現（`kb-nginx` 實錄 200 載入第 8 頁 259.8 KB、第 9 頁 396.1 KB 及燈箱高清 537.9 KB）、頁碼定位／圖片操作入口與延伸知識均 PASS；本輪零改碼、零重部署，保留冷載與 30 秒目標未結案技術債追蹤，接續正式上線前安全權限驗收（等待 CSIT DEV 提供合法測試帳號及環境群組樣本）。** 階段與完成條件見 [KM_ROADMAP.md](KM_ROADMAP.md)；架構、決策、私有證據對照及完整歷史見本機 [PROJECT_MEMORY.md](PROJECT_MEMORY.md)。本文件是目前進度、驗收結果及待辦的維護位置，歷史 README 或舊 Phase 紀錄不能取代本頁。

## 版本與證據範圍

| 項目 | 本次核對結果 |
|---|---|
| Repository／branch | `pattymou/KM-System`／`patty/first-task` |
| Remote | `https://github.com/pattymou/KM-System.git`；可見性 PUBLIC，發布僅含必要原碼、合成回歸及去敏文件 |
| 永久保護回退基準（已驗證可隔離還原） | • **最新首選零外傳永久保護基準（2026-12-31 Owner 多模態＋原圖證據真人 UAT PASS 凍結）**：Web `592fdd69`（`km-permanent-mmvis-web-592fdd69`／`km-protected/km-da40-web:permanent-mmvis-592fdd69`）＋Worker `3d6e4072`（`km-permanent-stage3-worker-3d6e4072`／`km-protected/km-csit-worker:permanent-stage3-3d6e4072`）＋前端 `2e821b54`（`km-permanent-mmvis-frontend-2e821b54`；完整保存 12 HTML＋4 JS＋Nginx／Compose 設定＋唯讀外傳政策 `0o400` SHA256 `60d6af29...` 與回退配套），累計 **10 組受保護映像**＋**10 組永久遠端 Git Tag**<br>• **Stage 4B／4C 核心真人驗收凍結基準（2026-12-30 Owner 真人 3 題 PASS）**：Web `28af8dd2`（`km-permanent-stage4bc-web-28af8dd2`／`km-protected/km-da40-web:permanent-stage4bc-28af8dd2`）＋Worker `3d6e4072`<br>• **Stage 3 核心最終凍結基準（2026-12-30 Owner 真人驗收全核心 PASS）**：Web `22678c94`（`km-permanent-stage3-final-web-22678c94`／`km-protected/km-da40-web:permanent-stage3-final-22678c94`）＋Worker `3d6e4072`<br>• **Stage 3 前置／問答／3C／第二階段永久基準（全部保留）**：Web `49300bfa`、Web `f5fe06db`、Web＋Worker `5c4bfb60`、Web `b41202e9`＋Worker `4e046f5d`（既有 9 組永久備份與舊版靜態檔零異動）<br>• **Layer 3（DEV 資料與設定）**：PostgreSQL `km_control`、TimescaleDB `kb_timeseries_da40`（皆經臨時隔離容器還原驗收 PASS）、Qdrant 唯讀匯出、Neo4j 邏輯匯出（實體 dump 需離線窗口，誠實標記）、Storage 與前端靜態檔 |
| 前輪文件基準 HEAD SHA | `386960cae0fe24f2f8e0c9684780d0470c0563a0`（真人驗收圖片未呈現缺陷修正） |
| **目前 DEV 3030 Web／Worker／靜態資產 Runtime SHA** | • **Web（`km-da40-web-1`，未更動）**：**`592fdd69dea3aa514994d352efd444e562412a8f`**（`km-da40-web:mmvis-592fdd69-3030`、`RestartCount=0`、外部 HTTPS `/health=200`；`KM_STAGE4_RESERVATION_LIVE=1`、`KM_STAGE4_CASE_PROGRESS_LIVE=1`、`KM_LOCAL_MULTIMODAL_OPTIMIZE=1`、`KM_LOCAL_TEXT_KEEP_ALIVE=10m`；全域 Stage 3 五開關維持 `0`＋後端試用白名單、唯讀外傳政策掛載＋離線 BGE＋本機 `qwen2.5:32b`/`gemma4:12b`）<br>• **靜態資產（`kb-nginx`，`2e821b54b910866a3d26c274273859dc5b7ad07d`）**：`knowledge-browser.0fbb8e2cff5d.js`、`zones/zone.ccab3a53cdfa.js`、`zones/zone.4ae16098d370.js`、`wifi8/wifi8.32dcfe68d764.js`＋12 頁 HTML 原子切換且 Git／Host／`kb-nginx` SHA256 全一致；舊版 `knowledge-browser.a5132fe41a65.js`／`812dbd866825.js`／`9af7f74adb76.js`、`zones/zone.17c3fabed482.js`、`wifi8/wifi8.75a7cd92f101.js` 與前版 12 HTML 備份完整保留可即時回退<br>• **Worker（`km-csit-v1-dev-worker-1`，未更動）**：**`3d6e407200ea5d9e20725d5430e11988585742dd`**（`km-csit-worker:stage3-3d6e4072-3030`、`Health=healthy`、`RestartCount=0`、`KM_STAGE3_GENERIC_REPORT_INGEST=1`、全域五開關 `0`、唯讀外傳政策掛載＋離線 BGE＋本機 `qwen2.5:32b`/`gemma4:12b`） |
| 文件版次／目前文件 Commit | 以包含本文件的實際 Git commit 為準，避免自填自指 SHA |
| 本輪變更 | 1) **修正多模態回答內容退化（`2b6e5a82`）**：保全 2026-12-31 Owner 真人任務 `93b3caf5` 查明根因為模型單段產出 4 句且前 2 句（圖 1）未附 `[S3]`，`prune()` 因門檻 `removed>=3` 未攔截而靜默刪除 50% 內容並遺留孤立「圖 2 顯示了類似的設置」；修正 [agent.py](src/zone_pages/agent.py) 優先執行具嚴格依據核對之多引用單段對齊、收緊 `prune()` 禁止刪除 `>=40%` 或孤立圖號／比較指涉，並補強精簡多模態提示要求每頁獨立成段完整呈現所有圖示。<br>2) **ACL 受保護原始圖片 API 與 AI 內嵌原始圖片證據（`2b6e5a82`＋`592fdd69`）**：[zone_routes.py](src/web_api/zone_routes.py) 新增 `/api/zones/{zone}/documents/{revision_id}/page-image`（即時 CSIT ACL 讀取前後雙重 `require`＋`revalidate`、純記憶體 `pypdfium2`＋`PIL` 繪製 PNG、`Cache-Control: no-store, private`、`X-Content-Type-Options: nosniff`、零磁碟暫存與零 Vision 呼叫）；[stage3d.py](src/zone_pages/stage3d.py) 新增 `build_visual_evidence_items()` 僅對實際引用之多模態頁面產出圖片卡片；[knowledge-browser.js](frontend/zones/src/knowledge-browser.js)（`knowledge-browser.9af7f74adb76.js`）於視覺回答內嵌延遲載入原圖卡片與 `fetch(..., {cache:'no-store'})` 放大燈箱（防 Chromium MemoryCache 於撤權後殘留舊圖）。<br>3) **原文檢視器原圖預覽、單頁隔離與 `asset://` 隱藏**：[zone_routes.py](src/web_api/zone_routes.py) 強化 `zone_document_chunks(?page=N)` 依顯式頁碼標記切片、隱藏內部 `document_intelligence` 與所有 `asset://`／切斷路徑殘段、分離 `raw_text` 與 `ai_visual_descriptions`、不可分割跨頁段明標實際頁碼；[knowledge_browse.py](src/web_api/knowledge_browse.py) 與前端檢視器於上方呈現原始頁面預覽圖，下方清楚區分原文／OCR 與 AI 視覺描述。 |

```bash
git log -1 --format=%H -- KM_QA_STATUS.md
git rev-parse HEAD
git ls-remote origin refs/heads/patty/first-task
```

提交後以實際 HEAD、上列遠端 ref 及最終交付對帳。之後新工作階段必須重新核對；此頁是註明日期的觀測，不是永久即時狀態。完整部署及本機證據位置只在本機記憶維護，不發佈主機路徑、身分或原始日誌。

## 統一狀態與驗收層級

PASS＝在列明範圍實際驗證通過；PARTIAL＝部分通過或證據不完整；FAIL＝已重現不符預期；BLOCKED＝缺合法授權／必要外部條件；NOT_RUN＝未執行。部署完成、離線測試、內部模型問答及真人操作是不同範圍，不能互相代替。

| 驗收層級 | 狀態 | 已知證據與限制 |
|---|---|---|
| 離線單元／固定回歸 | PARTIAL | 本輪 `b41202e9` 工作樹 35 個無阻擋 `knowledge_access` 套件 **458/458 PASS**（含 `test_central_only` 27/27、`test_central_access` 8/8、`test_streaming_safety` 14/14）、不可變候選映像 `--network none --read-only` 21 個 Web 適用套件 **304/304 PASS**；其餘 12 個套件逐一核對皆為主機 venv 缺 `jsonschema`/`psycopg`（4 套件＋3 方法）或既有歷史預中央授權／退役 `zones-mock` 漂移（8 套件），無產品退化；Chromium Playwright 3 套現行腳本（[streaming_display.cjs](tests/frontend/streaming_display.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)）全數 PASS（3 套歷史舊斷言腳本零 JS `pageerror`） |
| 內部真實 RAG／模型／來源 | PARTIAL | 本輪於 `b41202e9` 不可變候選映像完成真實 Chromium＋實裝靜態前端＋真實 FastAPI／Qdrant／Neo4j／TimescaleDB／CSIT ACL／Sub2API／`knowledge_browse.router` 九大情境整合回歸 **PASS**（零 JS `pageerror`）：包含企業檢索＋真實 `開啟原文` 三支 API 全 HTTP 200 顯示標題與 `來源段落`、同分頁企業轉 `EN-DC` 一般知識串流（首次 DOM 輸出 **4.05s**、71 階段漸進更新、153 `delta`、「知識來源：AI 一般知識」、0 企業污染且真實模型產出 **3 項**一般延伸建議）、產品比較（39.99s、10/10 事實、9/9 數值、0 旗標、0 `/events`）、點選真實延伸按鈕續問（10.38s、10/10 事實、沿用 12/24 實證）與跨專區取消 404／`reset`/`done`；**仍屬內部授權瀏覽器 E2E，非真人 UI 驗收** |
| 真人登入 UI | PARTIAL（**2026-12-28 `b41202e9` 問答核心驗收 PASS 並凍結**） | Owner 於 `b41202e9` 實測：`EN-DC` 一般知識（24s）逐步串流／來源標示／3 項延伸知識 **PASS**；點擊「EN-DC 與 5G SA」延伸知識（20s）完整回答／表格／延伸知識 **PASS**；併用 12/24 `38b4a708` 產品比較與多輪追問 PASS，**凍結第二階段問答核心**。多輪追問未逐步輸出列後續 UX 優化（非第三階段阻擋項）；尚保留跨帳號／撤權與原始報告／原文下載 UI 待辦 |
| 跨帳號／跨角色／跨部門及實際撤權 | BLOCKED | 離線單元與負向隔離證據齊備，但欠缺合法多角色／多部門真人測試帳號、登入 Session 與即時停用／撤權聯測窗口，明確列為外部待辦 |
| 已部署修正的完整新版題庫 | PARTIAL | 本輪最終 131 項針對性回歸與五項保存答案／負向重檢；沿用先前完整鏈與未受影響案例，不代表整組十三類最新版本皆已重驗 |
| 原始產品附件比較 | BLOCKED | 既有內部驗收身分被來源部門 ACL 拒絕；不能把可讀指南數值當兩份產品原件驗證 |

固定情境定義：[十三類題庫及保留題](tests/fixtures/qa_regression.json)、[驗收方法](tests/fixtures/QA_REGRESSION.md)、[既有工具](tools/km_qa_regression.py)。沿既有測試架構及內部合法機制驗證；工具的 `authorized_ui` 只接受實際 UI 紀錄，本輪內部 RAG 沒有灌入該模式。

## 2026-12-31 多模態真人驗收完成與最新永久基準凍結（目前優先；Web `592fdd69`＋Worker `3d6e4072`＋前端 `2e821b54`，零改碼、零重部署）

證據 ID：`KM-QA-20261231-MMVIS-UAT-PASS-FROZEN`。2026-12-31 Owner 於主 DEV 3030 真人 UI 驗收 **PASS**，正式凍結本輪多模態效能優化與原圖證據／原文檢視器 UX 成果，建立第 10 組永久保護映像與配套永久回退包（保留全部既 9 組永久備份），並轉入正式上線前安全權限驗收等待閘門。

| 項目 | 狀態 | 實測證據與追蹤界線 |
|---|---|---|
| **1. Owner 2026-12-31 真人 UI 驗收結果** | **PASS（核心與 UX 成果正式凍結）** | • CAM2301 多模態回答完整（圖 1／圖 2／DUT 正背面），實測 **32 秒**（較原 78 秒改善約 59%）。<br>• 重整載入 `zone.ccab3a53cdfa.js`＋`knowledge-browser.0fbb8e2cff5d.js` 後，第 8、9 頁原始圖片卡片正常呈現（`kb-nginx` 真實存取紀錄：`page=8&width=960` HTTP `200` 259,839B、`page=9&width=960` HTTP `200` 396,135B、燈箱 `page=8&width=1600` HTTP `200` 537,895B）。<br>• 頁碼定位、圖片操作入口（放大檢視／開啟原文）與延伸知識均 PASS。 |
| **2. 最新永久保護基準與完整回退配套** | **PASS（10/10 映像＋10/10 標籤）** | • 新增永久映像 `km-protected/km-da40-web:permanent-mmvis-592fdd69`（配對既有 `km-protected/km-csit-worker:permanent-stage3-3d6e4072`），累計 **10 組受保護映像**（既 9 組完好無損）。<br>• 推送永久遠端 Git 標籤：`km-permanent-mmvis-web-592fdd69`（`592fdd69`）與 `km-permanent-mmvis-frontend-2e821b54`（`2e821b54`），累計 **10 組永久標籤**。<br>• 本機私密回退包完整保存 12 HTML、4 支新版 JS（含 `SHA256SUMS.txt`）、`nginx.runtime.conf`、Compose overlay、唯讀零外傳政策（`0o400`、SHA256 `60d6af29...`）、去敏容器規格與回退程序。 |
| **3. 保留追蹤之未結案技術債與上線前 Gate** | **TRACKED／BLOCKED（待外部提供）** | • **保留技術債（不阻擋本輪凍結）**：本機多模態冷載逾 30 秒與 30 秒效能目標持續列管；Excel 內嵌向量圖支援。<br>• **下一階段（正式上線前安全權限驗收）**：等待 CSIT DEV 提供合法測試身分（`RdApplicant` 跨兩部門、異部門 `CsitStaff`、一次性停用／即時撤權帳號）及含多台設備之環境群組樣本；本輪不自建帳號、不動 CSIT／Production／Shared Identity。 |

## 2026-12-31 真人驗收圖片未呈現缺陷修正（前輪保留，靜態 `2e821b54` 已原子部署）

證據 ID：`KM-QA-20261231-VISUAL-UI-FIX`。針對 2026-12-31 Owner 真人 32 秒驗收（Task `0fa4d8e8-88b5-4bd8-9e6c-7b7fa4246b23`：耗時 32 秒、圖 1／圖 2／DUT／頁碼引用／延伸知識全 PASS，但產品驗證助理對話畫面未顯示原始圖片卡片）完成全鏈路追查、最小前端修正與主 DEV 3030 原子部署（零修改後端／模型／Prompt／效能／引用修訂／已通過回答內容）。

| 查核與驗證項目 | 狀態 | 實測證據與根因說明 |
|---|---|---|
| **1. 後端 `visual_evidence` 產出與 API 序列化查核** | **PASS（後端無遺失）** | 保全 Owner 真人任務 `0fa4d8e8`（`02:35:27 UTC`）：Redis 結果已完整產出 2 筆 `visual_evidence`（`S3` 第 8 頁、`S2` 第 9 頁）；`zone_result()` 輸出 UTF-8 精簡 JSON 為 **10,837 bytes**（不含 `visual_evidence` 為 9,099 bytes），與 `kb-nginx` 實錄 `GET /api/zones/csit/agent/0fa4d8e8-... 200 10837` 精確相符。 |
| **2. 實際根因定位（3 項前端缺口）** | **已實證並修復** | ① **主因（舊分頁漏檢共享腳本更新）**：`kb-nginx` 實錄證實 Owner 分頁開於 `02:23:12 UTC`（早於 `02:25:35` 部署），載入舊版 `knowledge-browser.812dbd866825.js`（無 `answerVisuals()`）；雖分頁於 `02:35:18` 執行 `checkForUpdate()` 取得最新 `/zones/csit/` HTML，但 `zone.17c3fabed482.js` 僅比對 `(?:wifi8|zone).[0-9a-f]{12}.js` 而忽略 `knowledge-browser.*.js`，未跳出更新橫幅。<br>② **次因（`loading="lazy"` 延遲觸發）**：即使 `02:43:17` 自動重登載入新 JS 並還原 `0fa4d8e8`，原圖採 `loading="lazy"` 在折線下／背景分頁延後不發 `/page-image` 請求。<br>③ **錯誤呈現缺口**：`.qa-visual-card img{display:block}` 覆蓋 `[hidden]` 屬性且缺載入提示與重試按鈕。 |
| **3. 最小前端修復與部署對帳（`2e821b54`）** | **PASS（SHA256 全一致）** | 更新 `knowledge-browser.0fbb8e2cff5d.js`、`zones/zone.ccab3a53cdfa.js`、`zones/zone.4ae16098d370.js`、`wifi8/wifi8.32dcfe68d764.js` 與 12 HTML（Git == Host == `kb-nginx` SHA256 全一致）；舊版 5 支 JS 與前版 12 HTML 備份完整保留；外部 HTTPS `/health=200`、未登入 `/zones/csit/` `302`、未登入 `/page-image` `401`、Web `592fdd69`／Worker `3d6e4072` `RestartCount=0`、**9/9 永久保護映像**完好。 |
| **4. 實境已部署 `/zones/csit/#/ai` Chromium 6/6 與真實 PNG 截圖驗證** | **PASS（待 Owner 頁面重整確認）** | • 已部署靜態根目錄 Chromium Playwright **6/6 PASS**（新增 [csit_visual_chat_e2e.cjs](tests/frontend/csit_visual_chat_e2e.cjs)＋既 5 套）。<br>• 以實際部署 `/zones/csit/` 前端＋保全 `0fa4d8e8` 真實回答＋活體 `km-da40-web-1` `pypdfium2` 產出之 CAM2301 第 8／9 頁真實 PNG 驗證：回答下方立即出現 2 張原圖卡片（`960×1358`、`loading="eager"`、0 `pageerror`），「放大檢視」開啟 `1600×2263` 燈箱、「開啟原文（第 8 頁）」開啟原圖預覽檢視器；亦驗證舊分頁 `zone.17c3fabed482.js` 面對新部署立即顯示「本專區已更新，請重新整理以使用最新版本。」橫幅。Owner 真人 OIDC 分頁因不代登亦不繞過權限，請於既有瀏覽器按橫幅「重新整理」即可直接看到原圖卡片。 |

## 2026-12-31 多模態內容完整性與原始圖片證據呈現收尾（前輪保留，Web `592fdd69`）

證據 ID：`KM-QA-20261231-MULTIMODAL-VISUAL-CLOSEOUT`。針對 Owner 2026-12-31 真人驗收（`93b3caf5`，UI 38 秒、較原 78 秒改善約 51%）回報之四項問題完成根因修補、ACL 保護原始圖片預覽 API、AI 回答內嵌原圖證據、原文檢視器原圖預覽＋單頁切片與實境 Chromium 5/5 驗收，並完成主 DEV 3030 受控部署。本輪後停止多模態效能與 UX 優化（保留 38 秒改善與 30 秒目標未結案追蹤），轉入正式上線前真人權限驗收。

| 項目 | 狀態 | 實測證據與安全界線 |
|---|---|---|
| **1. 回答內容退化根因與完整恢復（CAM2301 第 8／9 頁活體實測）** | **PASS（1 次呼叫、零退化）** | 保全 `93b3caf5` 證實原稿完整但 `prune()` 刪除前 2/4 句（圖 1）。修補後於活體 `km-da40-web-1`（`592fdd69`，本機 `qwen2.5:32b`、`0` 外呼、`0` 查詢期 Vision）實測：**`34.1s`**、`1` 次呼叫、`repair_status=not_needed`、`grounding_status=source_referenced`（`8/8` 句、`6/6` 值），完整包含 **圖 1（控制電腦、Amarisoft 基站、DUT、客戶端電腦與以太網／無線連接）**、**圖 2（SA 獨立模式 vs LTE）**、**第 9 頁 DUT 正背面與白色圓柱多天線／藍色泡沫測試室**、`visual_evidence`（第 8／9 頁對應 `[S3]`/`[S2]`）與 3 項延伸知識；另含回歸單元測試重現 `93b3caf5` 單段多引用樣本 PASS。 |
| **2. ACL 受保護原始圖片 API（`/page-image`）與安全門檻** | **PASS（實境 API＋安全負向全過）** | • 授權活體 CAM2301：`page=8&width=960`（`960×1358`、`259.8 KB` PNG）、`page=9&width=1600`（`1600×2263`、`892.3 KB` PNG），均回 `image/png`、`Cache-Control: no-store, private`、`X-Content-Type-Options: nosniff`，純記憶體 `pypdfium2` 繪製、0 公開靜態路徑、0 Vision 呼叫。<br>• 邊界與負向：不存在頁 `page=99` → `404`；非 PDF Excel（`RTM4100AH`）→ `404`；異部門 `OtherDept-NegativeTest` → `404` 拒絕；未授權／未知主體 → `AccessDenied` 拒絕；前端燈箱採 `fetch(..., {credentials:'same-origin', cache:'no-store'})`＋Blob URL 卸載，確保撤權後絕不命中瀏覽器 MemoryCache。 |
| **3. 原文檢視器單頁隔離、原圖預覽與 `asset://` 清除** | **PASS（活體＋實境 Chromium）** | 活體 `zone_document_chunks(?page=8)` 與 `?page=9` 均回 `page_preview`、**`zero_asset_uri=true`**（含清除 `document_intelligence` 與切斷殘段）、**`zero_other_page_bleed=true`**（無第 4 頁 `Sandra Cai`、第 7 頁 `XLB Test Card` 或第 11 頁混入），並清楚分離 `raw_text`（原文／OCR）與 `ai_visual_descriptions`（AI 視覺描述，非原文實測值）。 |
| **4. 實境已部署靜態資產 Chromium Playwright 5/5 與全回歸** | **PASS** | • 已部署根目錄 Chromium Playwright **5/5 PASS**：[source_page_jump.cjs](tests/frontend/source_page_jump.cjs) 驗證 AI 回答內嵌原圖卡片（2 張 `naturalWidth>0`）、一般知識不插圖、點擊「放大檢視」開啟 `no-store` 高清燈箱、點擊「開啟原文（第 8 頁）」顯示上方原圖預覽＋原文／AI 描述分區＋零 `asset://`＋頁碼切換（第 9 頁／檢視全文／PDF `#page=N`／下載／第 99 頁缺頁提示）＋撤權 `403` 同時阻擋檢視器與燈箱；既有 4 套全過。<br>• 不可變 Web 離線 `web22=313`＋`stage3_mmvis_egress=49`（4 略過，`pypdfium2=ok`）PASS；未動 Worker `24`（8 略過）PASS；活體非退化 Stage 4B `FSW`（`3.28s`/`0` LLM/`0` 圖）、4C `VA-20261229-000034`（`4.24s`/`0` LLM/`0` 圖）、Stage 3 Excel（`10.06s`/`0` LLM/`0` 圖）全 PASS；外部 `/health=200`、88 非目標容器、**9/9 永久保護映像**完整保留。 |

## 2026-12-31 多模態本機推論效能優化與原文檢視器自動跳頁 UX（前輪保留，Web `55e08ed0`＋靜態 `knowledge-browser.812dbd866825.js`）

證據 ID：`KM-QA-20261231-MULTIMODAL-PERF-AND-VIEWER-UX`。本輪處理選項 B 兩項延期技術債，不動 Stage 2／3／4A–4C 已凍結核心邏輯、不動 Worker `3d6e4072`、不替換線上 `qwen2.5:32b`、不放寬引用驗證、不對特定產品或檔名硬編碼、不動 CSIT／Production／Shared Identity 與 9/9 永久保護映像；兩項變更皆具獨立回退機制（環境開關與保留舊版靜態檔）。

| 項目 | 狀態 | 實測證據與誠實限制 |
|---|---|---|
| **1. 多模態本機推論配對實測（活體 `km-da40-web-1`＋真實 `qwen2.5:32b`、`0` 外呼、`0` 查詢期 Vision）** | **PARTIAL（熱態 <30s PASS；冷載／2 次修補仍逾 30s，技術債持續列管）** | • **改善前真人基準**（`d3045f6a`，`28af8dd2`）：UI **78.0s**（引擎 76.1s：`qwen2.5:32b` 2 次呼叫 44.14s＋24.98s、`keep_alive=60s`）。<br>• **CAM2301 熱態 #1（`opt=1`）**：**`27.13s`**、`1` 次呼叫、`repair=not_needed`、`source_referenced`（**<30s PASS**）。<br>• **CAM2301 熱態 #2（`opt=1`）**：**`26.45s`**、`1` 次呼叫、`repair=aligned_deterministic`（零模型段落引用對齊並重過完整 `citation_check`）、`source_referenced`（**<30s PASS**）。熱態平均 **`26.79s`**（較原引擎基準降 **-64.8%**）。<br>• **CAM2301 熱態開關關閉對照（`opt=0`）**：**`43.42s`**、`1` 次呼叫（證實 `-16.63s` 來自通用精簡與確定性定位，且可由 `KM_LOCAL_MULTIMODAL_OPTIMIZE=0` 即時回退）。<br>• **CAM2301 冷載（強制卸載後 `opt=1`）**：**`66.39s`**、`2` 次呼叫（`repair=corrected`）——誠實揭露：32B 權重冷載約 15–18s 且遇不可對齊修補時仍逾 30s；已調高 `KM_LOCAL_TEXT_KEEP_ALIVE=10m` 減少日常冷載，但未宣告 100% 結案。<br>• **合成多模態樣本（`SYNTH-TR-X900-V1.pdf` 第 8／9 頁，熱態 `qwen2.5:32b`）**：**`17.88s`**、`1` 次呼叫、`repair=not_needed`、`source_referenced`、`0` 缺值（證實跨文件通用、無硬編碼）。 |
| **2. 隔離唯讀模型比較（`qwen2.5:14b`，未替換線上設定）** | **唯讀參考完成** | 以同一份 711-token 精簡多模態 Prompt 直接隔離實測本機 `qwen2.5:14b`（測畢立即卸載、未改任何線上設定）：冷載 **`12.83s`**（load 4.49s＋eval 7.90s、`169 tok`、`source_referenced`）、熱態 **`9.02s`**（load 0.12s＋eval 8.84s、`190 tok`、`source_referenced`），推估含檢索與 ACL 端到端約 `15–19s`（冷熱皆 <30s）；是否於後續核准多模態路由採用留待 Owner 決策。 |
| **3. 原文檢視器自動跳頁 UX（`?page=N`＋多頁切換＋同源內嵌 PDF `#page=N`）** | **自動化＋實境 API＋實境 Chromium PASS（待 Owner 單題 UI 確認）** | • **實境已部署靜態資產 Chromium Playwright 5/5 PASS**：新增 [source_page_jump.cjs](tests/frontend/source_page_jump.cjs) 實測點擊「開啟原文（第 8 頁）」自動跳轉 `?page=8` 並高亮第 8 頁段落、切換「第 9 頁」請求 `?page=9`、切換「檢視全文」、內嵌 PDF `?inline=1#page=N`、跳頁至不存在第 `99` 頁誠實顯示缺頁提示、即時撤權 `403` Fail-Closed 零外洩；既有 4 套（[streaming_display.cjs](tests/frontend/streaming_display.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)、[equipment_search.cjs](tests/frontend/equipment_search.cjs)）全過。<br>• **活體 DEV Web API 實測 PASS**：`source_document?page=8`（`viewer_page=8`、`full_chunks_url`）、`chunks?page=8`/`9`（`page_matched=True`）、`?page=99`（`page_matched=False`）、`/download?inline=1`（`200`、`application/pdf`、`inline`、`no-store`、`%PDF-`）、預設 `/download`（`attachment`）、未授權身分 Fail-Closed 拒答。 |
| **4. 不可變映像離線保護網、防退化與永久備份** | **PASS** | 不可變 Web 映像 `--network none --read-only`：`web22=313/313`＋`stage3_mmux_egress=47/47`（4 略過，含 [test_multimodal_perf_and_viewer.py](tests/document_understanding/test_multimodal_perf_and_viewer.py) 正負向與防 XSS 測試）；未動 Worker `24/24`（8 略過）；活體非退化：Stage 4B `FSW`（`3.59s`/`0` LLM）、Stage 4C `VA-20261229-000034`（`3.77s`/`0` LLM）、Stage 3 Excel `RTM4100AH`（`12.32s`/`0` LLM/`2` 延伸）全 PASS；外部 `/health=200`、`RestartCount=0`、88 非目標容器未動、**9/9 永久保護映像**完整保留。 |
| **5. 正式上線前安全權限驗收唯讀盤點** | **盤點完成（BLOCKED，待外部測試身分與資料備齊）** | 唯讀核實 `km-control-3030` `km_external_identities` 目前僅 1 組已綁定中央帳號（`DEV Test` `CsitStaff/Admin`）；正式上線前仍需準備：① `RdApplicant` 中央 OIDC 測試帳號（建議跨兩部門 RD-A／RD-B）；② 第二組異部門 `CsitStaff` 測試帳號（如 `DA40`）；③ 一次性停用／即時撤權測試帳號；④ CSIT DEV 至少 1 組含多台（含 1 台不可借／占用中）設備之 `EquipmentGroup` 樣本。本輪未自建帳號或改動 CSIT 資料。 |

## 2026-12-30 Stage 4B／4C 真人驗收收尾凍結與 Stage 4D／4E 唯讀盤點（前輪保留，Web `28af8dd2`／Worker `3d6e4072` 零異動）

證據 ID：`KM-QA-20261230-STAGE4BC-UAT-CLOSED-4DE-INVENTORY`。本輪零程式／Prompt／模型／前端／API／索引異動、未重新部署；保全 Owner 真人驗收紀錄、建立成對永久保護基準並凍結 Stage 4B／4C 已支援核心，同步完成 Stage 4D（產品認證進度）與 Stage 4E（Confluence／Jira／TestRail）唯讀盤點與依賴規劃，停於下一步核准點。

| 項目 | 狀態 | 實測證據與追蹤界線 |
|---|---|---|
| **1. Owner 2026-12-30 Stage 4B／4C 真人 UI 驗收（3 題）** | **PASS（已支援核心凍結；整體 Stage 4 維持 PARTIAL）** | • FSW 明天下午預約空檔（Task `8ed8205c`，worker 2.97s／UI ~5s，`0` LLM）：正確顯示 `2026/12/31 13:00–18:00` 共 5 小時。<br>• CMW500 明天可否預約（Task `1c1c874c`，worker 3.16s／UI ~5s，`0` LLM）：正確判定逾期未歸還、`UnableToConfirm` 並區分保管人與實際借用人。<br>• `VA-20261229-000034` 驗證案件進度（Task `9fbf9a52`，worker 3.04s／UI ~5s，`0` LLM）：正確顯示已受理、執行中、0/1、0%、`2027-01-05` 與任務明細。<br>Owner 接受目前效能與呈現方式，不再修改已驗收功能；保留環境群組實境樣本（DEV 0 筆）、4A 維修／校驗狀態、跨角色及撤權真人驗收為未完成項，不宣告全面 PASS。 |
| **2. 成對永久保護基準（Web `28af8dd2`＋Worker `3d6e4072`）** | **PASS（9/9 受保護映像）** | 新增 `km-protected/km-da40-web:permanent-stage4bc-28af8dd2`（配對 `permanent-stage3-3d6e4072`）與已推送遠端之 Git 標籤 `km-permanent-stage4bc-web-28af8dd2`；保留前 8 組永久保護映像；核對外傳政策（`0o400`、SHA256 `60d6af29...`）與 14/14 前端靜態檔完好無損。 |
| **3. Stage 4D 產品認證進度唯讀盤點** | **BLOCKED（確認無權威來源，維持誠實拒答）** | 核實 CSIT `4bc78066` 無任何產品認證申請／進度實體或 API（`Certification*Tests.cs` 僅測報告上傳主管審核），且 CSIT 契約明文確認無認證來源模型；嚴格區分驗證進度（4C）、認證進度（4D）與歷史測試報告／認證文件，維持 `capability_unavailable`／`KM_CERTIFICATION_AUTHORITY_UNAVAILABLE`，不另建認證管理系統、不捏造進度。 |
| **4. Stage 4E 企業知識來源唯讀盤點（Confluence 優先，其次 Jira／TestRail）** | **盤點完成（待 Owner 提供實例與授權條件）** | 既有資產：[km_control.py](src/km_control.py) `km_source_credentials`（X25519+AES-GCM 個人憑證封裝，目前 0 筆）、[cross_search_bridge.py](src/web_api/cross_search_bridge.py) 與測試容器 `km-cross-api-test` query-through 連接器（Confluence CQL／Jira JQL／TestRail API v2，目前僅啟用 `km`，未設定外部 URL）。必要補齊：對齊中央 KM Access 與 `RdApplicant` 隔離、全面納入 [egress_governance.py](src/egress_governance.py) `local_only` 全本機零外傳、取得目標實例類型（Server/DC vs Cloud）／HTTPS URL／允許 Space／核准憑證政策後，依 4E-1（Confluence 個人權限即時查詢）→ 4E-2（核准共享空間受控編譯入庫）→ 4E-3（Jira／TestRail 即時查詢）推進。 |
| **5. 未結案技術債與正式上線前 Gate（持續列管）** | **TRACKED** | ① **多模態分析真人耗時 78 秒，後續優化目標 30 秒內**；② 原文自動跳頁 UX（`?page=N`）；③ Excel 內嵌向量架構圖支援；④ 真實跨帳號、跨角色（含 `RdApplicant`）及停用撤權真人驗收（正式上線前必要 Gate）；⑤ 4A 維修／校驗狀態及 4B 實際環境群組資料驗收限制（DEV 目前 0 筆環境）。 |

## 2026-12-30 Stage 4B／4C 權威業務 API 介接、受控部署與真實 CSIT `7444` 活體聯測（前輪保留，Web `28af8dd2`／Worker `3d6e4072`）

證據 ID：`KM-QA-20261230-STAGE4BC-LIVE-INTEGRATION`。對齊 CSIT 正式交付 `4bc780668e1ac136640346d9f93b9aedc52fdf8b`（`dev-ready-20261230062456-4bc78066`），完成 KM Stage 4B／4C 權威介接、不可變 Web 映像驗證、Web-only `Pipeline.deploy` 受控部署（DEV 啟用 `KM_STAGE4_RESERVATION_LIVE=1`、`KM_STAGE4_CASE_PROGRESS_LIVE=1`）與 22 項真實 CSIT `7444` 活體全路徑聯測（全部 `0` 模型呼叫、0.01s–0.56s）。現停於 Stage 4B／4C 真人驗收閘門，不啟動 4D／4E。

| 項目 | 狀態 | 實測證據與誠實限制 |
|---|---|---|
| **1. Stage 4B 活體設備預約空檔（真實 CSIT `7444`）** | **PASS（`0` 模型呼叫）** | • `DEV-KM-FSW-20261209`（明天下午 `2026/12/31 13:00–18:00`）：**0.56s**，`Available`、`Confirmed`、保管人 `Team Lead DEV`、`Idle`。<br>• `DEV-KM-VNA-20261209`（下週 `2027/01/04–01/11`）：**0.26s**，`Available`、`168 小時`、保管人 `Development Admin`。<br>• `DEV-KM-APTEST-20261209`（`2026/12/31 09:00–17:00`）：**0.21s**，`Available`、`8 小時`。<br>• `DEV-KM-CMW500-20261209`（明天，逾期未歸還）：**0.20s**，`UnableToConfirm`（`isReservable=null`），嚴格 Fail-Closed 不宣稱可預約，明確區分保管人 `Development Admin`、使用中【逾期未歸還】與實際借用人 `Staff DEV`（`RSV-20261209-000019`）。<br>• 負向與邊界：查無設備 404（**0.24s** `empty`）、缺時間條件（**0.10s** `clarification`）、超過 31 天窗（**0.10s** `clarification`）、`RdApplicant` 拒絕（**0.01s** `denied`）、強制 503 Fail-Closed（**0.14s** `source_unavailable`，零 RAG 回退）。 |
| **2. Stage 4B 活體測試環境查詢（真實 CSIT `7444`）** | **空清單 PASS／實境衝突樣本 BLOCKED** | `目前有哪些測試環境可以預約？`（**0.15s**）與 `測試環境 RF-A 明天有沒有預約空檔？`（**0.15s**）實測真實 CSIT `200 items=[]`（目前 DEV 環境群組為 0 筆），誠實回傳 `empty`（0 筆），`model_calls=0`；環境衝突／`NotReady`／成員截斷已通過離線契約測試，實際環境群組衝突聯測列待辦（不虛報 PASS、不自建 CSIT 資料）。 |
| **3. Stage 4C 活體驗證申請與案件進度（真實 CSIT `7444`）** | **PASS（`0` 模型呼叫）** | • `VA-20261229-000034`（**0.16s**）與 `VA-20261229-000035`（**0.16s**）：`Accepted`、已建案 `Open`、`0/1`、`0%`、`2027-01-05` 與任務明細完整呈現。<br>• `VA-DEMO-20261125-12`（**0.16s**，已受理無任務）：明確顯示 `0/0`、`權威進度比例：尚無／null，非 0%`，絕不顯示 `0%`。<br>• `VA-20261103-000030`（**0.18s**，未受理 `Submitted`）：明確顯示「尚未建立執行案件（無任務與進度比例，非 0%）」。<br>• `VA-20261104-000032`（**0.15s**，他人草稿）：真實 CSIT 回 `404 application_not_found`，KM 誠實回 `empty` 且零 RAG 推估。<br>• 依產品型號搜尋 `CAM2301-RoHS-QGZ`（**0.24s** 自動展開 `VA-20261229-000034`）、依狀態搜尋未受理案件（**0.20s** 列出 7 筆含 `VA-20261103-000030`）、強制 503 Fail-Closed（**0.11s**）。 |
| **4. 隔離、防退化回歸與永久備份保護** | **PASS** | 認證進度維持 `capability_unavailable`（**0.08s**，不與 4C 混淆）；Stage 4A 活體非退化（單台 `0.34s`、多台 `0.23s`、`0` LLM）；Stage 3 Excel 結構化活體非退化（`9.56s`、`local_only=true`、`source_referenced`、`0` LLM、2 延伸）；不可變 Web 離線 `web22=313/313`＋`stage3_conv_and_egress=44/44`（4 略過）；未動 Worker `24/24`（8 略過）；Playwright **4/4 PASS**；外部 `/health=200`、88 非目標容器、14/14 靜態檔與 **8/8 永久保護映像**完整無損。 |
| **5. 未結案技術債與誠實限制（持續列管）** | **TRACKED** | ① **多模態分析真人耗時 78 秒，後續優化目標 30 秒內**；② 原文自動跳頁 UX（`?page=N`）；③ Excel 內嵌向量架構圖支援；④ 真實跨帳號、跨角色（含 `RdApplicant`）及停用撤權驗收（仍為正式上線前必要 Gate）；⑤ 4A 維修／校驗狀態（`/live-status` 契約邊界）及 4B 實際環境群組資料驗收限制（DEV 目前 0 筆環境）。 |

## 2026-12-30 Stage 4A 設備即時狀態實境驗收、精確編號補查部署與 Stage 4B／4C 唯讀盤點（前輪保留，Web `ceacf17c`／Worker `3d6e4072`）

證據 ID：`KM-QA-20261230-STAGE4A-LIVE-AND-4BC-INVENTORY`。本輪完成 Stage 4A 真實 CSIT DEV `7444`＋KM 主 DEV 3030 完整 Web 路徑實境驗收，修補精確設備編號查無之實證缺陷（僅改 [csit_access.py](src/csit_access.py)、[tools.py](src/zone_pages/tools.py) 與 [test_equipment_search.py](tests/knowledge_access/test_equipment_search.py)，零動 Stage 2/3 核心），透過不可變映像與 Web-only `Pipeline.deploy` 部署至主 DEV 3030（`ceacf17c`、`rollback: false`），並完成 `pattymou/CSIT-System` 唯讀盤點與 Stage 4B／4C 介接開發規格交付（未動 CSIT／Production／Shared Identity／8 組永久備份）。

| 項目 | 狀態 | 實測證據與誠實限制 |
|---|---|---|
| **1. 名稱／型號／精確編號、單多台、台北時間與 `0` 模型呼叫** | **PASS（實境 Web 完整路徑 `ceacf17c`）** | • 精確編號未使用（`DEV-KM-APTEST-20261209`）：**0.63s**（引擎 322ms）、`AP Test（AP-1）：未使用；借用至：—；保管人：Team Lead DEV`、`Asia/Taipei`、`model_calls=0`、`generation_status=not_requested`。<br>• 精確編號逾期未還（`DEV-KM-CMW500-20261209`）：**0.21s**（引擎 180ms）、`CMW500（CMW500）：使用中（逾期未還）；借用至：2026/12/10 12:00`（與 CSIT UTC `2026-12-10T04:00:00+00:00` 精確一致）、`model_calls=0`。<br>• 多設備查詢（`CMW500 和 AP Test`）：**0.25s**（引擎 225ms），輸出合併 Markdown 表格、`model_calls=0`。<br>• 查無編號（`NONEXISTENT-EQ-99999`）：**0.25s**，走明確 `KM_EQUIPMENT_NOT_FOUND` 回 `empty`、`citations=[]`、零歷史文件回退、`model_calls=0`。<br>• 實境 REST 路由：未登入 `/api/equipment/search` 回 `HTTP 401` Fail-Closed；授權實測 `/api/equipment/search?q=CMW500` 與 `/api/equipment/status?query=DEV-KM-CMW500-20261209` 均回 `HTTP 200` 與完整 7 欄（`equipment_id`/`name`/`model`/`in_use`/`custodian`/`checked_at`/`borrowed_until`）。 |
| **2. 設備狀態涵蓋範圍（未使用／借用中／逾期未還 vs 維修／校驗中）** | **PARTIAL（契約邊界誠實列記）** | 實境已驗證「未使用」、「使用中（逾期未還）」與實境 CSIT 缺保管人 503 不可確認（`SYNTH-EQ-DEV-ISO-001`，0.23s）；唯讀查核 CSIT `KmEquipmentLiveStatusService.cs` 確認現行 `/live-status` 僅由 `ReservationStatus.Borrowed` 產出 `isInUse`，**尚未輸出 `Apparatus.ReservationStatus`（`校驗中`/`異常維修中`/`不可借用`/`採購中`）**，已誠實記錄並納入 Stage 4B CSIT API 規格擴充。 |
| **3. 權威 503 Fail-Closed（禁止回退歷史文件）** | **PASS（實境＋強制故障）** | 真實 CSIT 503（`SYNTH-EQ-DEV-ISO-001`，0.23s）與強制模擬 503（`CMW500`，0.15s）均回 `live_status=source_unavailable`（`設備權威來源暫時無法確認；不能判定為查無設備或未使用`）、`citations=[]`、`model_calls=0`，絕不回退歷史文件推估。 |
| **4. 角色欄位隔離（`CsitStaff` 7 欄 vs `RdApplicant` 6 欄）** | **自動化 PASS／真人跨角色待驗（BLOCKED）** | `test_equipment_search`（含新增 6 欄不含 `borrowedUntilUtc`/`借用至`/`逾期未還` 驗證）與 `test_km_permissions` 全過；核對 DEV `km_users` 僅有 1 組真實中央 OIDC `CsitStaff/Admin` 帳號、尚無真實 `RdApplicant` 中央帳號，故真實跨角色 UI 驗收誠實維持待辦，不冒用帳號或修改角色。 |
| **5. 防退化回歸、不可變映像與永久備份保護** | **PASS** | 不可變 Web 映像 `--network none --read-only` `web21=306/306`＋`stage3_conv_and_egress=44/44`（4 略過）；未動 Worker `24/24`（8 略過）；Chromium Playwright **4/4 PASS**（`streaming_display.cjs`、`task_reference_recovery.cjs`、`extension_actions.cjs`、`equipment_search.cjs`）；外部 HTTPS `/health=200`、88 非目標容器、14/14 靜態檔與 **8/8 永久保護映像**完整無損。 |
| **6. Stage 4B／4C CSIT 唯讀盤點與介接規格** | **盤點完成＋規格已交付** | 唯讀盤點 `pattymou/CSIT-System` 確認現有預約（`IApparatusAvailabilityService`、`IEnvironmentAvailabilityService`、`ApparatusReservationRules`、`ReservationOccupancyRules`）與驗證申請／工作進度（`VerificationApplication`、`VerificationWorkManagementService`）領域服務可重用，但尚缺 `/api/integrations/km/v2/...` M2M 唯讀端點；已產出可直接轉交 CSIT AI 實作之完整規格（含 DTO 白名單、`CsitStaff`/`RdApplicant` ACL、M2M Scope、錯誤碼與 DEV 驗收條件）。 |
| **7. 持續列管技術債清單（禁止遺漏）** | **TRACKED** | ① **本機長文與多模態分析效能優化：現行真人回答約 78 秒，目標壓降至 30 秒內**；② 前端「開啟原文」自動頁碼跳轉（`?page=N`）；③ Excel 內嵌向量架構圖支援；④ 跨帳號／跨角色（含 `RdApplicant`）／部門隔離與停用即時撤權真人驗收（仍為正式上線前必要 Gate）。 |

## 2026-12-30 Stage 3 核心功能正式收尾凍結與 Stage 4 唯讀啟動規劃（前輪保留，Web `22678c94`／Worker `3d6e4072` 零異動）

證據 ID：`KM-QA-20261230-STAGE3-CORE-FROZEN-STAGE4-PLAN`。本輪零程式／模型／前端／索引異動、未重新部署；保全 2026-12-30 Owner 最終真人驗收紀錄、建立成對永久保護基準並正式凍結 Stage 3 核心，同時完成 Stage 4 唯讀盤點與分階段啟動規劃，停於第四階段實作核准點。

| 項目 | 狀態 | 實測證據與追蹤界線 |
|---|---|---|
| **1. Owner 最終真人 UI 複驗（CAM2301 第 8/9 頁多模態）** | **PASS（Stage 3 核心功能收尾完成並凍結）** | Task `d3045f6a-c8d0-4955-8efc-329b0bde49e5`（引擎 76.1s／UI 78s，`end_turn`，`source_referenced`，`[S3]` 第 8 頁、`[S2]` 第 9 頁，3 項延伸知識）：LTE／NR SA 架構、設備連接、DUT 外觀與非空白原圖頁碼定位全過；Owner 接受品質與效能，78s 列後續效能優化（非第三階段核心收尾阻擋項）。 |
| **2. 原文點擊與授權跳頁補核（AI 合法授權唯讀核對）** | **後端 PASS／前端跳頁列追蹤** | 授權實測 `source_document` 預設回 `chunks?count=60`（51/51 全段含第 8／9 頁）、`?page=8`（4 段）／`?page=9`（3 段）命中、`download` HTTP 200（`938,799B` `%PDF-`）；既有凍結靜態前端 `knowledge-browser.a5132fe41a65.js` 點「開啟原文」可開啟全 51 段對話框與下載 PDF，自動傳 `?page=N` 跳頁列後續 UX 優化（本輪不動靜態檔）。 |
| **3. 成對永久保護基準與安全回退完整性** | **PASS（8/8 受保護映像）** | 新增 `km-protected/km-da40-web:permanent-stage3-final-22678c94`（配對 `permanent-stage3-3d6e4072`）與 Git 標籤 `km-permanent-stage3-final-web-22678c94`；保留原 7 組永久備份；外傳政策檔（`0o400`、SHA256 `60d6af29...`）、Compose 設定與 14/14 前端靜態檔全數驗證一致。 |
| **4. Stage 3 追蹤清單（不得冒充已完成；安全項仍為上線前 Gate）** | **TRACKED** | 跨帳號／跨角色／部門隔離真人驗收；停用與即時撤權驗收；Excel 內嵌向量架構圖支援；本機長文與多模態分析效能優化；前端原文自動跳頁 UX。 |
| **5. Stage 4 唯讀啟動規劃（4A–4E）** | **規劃完成（停於實作核准點）** | 盤點既有 `equipment_live_status` 接線與缺口，擬定 4A（既有設備即時狀態跨角色收尾）→ 4B（預約時段）→ 4C（驗證案件進度）→ 4D（認證進度）→ 4E（Confluence／Jira／TestRail，含零外傳治理）五里程碑與第三階段防退化保護門檻；待 Owner 核准後啟動。 |

## 2026-12-30 Stage 3 真人複驗登錄與多模態最終收尾（前輪保留，Web `22678c94`／Worker `3d6e4072`）

證據 ID：`KM-QA-20261230-STAGE3-MULTIMODAL-CLOSEOUT`。先建立 `49300bfa` Web＋`3d6e4072` Worker 成對永久保護基準（7/7 受保護映像完整），保全 2026-12-30 Owner 兩筆真人複驗紀錄（`d1a9a890` Excel ~12s **PASS**；`754a9610` PDF 多模態 ~52s 路由 **PASS**、內容與原圖頁碼定位 **PARTIAL**），針對實證根因完成最小通用修補（`7a923ee9`＋`22678c94`）與 Web-only `Pipeline.deploy`（`rollback: false`），於已部署主 DEV 3030 透過真實 `Permissions.verified` 完成活體複驗（不修改結構化快速查表／Streaming／延伸知識／專區路由／前端靜態檔）。

| 驗收項目（2026-12-30 真人登錄與 `22678c94` 實境活體驗證） | 結果 | 實測證據與誠實限制 |
|---|---|---|
| **1. Owner 2026-12-30 真人 UI 第一題（Excel 結構化查詢）** | **PASS（真人確認通過，本輪不動）** | 實際 UI ~12s（引擎 10.24s，較前次 57s 大幅改善），6 組 Channel、CH 116 缺值、儲存格定位、引用與 2 項延伸知識全正常；部署 `22678c94` 後活體非退化複驗 **6.48s**（0 模型、`ext=0`、`flagged=[]`）。 |
| **2. Owner 2026-12-30 真人 UI 第二題（PDF 第 8/9 頁多模態）** | **2026-12-30 原 `49300bfa` PARTIAL → `22678c94` 內部實境路由 PASS（待真人單題複驗）** | 原 `754a9610` 遭 `prune()` 靜默刪除 4/8 句（含設備連接、DUT 外觀與兩條頁碼定位）並遺留空白「原圖頁碼定位：」；修補後 `22678c94` 活體實測（`81d6a323`，78.40s，含區塊引用修補、0 剪除、0 外呼、`query_time_vision_calls=0`）完整呈現第 8 頁 `Control PC`/`Amarsiroft`/`DUT`/`Client PC` 與 Ethernet／LTE／SA 連接、第 9 頁 Front/Back 白色圓柱多天線外觀與藍色泡棉腔室、非空白原圖頁碼定位（`[S3]` 第 8 頁、`[S2]` 第 9 頁，排除第 11 頁雜訊）、`claims=8/8`、`values=8/8`、`flagged=[]` 與 2 項延伸知識。 |
| **3. 原文檢視器授權頁碼定位（`?page=N` 與跨部門負向）** | **PASS** | 授權身分實測 `source_document?page=8`／`?page=9` 正確回傳 `viewer_page` 與 `?page=N` 分段 URL、預設改為 `count=60`（既有 UI「開啟原文」免改前端即涵蓋第 8/9 頁）、`chunks?page=8`（4 段）／`?page=9`（3 段）命中、`?page=99` 誠實回 `page_matched=false`（0 段不虛構）；異部門 `OtherDept-NegativeTest` 遭 `HTTP 404` 拒絕。 |
| **4. 保護回歸（離線、雲端串流、Playwright、備份）** | **PASS** | 不可變 Web 映像 `--network none --read-only` `web21=304/304`＋`stage3_conv_and_egress=44/44`（4 略過）；Worker `24/24`（8 略過）；Playwright `3/3`；雲端 `EN-DC` 串流 `19.49s`（首字 `2.44s`、3 延伸）；外部 `/health=200`、88 非目標容器、14 靜態檔與 7/7 永久備份完整無損。 |

## 2026-12-29 Stage 3 最終品質收斂與真人驗收缺陷修正（前輪保留，Web `49300bfa`／Worker `3d6e4072`）

證據 ID：`KM-QA-20261229-STAGE3-FINAL-CONVERGENCE`。先完整保全 2026-12-29 Owner 兩筆真人 UI 請求（Excel `b7955185` 55.6s 內容 PASS、PDF `0c5e1b7a` 45ms 誤導向 `lab` FAIL），再完成三項通用修正、新增正負向回歸 [test_stage3_final_convergence.py](tests/document_understanding/test_stage3_final_convergence.py)、不可變 Web 映像離線全驗與 Web-only `Pipeline.deploy`（`rollback: false`），並透過**實際已部署 Web 路徑 `_run`＋真實 `Permissions.verified`** 完成四類問題與安全／防退化驗收（未重編譯全庫、未重建索引、Worker 與 5/5 永久備份零異動）。

| 驗收項目（實境已部署 Web 路由 `49300bfa`＋真實 `Permissions`） | 修前（`3d6e4072`） | 修後（`49300bfa`） | 實測證據與誠實限制 |
|---|---|---|---|
| **1. Excel 結構化查值（RTM4100AH US test 60dB 4M＋未量測）** | Owner 真人 **57s**（`qwen2.5:32b` 42.1s＋287 ACL） | **PASS：熱態 `7.03s`（引擎 `6.80s`）**／冷載 `18.37s`；**0 模型** | `stage3b_structured_fastpath`、`source_referenced`、`flagged=[]`、`ext=0`；全列 CH 8/162/163/164/165 TX/RX `Mbps`＋精確格位 `US test!C6:D11`＋**CH 116 `-（未量測）`**＋2 延伸；6.80s 分布：CSIT ACL `5.92s`（172 次）＋Qdrant `0.86s`＋BGE `0.20s`＋格式化／驗算 `0.02s` |
| **2. PDF 多模態路由（CAM2301 第 8/9 頁架構圖與 DUT 外觀）** | Owner 真人 **FAIL**（45ms 誤導向 `實驗室管理專區`） | **PASS：`49.08s`–`53.25s`**（留於 `產品驗證專區`，`nav=None`） | 帶真實 `Permissions.verified` 經實境 Web 路由不再轉介 `lab`；`source_referenced`、`flagged=[]`、`ext=0`、`query_time_vision_calls=0`；回答第 8 頁 LTE／NR SA 方塊圖與第 9 頁 Front／Back 照片＋暗室背景＋2 延伸（耗時受限於 DGX 本機 32B 約 `9.2 tok/s`） |
| **3. Q1 PDF 版本、日期、整體結果與第 10 頁統計矛盾** | `54.60s` PARTIAL（32B 誤引頁碼且漏抓算術矛盾） | **PASS：`6.49s`（引擎 `6.18s`）**；**0 模型** | `stage3b_report_audit_fastpath`、`source_referenced`、`flagged=[]`、`ext=0`；精確列出第 4 頁版本 `1.2`／`2024/7/30`／`Fail`，並檢出第 10 頁 `Executed Test Cases Failed`（TS#1=1＋TS#2=1 vs TS Total=0）與 `Labor Hour`（40＋40 vs 40）兩項矛盾，原值保留未修改＋2 延伸 |
| **4. Q2 PDF NR SA(RedCap) Downstream Fail 頻段** | `58.48s` PARTIAL（32B 波動、誤讀 `n40A` 為 `n8A` 或拒答） | **PASS：`6.19s`（引擎 `5.94s`）**；**0 模型** | `stage3b_split_table_filter_fastpath` 跨 `chunk#40`/`#41` 拼接完整表格、`source_referenced`、`flagged=[]`、`ext=0`；精確列出全部 4 頻段 **`n40A` (147.6/145)、`n41A` (150.3/145)、`n77A` (150.3/145)、`n78A` (150.3/145) Mbps**，零誤讀＋2 延伸 |
| **5. 負向路由、異部門 ACL、零外傳與雲端／Playwright 防退化** | — | **全數 PASS** | 真實驗室題（8F 5G 實驗室海報）仍正確導引至 `lab`（`2.34s`）；異部門 `OtherDept-NegativeTest` 目標真實工程檔洩漏 **`0`** 筆；受保護文件外部模型呼叫 **`0`** 次；雲端 `EN-DC` 串流 **`14.85s`**（首字 `1.15s`、`local_only=false`、3 延伸）；離線 Web **`304+39`**／Worker **`24`**／Playwright **`3/3`** 全過；外部 `/health=200`、5/5 永久備份完整 |

## 2026-12-29 第三階段真實工程文件缺陷修補與最終收尾驗收（前輪保留，`3d6e4072`）

證據 ID：`KM-QA-20261229-STAGE3-REAL-FIXES-CLOSEOUT`。本輪僅針對前次實證缺陷進行通用共用機制修補（全碼零產品／檔名／儲存格硬編碼），並以不可變 Web＋Worker 映像透過 `Pipeline.deploy` 協調部署至主 DEV 3030（**`3d6e407200ea5d9e20725d5430e11988585742dd`**，`rollback: false`），**僅對兩份已正常入庫之真實授權工程文件執行單來源受控增量發布與四庫對帳**，未要求重複上傳、未重建全庫索引、全域五開關維持 `0`、五組永久保護備份與 87 非目標容器／14 靜態資產零異動。

| 驗收項目（活體主 DEV 3030 `3d6e4072`） | 結果 | 實測證據與誠實限制 |
|---|---|---|
| **1. 不可變映像離線回歸與協調部署** | **PASS** | Web `km-da40-web:stage3-3d6e4072-3030`（`web21=304/304`＋`stage3_and_egress=33/33` PASS，含正負向 Stage 3B/3C 引用驗證、跨段表格與檔名主體分流測試）；Worker `km-csit-worker:stage3-3d6e4072-3030`（`24/24` PASS，含幾何正規化正負向、並列子表、Logo 過濾與 JSON 圍欄測試）；`DEV_READY_RUNTIME_VERIFIED`、外部 HTTPS `/health=200`、5/5 永久備份完整。 |
| **2. 兩份真實工程檔受控增量發布與四庫對帳** | **PASS** | • **PDF（CAM2301）**：`PREPARED`（7.38s，**6/6 `.multimodal-cache` 命中，`vision_calls=0`**，跨頁重複頁首 Logo 過濾跳過 12 頁純 Logo 頁，保留 6 頁實體圖含第 8/9 頁）→ `PUBLISHED`（8.72s）→ **`RECONCILED`**（Storage／Timescale／Neo4j／Qdrant 四庫一致，`km_csit_docs` 51 段皆帶 `local_only=True`/`egress_policy=local_only`，104 resolved／68 unresolved，6 筆 `vision_description`）。<br>• **Excel（RTM4100AH）**：安全回退舊編譯版 → `PREPARED`（0.13s）→ `PUBLISHED`（1.30s）→ **`RECONCILED`**（全文由 12,967 縮至 5,023 字元、11→5 乾淨分段，**218 resolved**＋**142 筆 `-` 缺值標記**，`km_csit_docs` 5 段皆帶 `local_only=True`；`測試架構` 內嵌向量圖仍列既知未支援限制）。 |
| **3. 全程零外傳、跨部門 ACL 與雲端零退化** | **PASS** | 七題活體 `ZoneAgent` 全程掛載外部模型攔截陷阱 **`total_ext_calls_on_local_docs=0`**；部署後 45 分鐘 Web／Worker 容器日誌外部 LLM HTTP 紀錄均為 **`0`**；異部門負向測試（`OtherDept-NegativeTest`）可見 **`0`** 份文件；雲端純一般知識 `EN-DC` 驗證 `local_only=false`、`egress_policy=cloud_allowed`、`cloud_called=true`、延伸知識保留（零退化）。 |
| **4. 活體七題本機 `qwen2.5:32b` Stage 3D 驗收** | **PARTIAL（5/7 穩定 `source_referenced`＋1 題波動＋1 題 32B 算術盲點）** | • **Q3（PDF 第 8/9 頁視覺與頁碼定位，39.97s）**：**PASS**（`source_referenced`、`flagged=[]`、`mm_vis=4`、**`query_time_vision_calls=0`**，完整回答第 8 頁 LTE/NR SA 方塊圖與第 9 頁 Front/Back DUT 照片與暗室背景）。<br>• **Q4（PDF DUT 硬體/FW/5G 模組、Baseline 規則與 UL 限制，36.55s）**：**PASS**（`source_referenced`、`flagged=[]`，完整輸出型號、FW `05.06 (1519)`、5G 模組 `19003.1000.00.02.01.32`、90%/90%/50% 與 UL 設備限制）。<br>• **Q5（Excel `US test` 60dB 4M 全頻道 TX/RX 與未量測，43.00s）**：**PASS**（`source_referenced`、`flagged=[]`、`se=116`，完整精確列出 CH 8/162/163/164/165 全部 TX/RX `Mbps` 數值，並明確標示 **CH 116 未量測**，零補造）。<br>• **Q6（Excel `US test` vs `JP test` 60dB 4M 與可比性，64.53s）**：**PASS（`verified_partial`）**（`source_referenced`、`flagged=[]`，正確輸出數值與「條件不足或不可直接比較 (`same_document_distinct_conditions`)」判定）。<br>• **Q7（跨產品 CAM2301 vs RTM4100AH，85.49s）**：**PASS（`verified_partial`）**（`source_referenced`、`flagged=[]`、`ext=0`，同時檢索並並列引用兩份文件，無誤排名；因 GB10 本機 32B 解碼約 `9.2 tok/s`，冷載時須注意預熱）。<br>• **Q2（PDF NR SA Downstream Fail 頻段）**：**PARTIAL（本機 32B 波動）**——檢索已精準帶出 `chunk#40`（p.17 表頭）與 `chunk#41`（`n41A/n77A/n78A Fail`），於 `dbg-q2` 實測通過（`n41A/n77A/n78A` `150.3/145 Mbps`，但將跨段首列 `n40A` 誤讀為 `n8A`），另一輪因未同時引表頭段而觸發嚴格引用拒收回退 `insufficient_evidence`。<br>• **Q1（PDF 版本日期與第 10 頁彙總矛盾，54.60s）**：**PARTIAL**——檢索已精準帶出第 1 頁與第 10 頁 `page-10-table-2`，但本機 32B 模型將第 1 頁日期誤引為 `[S3]`（遭嚴格驗證正當攔截）且未主動察覺 `TS Total Failed=0` 與 `TS#1/TS#2 Failed=1` 之細微算術矛盾。 |

## 2026-12-29 兩份真實工程文件入庫對帳與第三階段實境驗收（前輪保留）

證據 ID：`KM-QA-20261229-REAL-DOCS-STAGE3-ACCEPTANCE`。主 DEV 3030 Web／Worker 全程維持 **`d7d2442de7a05268936dd49b50aa1f4b97ab1244`**，零改碼、未重新部署、全域五組 Stage 3 開關維持 `0`、Production／CSIT／Shared Identity／五組永久備份零異動。兩份文件皆保留於 `產品驗證專區` 供 Owner 試用。

| 驗收項目 | 結果 | 實測證據與實證限制 |
|---|---|---|
| **1. 實際入庫、雜湊、回呼與 ACL 隔離** | **PASS** | • **PDF（`TestReport`，v1 端點）**：`Completed`（14.595s），SHA256 一致，v1 回呼 HTTP 204 Delivered；入庫 `knowledge_base` 43 段、Neo4j 314 實體／313 關聯。<br>• **Excel（`VerificationApplicationAttachment`，v2 端點）**：已於 15:21:13 完成 `Completed`（總耗時 5m50s，係因 v2 語意萃取呼叫本機 `qwen2.5:32b` 3×115s 未解析出 JSON 並誠實記警告，故 15:18:45 仍為 `Processing`），SHA256 一致，v2 回呼 HTTP 204 Delivered；入庫 `km_csit_docs` 11 段。<br>• **ACL 隔離**：Owner（同部門）可見 2 份文件；異部門負向測試可見 0 份、目標文件洩漏 **0 筆**。 |
| **2. 全程本機零外傳與無外部備援** | **PASS** | 入庫至問答期間 Web／Worker 外部 LLM 請求數均為 **`0`**；Live `ZoneAgent` 檢索前即觸發 `zone_contains_local_only_docs:2`（`egress_policy=local_only`、`local_only=true`），外掛外部模型攔截陷阱 `external_calls=0`；PDF 雖因 v1 舊管線未於 `knowledge_base` 頂層寫入 `local_only`，但由政策 `local_only_source_types=["TestReport"]` 保護仍判定 `record_is_local_only=True`；實測本機修訂超時取消（90s 預算）時嚴格 Fail-Closed 不轉外部備援。 |
| **3. Stage 3A Compile-time RAG（單次受控程序）** | **PARTIAL** | • **Excel**：`prepare_revision`（0.10s）→ `publish_revision`（2.16s）→ `reconcile_revision` **RECONCILED**（四庫全驗、11 向量點皆帶 `local_only=True`、`COMPILE_ACTIVE` 已生效）。<br>• **PDF**：`prepare_revision` **PREPARED**（319.87s，帶 `local_only=True`），Storage／Timescale（`rows=0` 誠實記錄）／Neo4j 均驗證通過；但 `publish_revision` 於 Qdrant `verify()` 觸發 **`COMPILE_VECTOR_INTELLIGENCE_MISMATCH`**（實證根因：`pdfplumber` 原始 float64 `bbox` 經 Qdrant JSON 往返於小數第 6 位產生 `1e-6` 差異，致嚴格 `_digest()` 不符），安全中止未切換 `COMPILE_ACTIVE`，已清理未發布暫存點，活體安全維持原 v1 43 段。 |
| **4. Stage 3B Structured RAG** | **PARTIAL** | • **PDF（編譯產物）**：17 張表、951 儲存格、120 筆 `structured_evidence`（**53 resolved／67 unresolved**），保留原始數值、單位與頁／格定位。<br>• **Excel（已發布）**：保留 `測試架構`/`US test`/`JP test` 3 工作表與 33/31 組對合併格原值；因 `US test`/`JP test` 採「同工作表空欄分隔並列多子表（如 60dB 與 123dB 並列）＋浮動列 `Unit：Mbps`」，Stage 3B 保守標記 3/3 `unresolved_value_column`（拒絕猜值補造），原文段落與儲存格內容可由混合檢索取回。 |
| **5. Stage 3C Multimodal RAG（DGX 本機 `gemma4:12b`）** | **PARTIAL** | • **PDF（編譯產物，零外傳）**：本機 `gemma4:12b`（`think=false`，13 頁呼叫、單頁 12.8–36.2s、總 315.3s）成功產出 **第 8 頁測試架構圖**（`architecture_diagram`，辨識 Control PC／Amarisoft／LTE／NR SA RedCap／DUT／Client PC／Ethernet、`bbox` 與頁快照定位）與 **第 9 頁 DUT 圖片**（Front／Back 白色圓柱機體與暗室背景、`bbox` 與頁快照定位），且 `formal_measurement_eligible=false`／`pass_fail_eligible=false`。<br>• **實證限制**：PDF 尚未發布至 `COMPILE_ACTIVE` 故線上問答尚未讀回第 8/9 頁視覺描述；另因每頁含 41px 頁首 Logo 致 18 頁全入候選且第 14–18 頁觸及 300s 預算裁切、部分回傳帶 JSON 圍欄觸發 fallback；Excel `測試架構` 內嵌向量圖屬既知不支援。 |
| **6. Stage 3D 本機問答、工程分析與原文追溯** | **PARTIAL** | • 兩份文件於 `產品驗證專區` 混合檢索均正常命中且可追溯來源版本／段落。<br>• 兩道真實問答實測（Q1 PDF 85.38s／本機 1 次 64.08s＋修訂於 16.1s 達 90s 預算安全取消；Q2 Excel＋跨產品比較 75.55s／本機 2 次 40.42s＋32.81s）均 **100% 走本機 `qwen2.5:32b`（`external_calls=0`）** 且觸發 `stage3d.active=true`（`controlled_trial_subject`）；但 `qwen2.5:32b` 初稿與修訂稿於現行嚴格引用／數值覆核下出現 `no_source`/`value_not_found`（Q1 10/7、Q2 4/6）致終態回退 `insufficient_evidence`，顯示本機 32B 模型於複雜工程多欄表格之引用格式遵循與 90 秒預算需針對性調整（待 Owner 核准，本輪不改 Prompt／驗證規則）。 |

## 2026-12-29 零外傳治理主 DEV 3030 協調部署與上傳前活體安全驗收（前輪保留）

證據 ID：`KM-QA-20261229-ZERO-EGRESS-DEPLOYED`。依 Owner 核准執行 `Pipeline.deploy` 協調升級，並於部署後活體回歸捕捉並即時修補一項純一般知識 `general_only` 快速路徑相容性細節（`d7d2442d`），使活體 Web 與 Worker 統一對齊 **`d7d2442de7a05268936dd49b50aa1f4b97ab1244`**；兩份真實工程檔尚未上傳，Production、CSIT、Shared Identity 與五組永久備份零異動。

| 驗收項目（活體主 DEV 3030 `d7d2442d`） | 結果 | 實測證據 |
|---|---|---|
| **1. `Pipeline.deploy` 協調部署與隔離檢查** | **PASS** | Web `km-da40-web:local-egress-d7d2442d-3030`（`RestartCount=0`、外部 HTTPS `/health=200`）＋Worker `km-csit-worker:local-egress-d7d2442d-3030`（`Health=healthy`、`RestartCount=0`、`KM_STAGE3_GENERIC_REPORT_INGEST=1`）；全域五開關全為 `0`（Web 維持核准試用白名單）；唯讀掛載外傳政策檔；14 靜態檔、87 非目標容器與 5 組永久備份完整無損 |
| **2. 活體 Worker 零外傳安全驗收** | **PASS** | 政策檔容器內唯讀防寫入（`OSError`）；實際 Sub2API `:18080` 於 `local_only` 範圍遭 `EgressPolicyViolation` 攔截；上傳前免 ID／檔名分類涵蓋 `TestReport`、`DocumentLibraryFile`（`DEV Test`／`DepartmentExclusive`／`CsitInternal`）與缺 `source_type` Fail-Closed；本機 `qwen2.5:32b` 摘要 **6.31s**（0 外呼）、本機 `gemma4:12b` 視覺 **6.59s**（0 外呼）、Stage 3C 外部視覺阻擋、離線 BGE **768 維**、故障回 `LOCAL_LLM_UNAVAILABLE` 零備援與缺政策 Fail-Closed 全過 |
| **3. 活體 Web 零外傳安全與雲端零退化驗收** | **PASS** | 政策檔容器內唯讀；實際外部主模型（Sub2API `:18080`）與備援模型（ModaOne）於 `local_only` 範圍雙雙阻擋（`backup_calls=0`）；合成機密 `TestReport` 問答走本機 `qwen2.5:32b`（0 外呼）；既有雲端 **`EN-DC` 純一般知識串流** **18.14s**（`local_only=false`、`pure_general_knowledge`、**688 delta**、0 引用、**3 項延伸**）與 **`DEV-A100/B200` 比較**（`local_only=false`、`end_turn`、4 引用、0 警告、`stage3d.active=true`、`cross_domain_guarded=1`）均未被誤攔截；Playwright 現行 3 套 **3/3 PASS**；測畢 Ollama VRAM 清空（`models=[]`） |

## 2026-12-29 企業機密資料零外傳治理與真實報告通用入庫候選驗收（前輪保留）

證據 ID：`KM-QA-20261229-ZERO-EGRESS-CANDIDATE`。本輪候選 Commit **`0215dd0808cf7fa141a1e9a0a0f7af2348b49f76`**，嚴守零產品／檔名硬編碼，未修改既通過問答核心 Prompt／Streaming／延伸知識／前端／ACL／引用驗證標準，未部署主 DEV 3030（現行活體維持 Web `f5fe06db`／Worker `edaeeac7` 零異動、五組永久保護映像完整無損），兩份真實工程檔尚未上傳；不提前進入第四階段。

### 一、DGX 本機文字模型合成對照選型（純合成工程題，零外部呼叫）

| 模型（DGX Ollama 本機） | 磁碟大小 | 合成工程比較＋引用＋延伸知識 | 嚴格 JSON 條件可比性與缺值偵測 | 選型結論 |
|---|---|---|---|---|
| **`qwen2.5:32b`** | 19.85 GB | **37.75s**（冷載 6.64s、生成 30.71s、252/304 tok）；`[S1]`/`[S2]` 正確、拒絕跨技術混比、保留缺值 `CH 116`、產出 **2 項不重複延伸追問** | **8.57s**（熱態、120/82 tok）；有效 JSON、`comparable=false`、準確標出 `CH 116 為 '-'` | **採用為預設本機文字模型**（視覺固定 `gemma4:12b` `think=false`；Embedding 固定本機離線 `bge-base-zh-v1.5`） |
| `gemma4:31b`（`think=false`） | 19.87 GB | 36.44s（冷載 8.97s、生成 27.01s、252/270 tok）；引用正確，但延伸追問重複已回答指標 | 8.23s（熱態、121/76 tok）；有效 JSON，但漏抓 `CH 116` 缺值且將 `60dB` 衰減誤稱信號強度 | 不採用（保留本機 `gemma4:12b` 專責視覺） |

### 二、雙不可變候選映像離線回歸與實境容器網路層零外傳蜜罐驗收（`0215dd08`）

| 驗收項目 | 結果 | 實測證據 |
|---|---|---|
| **1. 不可變 Web 映像離線回歸（`--network none --read-only`）** | **PASS** | `km-da40-web:local-egress-0215dd08-3030`（40 檔 overlay）：於 `KM_STAGE3D_ENGINEERING_ANALYSIS=0` 與 `1` 下，Web 21 套件 **304/304**＋Stage 3B **6/6**＋Stage 3D **12/12**＋Web 零外傳治理 **13/13**（4 項 Worker 專屬略過）全數 PASS |
| **2. 不可變 Worker 映像離線回歸（`--network none --read-only`）** | **PASS** | `km-csit-worker:local-egress-0215dd08-3030`（17 檔 overlay）：全模組 AST／匯入＋Tesseract `chi_tra+eng`＋Worker 功能 6 套件 **53/53**＋`pdf_measurements` **5/5**＋Worker 零外傳治理 **9/9**（8 項 Web 專屬略過）＋無網下本機 `bge-base-zh-v1.5` **768 維**真實 Embedding 計算全數 PASS |
| **3. 實境容器網路層零外傳蜜罐 E2E（Worker＋Web 對真實 DGX Ollama＋外部 HTTP 蜜罐）** | **PASS（`external_honeypot_hits=0`）** | 以真實主機 HTTP 蜜罐偽裝外部主／備閘道並啟用真實 DGX `qwen2.5:32b`＋`gemma4:12b`＋離線 BGE：<br>• **Worker 實境容器**：合成含圖機密 PDF（本機 `qwen2.5:32b` 摘要＋本機 `gemma4:12b` Stage 3C 視覺描述 `22.5s`＋離線 768 維 BGE＋通用 `TestReport` 編譯 `Timescale rows=0`＋三庫黏性 `local_only=True`）、合成多工作表機密 Excel（`US test`/`JP test` 保留與缺值 `-` 未補造）、舊版 `describe_image` 本機視覺（`276` 字）與本機 Ollama 故障斷線（`LOCAL_LLM_UNAVAILABLE` 零外部備援）全過，**`external_honeypot_hits=0`**。<br>• **Web 實境容器（43.5s 完成 6 情境）**：(S1) 單一機密 PDF 問答（本機 `qwen2.5:32b`、引用＋2 延伸）、(S2) 雲端指南＋機密 Excel 混合查詢（實測初版曾被蜜罐攔出跨區檢索前 `ReportStats` 外呼，已立即於 `0215dd08` 封堵並複驗 0 外呼）、(S3) 受污染對話跨專區且刪關鍵字追問維持本機、(S4) 本機引用修訂 2 次呼叫修正錯誤數值 `999.9 → 24.1 Mbps`、(S5) 本機模型故障 Fail-Closed（`KM_LOCAL_MODEL_UNAVAILABLE` 零外部備援）、(S6) 外傳政策檔缺失 Fail-Closed（`policy_error_fail_closed`），全情境 **`external_honeypot_hits=0`**，測畢 Ollama VRAM 清空（`models=[]`） |
| **4. 現行活體 DEV 3030 與永久備份保護確認** | **PASS（零異動）** | `km-da40-web-1` 維持 `f5fe06db`、`km-csit-v1-dev-worker-1` 維持 `edaeeac7`（`healthy`）、五組永久受保護映像（`b41202e9`、`4e046f5d`、`5c4bfb60` Web/Worker、`f5fe06db`）完整無損 |

## 2026-12-29 Owner 真人驗收登錄（`f5fe06db` PASS）與實際工程文件入庫前核對（前輪保留）

證據 ID：`KM-QA-20261229-OWNER-UAT-AND-REAL-DOCS-PRECHECK`。本輪零程式異動、零部署、零重建索引、零直接寫庫；完整保留既有永久備份與 `f5fe06db` 穩定問答核心。

### 一、2026-12-29 Owner 真人 UI 驗收登錄（`f5fe06db`，主 DEV 3030）

| 真人驗收項目 | 結果 | 實測紀錄與基線保護 |
|---|---|---|
| **EN-DC 一般技術知識** | **PASS** | **19 秒**，Streaming 逐步輸出、下方來源標示與 **3 項延伸知識**皆正常 |
| **DEV-A100／DEV-B200 模擬產品比較與工程改善建議** | **PASS** | **40 秒**，工程分析完整、**P1～P3** 優先改善與驗證順序完整、延伸知識正常、**無「部分回答／引用修訂受限」警示** |
| **第三階段問答穩定基準保護** | **PASS** | 已建立本機永久 Git 標籤 `km-permanent-stage3-qa-f5fe06db` 與受保護 Docker 映像 `km-protected/km-da40-web:permanent-stage3-f5fe06db`（`b41202e9`、`4e046f5d`、`5c4bfb60` 全數完整保留） |

### 二、兩份實際工程文件入庫與外傳安全前置查核（目前 `BLOCKED` 待 Owner 確認兩項條件）

| 核對項目 | 狀態 | 查核結果與處置方式 |
|---|---|---|
| **1. 合法文件庫入庫狀態**（兩份真實工程檔：NR/LTE 測試報告 PDF＋Wi-Fi HaLow 吞吐量 Excel） | **BLOCKED（尚未經合法入口上傳）** | 核對 DEV 檔案系統、`km_csit_v2_jobs`、`km_csit_doclib_jobs` 及 Qdrant `km_csit_docs` 均無此兩檔；依「不得直接寫入資料庫、偽造來源譜系、繞過審核或 ACL」原則停止直寫，已提供 CSIT DEV 合法上傳入口、來源型別與部門（`DEV Test`）操作指引待 Owner 上傳 |
| **2. 真實機密文件文字外傳授權核對** | **BLOCKED（待 Owner 明確核定）** | PDF 內頁標示 `CONFIDENTIAL`；視覺分析維持 100% DGX 本機 `gemma4:12b`（`KM_STAGE3C_ALLOW_EXTERNAL_VISION=0`，零外傳），唯現行 DEV Worker 與 Web 文字模型預設連線外部 Sub2API（`gpt-5.6-luna`），尚未查見真實 `CONFIDENTIAL` 文件文字送往外部模型之既有書面授權，已請 Owner 核定採 **本機 DGX Ollama 零外傳模式** 或明確授權 DEV 衍生文字送往既有核准 `Sub2API` |
| **3. 預檢兩份文件重點與已知格式限制** | **已完成唯讀審查** | (a) PDF 已預檢出 §3.2 總計失敗數矛盾（`1+1` 卻記 `0`）、§3.3 舊範本殘留、Ethernet `100Mbps` 與實測 `>175 Mbps` 不一致、4.1.2/4.2.2 缺 `Result` 欄與第 8/9 頁圖照定位重點；(b) Excel `US test`／`JP test` 隔離、多層合併表頭與缺值保留已確認，且「測試架構」內嵌向量圖屬目前未支援範圍已誠實標記 |

## 2026-12-29 Stage 3D 首輪真人驗收缺陷查核與最小收尾（前輪保留）

證據 ID：`KM-QA-20261229-STAGE3D-UAT-FIX`。針對 Owner 於 `edaeeac7` 進行的 2 題真人 UI 驗收（Q1 `EN-DC` 17s 無延伸知識；Q3 `DEV-A100/B200` 83s、無延伸知識、「部分回答／引用修訂受限」、重複聲明、深度不足與 Wi-Fi 文件誤套 5G NR 疑慮），先完整保全兩筆實境 Redis 結果、日誌與修訂紀錄，完成根因定錨與最小共用修正（`41662139`＋`f5fe06db`，僅改 [agent.py](src/zone_pages/agent.py)、[stage3d.py](src/zone_pages/stage3d.py) 與 [test_stage3d_engineering_analysis.py](tests/document_understanding/test_stage3d_engineering_analysis.py)），通過離線回歸與不可變映像驗證後部署主 DEV 3030（`f5fe06db`）：

1. **五項實證根因與最小修正**：
   - **根因 1（`5G` 誤判量測值 `5 G` 致 60/60 修訂稿遭退貨降級）**：Q3 Call 2 修訂稿已達 **60/60 引用、37/37 數值驗證通過**，卻因 `grounding()` 將 `5G NR` 的 `5G` 解析為數值 `5`＋單位 `G`（跨引用至無 `5G` 字樣之 `[S4]` 報 `value_not_found: "5", "5 G"`）而整篇拒收並降級為 `部分回答／引用修訂受限`。修正為僅將獨立行動世代標記 `2G–6G` 排除於量測單位抽取（`5 GHz`、`5 Gbps`、`5 g` 與所有真實數值仍 100% 嚴格驗證）。
   - **根因 2（待驗證聲明與條件式假設被當無來源事實，浪費 35.2s 全篇重寫並被刪除）**：Q3 Call 1 其實已 **31/31 數值驗證通過**，僅因「這些屬待驗證工程判斷」「此因果仍需實測支持」與 2 句 `若...可支持/不能歸因...` 條件式驗證邏輯觸發 `no_source`（且全域 `has_orphan_ref` 連帶誤殺），耗去 **35.22s** 重寫並在降級時整段移除。修正 `_substantive_flags()` 放行無數值、無虛假實測／因果斷言之純待驗證標示與條件式驗證假設，並於 `grounding()` 保護 `### P1：`／`P2：`／`P3：` 結構子標題不被 `prune()` 誤刪（含數值／斷言之標題仍嚴格檢核）。
   - **根因 3（延伸知識消失）**：(a) `_general()` 與 `SYSTEM` 規則 5 過度弱化提示，致模型在 `none`/`low` 下直接省略 `追問：`；(b) `split_followups()` 僅支援單行 `追問：A｜B`，漏接多行清單；(c) `_repair_citations()` 的 `incomplete()` 與 `scope='answer'` 修正路徑未將 Call 1 有效 `追問：` 接回。同步修補解析、修訂／部分回答保留與精簡提示（零額外模型呼叫）。
   - **根因 4（四段重複抄表與深度不足）**：實證 `stage3d.context_injected` 原為 `false`（無重複注入），重複來自 `PRODUCT_ANALYSIS` 強迫四段反覆重述原值與模擬聲明；精簡為三段（「測試結果比較表」「工程分析與待驗證假設」「優先改善與驗證順序（P1／P2／P3）」），模擬限制僅聲明一次、不重抄原值。
   - **根因 5（Wi-Fi 排查指南誤套 5G NR `n78`）**：於 `stage3d.py` 新增通用跨技術領域來源適用性檢查 `tag_cross_domain_passages()`，自動偵測 Wi-Fi ↔ 5G NR 跨介面來源並於段落標頭與 Stage 3D 提示標明不可套用，強制隔離於獨立「跨情境參考限制」。

| 配對複驗項目（`edaeeac7` 真人基線 vs `f5fe06db` 內部授權實境複驗，**非真人 UI**） | 修正前（`edaeeac7`） | 修正後（`41662139`／`f5fe06db`） | 改善與防退化結果 |
|---|---|---|---|
| **Q1. `EN-DC` 一般知識串流（`mobile`）** | 16.80s（TTFT 1.03s）、1 次模型、**`followups=[]`** | **20.44s**（首字可見 **1.84s**、TTFT **0.98s**、77 批 `delta`）、1 次模型（`none`）、**3 項延伸知識**、`stage3d=null`、0 企業污染 | **PASS**：Streaming 與來源標示零退化、延伸知識完全恢復（3 項） |
| **Q3. `DEV-A100` vs `DEV-B200` 比較與改善建議（`csit`）** | **80.43s**（真人 83s）、2 次模型（13,446 tok）、`verified_partial_answer`（`部分回答／引用修訂受限`）、**`followups=[]`**、Wi-Fi `[S4]` 混入步驟 4 | **`49.75s`**（引擎 48.69s，**-39.5%**；無修訂路徑 `38.60s`、1 次模型 **-52.8%**）、`end_turn（完成）`、`source_referenced`、**0 警告**、恢復延伸知識、完整 **P1／P2／P3** 優先驗證順序、**`cross_domain_guarded=1`**（`[S4]` 嚴格隔離於「跨情境參考限制」） | **PASS**：消除降級與重複聲明、恢復深度與延伸知識、阻斷 Wi-Fi 結論套用 5G NR |
| **防退化與部署驗證（`f5fe06db`）** | — | 不可變 Web 映像 `--network none --read-only`（Flag 0/1）：Web 21 套件 **304/304**＋Stage 3D **12/12 PASS**；Playwright 現行 3 套 **3/3 PASS**；`HTTPS 3030 /health=200`、`RestartCount=0`、全域五開關 `0`、14 靜態檔與 88 非目標容器零異動、兩層永久備份（`b41202e9`、`5c4bfb60`）完整保留 | **PASS**（待 Owner 擇題確認，不要求重跑全題庫；第三階段整體維持 **PARTIAL**，不啟動第四階段） |

## 2026-12-29 穩定版本永久保護＋Stage 3D 深度工程分析整合與成品交付（前輪保留）

證據 ID：`KM-QA-20261229-STAGE3D-DELIVERY`。本輪先完成強制三層永久備份保護與隔離可還原驗證，再以最小增量完成 Stage 3D 深度工程分析整合與主 DEV 3030 協調部署（`edaeeac74e11dd1495a0dfe1905b41df78955155`），保留第二階段凍結核心零退化；Production、CSIT、Shared Identity、既有索引與 87 個非目標容器完全未動。

### 一、開發前強制三層永久備份與隔離還原驗證（GATE PASS）

| 保護層級 | 保護版本與內容 | 隔離驗證結果 |
|---|---|---|
| **Layer 1：第二階段真人驗收穩定基線** | Git 標籤 `km-permanent-p2-b41202e9`（Web `b41202e9`）與 `km-permanent-p2-worker-4e046f5d`（歷史實際配套 Worker `4e046f5d`，非同 SHA）；原生 Docker 映像保護標籤與離線去重封存（皆為原始映像，非重建） | **PASS**：隔離容器（`--network none --read-only`）直接驗證 Layer 1 原生 Web 映像 **21 套件 304/304 PASS**＋`EN-DC`/`DEV-A100` 路由正確；配套原生 Worker 匯入 PASS |
| **Layer 2：Stage 3C 穩定基線** | Git 標籤 `km-permanent-stage3c-5c4bfb60`（Web＋Worker `5c4bfb60`）；原生 Docker 映像保護標籤與部署命令／設定／14 份靜態資產快照 | **PASS**：映像 digest、設定與 14 份靜態檔 SHA256 全數驗證一致 |
| **Layer 3：DEV 資料與設定保護** | PostgreSQL `km_control`、TimescaleDB `kb_timeseries_da40`、Qdrant 唯讀匯出（`170/157/3`）、Neo4j 唯讀邏輯匯出（`13` 約束／`7,238` 節點／`23,378` 關聯）、Storage（140 成員）與 14 份前端靜態資產 | **PASS（附 Neo4j 邊界）**：臨時隔離 PG 還原驗證 `km_csit_v2_jobs=20`、臨時隔離 TimescaleDB 還原驗證 `test_run=3 / test_measurement=1,233`；Neo4j Community 實體離線 `database dump` 依既有政策須維護窗口，已誠實記錄 |

### 二、Stage 3D 不可變映像驗證與主 DEV 3030 協調部署

| 驗證與部署項目 | 結果 | 實測證據 |
|---|---|---|
| **1. 真正不可變 Web／Worker 映像（無工作樹掛載）** | **PASS** | • **Web** `km-da40-web:stage3d-edaeeac7-3030`（37 檔）：`KM_STAGE3D_ENGINEERING_ANALYSIS=0` 與 `1` 下，21 Web 套件 **304/304**＋Stage 3B **6/6**＋Stage 3D **7/7** 全綠，外部 Vision 預設拒絕<br>• **Worker** `km-csit-worker:stage3d-edaeeac7-3030`（12 檔）：全模組語法匯入、Tesseract `chi_tra+eng`、外部 Vision 拒絕、離線 **77/77 PASS**、本機 Ollama `/api/tags` 連通（`has_gemma4_12b=True`） |
| **2. 主 DEV 3030 協調部署與保護確認** | **PASS** | `Pipeline.deploy` 協調升級（`rollback: false`、`RestartCount=0`、`HTTPS 3030 /health=200`、Worker `healthy`）；全域五開關全為 `0`（`3A=0`/`3B=0`/`3C=0`/`ALLOW_EXTERNAL_VISION=0`/`3D=0`），Web 後端啟用伺服器端核准試用白名單（前端不可控、不繞過 ACL）；6 佇列 `active=0`、14 靜態檔與 87 非目標容器零異動、兩層永久保護映像均完整保留 |
| **3. Playwright 前端基線回歸** | **PASS（3/3）** | [streaming_display.cjs](tests/frontend/streaming_display.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs) 全數 PASS |

### 三、實境前後對照（Stage 3D OFF vs 受控試用 ON）與自動化 Chromium 畫面驗收（**非真人 UI**）

| 實測情境（已部署映像 `edaeeac7`，相同授權 DEV 身分） | 耗時／首字 TTFT | 模型呼叫／Token（prompt / comp） | 引用／驗證／Stage 3D 狀態 | 關鍵觀測與誠實邊界 |
|---|---|---|---|---|
| **A1. 第二階段保護：`EN-DC` 純一般知識串流（試用 ON）** | 首字可見 **4.64s**（上游 TTFT **4.30s**，61 批 `delta`）／完整 **20.23s** | 1 次（`none`）／441 / 956（1,397） | `citations=0`、`stage3d=null`、`model_general_knowledge` | **PASS**：Stage 3D 零介入、零企業污染、真實 Chromium 確認下方顯示「知識來源：AI 一般知識」且無舊前綴 |
| **B1-OFF. 配對基準：`DEV-A100` vs `DEV-B200` 比較（Stage 3D OFF）** | 完整 **44.75s**（初稿 33.66s＋修訂 3.88s） | 2 次（`low`）／8,917 / 1,920（10,837） | 3 引用、`source_referenced`、`stage3d=null` | 完整比較表（DL/UL/TRP/TRS 門檻判定），2,283 字 |
| **B1-ON. 配對比較：`DEV-A100` vs `DEV-B200`（Stage 3D 試用 ON）** | 完整 **71.83s**（初稿 36.06s＋修訂 33.40s） | 2 次（`low`）／9,583 / 3,689（13,272） | 3 引用、`source_referenced`、`stage3d.active=true`（`controlled_trial_subject`、`compile_chunks_reused=4`、`query_time_vision=0`、`external_vision=false`） | 回答明確於首列區分「模擬數據，不得用於正式產品放行」並精確量化門檻差距（+150 / -80 Mbps、TRP/TRS 差 1.7 dB）；初稿僅增 2.4s，整體耗時增加係因輸出較長觸發較長修訂。另誠實記錄：因嚴守「不得全量重建索引」，活體既有 DEV 文件尚無 Stage 3B 預編譯 `structured_evidence`（`structured_resolved=0`），已於單元與隔離四庫驗證 3B/3C 讀回閉環 |
| **B2-ON. 跨庫圖譜＋TimescaleDB 趨勢查詢（試用 ON）** | 完整 **2.94s**（`neo4j` 125ms、`timescale` 66ms） | **0 次**／0 tok | `insufficient_evidence`、`stage3d.active=true` | **PASS（Fail-Closed 正向安全證據）**：`numeric_scope` 嚴格透過 CSIT 權威檢查 `km_test.test_run`，活體舊測報未具現行授權故拒絕洩漏與偽造趨勢，2.94s 誠實回覆證據不足 |
| **C1. 負向安全：非試用帳號白名單隔離** | 完整 **12.01s** | 1 次（`low`）／3,182 / 474（3,656） | 2 引用、0 警告、3 項延伸建議、`stage3d=null` | **PASS**：未列伺服器白名單之身分完全不啟用 Stage 3D；自動化 Chromium 亦完成 5 張實際前端截圖與 403 拒答驗證（0 `pageerror`） |

- **目前階段判定**：**第三階段整體維持 PARTIAL（待 Owner 真人試用驗收）**，不提前進入第四階段；Stage 3C 活體含圖／掃描 PDF 單來源實境編譯維持 `BLOCKED`；外部跨帳號／角色／部門／撤權與同部門 `TestReport` 原件驗收維持既有外部待辦。

## 2026-12-28 Stage 3C 候選映像驗證、主 DEV 3030 協調部署與受控收尾（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3C-DEPLOY-AND-CLOSE`。本輪未修改任何 `src/` 產品碼、第二階段問答核心／Prompt／Streaming／延伸知識／引用驗證／模型分流／ACL、Stage 3A／3B 已驗收能力、Production、CSIT 或 Shared Identity，未提前開發 Stage 3D，未進行任何外部 Vision 傳輸；完成全部部署門檻後協調升級主 DEV 3030 Web＋Worker 至 `5c4bfb60ee143305e71f70dd7370aaefb3369e29`（全域四開關維持 `0`）：

### 一、候選不可變映像驗證、`38/478` 回歸核對與協調部署結果

| 驗證與部署項目 | 結果 | 實測證據 |
|---|---|---|
| **1. `knowledge_access` `38/478` vs `37/451` 差異核對** | **PASS（零退化）** | 查明前輪差異唯一原因為臨時執行腳本設定 `logging.disable(logging.CRITICAL)`，抑制 `test_central_only`（27 題：`451+27=478`）對 `km.oidc.audit` INFO 稽核日誌的斷言；移除該抑制後重跑工作樹全部套件，恢復 **38 套件 478/478 PASS**（另 9 個既列歷史／主機缺 `psycopg` 套件與 Stage 3B 完全一致） |
| **2. 真正不可變候選映像直接驗收（無工作樹 `/app` 掛載）** | **PASS** | `5e50eec2..5c4bfb60` 零 `migrations/` 與相依套件變更；以 `--network none --read-only --tmpfs /tmp` 直接對內建 `/app` 實測：<br>• **Web 映像** `km-da40-web:stage3c-5c4bfb60-3030`（36 檔 overlay）：於 `KM_STAGE3C_MULTIMODAL_RAG=0` 與 `1` 下，21 套 Web 保護回歸皆 **304/304 PASS**＋Stage 3B **6/6 PASS**＋Stage 3C 開關 ON/OFF／竄改 Fail-Closed／外部 Vision 預設拒絕（`STAGE3C_EXTERNAL_VISION_NOT_AUTHORIZED`）**PASS**<br>• **Worker 映像** `km-csit-worker:stage3c-5c4bfb60-3030`（12 檔 overlay）：全模組語法與匯入 PASS、Tesseract 5.5.0＋`chi_tra`/`eng`＋`pdftoppm`/`pdfimages` OK、三階段開關預設 `0`＋外部 Vision 預設拒絕 PASS、離線測試 **77/77 PASS**（`funcs=53`＋`stage3c=6`＋`unittests=18`）；唯讀驗證連通本機 Ollama `/api/tags`（`has_gemma4_12b=True`） |
| **3. 主 DEV 3030 協調部署與四開關確認** | **PASS** | 沿既有 `Pipeline.deploy` 協調升級 `km-csit-v1-dev-worker-1` 與 `km-da40-web-1`（`rollback: false`、`RestartCount=0`），兩者均對齊 `5c4bfb60` 且全域明確維持 `KM_STAGE3A_COMPILE_RECONCILE=0`、`KM_STAGE3B_STRUCTURED_RAG=0`、`KM_STAGE3C_MULTIMODAL_RAG=0`、`KM_STAGE3C_ALLOW_EXTERNAL_VISION=0`；6 張佇列 `active=0`、14 份既有前端靜態檔與 87 個非目標容器零異動 |
| **4. 部署後健康與第二階段保護回歸** | **PASS** | 外部 `https://km-dev-da40.duckdns.org:3030/health` HTTP `200`、Worker `healthy`、活體 `query_plan` 路由（`EN-DC` `general_only=True`、`DEV-A100/B200` `general_only=False`）PASS、Playwright 現行 3 套（[streaming_display.cjs](tests/frontend/streaming_display.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)）**3/3 PASS**；未要求 Owner 重跑既有題目 |

### 二、單來源受控驗收（活體 DEV 稽核與已部署映像＋本機 `gemma4:12b` 閉環分開標示）

| 驗收範圍與項目 | 狀態 | 實測證據、耗時與邊界 |
|---|---|---|
| **A. 活體 DEV 3030 原生優先跳過與零殘留（`測試方法.pdf`，`compiled=True`）** | **PASS** | 單次程序帶入 `3A=1`/`3C=1`/`ollama_local:gemma4:12b`/`ALLOW_EXTERNAL_VISION=0`：`prepare`→`publish`→`reconcile` 驗證 `skipped_native_pages=[1]`、`14.35 ms`、`0` OCR、`0` Vision、`RECONCILED`、活體 Web 讀回原文 `pages=[1]`、`rollback_revision` 後四庫與原檔雜湊 **`zero_residue_exact_match=true`** |
| **B. 活體 DEV 3030 含圖／掃描 PDF 單來源四庫多模態編譯** | **BLOCKED（誠實標記，不冒充 PASS）** | 盤點現行活體 DEV 全部 20 筆 Active Completed v2 紀錄：12 筆 `compiled=True` 皆為純文字／Excel／DOCX（0 張掃描頁／內嵌圖）；唯二合法授權含圖 PDF（`MT8821C_Product Brochure.pdf`、`Askey_SIT_ MT8821C 修改檔 V1.pdf`，`CsitInternal / DA40 / Active`）皆屬早期 `compiled=False` 紀錄，實測 `prepare_revision` 嚴格 Fail-Closed 拒絕（`COMPILE_SOURCE_VERSION_MISMATCH`），絕不竄改 `normalized.json` 或繞過譜系驗證 |
| **C. 已部署不可變映像（Worker＋Web `5c4bfb60`）＋DGX 本機 `gemma4:12b`（`think=false`）合成四庫閉環** | **PASS（獨立合成閉環，非活體含圖檔）** | 使用實際已部署映像於臨時四庫沙盒連通本機 Ollama `gemma4:12b`（`keep_alive=0`，外部 Vision 確認拒絕）：<br>• **2 頁合成掃描 PDF**：第 1 頁原生跳過、第 2 頁 Tesseract OCR **`606.35 ms`**、`0` Vision 呼叫、`ocr_candidate`、`Timescale rows=0`，已部署 Web 讀回 `page=2`＋`bounding_box`＋`source_download_ref=True`<br>• **合成 RvR 曲線 PNG**：本機 `gemma4:12b` **`17.63 s`**（含冷載與卸載）、`379` prompt＋`253` completion tok、`rvr_curve`/`vision_description`/`formal_eligible=False`/`flags=[]`/`Timescale rows=0`，已部署 Web 讀回 `bounding_box` 與原圖定位<br>• **去重快取與 ACL／竄改隔離**：二次重跑快取命中 **`15.81 ms`**（**`0` Vision 呼叫**）、跨部門 `acl_scope_hash` 快取隔離、跨來源讀取與竄改 `formal_measurement_eligible=True` 全遭 Fail-Closed 阻擋、開關關閉回傳空<br>• **DGX 資源與無干擾**：`gemma4:12b` 測畢即卸載（`gemma4_unloaded=True`），不強制卸載其他服務模型，系統可用記憶體維持 `103.69 → 102.68 GB` |

### 三、Stage 3C 完成判定、剩餘限制與 Stage 3D 進入條件

- **Stage 3C 完成判定**：**PARTIAL（受控部署收尾完成；活體 DEV 含圖樣本單來源編譯 BLOCKED）**——候選映像驗證、主 DEV 3030 協調部署（`5c4bfb60`，四開關皆維持 `0`）、外部 Vision 零外傳鎖定、活體原生優先跳過零殘留與已部署映像本機 `gemma4:12b` 合成閉環皆 **PASS**；待活體 DEV 透過正式入庫補入具 `intelligence.compiled` 譜系之合法授權含圖／掃描 PDF 後即可補完活體單來源實境驗證。第三階段整體維持 **PARTIAL**。
- **剩餘限制**：(1) 活體 DEV 缺具 `compiled=True` 譜系之含圖／掃描 PDF 樣本；(2) 多模態證據維持查詢讀回與原圖定位，未改寫第二階段凍結問答 Prompt；(3) 曲線未標示數值插值估讀、低品質／亂碼／空白圖維持 `unresolved`；(4) Office 內嵌向量圖尚未納入（Worker 無 `soffice`）。
- **Stage 3D（按需 Hybrid／Reranking、GraphRAG 與 Agentic 深度工程分析）進入條件**：技術基礎已就緒（第二階段問答核心凍結且保護網綠燈、Stage 3A／3B／3C 已協調部署對齊 `5c4bfb60` 且全域開關維持 `0`），須待 **Owner 明確核准啟動 Stage 3D** 並核定：(1) 是否於 Stage 3D 採獨立開關納入按需 Reranking／Neo4j 工程圖譜串接／TimescaleDB 跨版本趨勢；(2) 是否同步由 CSIT DEV 補送一份含圖／掃描 PDF 以解除 Stage 3C 活體單來源 `BLOCKED`。

## 2026-12-28 Stage 3C Multimodal RAG 候選實作與隔離驗收（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3C-CANDIDATE`。沿用既有 `pdf_ocr.py`、`image_reader.py`、`document_intelligence.py`、`incremental_compile.py`、`facts.py`（未重建解析／RAG 管線，不動第二階段問答／Prompt／Streaming／延伸知識／引用驗證／模型分流／ACL 與 Stage 3A／3B，不部署現行 DEV 3030），所有新能力由獨立 Feature Flag **`KM_STAGE3C_MULTIMODAL_RAG`**（預設 `'0'` 關閉）控制：

### 一、視覺與 OCR 模型實測盤點（僅純合成工程圖樣本，零企業資料外傳）

| 引擎／模型 | 執行位置與資料邊界 | 合成 RvR 圖實測結果 | 耗時／Token／資源觀測 | 採用建議 |
|---|---|---|---|---|
| **Tesseract 5.5.0（`chi_tra+eng` TSV）** | DGX 本機（Worker 內建，零外傳） | 2 頁混合掃描 PDF：第 1 頁原生文字跳過、第 2 頁純掃描表格精準讀出 `5180 MHz`/`18.5 dBm`/`920 Mbps`＋信心值與框座標 | `0.66 s`／`0` Vision 呼叫／`0` Token | **掃描文字與圖片表格優先使用** |
| **Ollama `gemma4:12b`（`think=false`）** | DGX 本機 GB10（`127.0.0.1:11434`，**零外傳**，已預裝無需下載） | 六類合成工程圖全數準確分類、讀出可見標籤與單位、零幻覺旗標；注意預設開啟 `thinking` 會耗盡 Token 回空字串，須明設 `think: false` | 首張冷載 `17.85 s`、熱態 `7.72–10.22 s`；`335–379` prompt＋`146–258` completion tok；峰值 VRAM `10.03 GB`（`119.69 GB` 統一記憶體餘裕 `>104 GB`），`keep_alive: 0` 測畢即釋放為空 | **推薦為企業內網零外傳主用視覺模型** |
| **Ollama `gemma4:e4b`（`think=false`）** | DGX 本機（零外傳） | 可理解圖表類型與軸線，但漏掉曲線數據標籤（`1240/820/185 Mbps`） | `10.12 s`、`240/173` tok（6.58 GB） | 精度不如 `gemma4:12b`，不建議主用 |
| **Sub2API `gpt-5.6-luna`** | 既有核准閘道（上游屬外部服務，**未經授權嚴禁送入原始企業圖**） | 合成 RvR 圖 10/10 標籤精準輸出 | `7.08–9.28 s`、`511` prompt＋`321–440` completion tok（含 `114–262` reasoning tok） | 保留 `openai_approved` 適配器，預設鎖定須明設 `KM_STAGE3C_ALLOW_EXTERNAL_VISION=1` 才放行 |

### 二、候選實作、六類合成工程樣本與隔離四庫驗證結果（Commit `5c4bfb60`）

| 驗證項目 | 結果 | 實測證據 |
|---|---|---|
| **1. Feature Flag 預設關閉一致性** | **PASS** | `KM_STAGE3C_MULTIMODAL_RAG=0`/未設時，`understand()`、`compile_document()`、`chunk_understanding()`、`prepare_revision()` 與 `facts.multimodal_evidence_records()` 100% 維持既有行為，不輸出 `multimodal` 欄位 |
| **2. 真實掃描 PDF 解析、原生優先與原圖回連** | **PASS** | 實境 2 頁 PDF（第 1 頁原生文字＋第 2 頁純掃描光柵表格）實測：第 1 頁自動跳過 OCR／Vision（`skipped_native_pages=[1]`）；第 2 頁經 `pdftoppm`＋Tesseract TSV 產出 `ocr_candidate`（保留 `page=2`、`bounding_box`、`asset_locator` 與 `source_download_ref=True`），且 OCR 數值**零滲漏**至原生 `observations`/`properties`/`Timescale` |
| **3. 六類代表性工程圖片通用契約實測** | **PASS** | 掃描 PDF 文字表格（OCR `0.66s`）、RvR 曲線（`17.85s`）、RF 頻譜圖（`10.22s`）、天線場型圖（`8.54s`）、儀器量測截圖（`7.72s`）、測試架構方塊圖（`8.74s`）全數經 DGX 本機 `gemma4:12b` 實測通過，完整保留 `source_version`/`page`/`image_id`/`bounding_box`/`asset_locator`/`ocr_text`/`visual_description`/`recognized_labels`/`recognized_units`/`evidence_type`/`verification_status`，且全數 `formal_measurement_eligible=False`、`pass_fail_eligible=False`；二次重跑快取命中（`cache_hits=1`、`vision_calls=0`） |
| **4. 錯誤 OCR、虛構估讀數值與竄改攔截** | **PASS** | 空白／低變異圖→`unresolved`（0 Vision 呼叫）；低信心亂碼 OCR→`unresolved`（清空雜訊）；Vision 幻覺未印數值或「approximately / estimated from curve」猜測詞→明標 `vision_unverified_numeric_claim`／`vision_guess_language_detected` 且禁作正式實測；`unreadable_or_uncertain=true`→降級 `unresolved`；竄改 Qdrant `formal_measurement_eligible=True`／`source_version`／`chunk_digest`→Fail-Closed 拒絕 |
| **5. ACL 範圍去重快取、預算上限與外傳防護** | **PASS** | 同圖同版同 `acl_scope_hash` 命中快取（0 重複呼叫）；跨部門 `acl_scope_hash` 或換版必不共用快取；`max_vision_calls=0` 正確阻擋；非本機 Ollama URL、`:cloud` 模型與未授權外部 `openai_approved` 全數 Fail-Closed 拒絕 |
| **6. 隔離四庫 E2E（編譯／發布／對帳／竄改／撤權／換版／無損回退）** | **PASS** | 獨立 `--internal` 四庫沙盒（TimescaleDB／Qdrant／Neo4j／Storage，測畢已清除）驗證 2 頁掃描 PDF＋獨立 RvR PNG：`RECONCILED`、`Timescale rows=0`、Neo4j 零 OCR 滲漏、Qdrant `multimodal` 竄改觸發 `COMPILE_VECTOR_INTELLIGENCE_MISMATCH`、跨來源查詢回傳空、撤權阻擋回退、`Superseded` 版本阻擋讀取與對帳、合法回退 `ROLLED_BACK` 無損 |
| **7. 第二階段與 Stage 3A／3B 保護回歸網** | **PASS** | Worker 離線沙盒 **74/74 PASS**（Stage 3A 7/7＋Stage 3B 8/8＋Stage 3C 6/6＋既有 `document_understanding` 23/23＋`test_pdf_ocr` 10/10＋`test_v2_patch_image` 20/20）；不可變 Web 映像 21 套件於 `KM_STAGE3C_MULTIMODAL_RAG=0` 與 `1` 下皆 **304/304 PASS**；工作樹 `knowledge_access` **37 套件 451 PASS**（另 10 歷史／主機相依套件如實排除）；Playwright 現行 3 套 **3/3 PASS**；主 DEV 3030 零異動 |

### 三、尚不支援或刻意維持 `unresolved` 的格式與邊界

- 無標示刻度／未印數值之曲線點插值估讀（刻意禁止由曲線外觀反推數值，僅輸出視覺趨勢描述並保留原圖定位供人工核對）。
- 極度模糊、反光、低解析度、破損或空白／低變異圖片、低信心亂碼 OCR（`<45` 信心值）→ 維持 `unresolved`。
- Office 內嵌向量圖／SmartArt／未轉檔 `.pptx`/`.docx` 內部物件（現行 Worker 無 `soffice`，尚未納入 Stage 3C 編譯轉換）。
- 多模態證據目前完成「入庫編譯＋四庫治理＋查詢讀回與原圖定位」，尚未接線修改第二階段凍結之 AI 問答 Prompt（不讓一般文字問答觸發 Vision AI）。

## 2026-12-28 Stage 3B 候選映像驗證、主 DEV 3030 協調部署與單來源實境收尾（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3B-DEPLOY-AND-CLOSE`。本輪未修改任何 `src/` 產品碼、第二階段問答核心、Prompt、Streaming、延伸知識、引用驗證、模型分流、ACL、Production、CSIT 或 Shared Identity，亦未提前開發 Stage 3C／3D；完成全部部署門檻後協調升級主 DEV 3030 Web＋Worker 至 `5e50eec27f70663a9d519e7a6e8c2bb77f466b59`（全域雙開關維持 `0`），並完成單來源實境受控驗收與零殘留核對：

### 一、候選映像驗證、實境跨頁 PDF 補測與協調部署結果

| 驗證與部署項目 | 結果 | 實測證據 |
|---|---|---|
| **1. 實境兩頁 PDF 解析管線跨頁延續與相鄰異表防誤併** | **PASS** | 僅補測試（`4681735b`，零 `src/` 改碼），以真實兩頁 PDF 經 `Parser().parse()`（`pdfplumber`→`pdf_tables`→`continue_header`→`understand`）實測：`3B=0` 不延續；`3B=1` 幾何對齊（無顯式「續表」）延續表頭並解析第 2 頁 3 列數據；插入新章節標題（`Table 2: Separate Thermal Table`）或欄邊界偏移 `30pt` 之相鄰異表皆**絕不誤併**，明確保留 `unresolved`（`unresolved_header`） |
| **2. Web／Worker 版本差異、相依套件與資料結構核對** | **PASS** | `28c6315e..5e50eec2` 零 `migrations/` 與相依套件變更；Web 35 檔 overlay 僅更新 3 檔（`document_tables.py`、`document_intelligence.py`、`zone_pages/facts.py`），Worker 10 檔 overlay 僅更新 3 檔（`document_tables.py`、`document_intelligence.py`、`incremental_compile.py`），其餘第二階段檔案 100% 位元一致 |
| **3. 真正不可變候選映像直接驗收（無工作樹 `/app` 掛載）** | **PASS** | 以 `--network none --read-only --tmpfs /tmp` 直接對內建 `/app` 實測：<br>• **Web 映像** `km-da40-web:stage3b-5e50eec2-3030`：於 `KM_STAGE3B_STRUCTURED_RAG=0` 與 `1` 下，21 套 Web 保護回歸皆 **304/304 PASS**＋Stage 3B 讀回與比較 **6/6 PASS**<br>• **Worker 映像** `km-csit-worker:stage3b-5e50eec2-3030`：全模組語法與執行期匯入 PASS、雙開關預設 `0` PASS、`document_understanding` 23/23＋Worker `CompilationTests`/`test_report_replacement` 18/18＋實境 Excel 合併表頭／`#DIV/0!`＋實境兩頁 PDF 跨頁與相鄰異表防誤併 **ALL PASS** |
| **4. 主 DEV 3030 協調部署與雙開關確認** | **PASS** | 沿既有 `Pipeline.deploy`（含 journal 與原子回退）協調升級 `km-csit-v1-dev-worker-1` 與 `km-da40-web-1`（`rollback: false`、`RestartCount=0`），兩者均對齊 `5e50eec2` 且全域明確維持 `KM_STAGE3A_COMPILE_RECONCILE=0`、`KM_STAGE3B_STRUCTURED_RAG=0`；全數 6 張入庫／回呼／刪除佇列 `active=0`、14 份既有前端靜態檔（含 `kb-nginx` 2 支 JS）雜湊零異動、87 個非目標容器零異動 |
| **5. 部署後健康與第二階段無退化 Smoke** | **PASS** | 外部 `https://km-dev-da40.duckdns.org:3030/health` HTTP `200`、Worker `healthy`、Web 活體第二階段路由（`EN-DC` `general_only=True`、`DEV-A100/B200` `general_only=False`）PASS、Playwright 現行 3 套（[streaming_display.cjs](tests/frontend/streaming_display.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)）**3/3 PASS**；未要求 Owner 重跑既有題目 |

### 二、單來源實境受控驗收與零殘留核對

採用活體 DEV 合法授權且含工程表格之合成樣本 **`衰減設定.xlsx`**（`EquipmentAttachment` v1、`DEV simulation` 工作表、`accessScope=CsitInternal`、`owningDepartment=DEV Test`、`isRevoked=false`、`permissionVersion=1`），全程不變更主 DEV 3030 全域設定，僅於單次測試程序傳入 `KM_STAGE3A_COMPILE_RECONCILE=1`＋`KM_STAGE3B_STRUCTURED_RAG=1`（零額外模型呼叫）：

| 實境受控驗收項目 | 狀態 | 實境證據與明確邊界 |
|---|---|---|
| **1. `structured_evidence` 產出與四庫一致性** | **PASS** | `prepare_revision`→`publish_revision`→`reconcile_revision` 回報 `status=RECONCILED`、`structured_evidence_resolved=3`、`structured_evidence_unresolved=0`；四庫全驗證通過（`Storage` 獨立暫存檔驗證、`Qdrant` `km_csit_docs` 1 筆 shadow point、`Neo4j` 7 `:CsitCompilationEntity`＋6 `:CsitCompilationRelation` 共 13 節點、`Timescale` `rows=0 / no_timestamped_or_registered_report_values`） |
| **2. 既有 Web 查詢架構結構化證據讀回與定位** | **PASS（結構化讀回，非 AI 完整問答）** | 單次 Web 程序（`KM_STAGE3B_STRUCTURED_RAG=1`）實測：`ReportPublication.compilation(ref)` 正確解析、`ZoneCatalog.documents(['設備儀器專區'])` 與 `ZoneCatalog.search('衰減設定', ['設備儀器專區'], 20, mode='hybrid')` 以 `vector`＋`fulltext` 雙命中取回該 shadow point，`facts.structured_evidence_records()` 完整讀回 3 筆結構化紀錄（`D9=92.4 dB`、`D10=91.8 dB`、`D11=93.1 dB`，`unit_source='unit_column'`，保留 `sheet="DEV simulation"`、精確儲存格定位、`source_version` 與 `Trial / Frequency (GHz) / Setting (dB) / Note: simulated` 條件）。同文件 `D9` 與 `D10` 經 `assess_comparability` 正確判為 `not_comparable_or_insufficient`（`same_doc_distinct=True`、`no_shared_conditions`）。**註：本項僅證明「結構化證據編譯與查詢讀回／可比性成功」，未接入或修改第二階段凍結之 AI 問答 Prompt，不得冒充 AI 完整問答整合** |
| **3. 正負向 ACL 與全域預設關閉核對** | **PASS** | 未授權合成身分遭 Fail-Closed 拒絕（`AccessDenied: KM_SOURCE_AUTHORITY_UNAVAILABLE`）；同時確認活體 `km-da40-web-1` 全域 `KM_STAGE3A_COMPILE_RECONCILE=0`、`KM_STAGE3B_STRUCTURED_RAG=0` 下 `stage3b_structured_rag_enabled()=False` 且結構化讀回為 0（100% 維持既有行為） |
| **4. 無損回退與四庫零殘留核對** | **PASS** | `rollback_revision` 狀態 `ROLLED_BACK`（讀回 `None`），精準移除 1 筆 Qdrant shadow point、13 個 Neo4j 編譯節點、1 筆 PG `Compile:<rev>` checkpoint 與暫存目錄；前後快照比對 PG、Qdrant、Neo4j、TimescaleDB 及原 `.xlsx`/`normalized.json` 雜湊 **`phase_d_zero_residue_exact_match=true`**（100% 零殘留） |

### 三、Stage 3B 完成判定、剩餘限制與 Stage 3C 進入條件

- **Stage 3B 完成判定**：**PASS（受控範圍收尾完成）**——候選不可變映像驗證、主 DEV 3030 Web＋Worker 協調部署（`5e50eec2`，雙開關維持 `0`）與單來源實境受控驗收全數通過且零殘留；第三階段整體維持 **PARTIAL**（3C–3D 未啟動）。
- **剩餘限制**：
  1. 結構化證據已打通至編譯與 `ZoneCatalog`／`facts` 查詢讀回，尚未接線至第二階段凍結之 AI 問答生成 Prompt（不冒充 AI 完整問答整合）。
  2. 掃描影像型／純圖片 PDF 表格、圖表曲線、無表頭且欄邊界不對齊之自由排板、單位缺失／衝突及 Excel 公式錯誤格（`#DIV/0!` 等）仍刻意保留 `unresolved`。
  3. 實境 DEV 受限於既有範圍邊界：Spec v1.3 `km_csit_doclib_jobs` 缺 `source_entity_id`/`event_id`、早期無 `intelligence.compiled` 舊檔由 `prepare_revision` Fail-Closed 拒絕、活體同部門 `TestReport` 仍受外部測試身分缺口阻擋。
- **Stage 3C（Multimodal RAG）進入條件**：已具備技術進入條件——(1) 第二階段問答核心凍結且保護回歸網綠燈；(2) Stage 3A／3B Web＋Worker 已協調對齊 `5e50eec2`（全域雙開關維持 `0`）且四庫增量編譯與結構化證據具隔離與實境零殘留證據；(3) 須待 Owner 明確核准啟動 Stage 3C 並確認合法測試含圖／掃描 PDF 樣本與核准視覺模型範圍（採獨立 Feature Flag、不動第二階段核心與現有索引）。

## 2026-12-28 Stage 3B Structured RAG 候選實作與隔離驗收（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3B-CANDIDATE`。沿用既有 `document_tables.py`、`document_intelligence.py`、`incremental_compile.py`、`facts.py`（未另建平行解析／RAG 架構，不動第二階段核心，不提前實作 3C／3D，不部署現行 DEV 3030），所有新能力由獨立 Feature Flag **`KM_STAGE3B_STRUCTURED_RAG`**（預設 `'0'` 關閉）控制：

### 一、候選實作與隔離驗證結果（Commit `5e50eec2`）

| 驗證項目 | 結果 | 實測證據 |
|---|---|---|
| **1. Feature Flag 預設關閉一致性** | **PASS** | `KM_STAGE3B_STRUCTURED_RAG=0`/未設時，`understand()`、`compile_document()`、`chunk_understanding()`、`comparison()`、`extract_header_unit()`、`continue_header()` 與 `facts` 新輔助函式 100% 維持既有行為，不輸出 `structured_evidence` |
| **2. 合併儲存格、多層表頭與單位副表頭（實境 Excel）** | **PASS** | 透過 `openpyxl` 建置真實 `.xlsx`（`5GHz 80MHz`／`6GHz 160MHz` 合併群組表頭＋指標副表頭＋單位副表頭列＋`#DIV/0!` 公式錯誤格），經 `Parser().parse()` 實測：3 筆正確解析（`unit_source='subheader_row'`、保留 `sheet/cell/merge/anchor/header_path` 與 `product_dut`/`firmware_version`/`band`/`bandwidth`），`#DIV/0!` 精準標記 `unresolved`（`formula_error`） |
| **3. 跨頁表格幾何表頭延續與負向防護** | **PASS** | 開關關閉時無顯式「續表」不延續；開啟時相鄰頁底／頁頂＋欄寬／欄邊界誤差 `<=3pt`＋數值相容即延續並標記 `continuation_mode='geometric'`；遇新章節標題或不同 `caption_key` 嚴格阻擋 |
| **4. 非括號單位、註腳單位／條件綁定與表間隔離** | **PASS** | 正確解析 `Throughput, Mbps`、`TX Power [dBm]`、`Latency / ms`、`Throughput in Mbps` 與註腳單位（`* Note: Aux Metric values are in dBi.`），綁定 6 類條件（`product_dut`/`firmware_version`/`band`/`channel`/`bandwidth`/`temperature`/`protocol`/`test_configuration`＋精確字元偏移）；實證 Table 1 條件不外洩至同文件 Table 2 或無條件 Table 3 |
| **5. 錯單位、缺單位、非數值與無表頭攔截** | **PASS** | 格內 `15 mW` 與欄單位 `dBm` 衝突→`unresolved`（`unit_conflict`）；無單位裸數值 `42.5`→`unresolved`（`missing_unit`，不猜單位）；文字欄值→`non_numeric_value`；無標示散文表→`unresolved_header` |
| **6. 跨文件三級條件可比性與同文件異條件防護** | **PASS** | 正確區分：**可直接比較**（`direct_comparable`，計算精確 `Decimal` 差值、`causal_conclusions=[]`）、**僅能條件式比較**（`conditional_comparable`，列明 `shared_conditions`/`differing_conditions`、不計算盲目差值）、**條件不足或不可直接比較**（`not_comparable_or_insufficient`：含 `unit_mismatch` 不暗中換算、`conditions_insufficient`、`incompatible_domain_conditions`、`unresolved_item`）；同文件不同溫度實證標記 `same_document_distinct_conditions=True`，絕不假設條件相同 |
| **7. 隔離四庫編譯發布、查詢讀回、ACL／竄改攔截與無損回退** | **PASS** | 於獨立 `--internal` 四庫沙盒（TimescaleDB／Qdrant／Neo4j／Storage，測畢已清除）以雙份真實 `.xlsx` 同時開 `KM_STAGE3A_COMPILE_RECONCILE=1`＋`KM_STAGE3B_STRUCTURED_RAG=1` 實測：`prepare`→`publish`→`reconcile`（`structured_evidence_resolved=3, unresolved=1`）→由 Qdrant 讀回經 `compiled_structured_evidence`＋`facts.compare_passage_evidence` 產出三級跨文件比較→無損 `rollback_revision`；來源不符、內容竄改與 `analysis_eligible=False` 全數 Fail-Closed 拒絕 |
| **8. 效能觀測（零額外模型呼叫）** | **PASS** | 50 次 `understand()` 實測平均耗時：開關 OFF `0.332 ms` → 開關 ON `0.675 ms`（增幅 **+0.343 ms**，純確定性解析、零新增模型呼叫） |
| **9. 第二階段凍結保護回歸網** | **PASS** | `tests/document_understanding/` **37/37 PASS**（含 Stage 3B 7/7＋Stage 3A 7/7＋既有 23/23）；工作樹 `knowledge_access` **38 套件 478/478 PASS**（另 9 個歷史／主機缺相依套件維持既有排除紀錄，未冒充 PASS）；不可變 Web 映像（`stage3a-28c6315e` 掛載候選檔 `:ro`）21 套件於 `KM_STAGE3B_STRUCTURED_RAG=0` 與 `1` 下皆 **304/304 PASS**；Playwright 現行 3 套 **3/3 PASS** |

### 二、尚無法可靠解析而明確保留 `unresolved` 的格式

- 掃描影像型／純圖片 PDF 表格（無文字層或僅圖表曲線，留待 Stage 3C Multimodal OCR／視覺模型）。
- 無表頭、無框線且欄邊界不對齊之自由排板／多欄報表，或同一儲存格混雜多重未標示數值且無明確分隔／標籤者。
- 欠缺明示單位或格內／欄頭／註腳單位互相衝突之欄位，以及 Excel 公式錯誤格（`#REF!`/`#DIV/0!`/`#VALUE!`/`#N/A`）與縮放記號（如 `5.16M` 搭配 `bps` 表頭，不自動換算）。
- 跨頁但中間插入新章節標題、更換表題或欄邊界漂移超過 `3pt` 之表格（刻意保守阻擋，避免錯併不同測試表）。

## 2026-12-28 Stage 3A 單來源實境受控驗收與收尾（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3A-SINGLE-SOURCE-ACCEPT`。維持主 DEV 3030 Web／Worker 現行 `28c6315e` 全域設定（`KM_STAGE3A_COMPILE_RECONCILE=0`）零異動，僅於單次受控測試程序傳入 `KM_STAGE3A_COMPILE_RECONCILE=1` 驗證實際 Compile-time RAG 入庫、發布、四庫對帳、既有查詢讀回與無損清理：

| 驗收項目 | 狀態 | 實境證據與邊界說明 |
|---|---|---|
| **1. 單一合法授權 DEV 樣本編譯與發布（單次程序 `KM_STAGE3A_COMPILE_RECONCILE=1`）** | **PASS** | 採用活體 DEV 已授權 v2 樣本 `測試方法.pdf`（`EquipmentAttachment` v1、`accessScope=CsitInternal`、`owningDepartment=DEV Test`、`isRevoked=false`、`permissionVersion=1`），通過即時 CSIT DEV ACL 驗證並執行 `prepare_revision` → `publish_revision`（`revision=0a0a8fcc...`），產出 `document_intelligence`（`sections=1`、`observations=1`、`properties=10`）與原始 PDF 第 1 頁定位（`{"kind":"pdf_page","pages":[1]}`） |
| **2. 四庫一致性對帳（`reconcile_revision`）** | **PASS** | 單次受控程序通過四庫唯讀對帳（`status=RECONCILED`）：`Storage`（獨立暫存目錄驗證原檔雜湊一致）、`Qdrant`（`km_csit_docs` 單一獨立 shadow point `b146075d...`，含完整 `document_intelligence` 與 `pdf_page` 定位、`index_state=Superseded` 不干擾舊讀者）、`Neo4j`（獨立 `:CsitCompilationEntity` 3 節點＋`:CsitCompilationRelation` 2 節點）、`Timescale`（`rows=0`、`no_timestamped_or_registered_report_values`，零異動 `km_test.*`；`TestReport` 實寫四庫已於前輪隔離 TimescaleDB 驗證通過） |
| **3. 既有 Web 查詢機制與 ACL 正負向驗證** | **PASS** | 不改第二階段問答核心、維持 Web 全域 `KM_STAGE3A_COMPILE_RECONCILE=0`，由活體 `km-da40-web-1` 實測：`ReportPublication.compilation(ref)` 解析至 `0a0a8fcc...`；`ZoneCatalog.source_zones()` 回傳 `["equipment"]`；`ZoneCatalog.documents()` 與 `ZoneCatalog.search(..., mode="hybrid")` 均合法取回該編譯 shadow point（`vector`＋`fulltext` 雙命中、帶 `document_intelligence` 與「第 1 頁」定位、`revision_id` 對應原件）。另實測跨部門樣本（`DEV_SYNTHETIC_TEST_DEV-A100_performance_report.pdf`，`DepartmentExclusive / CSIT`）與未授權身分皆遭真實 ACL Fail-Closed 拒絕（0 筆外洩） |
| **4. 專屬產物無損回退與零殘留核對** | **PASS** | 執行 `rollback_revision` 移除 `CompileActive`（讀回 `None`），並精準清除本次 1 筆 Qdrant shadow point、5 個 Neo4j 編譯節點、1 筆 PG `Compile:<rev>` checkpoint 與暫存目錄；前後快照比對 PG checkpoints（`6/20/78`、`CompileActive=0`）、Qdrant（`170/157/3/32380`＋原樣本點雜湊）、Neo4j（`7238` 節點／`23378` 關聯）、TimescaleDB（`3/1233`）及原檔雜湊 **100% 完全一致** |
| **5. 實證範圍邊界（非退化，本輪不改碼）** | 明確記錄 | (a) Spec v1.3 `km_csit_doclib_jobs` 缺 `source_entity_id`/`event_id`，現行 `CompilationStores`＋`V2QdrantWriter` 僅支援 v2 任務表（v1.3 樣本未強行改碼或繞過）；(b) 早期未帶 `intelligence.compiled` 譜系之舊檔（如 `SYNTH-KM-ISO-DOC-INTERNAL-01.pdf`）由 `prepare_revision` Fail-Closed 拒絕（`COMPILE_SOURCE_VERSION_MISMATCH`），確保不憑空補造來源版本；(c) 活體同部門 `TestReport` 仍受限外部測試身分缺口，維持不冒充 PASS |

- **Stage 3A 完成狀態**：**PASS（受控範圍收尾完成，全域開關維持 `KM_STAGE3A_COMPILE_RECONCILE=0`，未發現實證缺陷故零改碼、零重部署）**；第三階段整體維持 **PARTIAL**（3B–3D 尚未啟動）。
- **Stage 3B 進入條件**：已具備進入條件——(1) 第二階段問答核心凍結且保護回歸網綠燈；(2) Stage 3A Web＋Worker 已協調對齊 `28c6315e` 且四庫增量發布／對帳／回退均具隔離與實境零殘留證據；(3) 須待 Owner 明確核准啟動 Stage 3B（Structured RAG：複雜合併格／幾何跨頁表頭／非括號單位／測試條件綁定與跨文件條件可比性閘門，採獨立 Feature Flag、不動第二階段核心與現有索引）。

## 2026-12-28 Stage 3A 候選映像核對與主 DEV 3030 受控協調部署（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3A-DEV-DEPLOY`。完成全部部署前核對條件後，以既有 `Pipeline.deploy`（含 journal 與原子回退）協調部署主 DEV 3030 Web＋Worker 至 `28c6315e90667fc4e6684eb181f9d6c463ae94fa`，維持 `KM_STAGE3A_COMPILE_RECONCILE=0`（不開啟全域編譯對帳、不修改既有資料與索引、不提前實作 3B／3C／3D）：

| 核對與驗收項目 | 狀態 | 實測證據 |
|---|---|---|
| **1. Web／Worker 版本差異、相依套件與 DB 結構核對** | **PASS** | `4e046f5d..28c6315e` 零 `migrations/` 與相依套件變更（Web／Worker 同為 Python `3.12.13`、`psycopg 3.3.6`、`neo4j 6.3.1`、`qdrant-client`）；活體 `km_csit_v2_jobs.index_state` 欄位已存在；Worker 47 支 `csit_integration_v1` 僅 4 檔差異（`report_publication.py`、`incremental_compile.py`、`doclib_client.py`、`source_paths.py`），Web 35 檔 overlay 僅 1 檔差異（`report_publication.py`），其餘第二階段檔案 100% 位元一致 |
| **2. 完整候選映像隔離驗收（Worker＋Web 分開實測）** | **PASS** | 建置不可變單層映像 `km-csit-worker:stage3a-28c6315e-3030`（10 檔）與 `km-da40-web:stage3a-28c6315e-3030`（35 檔）：<br>• **Worker 映像直接實測**（不掛載工作樹 `/app`）：全模組語法與匯入 PASS、`KM_STAGE3A_COMPILE_RECONCILE=0` 預設關閉 PASS、`tests/document_understanding`＋`test_report_replacement` **41/41 PASS**；於獨立 `--internal` 四庫沙盒直接執行完整映像生命週期（情境 A／B／C：`Superseded` 阻擋、撤權／刪除回退阻擋、四庫對帳）**ALL PASS**<br>• **Web 映像直接實測**：21 Web 套件 **304/304 PASS**＋`AccessContext` `GENERATION_CHANGED`＋`ReportPublication` `index_state='Active'` 核對 PASS |
| **3. 既有入庫佇列、世代與資料結構安全確認** | **PASS** | 部署前後 `queue-check` 6 張入庫／刪除／回呼表全為 `active=0`、0 筆 Redis 待處理鍵、0 筆 `COMPILE_ACTIVE` checkpoint、0 筆 Web 進行中問答；未清除佇列、未強制重新派送、未觸發重編譯 |
| **4. 主 DEV 3030 協調部署與開關狀態** | **PASS** | 沿既有 `Pipeline.deploy` 協調升級 `km-csit-v1-dev-worker-1` 與 `km-da40-web-1`（雙容器 `KM_STAGE3A_COMPILE_RECONCILE=0`、`RestartCount=0`、零回退觸發）；全部 10 檔 Worker＋35 檔 Web overlay 雜湊、掛載、網路與政策檔一致；87 個非目標容器指紋零異動 |
| **5. 部署後健康、靜態資產、資料零變動與問答回歸** | **PASS** | 外部 `https://km-dev-da40.duckdns.org:3030/health` HTTP `200`、Worker `healthy` 且啟動無錯誤、Web `/api/auth/me` HTTP `200`；活體實測 `KM_STAGE3A_COMPILE_RECONCILE=0` 下 `reconcile_revision()` Fail-Closed 拋出 `STAGE3A_RECONCILE_DISABLED` 且 `ReportPublication` 唯讀執行 `index_state='Active'` SQL 正常；PG 各任務表與 Qdrant 3 集合（`170/157/3`）筆數部署前後 100% 相同；14 份既掛載靜態資產（含 2 支 JS 於 `kb-nginx` 實讀）零異動；Playwright 現行 3 套 **3/3 PASS**＋活體 Web `EN-DC` 一般知識與產品比較路由 Smoke **PASS**；未要求 Owner 重跑既有題目 |

## 2026-12-28 Stage 3A Compile-time RAG 深化候選實作與隔離四庫驗收（前輪保留）

證據 ID：`KM-QA-20261228-STAGE3A-CANDIDATE`。核准啟動 Stage 3A（不提前實作 3B／3C／3D，不重構入庫服務，不動第二階段問答／前端／Prompt／Adaptive RAG／Streaming／延伸知識／引用驗證核心），於 100% 獨立隔離 `--internal` 四庫沙盒（同版 `timescale/timescaledb:2.17.2-pg16`、`qdrant/qdrant:v1.16.2`、`neo4j:2026.03.1`＋臨時本地 Storage，零主機 Port、零接觸現行 DEV／PROD，測完已完全清除）完成基線重現、最小修正與完整生命週期驗證：

### 一、實證缺陷與最小增量修正（候選 Commit `28c6315e`，+103/-3 行）

| 項目 | 實證發現（隔離四庫基線重現） | 最小修正與控制方式 |
|---|---|---|
| **缺陷 1：已取代（`Superseded`）v2 版本仍可讀回／回退** | [report_publication.py](src/csit_integration_v1/report_publication.py) `compilation_bindings()` 查詢 `km_csit_v2_jobs` 未限定 `index_state='Active'`，隔離 PG 實測將 `v1` 標記 `Superseded` 後仍可讀出舊 `compilation()` 並執行 `rollback_revision()`；另 `rollback_revision()` 寫入前缺再次綁定比對 | 補上 `AND index_state='Active'`（+1/-1 行），並於 [incremental_compile.py](src/csit_integration_v1/incremental_compile.py) `rollback_revision()` 最終 `authorize(job)` 後再次比對 `compilation_binding(c, ref) == binding`（失配回報 `COMPILE_SOURCE_CHANGED`） |
| **缺陷 2：Qdrant `document_intelligence`／定位遭抹除或異動可靜默通過 `verify()`** | `CompilationStores.verify('Qdrant')` 原未核對 Qdrant payload 內 `document_intelligence` 與 `location`，將 payload 該欄位竄改為 `None` 仍靜默通過驗證，亦缺獨立唯讀四庫對帳入口 | 新增預設關閉 Feature Flag `KM_STAGE3A_COMPILE_RECONCILE`（`stage3a_reconcile_enabled()`，預設 `0`）：關閉時 100% 維持原行為且 `reconcile_revision()` Fail-Closed 拋出 `STAGE3A_RECONCILE_DISABLED`；開啟時嚴格比對每個 chunk 之 `document_intelligence`（`chunk_understanding` 雜湊）與 `location`（`pdf_page`），並提供唯讀 `reconcile_revision()` 驗證授權、活躍綁定、artifact digest 與 Storage／Timescale／Neo4j／Qdrant 四庫一致性 |

### 二、隔離四庫實測與第二階段防退化回歸結果

| 驗證層級與項目（候選 `28c6315e`） | 結果 | 關鍵證據與限制說明 |
|---|---|---|
| **全隔離真實四庫 E2E－情境 A（文件解析／中斷／冪等／竄改攔截／撤權阻擋／無損回退）** | **PASS** | 合成 CSV 產出 `document_intelligence`（3 properties、3 engineering records）；開關預設 OFF 阻擋 `reconcile_revision`；發布中途模擬 Qdrant 失敗保留舊 `COMPILE_ACTIVE` 指標並續跑補齊；重複執行冪等 `reused=True`；開啟開關後竄改 Qdrant `document_intelligence` 遭 `COMPILE_VECTOR_INTELLIGENCE_MISMATCH` 攔截；撤權狀態回退遭 `AccessDenied` 阻擋；合法 `rev2 → rev1` 無損回退保留兩世代實體 |
| **全隔離真實四庫 E2E－情境 B（`v1 → v2` 文件換版）** | **PASS** | `v1` 標記 `Superseded` 後 `compilation(v1)` 回傳 `None`，`rollback_revision(v1)` 與 `reconcile_revision(v1)` 雙雙 Fail-Closed 拒絕；`v2` 完成四庫發布與 `reconcile_revision` 讀回對帳 |
| **全隔離真實四庫 E2E－情境 C（`TestReport` 四庫對帳＋刪除與防復活）** | **PASS** | `TestReport` 通過四庫對帳（`Storage`＋`Timescale` 2 rows＋`Neo4j` 5 entities＋`Qdrant` 1 point）；建立 tombstone 並經 `DeletionExecutor` 驗證 `cleanupVerified=True`；刪除後讀取、對帳與回退全遭 `KM_COMPILE_SOURCE_RETIRED` 阻擋 |
| **Stage 3A 專屬與文件理解單元測試** | **PASS（30/30）** | `--network none --read-only` 沙盒執行 [test_compilation_publication.py](tests/document_understanding/test_compilation_publication.py)（7/7，含新增測試）＋`test_engineering_tables`（9/9）＋`test_evidence`（8/8）＋`test_properties`（1/1）＋`test_table_depth`（5/5）全數通過 |
| **第二階段凍結回歸保護網（後端＋Web 容器＋前端 Playwright）** | **PASS（既有範圍）** | 工作樹 35 個無阻擋 `knowledge_access` 套件 **458/458 PASS**；凍結 Web 映像掛載候選 2 檔（`:ro`、`--network none --read-only`）21 個 Web 套件 **304/304 PASS**；Playwright 現行 3 套（[streaming_display.cjs](tests/frontend/streaming_display.cjs)、[task_reference_recovery.cjs](tests/frontend/task_reference_recovery.cjs)、[extension_actions.cjs](tests/frontend/extension_actions.cjs)）**3/3 PASS**；**其餘 12 個歷史／主機缺相依 `knowledge_access` 套件維持既有排除標示，未冒充 PASS** |
| **現行 DEV 3030 部署狀態** | **未部署（待 Owner 核准）** | 依指示不替換現行 Web／Worker、不重啟服務、不寫入現行索引；現行 DEV Worker 仍為舊版映像 `km-csit-worker:compile-4e046f5d-3030`，核准部署時須採 **Web＋Worker 協調候選映像升級（預設 `KM_STAGE3A_COMPILE_RECONCILE=0`）** 並執行受控單源驗證後再評估開啟開關 |

## 2026-12-28 第二階段核心凍結與第三階段唯讀盤點規劃（前輪保留）

證據 ID：`KM-QA-20261228-PHASE2-FREEZE-AND-PHASE3-PLAN`。本輪嚴格唯讀、零改碼、零重啟、零部署，維持主 DEV 3030 Runtime `b41202e9` 原封不動。

### 一、2026-12-28 Owner 真人 UI 驗收與第二階段核心凍結

| 真人驗收項目（`b41202e9`，主 DEV 3030 瀏覽器） | 結果 | 耗時與實測紀錄 |
|---|---|---|
| **EN-DC 一般技術知識** | **PASS** | **24 秒**；逐步輸出（Streaming）正常、下方來源標示（「知識來源：AI 一般知識」）正常、顯示 3 項延伸知識 |
| **點擊「EN-DC 與 5G SA」延伸知識續問** | **PASS** | **20 秒**；完整回答、表格及新延伸知識正常 |
| **多輪追問逐步輸出** | 後續 UX 優化（非阻擋） | 現行設計因保守安全門檻（帶歷史上下文不開串流）一次呈現；本輪不修正，不列為第三階段阻擋項目 |

- **凍結結論**：**第二階段問答核心功能凍結**（`b41202e9`）；整體階段維持 **PARTIAL**，保留跨帳號／跨角色／部門隔離、即時停用撤權及合法同部門原始測試報告驗收待辦。

### 二、第三階段唯讀盤點（既有能力與缺口）

| 面向 | 既有能力（已驗證於程式碼與 DEV 活體） | 實際缺口（僅記錄，本輪不修正） |
|---|---|---|
| **1. Compile-time RAG** | `incremental_compile.py` 已具 `prepare_revision`／`publish_revision`（`pg_advisory_xact_lock`＋四庫不可變 shadow generation＋讀回驗證＋`COMPILE_ACTIVE` 原子切換）／`rollback_revision`；`catalog.py` 支援 `compilation_visible()`；`agent.py`＋`facts.py` 可消費 `_compiled_properties` | (1) DEV 活體主集合 `km_csit_docs`（170 pts）／`ai_km_knowledge_v1`（157 pts）尚未普遍寫入 `document_intelligence`/`compilation_revision`（僅 `knowledge_base` 3 pts 含此欄）；(2) 查詢側僅單一簡單屬性走 `extract_fact()`，複雜比較尚未消費編譯屬性與條件摘要；(3) 缺真實 DEV 多文件四庫增量發布／中斷回復對帳證據 |
| **2. Structured RAG** | `document_tables.py`（`km-tables-2`）支援 PDF 有框線＋對齊文字格、顯式續表跨頁續接、Excel OOXML 合併格實體座標、`table_cells` 無損格證據與 `table_properties`；`pdf_projection.py`＋`report_numeric`＋`zone_pages/stats.py` 支援 4 類報告固定 SQL 彙總；`agent.py` 具括號欄頭單位對齊與公式驗算 | (1) 非 `TestReport` 工程文件表格仍主靠文字 chunk，複雜合併格、無「續表」字樣之跨頁表、多行巢狀表頭、非括號單位與表外註腳／測試條件綁定易被切散；(2) `pdf_projection.py` 僅限固定標籤格式 `labeled_pdf_report`；(3) `zone_routes.py` 僅於 `verification` 專區注入 `_stats`，且一般表格缺自動化跨文件條件可比性檢查 |
| **3. Multimodal RAG** | `converter/__init__.py` 已具 PDF `pdftoppm` 頁快照／`pdfimages` 內嵌圖抽取與 Excel 圖表／圖片摘要；`pdf_ocr.py` 具受控稀少文字頁有界 Tesseract OCR；`image_reader.py` 具安全解碼、OCR 優先與低字數轉視覺模型（`Visual`/`Mixed`，明標描述非轉錄）；Worker 容器已預裝 `tesseract`/`pdftoppm`/`pdfimages` | (1) DEV Worker 預設未啟用 `KM_CSIT_PDF_OCR` 且未接視覺模型端點，入庫 `DeterministicConverter` 關閉隱式 LLM/OCR；(2) 圖表／曲線圖／方塊圖尚無結構化理解與索引，缺「視覺描述 vs 原文實測」區隔與原文檢視器原圖回連；(3) 缺多欄版面閱讀順序與圖說關聯；容器無 `soffice`（舊版 Office 格式受限） |
| **4. Qdrant／Neo4j／TimescaleDB 支援現況** | **Qdrant**：`km_csit_docs`(170)、`ai_km_knowledge_v1`(157，含頻段／頻寬／DUT 等 payload)、`wifi8_chunks`(32,380)、`knowledge_base`(3)，`catalog.py` 具 Hybrid RRF＋`spread()`。<br>**Neo4j**：已有 `Wifi8Concept`(5,670)、`CsitKnowledgeEntity`(465)、`CsitKnowledgeRelation`(438)、`TestCase`(51)、`TestResult`(21)、`Product`/`Firmware`(各 8)、`TestRun`(3)，`agent.py` 支援按需有界 3 跳 `graph_search`。<br>**TimescaleDB**：`km_test` 完整建表並已有 3 份 `test_run`、1,233 筆 `test_measurement`、189 筆 `test_item_result`、57 筆 `criteria_reference`、24 筆 `metric_dictionary` | **Qdrant**：詞法搜尋靠 2,000 筆 scroll 而非原生全文／sparse 索引；`wifi8/rerank.py` Cross-Encoder 預設關閉且未接入九專區。<br>**Neo4j**：`CsitKnowledgeEntity` 與 `TestRun`/`Product`/`Firmware`/`Equipment` 工程圖譜尚未完整串接，缺結構化多跳證據鏈。<br>**TimescaleDB**：僅 3 份 `test_run` 且僅 `verification` 專區掛接，缺非標準工程表格與跨版本趨勢查詢模板 |

### 三、第三階段最小增量開發順序與整合回歸方案（待 Owner 核准始啟動）

1. **Stage 3A（Compile-time RAG 深化）**：沿用 `incremental_compile.py` 驗證受控 DEV 樣本之四庫不可變世代發布、讀回與回退，補齊 `document_intelligence` 編譯覆蓋率與對帳證據。
2. **Stage 3B（Structured RAG 強化）**：擴充 `document_tables.py`／`pdf_projection.py` 覆蓋複雜合併格、幾何跨頁表頭、非括號單位與測試條件綁定，導入標準化 `(metric, value, unit, conditions, source_cell)` 與跨文件條件可比性閘門（不推測、不混排）。
3. **Stage 3C（Multimodal RAG 受控接入）**：先於 Worker 驗證 `KM_CSIT_PDF_OCR=1` 有界 OCR 與頁快照定位，再以可開關方式複用 `image_reader.py` 接入核准視覺模型解析圖表並回連原文檢視器（視覺描述不冒充實測）。
4. **Stage 3D（按需 Hybrid／Reranking、GraphRAG 與跨文件深度分析）**：依實測召回與延遲按需啟用全文索引／Reranking，補齊 Neo4j 工程關聯與 TimescaleDB 跨版本趨勢比較。
5. **防退化整合回歸方案**：所有 Stage 3 功能採 Feature Flag 可回退設計；每階段交付前均須全數重過第二階段凍結保護網（工作樹 458/458＋不可變映像 304/304＋Playwright 現行 3 套＋真實 Chromium＋後端整合回歸與 90s／2 次模型預算）外加 Stage 3 專屬四庫對帳、複雜表格負向攔截與 OCR／圖表定位測試。

## 2026-12-28 第二階段一次性整合回歸與中斷續接收尾（前輪保留）

證據 ID：`KM-QA-20261228-PHASE2-FINAL-REGRESSION`。續接 12/24 中斷之九大情境整合回歸（已安全中止原殘留測試任務與單一測試容器，未動 KM 正常服務或其他系統），逐一歸因 `knowledge_access` 12 個非通過套件，並針對實測揭露之 2 項共用機制缺陷一次完成最小修正（[planning.py](src/zone_pages/planning.py)、[agent.py](src/zone_pages/agent.py)、[test_streaming_safety.py](tests/knowledge_access/test_streaming_safety.py)），通過全套整合回歸後單次部署主 DEV 3030 READY（`b41202e9`）：

1. **實證缺陷與最小共用修正（+6/-4 產品程式行，無 Prompt／正則堆疊、無安全門檻放寬）**：
   - **缺陷 1（連字號標準技術術語誤判為企業型號）**：`planning.py` `public_question()` 原將任何未列於專區關鍵字的連字號英文字詞（如 3GPP/IEEE 標準術語 `EN-DC`、`MU-MIMO`、`CSMA-CA`、`NR-DC`）一概視同公司產品識別碼而清空 `public_question`，致明確排除企業文件之一般知識題（如「不查企業內部文件，請依一般技術知識說明 5G NR 載波聚合（CA）與雙連線（EN-DC）…」）誤入 `enterprise_knowledge` 並回報證據不足。修正為僅含數字或底線（如 `DEV-A100`、`DEV-B200`、`AP-100`、`DEV_TEST`）且不在已知公開關鍵字內者視為內部／產品識別碼，保留所有產品與內部代碼 100% 封鎖。
   - **缺陷 2（同分頁企業回合後以話語標記切回純一般知識遭劫持）**：`agent.py` `resets_context()` 未將「前輪為企業文件回合（含 `_authority_passages`）且本輪明確排除企業文件（`ENTERPRISE_EXCLUSION`）且未引用原文件（`not document_reference`）」判定為上下文重置，致以「那…」開頭的一般知識切換句被 `continues_question()` 納入舊企業歷史、污染 `access.dependencies` 並被 `document_followup` 強行覆寫回 `enterprise_knowledge`。修正 `resets_context()` 觸發乾淨重置（同步回滾 `conversation.py` `access.dependencies` 並開放安全串流），同時於 `document_followup` 補 `and not plan.get('general_only')` 防護，並於 `split_followups`／`_GeneralStreamEmitter` 相容粗體 `**追問：**`。

| 九大驗收情境（`b41202e9` 整合回歸＋12/24 保留證據） | 內部自動化／瀏覽器 E2E（**非真人 UI**） | 真人 UI／外部權限層級 | 關鍵實測數據與備註 |
|---|---|---|---|
| **1. 一般技術知識與零企業污染** | **PASS** | `PARTIAL`（`a682591e` 內容 PASS，`b41202e9` 待視檢） | `case_A`（RSRP 新對話 16.69s、0 企業污染）＋`case_B2`（`EN-DC` 未見題 33.09s、0 引用、0 企業污染） |
| **2. 合法企業文件檢索、引用及原文開啟** | **PASS** | `NOT_RUN`（原文下載 UI 待真人確認） | `case_B1`（13.55s、11/11 事實、6/6 數值、0 旗標）＋真實 `knowledge_browse.router` 點擊 `開啟原文` 三支 API 全 **HTTP 200**，彈窗顯示標題與 `來源段落` |
| **3. 產品比較、數值判定與工程改善建議** | **PASS** | `PASS`（`38b4a708` 既有真人通過） | `case_C1`（`b41202e9` 39.99s、2 次模型、10/10 事實、9/9 數值、0 旗標、5 引用；12/24 基線 24.40s、28/28 事實） |
| **4. 多輪追問、主題切換與上下文隔離** | **PASS** | `PARTIAL`（多輪追問既有 PASS，企業→一般切換待視檢） | 企業點選延伸追問 `case_C2`（10.38s、10/10 事實）＋同分頁企業→「那不查企業內部文件…`EN-DC`」乾淨重置並隔離舊依賴 |
| **5. 一般知識與企業問答延伸知識** | **PASS** | `NOT_RUN`（一般知識延伸待真人視檢） | 固定資料（`streaming_display.cjs`＋`extension_actions.cjs` 9 專區＋重載）＋真實模型生成（`case_B2` 一般知識 **3 項**、`case_C1` 企業 **3 項**均 API＝DOM 且點選可送出） |
| **6. 純一般知識 Streaming、來源標示、切換與取消** | **PASS** | `NOT_RUN` | `case_B2` 首次 DOM 可見 **4.05s**（TTFT 3.26s、71 階段更新、153 `delta`）、串流與終稿一致顯示「知識來源：AI 一般知識」、無舊前綴；`case_D` 跨專區取消 **404**、擁有者取消產出 `delta→reset→done` 終態 `cancelled`、WS 斷線取消單元測試通過 |
| **7. 企業問答等待進度與禁止提前輸出** | **PASS** | `PASS`（`38b4a708`/`a682591e`） | `case_B1`／`case_C1` 皆 `0` 次 `/events`、`0` 提前字元，僅依真實階段顯示等待狀態 |
| **8. Adaptive RAG 分流、模型預算與效能** | **PASS** | `PARTIAL` | 零額外分類呼叫 `none`/`low` 分流、全部實測 `<=2` 次模型且 `<45s`（90s 預算內）、單請求 ACL 去重維持有效 |
| **9. 權限、部門隔離、來源授權、撤權與快取** | **PASS**（離線＋單元＋單帳號負向） | **BLOCKED**（多角色／撤權／原件） | 工作樹 35 套件 **458/458**＋不可變映像 21 套件 **304/304 PASS**；真實多角色／多部門帳號與 Session、即時停用／撤權窗口及同部門原始 `TestReport` 屬外部待辦，不以程式重改替代 |

## 2026-12-24 一般知識來源標示、延伸知識與跨輪串流資格收尾（前輪保留）

證據 ID：`KM-QA-20261224-GENERAL-UX-CLOSEOUT`。針對 Owner 於 `a682591e` 實測一般知識（`task_id=9ce94262`，14.60s，內容正常、無企業資料，但未逐步輸出、未顯示延伸知識）完成 Redis／`kb-nginx`／`km-da40-web-1` 查核，定位並一次修正三項實證問題（[conversation.py](src/zone_pages/conversation.py)、[zone_routes.py](src/web_api/zone_routes.py)、[agent.py](src/zone_pages/agent.py)、[conversation.js](frontend/zones/src/conversation.js)、[knowledge-browser.js](frontend/zones/src/knowledge-browser.js)、`frontend/km-conversation.25972c09e573.js`、`frontend/knowledge-browser.a5132fe41a65.js`、12 份 `index.html`、[test_core_engine.py](tests/knowledge_access/test_core_engine.py)、[test_streaming_safety.py](tests/knowledge_access/test_streaming_safety.py)、[streaming_display.cjs](tests/frontend/streaming_display.cjs)），一次原子部署至 `17c4c8ff`：

1. **真人瀏覽器未逐步輸出之實證查核與修正**：
   - **瀏覽器 JS 版本**：`kb-nginx` 存取日誌證實瀏覽器於 `06:54:59` 已正確載入新版 `km-conversation.90ee347af2e3.js`（非快取問題）。
   - **為何未獲串流資格且未打 `/events`**：`9ce94262` 之 `stream_mode=None`、`llm_first_token_ms=None`、瀏覽器發出 `0` 次 `/events`；`timings` 顯示雖未執行 Qdrant，卻出現 18 次 `csit_source_policy`。根因為同一個 `mobile` 對話仍帶有上一輪企業回答（`693a5559`）於 `body.history`；`history_context()` 呼叫 `TaskStore.get()` 重驗舊回合時將其企業 `_authority_sources` 寫入本輪 `access.dependencies`，隨後 `continues_question()` 判定 `False` 捨棄該回合，但未回滾 `access.dependencies`，致 `_general()` 檢查 `not access.dependencies` 為 `False` 而退回非串流。
   - **修正**：於 `history_context()` 與 `_previous_answer()` 執行完完整撤權重驗後，僅保留「實際被納入本輪上下文」回合之來源依賴，被捨棄之無關舊回合不殘留於本輪 `access.dependencies`（不放寬任何串流安全門檻或撤權檢查）。
2. **一般知識延伸知識未出現之實證查核與修正**：
   - 查明**三處斷點**：(a) `_general()` 提示詞未說明可選輸出 `追問：`；(b) `_general()` 原為 `main, _ = split_followups(reply)` 直接丟棄解析結果，且 `_simple()` 寫死 `followups: []`；(c) `TaskStore.get()` 讀回時固定傳入 `evidence=value.get('_authority_passages', [])`（空串列），被 `novel_followups()` 的 `if not evidence: continue` 全數清零。
   - **修正**：於 `_general()` 補齊可選 `追問：` 指引（有價值才列 1–3 項、無新方向省略、不新增模型呼叫），接通 `split_followups` → `novel_followups(..., evidence=None)`（另過濾 `[S#]`／`《...》`）→ `extension.followups`，並於 `TaskStore.get()` 與 `_answer()` `MODE:GENERAL` 分支對一般知識同樣改傳 `evidence=None`；`_GeneralStreamEmitter` 於 `\n追問：` 截斷串流避免原文外露，終稿正常渲染點選按鈕。
3. **一般知識來源標示調整（Streaming 與完整回答一致）**：
   - 移除 `agent.py`（`_GeneralStreamEmitter`、`_general()`、`MODE:GENERAL`）於正文開頭固定加入的「模型一般知識，未經KM文件驗證。」前綴（仍清除模型偶發自帶前綴，並完整保留後端 `grounding.status='model_general_knowledge'`、`evidence_summary.answer_kind='general_knowledge'`、詳細資訊與權威核對限制句）。
   - 於 [knowledge-browser.js](frontend/zones/src/knowledge-browser.js)（完整回答 `.qa-source-note`）與 [conversation.js](frontend/zones/src/conversation.js)（串流中 `.live-source`，`reset` 即隱藏）一致於回答下方以低調 muted 文字顯示「**知識來源：AI 一般知識**」。

| 驗證項目（`17c4c8ff`，部署後驗證） | 驗證方式（明確區分） | 實測結果 |
|---|---|---|
| **單元與不可變候選映像回歸** | 工作樹＋read-only `--network none` 映像 21 套件 | **PASS**：工作樹 **303/303**、不可變映像 **303/303**（含跨輪未用企業歷史仍串流、`TaskStore` 讀回保留一般延伸建議、正文無舊前綴） |
| **合成 Chromium 真實 DOM 驗證** | Playwright `streaming_display.cjs`＋`task_reference_recovery.cjs`（**非真人 UI**） | **PASS**：串流期間與完整回答下方皆一致顯示「知識來源：AI 一般知識」、正文無舊前綴、`reset` 即隱藏清空、延伸知識按鈕正常顯示；企業問答 `0` 次 `/events` 與 `0` 提前內容 |
| **多輪企業歷史後接純一般知識實測**（Owner 原句，`mobile`） | 內部授權 API 模擬 `conversation.js` 流程（**非真人 UI**） | **PASS**：同對話先存真實企業回合再送一般問題，**465ms** 取得 `stream_mode=pure_general_knowledge`、上游 TTFT **1.42s**、首次可見內容 **2.10s**（99 批 `delta`／1,372 字）、完整 **20.51s**、串流與終稿字數一致且無舊前綴、0 檢索／0 引用／0 企業污染、`csit_source_policy` 降為 1 次（該次模型自行省略 `追問：`，依原則不強制） |
| **真人瀏覽器 Streaming／標示／延伸複驗** | Owner 實際操作 DEV 3030 瀏覽器 | **NOT_RUN**（不得以內部 API 或合成 UI 冒充真人驗收） |

## 2026-12-24 Streaming 真人驗收差異查核與修補（前輪保留）

證據 ID：`KM-QA-20261224-STREAMING-UAT-FIX`。針對 Owner 於 `30ab0bd1` 進行的兩題真人瀏覽器 UI 驗收，直接查核 Redis 任務紀錄、容器存取與模型執行日誌，定位並修正兩項實證缺陷（[planning.py](src/zone_pages/planning.py)、[zone_routes.py](src/web_api/zone_routes.py)、[conversation.js](frontend/zones/src/conversation.js)、`frontend/km-conversation.90ee347af2e3.js`、11 份專區 `index.html`、[test_streaming_safety.py](tests/knowledge_access/test_streaming_safety.py)、[streaming_display.cjs](tests/frontend/streaming_display.cjs)），部署至 `a682591e`：

1. **第一題誤入企業三引擎且混入 DEV-A100／DEV-B200（`task_id=693a5559`）**：
   - **根因**：`planning.py` 原 `ENTERPRISE_EXCLUSION` 未允許否定詞與企業修飾詞之間插入動作詞（如「不需要**查詢**」），亦不允許雙修飾詞疊加（如「**企業內部**文件」）；導致「不需要查詢企業內部文件」未被剝離，`ENTERPRISE.search(core)` 命中「企業／內部／文件」使 `public_question()` 回傳空字串、`general_allowed=False`、`general_only=False`，進而因「吞吐量／關係」啟動 `qdrant+neo4j+timescale`（66 次 ACL HTTP、3.43s 向量＋0.99s 圖譜）並強迫以僅含 DEV-A100／B200 之指南作答。
   - **修正**：擴充 `ENTERPRISE_EXCLUSION` 通用中／英文否定動詞＋1～2 層範疇修飾詞結構（無特定題目或技術詞硬編碼）；保留所有真實企業查詢、型號比較與混合／受限問題之企業檢索與 ACL 邊界。
2. **真人瀏覽器畫面未逐步顯示純一般知識文字（前端傳輸鏈斷點）**：
   - **根因**：存取日誌證實瀏覽器從頭到尾僅輪詢 `GET /api/zones/{zone}/agent/{task_id}`（0 次 `/events`）；現役靜態檔 `km-conversation.3a75e5310ea3.js` 並無 `.live-text` 區塊、未消費 `/events?after=` 的 `delta`/`reset`，且 `.live-status` 僅於每秒定時器刷新。
   - **修正**：`zone_routes.py` 於伺服器確認 `pure_general_knowledge` 且任務 pending 時於 `zone_result()` 回傳 `stream_mode: 'pure_general_knowledge'`（企業問答省略此欄），並於無 `TaskStore` 紀錄的撤權／取消終態使 `zone_events()` 回傳 `done=True`；更新 `conversation.js` 建置 `km-conversation.90ee347af2e3.js`（連同 11 份 `index.html` 原子部署並於 `kb-nginx` 內實讀雜湊核對），**僅於收到 `stream_mode==='pure_general_knowledge'` 時**切入 350ms `/events?after=` 迴圈逐步渲染 `.live-text` 並於 `reset` 立即清空；企業問答維持 0 次 `/events`、0 提前內容與即時刷新真實等待階段。
3. **第二題 A100／B200 模擬產品比較 46 秒查核（`task_id=c9391fed`，內容正常不改碼）**：
   - **實測耗時分布**：總 `worker_ms=44.81s`（`engine_ms=44.62s`），其中檢索＋ACL＋驗證合計僅 **2.07s**（`qdrant` 0.82s、`authority_acl` 1.38s、`m2m_headers=68`、`grounding` 0.03s），**95.3% 耗時在 2 次 `gpt-5.6-luna`（`reasoning_effort='low'`）推論**：Call 1 `22.09s`（3,290/1,165 tok）＋Call 2 全篇引用修訂 `20.46s`（4,786/1,055 tok）。觸發全篇修訂（`scope='answer'`）係初稿跨結論與 5 條編號建議共 8 處漏引／`5 G` 斷字，修訂後 **29/29 事實、29/29 數值、0 旗標 (`source_referenced`)**；瀏覽器以 ~1.5s 間隔穩定輪詢並顯示真實階段與已等待秒數。屬正常生成波動，未改動回答策略。

| 驗證項目（`a682591e`，部署後實測） | 驗證方式（明確區分） | 實測結果 |
|---|---|---|
| **Owner 第一題原句完整重測**（`mobile`） | 內部授權 API 模擬 `conversation.js` 雙階段輪詢（**非真人 UI**） | **PASS**：`general_only=True`、0 檢索／0 圖譜／0 時序庫、ACL HTTP `66→6`（-90.9%）、Prompt `1,760→382` tok（-78.3%）、**78.9ms** 偵測 `stream_mode`、首次可見有效內容 **4.19s**（TTFT 3.65s，112 批 `delta`／1,637 字）、完整 **25.30s**、0 引用、零 DEV-A100／B200 |
| **真實 Chromium DOM 串流／清除／企業隔離** | Playwright 合成瀏覽器實測 `streaming_display.cjs`＋`task_reference_recovery.cjs`（**非真人 UI**） | **PASS**：純一般知識 `.live-text` 於完成前逐步顯示、`reset` 立即清零半成品；企業問答 `0` 次 `/events`、`.live-text` 恆空、即時顯示真實階段（無虛構 `%`/預估時間） |
| **單元與不可變候選映像回歸** | 工作樹＋read-only `--network none` 映像 21 套件 | **PASS**：工作樹 **302/302**、不可變映像 **302/302** |
| **真人瀏覽器 UI 複驗** | Owner 實際操作 DEV 3030 瀏覽器 | **NOT_RUN**（僅需視檢第 1 題串流與無企業污染；不要求重跑全部題目） |

## 2026-12-24 Adaptive RAG 第三步－Streaming 與等待體驗（前輪保留）

證據 ID：`KM-QA-20261224-ADAPTIVE-RAG-STEP3`。承接 Adaptive RAG 第二步並凍結既有模型分流、檢索、表格關聯與引用規則（不新增模型、不重建索引、不改動 Production／CSIT／Shared Identity／既有靜態前端），沿用既有 HTTP `/agent`、`/events`、`TaskStore`、`progress.Emitter` 與 WebSocket 架構完成 Streaming 安全機制與等待體驗優化（[openai_compatible_client.py](src/web_api/openai_compatible_client.py)、[llm_failover.py](src/web_api/llm_failover.py)、[legacy_routes.py](src/web_api/legacy_routes.py)、[llm_profiles.py](src/web_api/llm_profiles.py)、[query_metrics.py](src/query_metrics.py)、[progress.py](src/wifi8/progress.py)、[agent.py](src/zone_pages/agent.py)、[zone_routes.py](src/web_api/zone_routes.py)、[test_streaming_safety.py](tests/knowledge_access/test_streaming_safety.py)）：

1. **Streaming 路徑安全與資源控制補齊**：`OpenAICompatibleClient._complete_streaming()` 補齊 `RagBudget` 檢查與單次預扣（事前串流握手失敗回退 `_complete()` 時沿用同一預扣，杜絕重複扣除預算與呼叫次數）、ACL 出口重驗、主模型 `reasoning_effort` ContextVar（不覆蓋 ModaOne）、`stream_options: {"include_usage": true}`、完整 Token 與 `first_token_ms` 統計、逐塊逾時檢查與 `cancel_scope` 協同取消；`FailoverClient` 補齊 `AccessDenied` 與 `StreamCancelled`（繼承 `StreamInterrupted`）不重試備援、不觸發冷卻。
2. **純一般知識安全串流（嚴格七重安全門檻，Fail-Closed）**：僅於同時滿足「`KM_GENERAL_STREAMING_ENABLED` 開啟、支援串流介面、`allow_stream`（無多輪歷史／無前輪／無上傳附件）、非混合／非拒答、零棄用企業段落、`access.dependencies` 為空、且開啟前剛完成新鮮 `access.revalidate()`」時，由伺服器側寫入獨立 Redis 標記 `pure_general_knowledge` 並透過 `_GeneralStreamEmitter` 即時清洗 `MODE:GENERAL`／`[S#]`／外部 Markdown URL／尾段 `追問：` 後串流交付；串流結束必再 `access.revalidate()`，途中任何撤權／取消／中斷／逾時一律送出 `reset` 並拒絕將半成品存為 `completed`。觸及企業段落之一般知識（`discarded_passages` 非空）自動維持完整驗證後一次交付，不強行開放。
3. **企業問答真實等待進度（零提前未驗證內容）**：企業資料問答絕不於 `TaskStore.save()` 前釋出任何 `delta`，僅依序呈現真實處理階段（`辨識問題` → `搜尋專區文件` → `讀取引用段落` → `AI 分析` → `驗證引用與數值` 〔→ `修訂引用與驗證`〕 → `檢查回答依據`），同時相容既有前端 `phase` 輪詢映射（無虛構百分比或預估時間）。
4. **取消、斷線與跨使用者任務隔離**：新增受 `source_authorization`、`TaskReferences` 擁有者／專區雙重隔離保護之 `POST /api/zones/{zone}/agent/{task_id}/cancel`；並於 `WS /api/zones/{zone}/agent/ws` 補齊 `RagBudget`、`measurements` 與斷線背景偵測，客戶端斷線即觸發 `cancel_scope` 中止上游串流且不寫入半成品。

| 實測情境（`30ab0bd1` 不可變映像並發實測） | 首次真實進度時間 | 首次可見有效內容時間（TTFT） | 完整回答時間 | 模型呼叫／Token | 安全性與完整性結果 |
|---|---|---|---|---|---|
| **1. 純一般知識安全串流**（`mobile`，明示不查企業文件問 RSRP／RSRQ／SINR） | **0.31s**（`辨識問題`→`生成一般技術回答`） | **2.51s**（上游 SSE TTFT **2.36s**；待完成期間即時收到 146 批 `delta`／2,265 字） | **30.95s**（2,305 字完整工程說明） | **1 次**（`streaming=true`，`387 / 1,644` tok） | **PASS**：首次可見內容較等完整回答提早 **28.4s（-91.9%）**；0 企業檢索、0 企業引用、0 污染 |
| **2. 企業文件問答等待進度**（`wifi`，Wi-Fi 吞吐量與連線穩定度排查） | **0.11s**（依序：`辨識問題`→`搜尋專區文件` 0.38s→`讀取引用段落`／`AI 分析` 3.93s→`驗證引用與數值`／`檢查回答依據` 23.30s） | **無提前內容**（pending `delta`＝**0 筆 / 0 字**；驗證後一次交付） | **23.49s**（947 字完整排查與指標） | **1 次**（`2,080 / 1,015` tok） | **PASS**：`grounding=source_referenced`、2/2 引用新鮮 ACL 通過、0 警告、0 虛構進度 |
| **3. 觸及企業段落之一般知識 Fail-Closed**（`mobile`，未排除企業文件問 RSRP／RSRQ／SINR） | **0.10s**（`辨識問題`→`搜尋專區文件`→`AI 分析`→`檢查回答依據`） | **無提前內容**（pending `delta`＝**0 筆**，自動 Fail-Closed 非串流） | **18.56s**（899 字完整一般知識） | **1 次**（`1,778 / 903` tok） | **PASS**：因檢索曾觸及企業段落，安全退回完整驗證後交付；0 企業引用、0 污染 |
| **4. 串流途中取消與跨專區隔離實測**（`mobile` 串流中取消＋`wifi` 異專區取消） | — | 於收到第 1 批 live `delta` 後 **2.35s** 送出取消 | **2.69s** 完成中止（取消反應 **343ms**） | 中止上游 SSE、無備援重試 | **PASS**：異專區取消 **HTTP 404**；擁有者取消 **HTTP 200**、發出 `reset`、終態 `cancelled`、無 `answer_main` 存庫 |

主 DEV 3030 沿既有 `Pipeline.deploy`／journal／rollback 與自然穩定窗口部署至 `READY`（Runtime SHA `30ab0bd12a4fb621265db2e636e4703df3128569`），工作樹 21 Web 套件 **300/300**（無外部相依套件共 501 PASS）、不可變映像 **300/300 PASS**，health 200／restart 0、35 份 overlay、13 份既掛載靜態檔及 88 非目標容器指紋通過。**第二階段仍維持 PARTIAL**：尚待真人 UI 完整視檢、跨帳號／角色／部門隔離與停用撤權矩陣及合法產品原件正向驗收。

## 2026-12-24 Adaptive RAG 效能優化第二步（前輪保留）

證據 ID：`KM-QA-20261224-ADAPTIVE-RAG-STEP2`。承接前次 Sub2API 實測評估，維持 `gpt-5.6-luna` 為主模型（不實作 Streaming、不換模型、不重建索引、不新增付費服務），完成三項通用優化（[openai_compatible_client.py](src/web_api/openai_compatible_client.py)、[planning.py](src/zone_pages/planning.py)、[agent.py](src/zone_pages/agent.py)、[test_query_performance.py](tests/knowledge_access/test_query_performance.py)）：

1. **零額外呼叫推理深度分流**：沿用 `query_plan` 與 `response_strategy`，以 `select_reasoning_effort()` 及 Request-scoped ContextVar `reasoning_effort()` 控制主模型 `reasoning_effort`（簡單知識與單／雙來源一般文件查詢用 `none`；工程分析、比較、門檻、公式、多來源 ≥3、複雜多輪追問與引用修訂用 `low`；不將所有追問一律歸為 `none`）。備援層與顯式 Profile 設定不受覆蓋；支援 `KM_ADAPTIVE_REASONING_EFFORT=0` 完整回退至原預設行為。
2. **純一般知識與不適用企業證據隔離**：`planning.py` 避免將「三者／兩者…」等無主詞代名詞殘句獨立檢索（純一般概念維持 1 次完整查詢）；`agent.py` 新增 `_has_applicable_public_evidence()`，未明確排除企業文件時仍先合法檢索並維持相關企業文件優先，僅於命中段落全屬「缺值／未量測／不可推算」等否定附註時，直接切純 `_general()`（不傳入無關企業段落，零企業殘留污染）。
3. **PDF／管線表格明確欄頭單位關聯**：`grounding()` 新增確定性 `_table_header_unit_pairs()`，僅當管線表格欄頭或固定欄寬 PDF 表格（單行 ≥2 個括號單位欄頭，採視覺字寬對齊）明示 `(Mbps)`／`(dBm)` 等單位時，關聯對齊資料格裸數值；絕不推測缺失單位、不修改原始數值、不放寬驗證（錯值 `999 Mbps`、錯單位 `850 dBm`、錯欄 `100 dBm`、未聲明單位 `100 GHz` 均 100% 攔截）。更複雜的跨頁／合併儲存格／非括號單位保留至第三階段 Structured RAG。

| 驗證情境（同源配對與獨立未見題，`fb722c53`） | 修前基線（`38b4a708` 真人實測） | 修後實測（`fb722c53`） | 分流／模型呼叫／引用與品質結果 |
|---|---|---|---|
| **1. 純一般知識：RSRP／RSRQ／SINR**（`mobile`） | `17.95s`（LLM `16.36s`）、Prompt `2,448` tok、3 次 Qdrant、45 ACL HTTP、尾段混入未詢問產品 | LLM **`14.50s`**（wall `23.22s` 含測試容器首載 BGE ~6.8s；熱容器約 ~15.5s）、Prompt **`381` tok（-84.4%）**、**1 次 Qdrant（-66.7%）**、29 ACL HTTP | `effort=none`、**1 次模型**、`citations=0`、**源頭 0 企業段落傳入、零污染**、1,037 字完整定義與關係 |
| **2. 文件排查：WiFi 訊號正常但傳輸慢**（`wifi`） | `19.04s`（LLM `14.19s`）、`9/10` 黃色警示、0 延伸 | **`11.60s`（-39.1%）**（LLM **`9.71s`**）、`citation_repair=not_needed` | `effort=none`、**1 次模型**、**`9/9` 綠燈（0 旗標）**、1 引用、3 項延伸 |
| **3. 跨文件產品比較＋門檻＋改善建議**（`csit`） | `53.60s`（Call 1 `27.83s`＋Call 2 `23.60s`＝`51.43s` LLM）、總 `10,701` tok、12 初始旗標 | **`27.42s`（-48.8%）**（Call 1 **`18.08s`**＋局部修訂 **`6.51s`**）、總 `8,988` tok（-16.0%） | `effort=low`、2 次模型（`S1` 8 筆欄頭單位全過，僅 1 格表頭門檻缺 `[S5]` 觸發 6.5s 局部修訂）、**`23/23` 綠燈（16/16 數值、0 旗標）**、5 引用、3 項延伸 |
| **4. 獨立未見題：WiFi 下 Chariot／iPerf3 用途與比較設定**（`wifi`，部署後實測） | 無（新題） | **`11.38s`**（LLM **`6.49s`**）、`m2m_headers=21` | `effort=low`（比較策略）、**1 次模型**、本地過濾無額外呼叫、**`10/10` 綠燈（1/1 數值、0 旗標）**、1 引用、完整對照表與模擬聲明 |
| **保留之未命中／導引紀錄（不隱藏）** | — | 未見題首測未註明專區語境時回傳 `zone_guidance`（16ms、0 模型）；改送 `csit` 跨專區問 Chariot 時因無 WiFi 關鍵字正確回報無足夠相關證據（6.15s、0 模型） | 均屬正常專區導引與保守拒答行為，無幻覺或無關引用 |

主 DEV 3030 沿既有 `Pipeline.deploy`／journal／rollback 與自然穩定窗口部署至 `READY`（Runtime SHA `fb722c532b409a91d4ef64bea2f3b75efe3a74eb`），工作樹 405/405、不可變映像 290/290 PASS，health 200／restart 0、32 份 overlay、13 份既掛載靜態檔及 88 非目標容器指紋通過。**第二階段仍維持 PARTIAL**：尚未完成 Streaming 安全輸出評估落地、真人 UI 完整複驗、跨帳號／角色／部門隔離及停用撤權矩陣與產品原件正向驗收。

## 2026-12-24 P0／P1／P2 真人 UI 驗收收尾（前輪保留）

證據 ID：`KM-QA-20261224-OWNER-UAT-CLOSEOUT`。Owner 於 `38b4a708` 完成 4 題真人瀏覽器 UI 驗收；本輪直接核對 4 筆實際執行紀錄（零模型查核，不重做已正常項目），區分實證缺陷與正常模型行為，僅針對兩項實證缺陷做最小通用修正（[agent.py](src/zone_pages/agent.py)、[test_citation_efficiency.py](tests/knowledge_access/test_citation_efficiency.py)、[test_core_engine.py](tests/knowledge_access/test_core_engine.py)），部署至 `db16c713`。

| 真人 UI 驗收項目（`38b4a708` 實測） | 真人判定 | 實際執行紀錄（耗時／模型／ACL） | 查核根因與本輪處置（`db16c713` 零模型重播） |
|---|---|---|---|
| **1. WiFi 技術排查** | **PARTIAL**（回答正常；出現黃色警示、無延伸） | `worker 19.04s`（`engine 18.93s`）、1 次模型（`prompt 2,081`／`completion 731`、LLM `14.19s`）、`m2m_headers 45`（`23 id + 22 pol`）、`citation_repair 8.07ms` | **黃色警示（實證缺陷）**：純結構冒號引言「建議依下列順序排查：」被計為第 10 句未引述事實（`claims=10, cited=9, advisory=1, flagged=[]`），靜態前端依 `9/10` 亮黃色 `warn`。已於 `factual_line()` 排除無數值／無斷言／無因果風險之短冒號引言並對齊 `claims_advisory` 計數，零模型重播為 `9/9` 綠燈（0 旗標）。<br>**無延伸**：`novel_followups` 實測未誤刪典型排查延伸；單頁排查指南 7 步已完整覆蓋，屬生成端依「無新方向才省略」未輸出，不強迫產出 |
| **2. RSRP／RSRQ／SINR** | **PARTIAL**（一般知識正常；無延伸、尾段混入未詢問產品） | `worker 17.95s`（`engine 17.85s`）、1 次模型（`prompt 2,448`／`completion 847`、LLM `16.36s`）、`m2m_headers 45`（`23 id + 22 pol`） | **尾段混入未詢問產品（實證缺陷）**：無多輪污染（`turns=0`），係 `public_fallback` 檢索命中含「RSRP／RSRQ／SINR 未量測不得推算」附註之模擬產品指南後，模型雖切 `MODE:GENERAL`（`citations=[]`）仍於尾段評論「本輪提供的資料…無法對未詢問產品評比」。已於 `allow_general` 補短句禁提未詢問產品並於 `MODE:GENERAL` 路徑新增通用 `_strip_general_retrieval_leak()`（依 `model_identifiers` 動態偵測未詢問型號／棄用資料評論段，無特定產品硬編碼），零模型重播 100% 清除尾段且完整保留表格與說明。<br>**無延伸**：`novel_followups` 未誤刪一般延伸，屬生成端切換 `MODE:GENERAL` 時未輸出 `追問：`，依原則不強制產出 |
| **3. 產品比較與改善建議** | **PASS**（完整表格、工程建議、引用及 3 項延伸均恢復） | `worker 53.60s`（`engine 53.40s`）、2 次模型（`3,290+4,672` prompt tok、LLM `27.83s+23.60s`）、**`m2m_headers 68`（`21 id + 47 pol`，較舊真人基線 269 降 74.7%）**、`grounding 27/27`、`flagged=[]` | 未重做；新修正零模型重播維持 `27/27` PASS |
| **4. 多輪追問** | **PASS**（體感快、回答與 3 項延伸正常） | **`worker 17.04s`（`engine 16.65s`）、1 次模型（`prompt 3,542`／`completion 716`、LLM `13.92s`）、`citation_repair 3.68ms`（本地過濾 1 句，0 修訂模型）**、`m2m_headers 103`（`26 id + 77 pol`）、`grounding 7/7`、`flagged=[]` | 未重做；補齊精確耗時與呼叫紀錄，新修正零模型重播維持 `7/7` PASS |

- **尚未驗收項目（第二階段維持 PARTIAL，不進入第三階段）**：
  1. 上述 2 項最小修正（`db16c713`）之真人 UI 視檢（已以 4 筆真人保存原答零模型重播＋工作樹 402/402＋不可變映像 287/287 驗證，無須重跑全部 4 題）。
  2. 完整跨帳號／跨角色／跨部門隔離與停用撤權真人矩陣。
  3. 具同部門權限及 DEV 資格之產品原始報告／附件正向驗收與原文下載完整 UI 鏈。

## 2026-12-24 P2 單請求 ACL 權限查詢去重（前輪保留）

證據 ID：`KM-QA-20261224-P2-ACL-DEDUP`。本輪僅針對既有真人請求紀錄中查明的重複 ACL 查詢位置進行單請求內安全等價去重（修改 [knowledge_access.py](src/knowledge_access.py)、[central_identity.py](src/central_identity.py)、[openai_compatible_client.py](src/web_api/openai_compatible_client.py)、[catalog.py](src/zone_pages/catalog.py)、[agent.py](src/zone_pages/agent.py) 與 [test_query_performance.py](tests/knowledge_access/test_query_performance.py)）；不調整 Prompt、模型、引用驗證、檢索策略、資料與索引，不建立跨請求或 TTL 快取。

- **定位之重複來源與安全等價去重**：
  1. **`source_context` 雙重 `central_km_access`**：原 `source_context()` 入口與每次 `verify()` 皆連續呼叫 `validate_entry_claims()`（內含 `central_client().verify()`）與 `authority_client().verify()`，對同一 CSIT 端點與同一身分發起 2 次完全相同 HTTPS 請求。改為先執行 `authority_client().verify()`，再以同請求、同 `base_url`、同 `Principal` 之單次同步權杖 `_central_verified`（`finally` 重置、消費一次即清空）消除 `central_identity.authorize()` 內之重複 HTTP 呼叫，其餘 `principal_from_session`、`instance_policy`、`policy_receipt` 與 Control DB `km_users` 檢查完全保留。
  2. **`ZoneCatalog.documents()`／`search()` 同來源 3 次檢查**：`documents()` 改採進出口各一次主體圍欄（`verify_subject`）與每份唯一文件一次新鮮 `access-policy`＋`PolicyFence` 檢查，於 `register_payload()` 確認完整 payload `ResourceRef` 一致後省去同文件第二次 `require()`；`search()` 剛執行完 `documents()` 時省去立即重複的第三次 `require()`（仍驗證 `_compile_revision`），並於 `ToolExecutor` 確定執行出口 `revalidate()` 時避免重複的背靠背 `revalidate()`（直接呼叫 `search()` 維持原有出口重驗）。
  3. **`ZoneAgent`／`OpenAICompatibleClient`／`TaskStore`／`revalidate_result` 鄰接重複與批次化**：新增 `AccessContext.revalidate(extra_sources=())` 與 `require_all()`（沿用進出口主體圍欄＋逐一新鮮來源政策檢查，原 `require()` 零快取契約不變），消除 `agent.py` 區塊迴圈重複與 `TaskStore.save()`／`revalidate_result()` 重複主體查核；並以單次上下文綁定權杖 `egress_verified()` 消除送往模型前與 `OpenAICompatibleClient.chat()` 之鄰接重複 `revalidate()`（重試或備援仍強制新鮮重驗）。
- **受控安全驗證**：新增 5 項測試涵蓋同帳號／異帳號隔離、跨角色與跨部門隔離、掃描與執行中停用撤權、權威異常 Fail-Closed、來源世代變更、快取／舊 Session 與單次語意權杖消費；工作樹 30 套件 **400/400 PASS**、不可變候選映像 20 個 Web 適用套件 **285/285 PASS**。

| 零模型真實權威配對實測（真實 Qdrant＋真實 CSIT HTTPS＋真實 PolicyFence DB，0 次 LLM） | 跨主機 HTTP（`m2m_headers`，前 → 後） | `central_km_access`（次／ms） | `csit_source_policy`（次／ms） | `source_policy_check` 耗時（前 → 後） | 零模型總耗時（前 → 後） |
|---|---|---|---|---|---|
| 雙查詢產品比較＋存讀（`bench_product_comparison_2q`） | **122 → 50（-59.0%）** | `57 (927.5ms) → 17 (259.9ms)` | `65 (564.5ms) → 33 (260.6ms)` | `2,481.2ms → 808.2ms`（**-67.4%**） | `6,273.5ms → 4,250.2ms`（**-32.3%**） |
| 單查詢 WiFi 排查＋存讀（`bench_wifi_single_q`） | **52 → 25（-51.9%）** | `27 (420.7ms) → 13 (209.0ms)` | `25 (211.6ms) → 12 (99.3ms)` | `886.0ms → 345.9ms`（**-61.0%**） | `1,202.5ms → 687.0ms`（**-42.9%**） |
| 三子查詢行動通訊＋存讀（`bench_mobile_multi_q`） | **112 → 49（-56.2%）** | `57 (882.6ms) → 25 (444.0ms)` | `55 (561.7ms) → 24 (192.6ms)` | `2,121.2ms → 675.9ms`（**-68.1%**） | `2,995.7ms → 1,540.6ms`（**-48.6%**） |
| 真人 `source_context` 雙重驗證 10 次對照（`bench_owner_verify_10x`） | **20 → 10（-50.0%）** | `20 (1,045.7ms) → 10 (142.2ms)` | N/A | N/A | `1,046.6ms → 142.6ms`（**-86.4%**） |

主 DEV 3030 已部署至 `READY`（Runtime SHA `38b4a70865c790585e703f9734c99a80fca48029`，health 200／restart 0、32 份 overlay、13 份既掛載靜態檔與 88 非目標容器指紋通過），並於部署後不可變映像覆驗零模型 Smoke Test，跨主機 HTTP 次數與上表完全一致（50／25／49／10）。Production、CSIT、Shared Identity、帳號、ACL 政策、資料與索引未異動。**第二階段仍為 PARTIAL**：尚待 Owner 真人登入 UI 複驗、完整跨帳號／角色／撤權矩陣與同部門產品原件正向驗收。

## 2026-12-23 P1 Prompt 與共用規則瘦身（前輪保留）

證據 ID：`KM-QA-20261223-P1-PROMPT-SLIM`。接續 P0 成果，本輪僅針對 [agent.py](src/zone_pages/agent.py) 與 [planning.py](src/zone_pages/planning.py) 進行 Prompt 瘦身、條件式規則注入、證據去重與 `semantic_planner` 限縮；不做 P2 ACL 去重、不換模型、不新增模型分流、不重建 RAG 或索引，維持 90 秒／最多 2 次實體模型呼叫上限與所有既有實質安全 Gate。

- **瘦身與共用規則整理（無針對特定產品或題目硬編碼）**：
  1. **Prompt 去重與條件式注入**：精簡 `SYSTEM`（2,483 → 884 字，-64.4%）與 `PRODUCT_ANALYSIS`（986 → 335 字，-66.0%），合併重複條款；將「測試數據彙總／報告基本資料（`STATS_RULE`）」「產品證據與門檻（`PRODUCT_EVIDENCE_RULE`）」「公式格式（`DERIVATION_FORMULA_RULE`）」「前輪談話指涉聲明」改為僅於相應來源／策略／多輪存在時注入；一般文件系統 Prompt 3,463 → 1,178 字（-66.0%）、產品分析 4,450 → 1,689 字（-62.0%）、公開回退 3,660 → 1,295 字（-64.6%）。
  2. **引用修訂回饋瘦身與死碼清除**：`_repair_citations()` 指示由 523 → 133 字（-74.6%），改為僅序列化 `_substantive_flags()` 實質待修項目；移除 `agent.py` 中 4 個無呼叫端之重複正則常數（`GRAPH_WORDS`、`NUMERIC`、`METADATA`、`DIRECT`）。
  3. **證據與歷史去雜訊**：`passage_evidence()` 於截斷前剝離 PDF 系統產物標頭（`## PDF 頁面`、`頁面快照引用`、`頁面文字`）並過濾已出現於正文之重複 `compiled_summary` 行（3 份保存快照證據字元縮減 14.4%～18.4%，0 實質數據遺失）；歷史上下文改保留最近 3 輪已重驗權回合並收斂單則長度。
  4. **限縮不必要 `semantic_planner` 與修補實測邊界**：明確領域關鍵字、中繼資料或具明確回答模式之型號查詢（且非即時設備／預約語境）直接略過 `semantic_planner`，保留模糊無領域複雜問題之語意規劃；另於實測收尾修補 `input_condition_flags()` 否定子句（「不是文件規格或實測結果」）與雙引用門檻判定格角色辨識，以及「目前模擬資料」誤觸發即時查詢提示之問題。

| 驗證層級／案例 | 修前基線（`eb1ee344`／前輪） | 修後實測（P1 已部署映像） | Prompt Tokens／耗時／模型呼叫變化 |
|---|---|---|---|
| 離線針對性回歸＋3 份保存答案重播 | 工作樹 274/274、映像 235/235 | **PASS**：工作樹 23 套件 **311/311**、不可變映像 17 套件 **254/254**；3 份保存答案重播 `source_referenced`（0 實質旗標），注入錯值／`S999`／無證據因果全攔截 | 0 模型呼叫；證據去雜訊 -14.4%～-18.4% |
| 產品比較＋工程改善建議（同題同源配對，`be429621`） | 74.09s／2 次模型；Call 1 `5,216` tok（23.84s）、Call 2 `6,705` tok（修訂 42.15s）、總 `15,421` tok | **PASS（保留比較結論、門檻判定與 6 項工程改善建議）**：59.76s（-19.3%）／2 次模型；`grounding: source_referenced`（14/14 事實、11/11 數值、0 旗標） | Prompt tokens Call 1 `5,216→3,290`（-36.9%）、Call 2 `6,705→4,741`（-29.3%）、總 `15,421→10,756`（-30.3%）；修訂模型 `42.15s→24.09s`（-42.8%）。備註：因原 PDF 數值表單位在欄頭不在行內，模型僅引表來源時仍嚴格攔截，保護性過濾該表以避免未驗算單位外洩 |
| 一般技術概念 RSRP／RSRQ／SINR（同題配對，`40237a0d`） | 18.48s／1 次模型；Prompt `4,439` tok、總 `5,243` tok、`model_general_knowledge`、0 企業引用 | **PASS**：22.43s／1 次模型、`model_general_knowledge`、0 企業引用、813 字完整定義與關係 | Prompt tokens `4,439→2,449`（-44.8%）、總 `5,243→3,438`（-34.4%）；生成耗時差異屬輸出 989 vs 804 tokens 波動 |
| 明確領域排查（WiFi 訊號正常但傳輸慢，`40237a0d`） | 歷史必觸發 `semantic_planner`（+4.65s、2 次模型） | **PASS**：`semantic_planner=not_needed`（0.64ms）、1 次模型、本地無模型 `filtered_uncited_prose`（3.99ms），完整 5 步驟排查＋2 追問 | Prompt `1,644` tok（總 `2,091`）、首次生成 9.32s、整體 **11.06s**、實體模型 **2→1 次** |
| 獨立未見題（DEV-B200 上行與射頻量產驗證證據缺口，`e1ea4c9d`） | 修 `live_hint` 前 40.75s／2 次模型（`semantic_planner` 8.76s） | **PASS（完整 1,532 字回答）**：`semantic_planner=not_needed`（13.65ms）、`citation_repair=not_needed`（10.02ms）、21/21 事實、24/24 數值、0 旗標、4 引用、3 追問 | Prompt `3,211` tok（總 `4,487`）、首次生成 24.52s、整體 **29.35s**、實體模型 **1 次** |

主 DEV 3030 沿既有 `Pipeline.deploy`／journal／rollback 與自然穩定窗口部署至 `READY`（最終功能／Runtime `be429621dc499856d9cbcb6258c4fbd2fb8f6c27`），health 200／restart 0、32 份 overlay 來源、13 份既掛載前端、政策／掛載／網路及 88 個非目標容器指紋通過。上述配對屬小樣本觀測，不能保證所有題目穩定降至單次呼叫；**第二階段仍為 PARTIAL**：尚待 Owner 真人登入 UI 複驗、完整跨帳號／角色／撤權矩陣、同部門產品原件正向驗收，以及後續視排程執行 P2（單請求 ACL 階段去重）。

## 2026-12-23 P0 功能退化修復與選擇性還原（前輪保留）

證據 ID：`KM-QA-20261223-P0-REGRESSION-FIX`。接續唯讀版本回溯分析結論，本輪只執行 P0 止血與選擇性還原，不執行 P1 全面規則瘦身、P2 ACL 去重或模型分流；維持 90 秒／最多 2 次模型預算、既有 ACL、索引與模型服務商不變。

- **規則差異（減法與修正已證實錯誤規則，無針對特定產品或題目硬編碼）**：
  1. **實質錯誤 vs. 非阻擋性格式／通用建議分級**：[agent.py](src/zone_pages/agent.py) 移除 `assertion` 中會誤殺純粗體小標（如 `**工程改善建議**`）的非斷言名詞字；新增 `_substantive_flags()` 嚴格攔截無效 S 編號、來源錯綁、錯誤數值、錯誤公式、錯誤比較方向、無數據門檻判定、條件冒充實測、表格漏引與無證據因果斷言，僅將已具引用基礎下之無數值／無因果通用建議句與直答短句歸為非阻擋提醒（`claims_advisory`），不再因此觸發 40 秒整篇重寫或靜默剪除結論句；同步於 `TaskStore.get()` 納入 `claims_advisory` 避免快取重讀誤蓋舊版警示，並清理 `prune()` 句首殘留星號。
  2. **移除使用者門檻四字魔咒**：`input_condition_flags()` 改依實質角色判定（是否具門檻／條件語意、是否將條件冒充為文件實測／規格、是否缺少產品數據來源），保留 `input_condition_without_data` 與真正的 `input_condition_as_measurement` 攔截。
  3. **修正修訂選擇與 `incomplete()` 降級**：通過實質驗證的修訂稿優先保留；真須退回 `incomplete()` 時於初稿／修訂稿間擇優保留通過實質驗證之獨立區塊與對應標題，絕不輸出錯數值或孤立結論。
  4. **修正一般技術概念與工具觸發**：[planning.py](src/zone_pages/planning.py) 合併重複概念正則為單一共用 `GENERAL_CONCEPT`（涵蓋定義／代表什麼／是什麼／關係／原理／差別），無企業詞與型號之純技術概念不再因單字「吞吐」「關係」鎖死一般知識模式或誤開 `timescale`／`neo4j`，且已識別公開概念不浪費 `semantic_planner` 模型呼叫。

| 驗證層級／案例 | 修前（`5d721de8`） | 修後（`c9e2a4fe` 實測／`eb1ee344` 部署） | 耗時／模型與人工覆核重點 |
|---|---|---|---|
| 離線針對性回歸＋既有保存稿重播 | 舊版誤殺 `**工程改善建議**`、門檻四字魔咒 `rejected`、靜默剪除直答結論句、RSRP 概念鎖死 `general_allowed=False` | **PASS**：工作樹 274/274、不可變映像 235/235；保存退化稿重播全數保留，真實錯值／`S999`／條件冒充／無證據因果全數攔截 | 0 模型呼叫；涵蓋 Redis 既有退化樣本與真實注入錯值草稿 |
| 完整產品比較＋工程改善建議（同真人退化題） | FAIL（69.8s／2 次模型，`verified_partial_answer` 截斷只剩 407 字表格，工程改善建議全消失） | **PASS（完整恢復）**：`end_turn（完成）`、`corrected`，保留比較表（24/24 數值全驗通過）、逐項原值比較、門檻判定、完整工程改善建議、待驗證推論、限制與重測紀錄表 | 74.1s（`elapsed_ms=72993`）／2 次模型（首稿因表格格漏引門檻觸發 1 次必要修訂，修訂稿通過實質驗證完整保留）；快取重讀誤蓋警示與剪除殘留星號已於 `eb1ee344` 修補並零模型驗證 |
| 一般技術概念與關係（同真人退化題） | FAIL（18.6s／1 次模型，誤開 `qdrant+neo4j+timescale`、`general_allowed=False`，拒答並附 4 份無關模擬引用） | **PASS**：`model_general_knowledge`、0 企業文件引用、未開 `neo4j`/`timescale`，明示「模型一般知識，未經KM文件驗證」並完整解釋定義、比較表與吞吐量關係 | 18.5s／1 次模型 |
| 未見重寫一般概念題（WiFi 專區含吞吐／延遲／關係） | 未執行 | **PASS**：`model_general_knowledge`、0 企業文件引用、未開 `neo4j`/`timescale`，完整回答並附 3 項延伸 | 17.7s／1 次模型 |
| 混合受限企業＋一般概念負向回歸 | 未執行 | **PASS**：受限其他部門測試報告與正式放行完全未檢索／未補造／未洩漏，僅以一般知識安全回答公開概念並明示企業資料隔離 | 15.9s／1 次模型、0 企業引用 |

主 DEV 3030 沿既有 `Pipeline.deploy`／journal／rollback 與自然穩定窗口部署至 `READY`（最終功能／Runtime `eb1ee3440b186a2dcde260616b7017fc0c4d9f2b`），health 200／restart 0、32 份 overlay 來源、13 份既掛載前端、政策／掛載／網路及 88 個非目標容器指紋通過。**第二階段仍為 PARTIAL**：尚待 Owner 真人登入 UI 複驗、完整跨帳號／角色／撤權矩陣、同部門產品原件正向驗收，以及後續排程之 P1（Prompt 與規則瘦身）與 P2（單請求 ACL 階段去重）。

## 2026-12-23 QA-30 回答效能與引用修訂最佳化（歷史範圍）

證據 ID：`QA30-PERF-20261223`。本輪沿前次唯讀盤點，未重新全面盤點或重跑十三類；模型服務商、90 秒／兩次上限及來源 ACL 不變。

- **根因分類**：一個表頭含數字時，純欄名被連帶當成事實；粗體名詞標籤也可能被誤判。首次工程原答另有子項漏引及未明示假設條件的門檻判定，這些是真正需要修訂的問題，沒有一律當成誤判或隱藏警示。技術名稱在一般文字中的數量解析仍有保守邊界，沒有加型號／文件白名單；錯值與來源不適用不得靠格式修補放行。
- **修正**：依各格內容及陳述角色判斷表頭，名詞性粗體標籤沿同一結構規則；含量值或實質陳述仍嚴格。只縮減有實際重複產出的工程子段落指令。僅單一段落／表格需修訂且其餘內容可獨立保留時局部修訂，拼回後整份重驗，其他內容不改字、不新增來源、不更換 S 編號。
- **預算與安全**：修訂傳輸窗口保留 5 秒供原驗權及結果保存，沒有延長總預算或增加模型流程；受限時只保留可獨立通過原引用／數值檢查的部分內容，明示限制，刪除前提後不留孤立結論。沒有安全內容則回驗證失敗訊息，不回傳原錯值。來源撤權、授權失效或總時間已到仍停止；既有警示保留。去敏診斷僅記不透明 task ID、狀態、旗標種類及計數，新增首次生成／修訂模型階段計時，不記問題、原答、來源內容或身分。

下表為各一組配對樣本；問題與完整順序授權來源核對一致，僅當題條件的 request-bound ID 不同。首次生成／修訂模型時間是完成器包覆計時（含驗權與傳輸），不是純模型運算時間；總時間為同一內部 API 測試方法的牆鐘量測，並非真人 UI；不得據單次樣本宣稱穩定延遲或長期成功率提升。

| 情境 | 首次生成秒：前 → 後 | 修訂模型秒：前 → 後 | 總秒：前 → 後 | 實體模型呼叫：前 → 後 | 實際驗證結果 |
|---|---:|---:|---:|---:|---|
| 合法文件簡答 | 7.204 → 6.189 | 無 → 無 | 18.998 → 17.359 | 1 → 1 | 兩者通過；沿既有程式移除無引用的獨立引言 |
| 雙樣本工程比較 | 32.432 → 29.513 | 49.797（逾時）→ 11.625 | 90.288（失敗）→ 45.397 | 2 → 2 | 改善後 24 項事實、20 個量值及引用檢查通過；仍須修正兩格假設條件標示，未宣稱消除所有第二次呼叫 |
| 確實錯值的受控修訂 | 不適用：固定錯值草稿，非首次生成 | 12.160 → 3.258 | 13.975 → 4.932 | 1 → 1 | 同草稿／Prompt／授權來源，兩者修後通過；局部修訂保留其餘八段原文，修訂輸出由 586 降至 42 tokens。此列為明示注入錯值的修訂測試，不是真人問題成功率 |

內部 API 配對樣本完成且驗證通過為 1/2 → 2/2；受控修訂兩側各 1/1。以上樣本的實體呼叫數未下降，結構誤判不再強迫修訂由離線測試證明，不能冒充真模型呼叫數下降。全輪共 9 次實體模型呼叫，含前期工具協定誤判的一次調查性生成；未重送遺失任務或無限重試。所有首次原答、失敗及中間測試結果均保留。

驗證：不可變最終映像 **131 項針對性測試 PASS**，涵蓋嚴格數值／逐格引用／來源綁定、無權／撤權、模板、推導、上下文／專區及延伸既有機制。部署後對三份保存最終答案及兩份錯值／未引用原答做五項零模型重檢：正向保持通過、負向仍報錯；這是保存答案重檢，不是五次重新生成。初始新增 11 項的 7 FAIL／2 ERROR 與工具路徑／202 接受碼／統計 fixture 錯配均保留；其後測試預期收緊為不再回傳未驗證原文，沒有刪掉負向標準。舊工程測試將名詞標題誤當事實的斷言改用真正陳述，以保留其原本「不可掩蓋未引述前提」目的。

主 DEV 只更新 Web，功能 Commit／Runtime `5d721de8f50edf38f93f0bb48a53c4bd160e5217`；32 份 overlay、image/config、政策／掛載／網路、13 份既有靜態檔及 88 個非目標容器指紋核對通過。嚴格 TLS Playwright 匿名入口 HTTP 200、登入可見、0 pageerror／failed request／5xx；通用瀏覽器工具缺 Chrome 時改用已安裝 Chromium，未安裝新工具或忽略 TLS。合法 Owner Session 仍缺，真人完整操作、跨帳號及實際撤權仍 NOT_RUN；未把內部 RAG、受控修訂或匿名頁冒充真人驗收。第二階段仍 PARTIAL，未開始第三階段。Production、上游 CSIT、Shared Identity、資料／索引及權限不變。

## 2026-12-23 QA-28／29 與測試入口收斂（前輪保留）

證據 ID：`KM-QA-20261223-STRUCTURE-LANGUAGE-TLS`。僅修共用回答檢查與延伸語言，不重做 QA-27、整組十三類或已正常的產品 ACL 拒絕。

- **QA-28**：舊檢查器以少量固定標題辨識結構，且將表格首欄名稱中的數字及任何緊隨數字的英文詞視為量測／單位。現依 Markdown 結構與陳述角色判斷，名稱從已授權 passage 的來源／原檔名 metadata 動態核對；名稱不是量測操作數，引用錯綁仍拒收。補齊編號子標題與英文連接詞／助動詞的語法角色；含實質陳述的標題、真正數值、單位、公式及同格引用仍檢查。沒有新增特定文件、標題或型號白名單。
- **QA-29**：同一次生成明示主文與每項延伸共用當輪語言及明確要求，來源原名不決定回答語言。只清除延伸內的 S 引用標記，主文引用維持；既有結果仍先重驗 ACL，再清理明顯語言不符的延伸，不另外呼叫模型轉譯。保留使用者視角、去重、上下文及點擊提交機制；測試包括英文、明示繁中／英文、中文文件名與日文假名的語言判斷。
- **TLS**：原測試用 IP 作 URL，而現有憑證只涵蓋既有 DEV 主機名稱。唯讀核對該名稱 DNS 指向同一 IP、SAN／CN 一致且憑證有效；改用既有名稱後，Playwright 嚴格 TLS 1.3 正常進入登入／SSO 流程，未修改憑證、DNS、hosts、代理或網路架構。原 IP 失敗保留為歷史，**不再列為網站 TLS 故障或需外部修憑證的阻礙**；匿名登入頁可達仍非真人登入驗收。

| 驗證層級／案例 | 結果與限制 |
|---|---|
| 最終工作樹與不可變映像 | 88 項針對性測試 PASS；包含純結構／名稱角色、事實標題、錯數值／單位／來源、主文引用、延伸語言與原對話契約。未重跑先前 259／220 項或完整題庫 |
| 原跨區題（已見） | 內部真實來源／模型回答 PASS：38.9 秒、1 次模型、兩份適用授權來源、最終無引用警示；中間仍見編號名稱標題被裁切，後續通用正規化已補。舊 9580 原答不改字以最終檢查器對照已保存來源重檢：17 個事實、27 個數值通過，0 模型 |
| 原英文部分證據題（已見） | 26.0 秒、1 次模型；英文主文及 3 項英文延伸，延伸無 S 標記、主文引用保留。最終檢查器的保存答案／來源重檢通過 |
| 首次未見英文明示題 | 原生成 FAIL：33.4 秒／2 次模型；修後同題再驗仍 FAIL：42.2 秒／2 次模型，分別保留英文語法詞被當作單位的誤判。原答與首次未見狀態不覆寫。最終檢查器對兩份未改字原答及保存來源離線重檢均 PASS（0 模型）；不是最終版重新生成或新的未見題通過 |
| 最後凍結後新未見題 | PASS：英文問題明示繁中，主文與 1 項延伸為繁中，來源原名保留、引用有效；11.3 秒／1 次模型。最終檢查器保存答案重檢通過；不代表所有語系皆已真人驗收 |
| 真人 UI／實際跨帳號與撤權 | NOT_RUN：無合法既有真人 Session／核准操作條件。正確名稱的匿名嚴格 TLS 入口 PASS，不能補成登入後問答、下載或安全矩陣 PASS |

本輪共 5 筆內部生成、7 次實體模型；每題均維持 90 秒／最多 2 次上限。首次獨立未見為 1 FAIL、最後另一新未見為 1 PASS，不能把最終離線重檢回填成首次全過。最終映像另完成 6 份已保存原答／來源的零模型重檢（含原 QA-28）；原失敗、模型結果、初始與最終檢查報告皆保留。38.9 秒與歷史 88 秒為不同次生成的小樣本，只證實本次沒有額外模型修訂，不作穩定效能改善聲明。

### 剩餘條件分類

| 分類 | 尚需完成或條件 |
|---|---|
| 可繼續完成 | 沿目前合法資料及身分，小量補齊十三類尚缺的逐題答案／原文／版本／成本證據與不同格式適用性；已確認通過的項目不重跑。原題的新生成複驗與保存答案重檢分開記錄 |
| 需外部條件 | Owner 的合法既有登入 Session；具同部門權限及 DEV 資格的產品原件正向測試條件；既有內外部 RD／管理角色各自合法 Session；權限管理者核准的停用／撤權與回復窗口；設備即時狀態上游可用性。不得新增帳號、借用身分或放寬 ACL。TLS 入口已更正，不再要求外部修改憑證 |
| 正式上線前必要驗收 | 真正登入後的問答／延伸／引用／原文完整鏈；跨帳號／角色／部門隔離；停用撤權後舊 Session、快取、歷史及原文出口拒絕；來源換版／刪除可見性與既有備份／回復、派送／Callback 的相應核准驗收。相關安全與真人缺口也關係本階段完成條件，不能因列在此欄就視為本階段已通過 |

**第二階段仍 PARTIAL，未自行開始第三階段。** 本輪僅主 DEV Web 必要功能部署，32 份來源 overlay／原 base 與設定、13 份既掛載前端、政策／掛載／網路及非目標保護維持；最終 SHA／READY 依版本表。Production、CSIT、Shared Identity、文件、資料與索引未異動。

## 2026-12-23 第二階段收尾驗收與通用缺陷修正（歷史範圍）

證據 ID：`KM-QA-20261223-PHASE2-CLOSEOUT`。本輪接續前次額度中斷時已凍結的五個驗收情境（含兩題獨立未見題）與既有測試證據，保留原 `f6ce4ec9` 基線失敗與 404 紀錄，不重跑已通過項目。

根因與通用機制修正（無針對特定題目、產品或單一關鍵字寫死路由或答案）：

1. **否定正式驗收限制句誤觸發放行流程**：`product_evidence_intent` 原有否定偵測未涵蓋中文處置式／介詞否定（「不把／不得將…當成／視為正式驗收」）與英文分詞／介詞否定，且 `real_request` 未共用子句否定檢查。改為共用同子句否定偵測（保留轉折後肯定子句觸發 `formal_release`），不影響既有正式放行門檻。
2. **英文既有文件查詢含 `simulated` 造成專區誤判**：`_operation` 操作與注意事項規則中英不對稱，且對 `simulated`／`模擬`／`synthetic` 不分語境一律導向僅含三大技術區的 `technical_knowledge`。補齊英文文件操作／注意事項對稱規則，並避免既有文件／附件查詢僅因描述模擬資料而被錯誤導離所屬專區；明確教學／範例／指南仍維持既有技術專區導引。
3. **一般技術知識問題混入不適用企業文件引用**：`public_question` 未排除「不需要公司個案／區分一般知識與企業來源」等元指令，亦未在三大技術專區內接受通用技術原理問題；同時 PDF 系統產物標籤（「頁面快照引用」「頁面文字」）與提問元指令停用詞會造成 `relevance` 假命中。改由伺服器端安全剝離純排除／區分元指令（正向企業與混合查詢仍嚴格攔截，開關關閉仍拒絕一般模式），明確純一般技術知識在權威重驗後直接走無引用一般知識模式，並強化 `public_fallback` 不混用無關企業引用的保護。
4. **測試腳本專區路徑錯誤（非產品缺陷）**：凍結題組的無證據獨立未見題原以內部專區代號呼叫 API 導致 HTTP 404，確認屬測試腳本未使用對應路由 slug；保留原 404 紀錄，修正測試腳本改沿用 `PAGE_KEY` 對應路由後首次真正執行。

| 凍結驗收情境（5 題，含 2 題獨立未見） | 修前基線（`f6ce4ec9`） | 本輪驗證結果（`9580f29a` 或沿用） | 耗時／模型與人工覆核限制 |
|---|---|---|---|
| 跨專區整合（`cross_zone_documents`） | FAIL：否定句誤觸發 `formal_release` 並漏擴跨專區，0 模型 | **PASS（實質內容）**，保留檢查器小缺口 | 88.0 秒、2 次模型；兩份跨專區授權來源與版本可追溯且重驗 ACL 通過，事實／共同判斷／缺口／推論分明、無冒充正式驗收。`grounding` 對 3 個未白名單標題與表格首欄 `5G` 誤判引發拒收修訂，列為剩餘缺口 |
| 同專區跨文件（`cross_document_equipment`） | PASS：25.3 秒、1 模型、`source_referenced`、無排名／無補寫 | **PASS（沿用已保存結果，未重跑）** | 0 新增模型呼叫；兩份授權設備附件引用與 ACL 皆通過 |
| 英文部分證據（`holdout_partial_english`，獨立未見） | FAIL：`simulated` 導往三大技術區 `zone_guidance`，0 模型 | **PASS**（保留延伸語言小瑕疵） | 31.1 秒、1 次模型、`source_referenced`（10/10）、`flagged=[]`；全篇英文、僅引用單一授權設備附件、明確列出接線注意事項與缺失證據（不建立 PASS/FAIL）。延伸建議為中文且第 3 項尾帶引用標記，列為小缺口 |
| 完全無證據（`holdout_no_evidence`，獨立未見） | NOT_RUN（測試腳本錯誤路徑 404，非產品缺陷） | **PASS（修正路徑後首次執行）** | 4.5 秒、0 次模型；正確回覆授權範圍無足夠相關證據，未引用其他產品或模擬指南、無虛構數值或驗收結論 |
| 一般技術知識區分（`public_vs_enterprise`） | FAIL：49.8 秒、2 模型、混入 3 份無關企業引用、`insufficient` | **PASS** | 13.5 秒、1 次模型、`model_general_knowledge`、0 企業文件引用；明示「模型一般知識，未經KM文件驗證」及權威核對提醒，無虛構 `[S]` 引用 |

本輪針對性回歸：工作樹 17 套件 **259/259 PASS**；不可變唯讀候選映像 15 個 Web 適用套件 **220/220 PASS**（首次含入庫專用 `v2_models` 套件的 2 次 `ModuleNotFoundError` 紀錄保留不刪，已於工作樹完整驗證）。選擇性重驗共 4 題、4 次實體模型呼叫（加上基線保留 3 次，每題皆在 90 秒／最多 2 次上限內，無自動重送）。主 DEV 3030 沿既有 `Pipeline.deploy`／journal／rollback 與自然穩定窗口部署至 `READY`（`9580f29a`），health 200、restart 0、32 份 overlay 來源、13 份既掛載靜態檔、政策／掛載／網路及 88 個非目標容器保護指紋均通過；Production、CSIT、Shared Identity、資料與索引未動。

**本節為前輪觀測，第二階段整體仍為 PARTIAL。** QA-28／29 與測試入口的最新修正依上方增量；不再將 IP 名稱不符當網站 TLS 故障。仍缺 Owner 真人 UI 完整鏈、真實角色／部門及停用撤權矩陣、同部門合法身分的產品原件正向驗收，尚未取得轉階完成條件及 Owner 驗收。

## 2026-12-23 文件延伸端到端流程修正（歷史範圍）

證據 ID：`KM-QA-20261223-FOLLOWUP-E2E`。本輪先讀取實際 Owner 請求的既有紀錄，沒有重送失效 task。原失敗請求已帶入一輪上下文，仍於檢索前被通用能力路由導向其他專區；因此問題不是單純未攜帶歷史。後端產生 Markdown 專區連結，而既有安全呈現器沒有啟用一般 Markdown 連結，造成 URL 百分比編碼顯示於正文。

修正沿共用路徑：重新授權的相關文件續問先保留目前專區；「該文件／同一份文件」限定既有引用來源並維持數值／引用驗證，不轉入無關報表統計或一般知識。相關跨文件比較保留原合法檢索；明確新主題、目的地及跨專區需求仍沿原規則。缺證據應說明限制，來源撤權不得以丟棄歷史後改導引掩蓋。

專區導引改為結構化 zone ID；前端僅從目前允許的 canonical 專區清單建立可點擊名稱，不啟用任意模型 URL。舊儲存導引僅相同 origin、合法專區路徑可轉換，其他網址不呈現為連結。沒有增加模型呼叫／分析引擎、變更 ACL、重建索引或重新上傳文件。

| 同一最終候選的驗證 | 結果與界線 |
|---|---|
| 受影響離線回歸 | PASS：93 項；文件續問／比較邊界、新題隔離、拒絕／撤權、延伸、引用修訂及會話穩定性；工作樹來源與不可變候選映像均通過 |
| 兩份任意合成文件完整鏈 | PASS（受控瀏覽器／API／RAG）：初問 → 實際檢索／回答 → 生成延伸 → 真實按鈕點擊 → 同 conversation／新 request → 同專區／文件續答 → 引用及授權片段開啟；包含 Owner 原失敗問法的手動對照 |
| 受控新主題及負向 | PASS：新主題無舊文件上下文，點擊短專區名稱可導覽；異部門來源 GET 403、問答不引用／不外洩，拒絕題不提供導引繞路；舊連結與外部／未知目的地呈現測試通過 |
| 既有合法內部身分＋實際來源／模型完整鏈 | PASS（內部授權 API／RAG／瀏覽器，非真人登入）：原問 → 2 項生成延伸 → 實際點擊參數／程序 → 原失敗問法手動續問 → 引用片段開啟；三輪各 1／1／2 次實體模型、約 17.0／19.4／38.2 秒，引用警示皆空，數值驗證通過；新題導引及拒絕另為 0 次模型。單次觀測不作穩定效能結論 |
| Owner 真人登入／實際入口 | NOT_RUN／BLOCKED：工具無既有登入 Session，主要入口仍為憑證名稱不符；沒有略過 TLS、借用身分或要求 Cookie／Token。內部測試不冒稱 Owner 驗收 |
| 真實跨帳號／撤權 | NOT_RUN：合成拒絕／撤權測試不能代替真人矩陣 |

上述完整鏈使用同一最終應用映像及已掛載的相同前端檔案，沒有將不同版本的單點通過拼成完整流程。受控模式只替換權威／儲存基礎設施與模型 completion，實際 API、TaskReferences、history、catalog、SourceGate 及引用驗證執行；內部實際模式則保留既有合法資格、來源 ACL 及正常模型登錄／預算。引用片段開啟不等同正式原件下載或真人入口驗收。

中間失敗均保留：原 Owner 錯誤導引、首輪瀏覽器離頁請求中止、新增安全測試物件名稱與來源標題斷言錯誤、內部容器缺少既有主機映射、首輪部署私有包裝未建立 journal 目錄（寫入前停止，未異動 Runtime），以及新增比較測試中被新主題規則正確重置的錯誤測試前提。沒有刪除失敗、放寬引用／數值／ACL 或排除非目標保護。最終部署狀態與來源 SHA 見版本表；完整原始證據只留本機。

## 2026-12-23 延伸價值保留與過度過濾修正（歷史範圍）

證據 ID：`KM-QA-20261223-EXTENSION-RECALL`。Owner 回報 8a 版本相同設備文件查詢沒有延伸。唯讀核對目前主體兩筆相同問句請求：較早結果有一項 AI 邀請，較新結果儲存時已為空，故不是前端單純隱藏非空建議。原該次模型草稿未保存，不反推那次必然由某條過濾規則造成。

同一句 Owner 問題另以既有合法內部機制重現：修前正常模型草稿即未生成追問，篩選輸入／輸出皆空。除此之外，合成案例獨立證實共用篩選會誤刪「已有其他表格但要求新內容表格」與「主文僅提到但尚未回答的問題」，以及動詞前有物件的邀請；未轉換的其他邀請語亦有缺漏。兩者分開定位，不把篩選缺陷冒稱為原請求的未留存草稿。

本輪只改後端延伸規則與對應測試：同一次生成主動檢視授權內容尚未答的合理方向，有價值時提供 1–3 項，確實無方向才 0；邀請優先轉為使用者指令。去重保留當輪／歷史同題判定，不再以文字出現在答案即視為已回答；已有表格只排除純重排原答案的格式要求，不排除新的表格主題。來源／文件／型號限制、ACL、引用、數值、多輪、90 秒／兩次模型上限均維持；沒有補叫模型、通用湊數建議、額外分析引擎或特定文件硬編碼。

| 驗證情境 | 實際結果 | 限制 |
|---|---|---|
| 有延伸價值 | PASS：同題修前 0 項→候選生成 2 項具體新方向，初次篩選及 TaskStore 讀回均保留；另驗物件先於動詞的邀請、新表格主題及尚未答問題 | 修前／候選各一個真模型呼叫，均 `source_referenced`、無 flagged／引用警示；不是真人點擊 |
| 無延伸價值 | PASS：來源只有唯一資訊且已完整回答的完整 RAG 合成案例，不產生建議、不加呼叫；模糊許可邀請也不湊數 | 沒有硬塞固定建議，無價值情境屬離線契約，不冒稱真人驗收 |
| 重複問題 | PASS：已問過的當輪／歷史方向與純同格式重排排除，新相關方向保留 | 不再使用答案字串包含或任意表格即刪除的粗略判定 |
| 相關回歸／映像 | PASS：工作樹 52 項、候選映像相同 52 項 | 包含前輪點擊所需的上下文／引用／來源失效契約；同一集合不加成 104 項，不重跑無關題組 |
| 代表性前端 | PASS（合成 UI）：實際掛載的設備入口顯示兩個取自候選的方向，點即送出、同對話、連點／等待單一 POST、授權拒絕不 POST，無新方向不增加區塊 | API／身分為合成；原 14 份前端資產雜湊不變，未重建或重部署前端 |
| Owner 修後真人 | NOT_RUN | 工具沒有可用既有登入瀏覽器；保留 Owner 原 FAIL，未將內部或合成結果替代真人 |

所有中間失敗保留：新增前後 14 項延伸測試在舊版有 6 個失敗紀錄；代表性 UI 私有測試首次用單元素 locator 等待兩個合法按鈕而中斷，僅改測試取第一元素，原畫面與紀錄保留，沒有改產品或標準。

本輪僅主 DEV Web 部署，保留 32 份 overlay／原 base 與設定。兩次部署／回復校驗因範圍外既有容器週期性自重啟觸發保護；原版回復後完整核對來源、image、Env 字典值、設定／掛載／網路／port、靜態檔與 health。保留 journal／指紋／log，等待其下一個自然穩定窗口，再以同鎖、同全部保護條件完成 recover 與部署；未刪除保護檢查、未修改範圍外容器。最終 journal READY、health 200、來源／政策與非目標部署窗口核對通過。一次回復檢查程式因 Env 清單順序不同停止，已證明值完全相同，改按原 Backend 的字典值語意比較，不放寬授權政策。

功能／應用 Runtime：`e4904bb73a588442da6e300665d2a12d6d686b4e`，普通 Commit／Push Gate 通過；QA 文件另行提交不重部署。同題候選是在獨立測試行程載入相同程式、環境 Runtime 標記當時仍為 8a，沒有偽稱那時已部署；候選來源逐字／hash 與最終映像核對。沒有重跑舊 Task 或自動重生歷史空延伸；Owner 私有複驗稿已更新為以新查詢驗證，保留點即送出。Production、CSIT、Shared Identity、資料、索引與帳號政策未動。

## 2026-12-23 延伸知識使用者視角與直接執行（目前優先）

證據 ID：`KM-QA-20261223-EXTENSION-ACTIONS`。Owner 已回報前輪文件標題、多輪、精簡回答、設備查詢正常；這是 Owner 回報的範圍，不擴大成跨帳號／撤權或所有設備即時狀態均驗收。本輪只修延伸，不重驗原件權限、索引或其他功能。

根因是共用 prompt 只要求「追問」，沒有指定使用者向 AI 下令的視角；後處理僅字面去重，前端則只填入輸入欄。修正同一輪既有模型規則，要求有價值才提供 1–3 項、可為 0 項，且同主題、依可用授權證據、不重複已回答內容。明確文字整理邀請轉為使用者指令；曖昧許可邀請刪除，正規化後去重、已完成的表格格式建議排除，不宣稱未提供的具名文件／型號有證據。真知識問句保留，沒有追加模型分類或分析引擎；任意語句的語意價值仍須同既有回答一起檢視。

前端所有共用入口改為點擊後沿原 `askAgent`／對話提交流程直接送出；保留 active／uploading、送出前權威重驗、同一 conversation、不同 request、附件與歷史、等待及重複送出保護。過往結果在原來源重驗後才套用相同建議篩選，不重生回答，必要澄清選項不變。沒有將舊回答警示隱藏或放寬引用／數值標準。

| 驗證層級 | 實際結果 | 範圍／限制 |
|---|---|---|
| 離線相關回歸 | PASS：最終 47 項；候選映像相同 47 項 | 建議語氣、句尾確認詞、0 項、去重、未提供文件／型號、舊快取、同題追問與引用修訂／來源失效；兩次執行不相加為 94 項 |
| Playwright 合成 UI | PASS：候選與實際掛載檔皆九專區及兩既有別名入口 | 實際開頁點擊、直接結果、同對話與歷史、連點／等待單一 POST、重新載入、授權拒絕不送出；API／身分為合成，不是真人驗收 |
| 內部真實模型 | PASS：一組合法文件用途→選取建議→直接列出結果 | 共 2 輪，各 1 次模型、均在 90 秒／最多 2 次模型上限；兩輪 `source_referenced`、無 flagged／引用警示，第二輪沿用授權上下文且延伸為空，不湊數 |
| Owner 真人延伸點擊 | NOT_RUN | 本輪無既有登入瀏覽器；主入口嚴格 TLS 名稱不符保留截圖與 1 個 failed request，不索取憑證、不借用身分 |

初始新增 8 項測試有 7 個 FAIL、舊掛載前端點擊未送出 FAIL 均保留。首次候選中 1 個新測試未先走 TaskStore 保存／讀取，就傳 trusted_previous 而遭原權威檢查拒絕；修正測試流程後通過，未改安全標準。沒有重跑先前大量固定／未見題，也未把內部真模型兩輪拼成真人 UI E2E。

僅主 DEV Web 與 14 個必要靜態檔更新（3 個新雜湊 JS、11 個 HTML 引用）。逐 byte 核對新 JS 只改點擊 handler 與註解，保留舊資產；確認靜態來源僅服務主 3030。沿既有部署鎖／journal／rollback，先資產後原子切換 HTML，有原始雜湊與備份；32 份後端來源、映像／設定、政策／掛載／網路、入口實際掛載檔與非目標容器保護均通過，READY／health 200，無額外 rollback 演練。Production、CSIT、Shared Identity、帳號、部門、ACL、資料及索引未動。

功能及應用 Runtime：`8a7f5771307705cdeb3ebe5328c47022d2e23f84`，已普通 Push／公開 Gate 通過；QA 文件另行提交不重部署。Owner 私有複驗稿已更新「點選即送出」，取代前次先點再修改／手動送出的步驟；實際帳號、文件、請求與畫面只留私有證據。舊 Mock FAIL、設備即時端點 503 及其他未完成矩陣保留，不因概括的設備查詢正常回報而自動結案。

## 2026-12-22 文件標題／原始檔名檢索修正與真人題組準備（目前優先）

證據 ID：`KM-QA-20261222-TITLE-SEARCH`。本輪只修正一般文件名稱／標題檢索，不重驗已確認的兩產品原件部門拒絕；帳號、部門、ACL、索引與引用／數值驗證標準不變，沒有重傳文件或新增引擎。

根因有三個相接的缺口：數字起始的技術名稱被斷詞成尾字，尾字又成為相關性必需錨點；關鍵字候選只看正文而遺漏標題；原始檔名與顯示標題不同時，文件列表、候選／相關性與回答前識別字檢查未一致使用現有檔名。修正保留數字字母混合名稱及識別字邊界、維持純數字不作實體錨點，以已授權且當前版本 metadata 的顯示名／原始檔名進入既有搜尋及識別字檢查。沒有增大候選／模型／時間預算、降低分數門檻、信任模型生成別名或繞過來源閘門。

| 層級／情境 | 修前與修後證據 | 狀態及界線 |
|---|---|---|
| 離線通用名稱／來源／回答回歸 | 最後工作樹 49 項、最終映像相同 49 項通過；涵蓋數字前綴、正文沒有名稱、檔名與顯示名不同、錯型號邊界、同名異部門排除、追問、引用修訂與失效合成契約 | PASS（限定離線），不與前輪失敗混算為全庫全綠 |
| 既有共享文件完整標題 | 同一合法來源、同題 keyword／hybrid：原 Runtime 兩模式均 `below_relevance`；最終 Runtime 兩模式皆命中且目前版本來源參照授權有效 | PASS（內部檢索／參照），初始 FAIL 保留 |
| 既有共享文件原始檔名 | 顯示名不同的實際檔名：首版修正後兩搜尋模式及文件列表仍失敗；補齊後兩模式及列表皆命中 | PASS（內部），不把顯示標題修好冒稱檔名路徑已驗 |
| 既有同部門設備文件 | 相同題目 keyword／hybrid 修前與最終 Runtime 皆命中，來源參照有效 | PASS（內部）；模擬設備文件，不是正式產品證據 |
| 真人入口／引用點擊／原文／延伸按鈕 | Playwright 實開主要入口保留嚴格 TLS，仍憑證名稱不符；工具沒有可用既有登入瀏覽器，截圖與 failed request 私存 | BLOCKED／NOT_RUN，沒有借用身分或要求憑證；來源參照合法不代表 UI 下載已驗 |

所有中間失敗保留：初始新增 6 項測試共 10 個失敗紀錄；首版 46 項中的 1 個新測試錯誤預期（本來合法的共享與本部門應皆允許，已改正合法集合並保留異部門排除）；原始檔名基線 9 項共 4 個失敗紀錄。最後通過不覆寫舊 log，也未更動原有驗收標準。部署後記錄程式一度誤讀列表投影未提供的內部欄位，該中斷保留；僅修正記錄欄位後沿同一合法題組核對，未改功能或放寬來源比對。舊 Mock 預期 FAIL、設備即時來源 503 及真人矩陣缺項仍保留，未無故擴大測試。

沿既有 `Pipeline.deploy`／journal／rollback 僅更新主 DEV Web。首版第一次 apply 前，範圍外舊入口自動重啟造成保護指紋漂移，回復校驗也因此留下 `ROLLBACK_FAILED`；當時主 DEV 未切換，原容器／來源 SHA 與健康不變。保留指紋／journal／log，重新取樣並使用同一完整保護檢查 recover 後部署成功，未排除或修改該入口。最終部署 `READY`，health、32 份 overlay 來源、image revision、設定／政策／掛載／網路及部署窗口內的非目標容器保護檢查通過；Production、CSIT、Shared Identity 未操作。

既有合法管理主體的真人最小題組已從既有私有計畫選出 4 題：對應技術專區完整標題／指標定義與引用、同對話短追問、延伸知識補查資料與建議邊界、設備專區獨立新題及原文開啟。每題含專區、可複製問題、預期文件與回答重點；完整檔名與帳號僅在 Owner 私有計畫，沒有加入 Public Git。延伸按鈕須實際點擊並確認帶入，原文須實際開啟核對，均不以內部檢索通過替代。任一題保留 task／request ID、Runtime、警示與失敗，不因缺 ID 自動重送。四題仍待真人執行，沒有把準備完成列成 UI PASS。

本輪真實模型呼叫 0；未重跑整組 RAG／未見題。功能 Commit／Push 與最終應用 Runtime 為 `24a327ba716261495a8c787144415a9277059b9d`；同日中間版 `897a38e2` 保留追溯。QA 文件另行普通提交，Runtime 不因純文件後續提交重部署。

## 2026-12-22 合法身分與文件最小正反向組合（本次提交）

證據 ID：`KM-QA-20261222-LEGAL-PAIR`。本次 Owner 明確要求提交去敏 QA，因此將前輪原本留工作樹的唯讀驗收紀錄一併納入；下方「未 Commit／Push」為前輪當時狀態，不是本次文件提交狀態。本次不修改功能、不新增帳號、不更改部門／ACL、不重傳、重建索引或部署，也不重跑大量模型題組。

目前有效 DEV 准入政策共有 1 個既有主體；逐一核對中央 KM Access 與部署准入後，只有現有內部管理主體 A-DEV-01，沒有屬於原件所屬部門且具合法 DEV 資格的候選。這是 DEV 准入範圍的結論，不宣稱全域 Shared Identity 不存在其他帳號；沒有枚舉全域帳號或以其他主體查詢文件內容。兩原件正向驗收仍 BLOCKED。

以 A-DEV-01 的既有合法機制讀取目前權威允許的目錄：可見來源 22 份，其中 4 份所屬部門與該主體相同，皆已有 1 個索引片段及有效 `km-compile-1` 分析編譯證據，來源／版次／內容綁定驗證通過，未重新分析。這 4 份的權限為 `CsitInternal`、來源為設備附件；可作合法文件正向，不能代替「同部門 DepartmentExclusive 測試報告」正向，也不是正式產品原件或放行證據。實際帳號、檔名、版本、參照及完整可用題目存於 Owner 專用私有題組，本機記憶有對照，未公開。

| 最小情境 | 既有資料與合法身分 | 本輪結果／限制 |
|---|---|---|
| 同部門合法文件 | A-DEV-01、D-OWN-01（既有模擬設備文件，有有效分析編譯） | PASS（內部）：標題檢索命中、片段可讀、現行來源參照授權通過。此為 `CsitInternal`，不冒稱部門專屬報告正向 |
| 不同部門測試原件 | A-DEV-01、原件 R-01／R-02 | PASS（正常負向）：兩來源均依現行部門政策拒絕，未取被拒正文；無合法原件所屬部門 DEV 帳號，正向仍 BLOCKED |
| 核准共享技術文件 | A-DEV-01、D-SHARE-01（`SharedTechnical` 且共享核准） | PASS（具體指標問法的內部檢索／引用）。只搜完整標題另有 FAIL，未覆寫，詳 QA-23；不代表真人或 RD 登入驗收 |
| CSIT 內部文件 | A-DEV-01、D-INTERNAL-01（既有內部合成文件） | PASS（內部）：按 `CsitStaff` 與 `CsitInternal` 允許檢索／引用，無需將部門改成來源所屬部門。外部 RD 真人拒絕仍 NOT_RUN；該檔未驗分析編譯，不列入前述 4 份已分析文件 |

Owner 可用題組範本（完整檔名與目前可用帳號僅放私有對照）：

1. 在設備知識查詢依 D-OWN-01 說明文件明載用途、接線與注意事項，附引用，不新增數據或宣稱實測。
2. 在產品驗證區要求只使用 R-01／R-02 原始申請附件；無權時說明限制，不改用指南代答。不得出現兩受限原件的原文或引用。
3. 在對應技術專區依 D-SHARE-01 解釋文件內指標定義與單位並附引用，不作產品驗收。
4. 依 D-INTERNAL-01 引用文件明載用途或範圍，不借其他文件；權限依權威政策判定，文件自己的「內部」文字不是授權依據。

上述是資料及題組準備；實際完成的是目錄／內容檢索、原文片段與現行來源參照檢查，模型呼叫 0。沒有把它們寫成 AI 生成回答、真人 UI、跨帳號或撤權通過。目前工具無可用既有登入瀏覽器，真人題組 NOT_RUN；不要求帳密、Token、Cookie，不新增或借用身分。前輪設備即時狀態來源 503、真人矩陣及其他未完成項保留；本輪驗的是既有設備文件，不是設備即時狀態。

共享文件只用數字開頭縮寫的標題搜尋，相關性步驟產生單字母錨點而拒收；文件本身可讀，索引與來源權限有效。加上實際指標的具體問題另驗命中並可引用，不能反過來將原標題未命中改判 PASS。初次檢查中斷及記錄程式 set 序列化錯誤均保留；沒有修改功能、索引、分數、引用／數值標準或 ACL 取得成功。

## 2026-12-22 身分映射與資料權限驗收（本輪唯讀結論）

證據 ID：`KM-QA-20261222-IDENTITY-ACL`。目前已查範圍未發現 Owner 身分映射或來源 ACL 判斷缺陷；兩原始 PDF 的拒絕符合既有部門隔離。本輪無功能修改，因此依 Owner 條件不 Commit、不 Push、不重新部署，僅本工作樹文件增量。下方開發輪的功能部署及測試數均為有日期的歷史，不算本輪重跑。

已核對 Shared Identity discovery issuer、目前 KM Access／CSIT 身分權威、既有兩次真人產品區請求的 subject／版本／owner 綁定、以及本機唯讀 UUID 技術投影。當前主體為 CSIT 內部、KM Active／Admin，但其權威部門與兩來源所屬部門不同；兩 PDF 為有效 `DepartmentExclusive`，無對該主體生效的額外授權，皆回 `KM_DEPARTMENT_ACCESS_DENIED`。不按帳號名稱或管理角色推定部門，未調整身分、ACL、准入或資料。帳號／實際部門／UUID／原始政策只留私有證據與本機記憶。

| 權限矩陣 | 本輪實際結果 | 真人／外部條件 |
|---|---|---|
| CSIT 內部人員 | 即時內部 PASS（限定主體）：合法技術來源可瀏覽搜尋；跨部門兩原件被排除，原件問答未送模型 | 已有真人拒絕請求紀錄；未重做真人登入及正向原件讀取 |
| 外部 RD | 離線契約 PASS：核准共享技術／本部門驗證資料可讀；其他部門報告、內部文件、設備附件與廠商文件拒絕 | 合法外部 RD 真人矩陣 BLOCKED，未新增帳號／借身分 |
| Admin／Team Leader | 12 個合成「角色×來源×同／異部門」案例 PASS；管理及上傳免審資格不產生報告跨部門權限；現有 Admin 主體的實際拒絕也符合政策 | Team Leader 真人未驗；未執行真實上傳或變更審核 |
| 設備資訊 | 內部權威搜尋 PASS，分頁及四欄符合契約；選定的合法搜尋結果之即時狀態端點回 HTTP 503，安全停止 | 即時狀態 BLOCKED；內外六／七欄白名單及失效回應拒絕已有離線 PASS；RD 真人未驗 |
| 停用／撤權 | 離線 PASS：中央停用／版本變更、DEV 准入撤回、來源撤權／新版本會阻止舊 Session、快取及上下文繼續使用 | 未實際停用／撤權任何真實主體，真人撤權 NOT_RUN |

| 資料出口 | 證據與限制 |
|---|---|
| 文件瀏覽／搜尋 | 目前主體的實際 catalogue／search 排除兩受限原件；授權指南可讀；部門與外部來源類型另有離線矩陣 |
| AI／跨文件數值與分析 | 共用來源閘門與 prompt／數值／RCA 授權測試通過；本輪受限原件測試 0 模型、0 受限引用，不作新的模型品質或真人驗收聲明 |
| GraphRAG | 目前兩個受限 reference 均在遍歷前拒絕，圖譜查詢 0 次；正向關係及快取撤權另有離線測試 |
| 引用／原文／匯出 | 原文／引用走相同 reference gate；本輪未下載被拒正文。JSON 文件出口、版本原文與獨立匯出契約有離線覆蓋；未適配的舊 files／export／proxy 路徑依既有政策阻擋，不視為正向功能驗收 |
| 多輪／延伸／快取／歷史 | 來源 manifest、主體／部門／角色／版本／部署綁定及回應前重驗已有離線覆蓋；內部以實際權威加合成負向 manifest 驗目前拒絕，沒有寫入快取、沒有假稱實際歷史撤權 |

離線結果分層保存：Web image 首輪 111 PASS，16 項受唯讀暫存目錄影響的相關子集改用隔離 tmpfs 後 PASS；實際登入 Control image 的相關 14 項 PASS（其中 audit-log 測試須解除測試 harness 全域禁用 logging 後才有意義）；工作樹序列化／OIDC／獨立匯出契約 9 項 PASS；角色矩陣另 12 案 PASS。這些不同部署面、合成輸入及重驗不混成一個真人成功率。首輪所有錯誤保留，未改驗收標準或功能換綠燈。

仍保留 1 項舊 Mock 預期 FAIL：來源邊界現會多傳第 5 個 authority snapshot 給 Registry，舊測試只預期 4 個參數；其 HTTP 行為已成功，參數增加維持中央驗證，未見來源越權。另已確認 Web 未掛載的舊 OIDC helper 不代表實際登入路徑；實際 Control helper 與工作樹吻合，issuer 精確匹配且保留 KM role／version。ingestion-only schema 與獨立匯出 builder 的 Web 缺件測試改於其適用契約層驗證，未把非 Web 部署面缺件當作身分缺陷或自行加裝。

本輪以 Playwright 實開主要入口仍 `ERR_CERT_COMMON_NAME_INVALID`，另無可用既有登入瀏覽器工作階段；真人 UI／跨帳號／實際撤權維持 BLOCKED／NOT_RUN。設備即時狀態的來源 503 未猜測後端根因，也未改 CSIT。Runtime、帳號、ACL、索引、文件、Production／CSIT／Shared Identity 均未變更；無重傳、重建或新引擎。下一步只補合法既有身分及可用權威服務下的真人矩陣，不重跑已完成內部與離線組，也不以合成通過替代真人。

## 2026-12-22 產品驗證過度拒答修正（目前優先）

證據 ID：`KM-QA-20261222-PRODUCT-EVIDENCE`。本節是前輪嚴格用途門檻的後續修正，下方原輪紀錄與中間失敗保留，不把歷史指南成功當原始附件驗收。

**原件實際狀態：BLOCKED。** 已唯讀找回 Owner 兩次產品專區拒答紀錄，並核對與既有核准內部測試主體相同。兩份目標 PDF 均已索引，來源為 `VerificationApplicationAttachment`、文件分類 `TestReport`、Active、產品驗證專區，沒有分類或入庫缺件的證據；目前官方來源授權對該主體都回 `KM_DEPARTMENT_ACCESS_DENIED`。未讀拒絕來源內容，未改 ACL、未借身分、未重傳或重建索引。

另有確定的共用程式根因：原先將數據查詢、結果比較、指定門檻判讀均當成正式驗收，過濾非正式報告或模擬證據，並停用既有授權技術資料補查。即使來源授權通過，無 `TestReport` 分類的合法申請附件也會被擋；同一合成正向案例在原 Runtime FAIL、修後 PASS。對 Owner 當前主體，來源 ACL 拒絕加上此用途／補查限制，造成整題拒答。

修正沿現有機制區分 `data`、`comparison`、`threshold`、`formal_release`：前三類可依符合問題、授權且可追溯的附件或其他證據回答，只答可確認部分，清楚標示模擬及來源種類；技術指南不能冒稱原始產品報告。正式驗收／放行仍須相應證據，不從數值或模擬 PASS 推定。可讀資料不足以支持正式狀態時，可保留有依據原文及限制，不自行作放行結論。

複合問句的原三次搜尋會被變體用完，導致補查永遠不執行；目前在相同上限內預留一個既有補查位置。使用者門檻僅作明示的 `user_condition` 假設輸入，不作文件規格或量測，不將問題其他數字當證據；門檻更新／取消／切題會移除舊條件。比較判定格須同時引用產品數值及條件來源，不能借鄰格引用，也不能只引假設門檻。原數值、單位、方向、公式、逐句／逐格引用、ACL 與 90 秒／兩次模型上限保留，未隱藏警示。舊快取重新辨識用途，正式問題的相關確認仍保留嚴格要求。

| 驗收層級／Runtime | 結果 | 範圍與限制 |
|---|---|---|
| 授權驗證申請附件正向／ACL 負向（離線） | PASS | 無正式報告分類也可查詢／比較；部門拒絕來源不進模型；已知一款、另一款受限時仍可回答合法部分；合成契約測試不是實際原件驗收 |
| 原固定比較題／`de51a349` | PASS 1/1 | 21.549 秒、1 次模型；回答 DL／UL／TRP／TRS 與文件判定，來源是可讀指南的模擬資料，未宣稱讀取兩份受限附件 |
| 首次未見兩題／`de51a349` | FAIL 0/2 | 新門檻與部分產品問句都因複合變體耗盡補查額度而拒答；各 0 模型，原始失敗保留 |
| 該兩題修後／`a43b3e83` | PARTIAL：1/2 PASS | 部分數據題 PASS：13.173 秒、1 次；門檻題雖自動綠燈，但判定格只引假設、缺數值來源，人工更正 FAIL：29.768 秒、2 次，未覆寫 |
| 原門檻題再修後／`33099318` | PASS 1/1（已見回歸） | 32.909 秒、2 次；每格同引數值與假設，文件原判定及本輪條件分開；不再算盲測 |
| 正式驗收／放行負向／`33099318` | PASS 1/1（限制保留） | 4.345 秒、0 模型；來源不足時不作正式放行結論，並不表示實際產品完成驗收 |
| 最後凍結後新未見題／`33099318` | PASS 2/2 | 未知產品排前仍列另一款合法模擬 RF 值：14.562 秒、1 次；較低假設門檻使本輪條件 PASS 與文件 FAIL 不同：22.948 秒、2 次，逐句／逐格核對來源與限制 |
| 最後候選／`33099318` | PASS 171/171 | 原檢索／Keeper／上下文／引用數值相關回歸及新增附件／部分證據／門檻用途；不是全 Repository 或真人 E2E |

本輪九次內部回答嘗試、共九次模型；每次均在既有上限內。未把不同 Runtime／子集合併成最新版整組全通過；沒有穩定效能改善聲明。另有一項額外 catalog 舊測試在原 Runtime 同樣因測試查詞與正文不相關而失敗，保留修前對照，不改相關性標準換綠燈。

最新主 DEV 已由既有 Pipeline／journal／rollback 部署並核對 health、Runtime／image／31 檔來源、政策／掛載／網路及 88 個非目標容器保護。僅主 DEV 變更，Production／CSIT／Shared Identity 未動，沒有重傳、索引重建或新引擎。最後 Playwright 實開主要入口仍 `ERR_CERT_COMMON_NAME_INVALID`，截圖與 failed request 保留；修後真人 UI、跨帳號與撤權仍 NOT_RUN，兩份原始附件的實際內容比較仍 BLOCKED。本輪正向內部 RAG 不代替上述驗收。

## 2026-12-22 專區治理、回答深度與真人引用警示根因

證據 ID：`KM-QA-20261222-POLICY`。已取得 Owner 提供原問題的既有真人 WiFi 請求紀錄，不曾借用該身分重送。其引用警示確由數值驗證器重用已驗算負缺口時，把絕對值正規化成科學記號後拿來比對一般數字文字而誤判。改為數值等價比對，仍要求同來源公式證明、相同單位及缺口方向；原答離線重驗 PASS，錯誤數學及相反方向仍拒收。未隱藏警示或放寬引用標準。

其他共用根因及修正：回答路徑未沿用 Keeper 專區用途路由，產品題又可能回退至含模擬數據的技術指南；目前先依既有能力與權限導引，產品實測／驗收須使用可授權且用途合格的原始報告。明確跨區靜態查詢保留原專區與來源 ACL。原先把解決指涉後的完整舊問題當成本輪意圖，導致數值查詢及完整工程結構沿襲；目前分離檢索主體與當輪回答策略，公式僅明確要求時展開，獨立問題切斷無關歷史鏈。短格式要求開頭的缺件追問曾漏接，補正後只重驗該題。

| 層級／Runtime | 結果 | 實際範圍 |
|---|---|---|
| 固定受影響題／`66c82c05` | PASS 3/3 | 原問題在 WiFi 導引、產品專區缺原件先說明限制、工具比較用必要表格及正確模擬限制 |
| 凍結後新問法／`66c82c05` | PASS 2/2（限定範圍） | 新產品識別字仍依通用用途導引；獨立新概念不帶舊產品／工具條件、引用或延伸，一般知識清楚標示未經 KM 驗證 |
| 延伸互動首次／`66c82c05` | PARTIAL：1/2 PASS | 簡單確認保留主體且不重做表格；短格式前綴的缺件追問失去主體，原失敗保留 |
| 該失敗追問修後／`fba6b8a5` | PASS 1/1（已見回歸） | 同題重驗前兩輪授權歷史，只列缺件、無重複比較表／公式；1 次模型、15.867 秒，不再算未見題 |
| 最後候選離線回歸／`fba6b8a5` | PASS 160/160 | 用途／深度／相關追問／切題、精確識別字、引用／數值、既有權限與 Keeper 路由；不是全庫 E2E |

首次七題共三次模型；只複驗失敗追問再一次模型。每題維持 90 秒／最多兩次上限。人工覆核答案、來源適用性、引用及延伸，不以自動 grounding 綠燈取代語意驗收；沒有把不同版本／子集合併宣稱最新版 7/7 或完整題庫通過。所有中間失敗及原始草稿私有保留。

最新主 DEV 沿既有 Pipeline／journal／rollback 部署；健康、Runtime／image／31 份來源雜湊、政策／掛載／網路與全體非目標容器保護檢查 PASS。僅主 DEV 變更，沒有重建資料／索引或增加分析引擎。修後真人 UI、跨帳號及撤權仍 NOT_RUN；Playwright 實開主要入口仍因 TLS 名稱不符受阻，保留截圖／failed request。原始產品附件仍需合法同部門身分，內部測試不補成正式驗收。下列 Dec21 指南範圍成功為歷史，不再作正式產品證據。

## 前次真實 RAG 歷史基準

證據 ID：`KM-QA-20261221-RAG`；原始答案、逐題人工判讀、來源及模型量測的本機映射見專案記憶。首批 Runtime 為 `f4945e3d48ff1d05d59aca957aa569e51bef5925`，不是最新 Runtime 的整批重驗。

| 情境 | 結果 | 判讀 |
|---|---|---|
| 未知產品 | PASS | 0 模型、0 引用，正確拒絕編造 |
| 產品數值／門檻比較 | PASS（指南範圍） | 可讀指南數值及驗收結果正確；產品原件另列 BLOCKED |
| 單文件流程及參數 | PASS | 來源可讀、保留模擬資料限制 |
| 第二輪省略追問 | PASS | 保留主詞與可信歷史 |
| 第三輪追問 | FAIL（基準樣本） | 上下文保留，但混用不同介面條件 |
| 延伸知識問題 | FAIL（基準樣本） | 引用編號存在，適用情境仍混在同表 |
| 對話切換主題 | PASS | 不帶舊上下文，依政策標示一般技術知識 |
| 不同問法保留題 | PARTIAL | 正確揭露缺量測，但推論裁切後文字銜接不足 |

- 首批嚴格成功率 **62.5%（5/8）**；確認錯誤拒答 0、無效引用編號 0、來源情境適用性錯誤 2 題。這不是全部引用語意正確或新版成功率。
- 該次整輪共 9 個不同問題、11 筆真實回答、**13 次實體 `gpt-5.6-luna` 呼叫**；耗時 7.397–72.021 秒，中位 **29.622 秒（約 29.6 秒）**。首批 8 題使用 9 次呼叫；其餘為必要複驗及未見型錄題，不作可比效能改善聲明。
- 首版延伸題複驗仍 FAIL；再調整候選提示後單次 PASS。候選是在內部程序覆寫 SYSTEM 及等義歷史限制，不是最終部署版本完整題庫驗收。
- 未見的既有原廠型錄案例 PASS；3 份指南及該型錄的原始 PDF 已在使用者 ACL 前後重驗下取得，3 頁指南與 7 個型錄索引段落核對相符。內部取回不等於真人 UI 點擊。
- 指南內數值屬既有 DEV 模擬樣本；型錄屬既有原廠文件。真實 RAG 管線不能被誤寫成真實實機產品量測。

## 中斷接續：第三批結果與最終分層驗收

證據 ID：`KM-QA-20261221-PHASE2`。先恢復已結束的第三批原始結果，沒有重送該整組。固定題沿原問法、順序、人工引用／數值／適用範圍標準及每題 90 秒／最多兩次實體模型；後續只重驗受影響案例。所有中間失敗、模型草稿、原始綠燈與人工更正均私有保留。

| 整組歷史／Runtime | 十題嚴格通過 | 實體模型呼叫 | 範圍 |
|---|---:|---:|---|
| 原基準 `740fbe90` | 7/10 | 14 | 原完整題組 |
| 第一批修正 `9acfd900` | 7/10 | 12 | 相同題組 |
| 第二批修正 `98ce996f` | 7/10 | 13 | 相同題組 |
| 第三批修正 `884c8d77` | 9/10 | 12 | 本次取回完整結果；推論題缺原問題要求的有限機制解釋，故 FAIL |

第三批固定核心八題為 7/8；兩個已參與修正的追加題為 2/2，不能再算盲測。後續沒有把不同版本、不同子集混成最新版 10/10，最新完整十三類題庫也尚未全部重跑。

| 接續補正／Runtime | 嚴格結果 | 模型呼叫 | 保留的失敗與判讀 |
|---|---|---:|---|
| `e587a431`：受影響九題 | 8/9 PASS | 11 | 推論恢復，但 Excel 待填表在引用修訂後變成一般摘要，FAIL |
| `8b36c5db`：五題內部互動鏈 | 5/5 PASS | 6 | 單文件、第二／第三輪及兩個格式延伸；單題 11.261–58.683 秒 |
| `500746cb`：受影響七題 | 6/7 PASS | 7 | **人工覆核更正**：先前僅依自動檢查寫 7/7 已撤回；混合指標被概括為均高於，與負值排序矛盾，FAIL |
| `f073ae75`：三個已見失敗題 | 2/3 PASS | 3 | 比較與證據缺口通過；英文語言修正，但 WiFi 專用步驟仍混入一般工具計畫，FAIL |
| `c3ad4bde`：該英文工具題修後回歸 | 1/1 PASS | 1 | 19.695 秒；只使用相關工具指南，未混用 WiFi 步驟；此題已見，不算新未見題 |

修正沿既有共用機制：文件事實問法省去多餘分類；逐句引用與有限推論保留前提／限制；引用修訂不得抹除原待填表格；無公式時用一般證據缺口敘述；依原當輪問題處理明確英文並尊重明示語言要求；追加帶正負號及同單位的顯式高低比較檢查，混合指標不能概括成全部較高／低。原逐句／逐格引用、數值／單位／公式、ACL 及原模型／工具預算沒有放寬。

最後共用檢索根因有直接證據：無關文件只因自動位置 `page-…-table-…` 中的通用 table 命中英文問題。修正只在 lexical 相關性判斷移除自動 PDF 位置及 asset 產物字串，沒有改原文、來源參照、索引、Embedding 或分數門檻。離線及最後實題均保留真正主體文件、排除僅產物字串命中的來源；精確型號及縮寫舊規則回歸通過。這不是任意文件的適用範圍皆已形式化驗證。

| 未見題層級 | 結果 | 成本及限制 |
|---|---|---|
| 原先尚未執行的保留題（`884c8d77`） | FAIL（0/1） | 2 次模型／41.650 秒，段前句缺引用且分類耗用修訂空間；失敗保留 |
| 同題修後回歸（`8b36c5db`） | PASS（1/1） | 1 次／32.349 秒，不能再算盲測 |
| 其後兩個獨立新問法（`8b36c5db`） | PARTIAL（嚴格 PASS 0/2） | 無公式推導標籤題 FAIL：2 次／73.970 秒；英文題內容可追溯但語言錯誤，PARTIAL：1 次／20.261 秒；均未覆寫 |
| **最後功能凍結後新未見題（`c3ad4bde`）** | **PASS（2/2）** | 負 TRS 排序不替代 DL 驗收：1 次／14.744 秒；英文 n78 實機放行證據缺口：1 次／15.812 秒；未參與修正，逐句人工核對原文／範圍／語言 |

延伸互動另列：內部設定檢查表及 Excel 欄位追問 **2/2 PASS**，保留待填欄位、原文設定及共同模擬樣本限制；不是下載實際 Excel 檔。真人實際延伸按鈕點擊／同題手動輸入對照仍 **NOT_RUN**，不能由內部可信歷史接續代替。

本次接續共 31 筆真實內部回答、36 次實體模型呼叫（含失敗及必要複驗）；此證據目錄含前四批共 71 筆／87 次，不能與其他歷史問答混算。逐題觀測均在原 90 秒／兩次上限內，沒有略過或新增超限重試。不同版本及小樣本不作穩定成功率／效能改善聲明。

部署沿原主 DEV Pipeline／journal／rollback。初期完整指紋 Gate 曾捕捉範圍外舊入口自行重啟，流程回復原版，失敗 journal 與恢復驗證保留；最後以批次讀取縮短檢查窗口，全部保護判斷保留，**88 個非目標容器**在最後部署窗口均核對通過，沒有排除或操作該舊服務。共用 CLI 預設隔離目標仍不符主 DEV，未改其設定。文件提交不重新部署，文件 SHA 不冒稱應用 Runtime SHA。

## 已知問題、修正與未結事項

| ID | 根因／事實 | 目前狀態與驗證限制 |
|---|---|---|
| QA-01 | 精簡工程結構標題被當成未引用事實，造成不必要裁切／修訂 | PARTIAL：四個固定結構標題已修正並部署，相關測試 PASS；其他推論／標題裁切的連貫性仍須複驗 |
| QA-02 | Web 原文下載匯入未打包的 worker 模組 | PASS（限定後端）：共用路徑常值改為輕量模組，路徑契約與 ACL 不變；相關測試及 4 份內部原文取回通過，真人 UI 仍 NOT_RUN |
| QA-03 | 有效引用不代表情境相容，模型又可能沿用前輪錯誤條件 | PARTIAL：代表性內部多輪及最後英文工具題通過；產物假命中已修，但任意來源的語意適用範圍與完整十三類仍須人工／真人驗收 |
| QA-04 | 推論被裁切留下孤立指涉，或修訂後只剩文件不足 | PASS（限定內部複驗）：孤立指涉保護保留，接續推論題實測保留前提、有限機制、限制及驗證方向；不是根因已被實測證明 |
| QA-05 | 產品原件來源限權威部門，現有身分不符合 | BLOCKED（正向原件驗收）：本輪權威、請求綁定及 UUID 映射一致；屬正常異部門拒絕，非待放寬政策或映射修補，不改 ACL／借身分 |
| QA-06 | 真實角色、跨帳號、停用／撤權後舊 Session／快取驗收缺項 | NOT_RUN：需合法既有身分及核准流程；合成結果不補成 PASS |
| QA-07 | 預約、案件／認證、Confluence 等能力尚缺權威接線或契約 | BLOCKED（功能完整驗收）：設備已有的能力另列既有文件，未介接部分不得改由 RAG 推估 |
| QA-08 | 共用 DEV Ready CLI 預設目標與目前主 DEV 不一致；範圍外舊入口自重啟會干擾全機指紋 | PARTIAL：主 DEV 已沿既有受控 Pipeline／journal 驗證部署；工具設定及非本任務服務維護另案處理，不得排除保護檢查硬標 Ready |
| QA-09 | 舊工程文件的複雜表格、增量編譯／跨儲存體一致發布仍有涵蓋限制 | PARTIAL：已有實作與歷史受限證據；不能寫成全庫完成更新，下一步依原文／版本／儲存體對帳 |
| QA-10 | 明確文件事實問法仍浪費分類額度、段末引用未涵蓋前句 | PASS（限定回歸）：中英文合成與原失敗題修後回歸通過，1 次模型保留修訂空間；首次未見題 FAIL 不覆寫 |
| QA-11 | 引用修訂把待填表格改成無空槽摘要 | PASS（限定內部）：共用拒收保護及合成測試通過，最後五題鏈含兩個格式延伸題 PASS；真人 UI 仍 NOT_RUN |
| QA-12 | 自動化測試把 IP 作 URL，但憑證僅涵蓋既有 DEV 名稱 | PASS（入口更正）：名稱 DNS 指向同一 IP、SAN／CN 及有效期吻合，改用既有名稱後嚴格 TLS 1.3／匿名登入流程通過。原 IP 失敗保留；未修改憑證／DNS／網路，登入後驗收仍缺合法 Session |
| QA-13 | 無可計算資料仍使用正式數值推導標籤，修訂又把提問條件當文件事實 | PASS（限定複驗）：缺口敘述及條件／事實分離已部署，實題複驗與最後英文未見題通過；原未見 FAIL 保留 |
| QA-14 | 明確英文文件問題受中文來源／上下文影響而回答中文 | PASS（限定文件 RAG）：原當輪問題控制英文提示並尊重明示語言，最後已見及未見英文實題通過；不宣稱任意語系或一般知識模式皆完成 |
| QA-15 | 引用可核對數值，卻未檢查帶正負號數值的相對方向，混合指標被概括為全部較高 | PASS（限定複驗）：追加比較保護已部署 `f073ae75`，實題比較通過，113項主機／候選回歸PASS；原錯誤與人工更正保留 |
| QA-16 | 自動產生的 PDF 表格位置及 asset 路徑被當成查詢主體關鍵詞，帶入不相干來源 | PASS（已識別 PDF 產物格式）：共用 lexical 修正已部署，修前失敗、離線原來源對照與最後實題複驗齊備；非所有格式或任意語意來源邊界的全面保證 |
| QA-17 | 已驗算負缺口重述的科學記號／一般記數字串不相等 | PASS（限定重現）：精確真人原答離線修後通過；正負方向、單位及公式嚴格測試保留；修後真人 UI 未驗 |
| QA-18 | 專區用途與原始報告要求未在回答路徑一致落實，後續又對一般比較過嚴 | PARTIAL：用途四類及合法部分資料回答已修，針對性驗證 PASS；實際原附件仍為部門 ACL 拒絕，未以指南成功代替 |
| QA-19 | 本輪意圖沿用歷史深度、獨立新題未切乾淨及短前綴追問漏接 | PASS（限定回歸）：當輪策略與歷史鏈修正，固定／未見及原失敗追問修後通過；真人互動及更廣泛自然語句尚未完整驗收 |
| QA-20 | 複合產品問句用完搜尋變體額度，既有授權補查無位置 | PASS（限定複驗）：同三次搜尋內預留一位置；原失敗問法與最後獨立未見通過，不增加模型／時間上限 |
| QA-21 | 使用者假設門檻與文件量測／規格未分層，達標格只引條件仍自動綠燈 | PASS（限定複驗）：獨立輸入類型、更新／取消清理、用途及同格雙前提檢查；原人工 FAIL 保留，修後同題與改變判定的新門檻題通過 |
| QA-22 | 設備搜尋可用，但實際選定結果的權威即時狀態端點回 HTTP 503 | BLOCKED（狀態正向驗收）：搜尋與欄位契約已核對；狀態安全停止，不猜設備狀態或服務內部根因，不修改 CSIT |
| QA-23 | 名稱數字前綴被截斷、候選漏標題，以及原檔名與顯示名路徑不一致 | PASS（限定內部修後）：通用 tokens／識別字邊界與可信名稱 metadata 一致性修正；49 項相關回歸、同題標題／原檔名兩模式與列表通過，原始 FAIL 保留。真人生成、引用點擊與原文開啟仍 NOT_RUN |
| QA-24 | 延伸為 AI 邀請使用者確認，且按鈕只填入不送出 | PASS（限定修後驗證）：共用使用者視角／建議篩選與原提交流程直接執行；47 項離線、11 入口合成 UI 及內部兩輪通過。Owner 真人延伸複驗仍 NOT_RUN |
| QA-25 | 延伸生成過於保守，且表格／字串去重與邀請規則誤刪新方向 | PASS（限定修後驗證）：同題內部 0→2 項、三類情境與 52 項相關測試、代表設備合成點擊通過；原始 Owner FAIL／部署失敗保留，後續完整流程缺陷另列 QA-26，修後真人仍 NOT_RUN |
| QA-26 | 已授權文件追問被通用專區路由覆蓋，後端 Markdown 導覽未被安全呈現器解析 | PASS（限定內部完整鏈）：最終同候選 93 項回歸、兩份受控文件與一組合法實際來源／模型瀏覽器鏈通過；保留新題導引、跨文件與 ACL，原始 FAIL 保留。Owner 真人、跨帳號及實際撤權未完成 |
| QA-27 | 否定「正式驗收」限制句誤觸發放行流程、英文既有附件 `simulated` 誤判專區、一般技術知識混入無關企業引用 | PASS（限定本輪回歸與 5 凍結情境）：通用子句否定、英文操作／既有附件專區保留、一般知識元指令剝離與 PDF 標籤排除已部署 `9580f29a`；工作樹 259／映像 220 通過，4 題選擇性重驗實質 PASS＋1 題沿用 PASS；測試腳本專區路徑 404 已修正並區分為非產品缺陷 |
| QA-28 | 結構標題、數字來源名稱及英文語法詞誤當量測／單位，增加不必要修訂 | PASS（限定已驗證角色）：動態來源名稱／結構與數量語法修正，無特定標題或型號白名單；88 項相關測試及原 QA-28 答案 27/27 數值重檢通過。兩次新題中間 FAIL 保留，最終原答重檢無誤判；未冒稱最終版全部實題重新生成 |
| QA-29 | 英文主文的延伸仍為中文，偶夾帶 S 引用標記 | PASS（限定本輪語言／生成）：當輪與明示語言共用、來源原名不決定語言、僅清理延伸標記；英文 3 項／明示繁中 1 項實際延伸通過，主文引用保留，原點擊／上下文契約維持，不加模型流程；真人多語驗收未完成 |
| QA-30 | 結構誤判及整份引用重寫增加耗時，修訂逾時丟失可驗證內容 | PASS（限定離線與內部配對）：131 項回歸、同題同來源工程題由逾時改為完成、受控錯值局部修訂通過；實體模型呼叫數未減，小樣本不外推。90 秒／兩次與 ACL 不變；真人完整複驗仍 NOT_RUN |

另有兩個舊 Browse／Keeper 入口測試在舊基準同樣因中央 Session 預期回 403；沒有修改其預期，也不能把相關套件通過寫成整個 Repository 全綠。此為歷史已知限制，非本輪重跑結果。

## 接續優先順序

1. **最優先：**使用已核對 SAN／DNS 的既有 DEV 主機名稱及合法既有 Session，補齊 Owner 真人完整鏈與原文；入口匿名嚴格 TLS 已通過，不再要求修網站憑證。不得借身分或要求 Token／Cookie，已確認內部項目不重跑。
2. 依風險補齊最新部署版十三類情境、跨專區及更多獨立未見問法；保留逐題來源／適用性、模型、耗時及 Runtime。代表題與少量未見題不能當作完整泛化或第二階段完成。
3. 以合法既有同部門身分補產品原件驗收、角色／跨帳號／跨部門／撤權矩陣；合成與內部身分結果不冒稱真人或正式安全驗收。範圍外共用部署工具設定／舊入口維護另案，不操作其他服務來取得本輪綠燈。
4. 第二階段完成條件滿足並經 Owner 確認後，沿既有第三階段成果接續；不自行切換階段、新建引擎或操作正式環境。

本輪僅處理主 DEV 第二階段品質驗收及實證通用缺陷；沒有新增知識文件、重建資料／索引、改 ACL 或操作 Production、CSIT、AI-SQG 或正式 KM 派送。最終文件更新不重複部署，文件一致性檢查不提升功能驗收狀態。
