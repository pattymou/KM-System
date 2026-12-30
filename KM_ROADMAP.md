# KM 專案路線圖

更新：2026-12-30。依 Owner 確認的六個產品開發階段管理，**第二階段問答核心凍結（整體 PARTIAL）；第三階段 Stage 3A–3D 核心功能正式收尾並凍結（Web `22678c94`＋Worker `3d6e4072` 維持永久零外傳保護基準，累計 8 組永久保護映像完好）；第四階段已完成 Stage 4A 設備即時狀態實境驗收與精確設備編號補查修補部署（Web `ceacf17c`／Worker `3d6e4072`），並同步完成 Stage 4B（預約時段）與 Stage 4C（驗證案件進度）之 CSIT 唯讀盤點與可轉交介接規格，停於 CSIT 實作與 Owner 最小真人驗收點**。本文件管理方向、工作與完成條件；實際版本、驗收數字及優先待辦只在 [KM_QA_STATUS.md](KM_QA_STATUS.md) 維護；架構、決策及完整歷史見本機 [PROJECT_MEMORY.md](PROJECT_MEMORY.md)，新 checkout 依 [README](README.md) 建立本機記憶。

全案保留現有 Qdrant、Neo4j、TimescaleDB 架構，不重新建構整套 KM。

本六階段取代「以舊功能 Phase 編號判斷目前產品階段」的做法，不刪除或重編歷史。[接手 Phase 0–7](docs/governance/KM_HANDOVER_ROADMAP.md)、舊功能 Phase 與 OIDC WP 各有原來用途，不能直接對號。階段可有先行成果，不代表依賴及驗收已完成，也不構成部署或正式操作授權。

狀態只用 PASS、PARTIAL、FAIL、BLOCKED、NOT_RUN；階段彙總不以單一功能或離線測試代替完整驗收。

| 階段 | 目前狀態 | 完成情況 |
|---|---|---|
| 一、系統基礎及權限治理 | PARTIAL | 核心流程已完成；真人安全驗收（角色／部門／撤權）未齊 |
| 二、通用 RAG、對話品質及推論效能 | PARTIAL（問答核心凍結） | 2026-12-28 真人 UI 驗證通過後**凍結第二階段問答核心功能**；整體維持 PARTIAL，保留跨帳號／角色／部門隔離、撤權及原始報告驗收待辦 |
| 三、深度工程分析 | PARTIAL（**Stage 3A–3D 核心功能正式收尾並凍結**；Web `22678c94`＋Worker `3d6e4072` 已建成對永久零外傳保護基準） | 2026-12-30 Owner 最終真人 UI 複驗全部核心題目 PASS（Excel 結構化查值 ~12s、CAM2301 第 8/9 頁多模態 78s、專區路由、原圖頁碼定位與延伸知識均過），正式凍結 Stage 3 問答與分析核心並保留全部 8 組永久保護映像；跨帳號／角色／部門隔離真人驗收、停用撤權、Excel 內嵌向量圖與本機長文效能優化列入追蹤清單（安全／權限待驗項目仍為正式上線前必要 Gate） |
| 四、業務系統即時整合 | PARTIAL（**Stage 4A 核心實境驗收完成並部署 `ceacf17c`；Stage 4B／4C 唯讀盤點與 CSIT 介接規格已產出**） | Stage 4A 經主 DEV 3030 完整 Web 路徑與真實 CSIT `7444` 驗證通過（名稱／型號／精確編號、單多台、逾期未還、台北時間、503 Fail-Closed、`0` 模型呼叫；實證缺口為現行 CSIT `/live-status` 未回傳維護／校驗中狀態，且 DEV 尚無真實 `RdApplicant` 中央帳號）；Stage 4B／4C 已盤點 CSIT 既有預約／案件領域服務並產出可轉交之 CSIT AI 介接規格；4D／4E 尚未啟動 |
| 五、系統成熟化與長期穩定性 | PARTIAL | 共用 UI、量測、恢復與維護工具已有成果，完整操作及維運驗收未齊 |
| 六、正式上線 | NOT_RUN | 已有規劃，正式建置、乾淨資料庫及上線驗收尚未執行 |

## 第一階段：系統基礎及權限治理

**階段目標：**接續 Anderson 原有 KM，建立可追溯、具權限邊界的文件及知識服務。

**工作項目：**Shared Identity 統一登入、中央 KM 使用資格；CSIT 文件派送、入庫、Callback、冪等及狀態契約；文件解析、分析、分類投影、索引及來源 ACL；整合既有知識專區及原始文件入口。

**目前狀態：PARTIAL。** Owner 已確認核心流程完成；不能因此把全部角色、部門及撤權驗收標 PASS。

**已完成項目：**沿原系統及資料庫接續，已有統一身分／中央資格、來源授權 adapter、文件處理及 Callback 流程、來源／版本追溯、既有專區共用入口。保留既有文件理解、附件、來源限定圖譜及數值服務。

**未完成項目：**真實合法角色與部門矩陣、停用／撤權／故障後重查及舊 Session／快取隔離；未核准來源、認證及歷史版本政策缺口仍須依權威契約處理。

**完成條件：**核准 DEV 端到端派送／處理／Callback 有對帳證據；合法角色矩陣及拒絕案例、換版／刪除後來源可見性均通過相應驗收；不以介接程式存在或單元測試代替真實結果。

**依賴關係：**依賴 Shared Identity 與 CSIT 的核准契約、合法測試身分及來源政策；提供第二至五階段基礎。現存核心可支持第二階段，安全驗收缺口持續追蹤。

## 第二階段：通用 RAG、對話品質及推論效能

**階段目標：**在既有授權知識上可靠、快速回答自然語言問題，維持多輪主題、正確來源、一般知識隔離及合理拒答。

**工作項目（依序推進）：**
- **Adaptive RAG 與模型分流**：沿用 `query_plan`／`response_strategy` 之零額外呼叫推理深度分流（`gpt-5.6-luna` 依複雜度採 `none`/`low`），維持可開關與預設回退。
- **一般知識及企業證據隔離**：純一般技術知識不混入無關企業產品段落，同時維持未明確排除時之合法相關企業資料優先與權限邊界。
- **表格來源關聯的必要修正**：在既有檢索／驗證鏈做確定性欄頭單位關聯（不推測缺失單位、不放寬驗證、不重建全庫索引）；複雜入庫結構保留至第三階段。
- **Streaming 安全輸出與進度呈現**：已補齊 Streaming 路徑之 `RagBudget`、模型呼叫／Token 統計、取消、逾時與權限重驗，開放零企業證據／零歷史上下文之純一般知識安全串流，並對企業問答維持完整驗證後一次交付＋真實階段進度呈現（絕不提前呈現未驗證內容、無虛構百分比或預估時間）。
- **真人 UI、跨帳號、角色、部門及撤權驗收**：涵蓋多輪、引用／原文、延伸、跨部門隔離與停用撤權矩陣。
- **第二階段完成評估**：收斂通用檢索、引用一致性、推論效能與安全驗收門檻，經 Owner 確認後始評估轉階。

**目前狀態：PARTIAL（問答核心功能已凍結）。** 2026-12-28 Owner 真人瀏覽器驗收 `b41202e9` 通過（`EN-DC` 一般知識 24s 逐步串流／來源標示／3 項延伸知識正常；點擊延伸知識 20s 完整回答／表格／延伸知識正常），決議**凍結第二階段問答核心功能**（檢索、Adaptive RAG、Streaming、來源標示、延伸知識、引用驗證與 ACL 不再反覆微調）；多輪追問未逐步輸出列為後續 UX 優化，不作為第三階段阻擋項目。最新實測與版本只依 [驗收狀態](KM_QA_STATUS.md)，不得提前宣稱本階段全面完成。

**已完成項目：**沿既有 RAG／GraphRAG、來源 ACL、Hybrid／RRF、受限查詢規劃及引用／數值驗證；已完成 P0 退化修復、P1 Prompt 瘦身、P2 單請求 ACL 去重、真人 UI 首輪 4 題查核修補、Adaptive RAG 第二步（推理深度分流、一般知識證據隔離、PDF／管線表格明確欄頭單位關聯）與第三步（Streaming 預算／權限／取消／Token 統計補齊、純一般知識安全串流、企業問答真實等待階段進度、前端漸進顯示接線、一般知識下方低調來源標示、一般知識與串流延伸建議支援及跨輪未用歷史依賴修正），以及第二階段九大情境一次性整合回歸與最小共用修正（連字號標準技術術語如 `EN-DC`/`MU-MIMO` 識別、同分頁企業回合轉純一般知識之話語標記重置與真實 `knowledge_browse.router` 原文開啟驗證），並於 2026-12-28 完成 Owner 真人串流與延伸續問驗收後凍結核心功能。

**未完成項目：**跨帳號／跨角色／部門隔離及停用撤權矩陣、合法同部門原始產品測試報告正向與原文下載 UI 驗收；多輪追問漸進輸出列後續 UX 優化（非阻擋項）；上述權限與原件驗收齊備後再行第二階段最終結案。

**完成條件：**代表情境與未見題具答案／原文／權限／效能對比證據，核心缺陷收斂；離線、內部真實 RAG、真人 UI、跨帳號／撤權分開判定；完成既有門檻及 Owner 對本階段的驗收，不能自行宣告完成。

**依賴關係：**依賴第一階段可用來源、權威 ACL 及模型；為第三階段工程結論的可靠證據輸入。

## 第三階段：深度工程分析

**階段目標：**根據可比、可追溯的結構化與多模態工程證據提供跨文件深度分析，不把摘要、關聯或推測當作量測及因果。

**工作項目：**
- **強化 Compile-time RAG**：於入庫時預先整理知識、屬性與可追溯摘要（沿用既有增量編譯與版本 lineage）。
- **Structured RAG**：保留數值、單位、條件、完整表格結構（含跨頁、無框線／多行、複雜合併儲存格與非括號單位）及原始來源頁／表／格定位。
- **Multimodal RAG**：支援圖表、圖片及文件版面理解。
- **依實際需求強化 Hybrid RAG 與 Reranking**：提升複雜工程檢索精準度。
- **按需啟用 GraphRAG 及 Agentic RAG**：僅於多跳關聯與複雜跨來源分析時受控啟用。
- **跨文件、跨產品及跨案件深度工程分析**：涵蓋 Benchmark、歷史趨勢、設備綜合分析、異常／RCA、風險與改善驗證建議。

**目前狀態：PARTIAL（Stage 3A–3D 核心功能正式收尾並凍結；2026-12-30 Owner 最終真人驗收 PASS，Web `22678c94`＋Worker `3d6e4072` 已建成對永久保護基準並保留全部 8 組永久保護映像；安全權限待驗項目與既知限制列追蹤清單，不因核心凍結而取消上線前 Gate）。** 既有功能及受限成果必須保留，不得重新開發或破壞已凍結之第二階段與第三階段問答及分析核心。

**最小增量開發順序（依序推進，皆採可開關受控接入並保留 Qdrant／Neo4j／TimescaleDB）：**
1. **Stage 3A｜Compile-time RAG 深化與四庫增量發布對帳（收尾完成，全域開關維持 `0`）**：已完成 `28c6315e` 主 DEV 3030 Web＋Worker 協調部署，並於實境 DEV 以單次受控程序（`KM_STAGE3A_COMPILE_RECONCILE=1`）完成單一合法授權 v2 DEV 樣本（`測試方法.pdf`，`EquipmentAttachment`）之編譯、四庫發布對帳、既有 Web `ZoneCatalog`／ACL 正負向查詢讀回、無損回退與零殘留清理驗證。
2. **Stage 3B｜Structured RAG 強化（收尾完成，主 DEV 3030 協調部署 `5e50eec2`，全域雙開關維持 `0`）**：沿用 `document_tables.py`／`document_intelligence.py`／`incremental_compile.py`／`facts.py`，已完成複雜多層合併表頭、單位副表頭列、無顯式續表字樣之實境多頁 PDF 幾何跨頁表頭延續（含相鄰異表防誤併）、非括號單位、表外標題／註腳單位與工程條件綁定、統一結構化證據契約（含明確 `unresolved` 保留）與三級跨文件條件可比性；已完成真正不可變 Web／Worker 候選映像驗收、主 DEV 3030 協調部署（雙開關維持 `0`）及單來源實境受控驗收（`衰減設定.xlsx`，結構化證據讀回／可比性／ACL 負向攔截／無損回退與零殘留 PASS；不冒充 AI 完整問答整合）。
3. **Stage 3C｜Multimodal RAG 受控接入（已部署主 DEV 3030 `5c4bfb60`，全域四開關維持 `0`；受控收尾 PARTIAL，活體含圖樣本 BLOCKED）**：沿用既有 `pdf_ocr.py`、`image_reader.py`、`document_intelligence.py`、`incremental_compile.py` 與 `facts.py`，已完成真正不可變 Web／Worker 候選映像驗收、主 DEV 3030 協調部署（`KM_STAGE3A_COMPILE_RECONCILE=0`、`KM_STAGE3B_STRUCTURED_RAG=0`、`KM_STAGE3C_MULTIMODAL_RAG=0`、`KM_STAGE3C_ALLOW_EXTERNAL_VISION=0`）、已部署映像＋DGX 本機 `gemma4:12b`（`think=false`，零外傳）合成四庫閉環與快取／ACL 隔離驗收，以及活體 DEV `測試方法.pdf` 原生優先跳過零殘留與舊版含圖檔 Fail-Closed 驗收；因現行活體 DEV 尚無具 `intelligence.compiled` 譜系之合法含圖／掃描 PDF，活體單來源多模態編譯誠實標記 `BLOCKED`（不冒充實境 PASS）。
4. **Stage 3D｜按需 Hybrid／Reranking、GraphRAG、TimescaleDB 趨勢與跨文件深度工程分析（已部署主 DEV 3030 `f5fe06db`，全域五開關維持 `0`＋後端受控試用範圍，待 Owner 真人驗收確認）**：於開發前完成三層永久備份與隔離還原 Gate（保護 `b41202e9`＋`4e046f5d` 與 `5c4bfb60` 原生映像及 DEV 四庫快照）；新增獨立開關 `KM_STAGE3D_ENGINEERING_ANALYSIS`（預設 `0`）與伺服器端試用白名單 `KM_STAGE3D_TRIAL_SUBJECTS`（前端不可控、不繞過 ACL），透過 `src/zone_pages/stage3d.py` 採零額外模型分類呼叫之按需觸發，絕不介入純一般知識／Streaming 快速路徑，整合 Compile-time 編譯重用、Structured 證據與三級條件可比性、Multimodal 編譯讀回（零查詢期 Vision、嚴禁外部 Vision）、ACL 限定 Neo4j 圖譜關聯、嚴格參數化 `numeric_scope` TimescaleDB 跨產品／版本趨勢查詢（零模型 SQL）、確定性輕量工程 Reranking 與跨技術領域來源適用性標註（Wi-Fi ↔ 5G NR 隔離），並於首輪真人驗收後完成 `5G` 世代詞誤判修復、延伸知識保留、去重精簡與 P1／P2／P3 優先驗證結構修補（`f5fe06db`）。

**已完成項目：**文件理解與部分表格／屬性擷取（`document_tables.py` `km-tables-2`）、Stage 3A 主 DEV 3030 協調部署（`28c6315e`）與單來源實境受控驗收、Stage 3B Structured RAG 主 DEV 3030 協調部署（`5e50eec2`）與單來源實境受控驗收、Stage 3C Multimodal RAG 主 DEV 3030 協調部署（`5c4bfb60`）與本機 `gemma4:12b` 合成閉環／活體原生優先跳過零殘留驗收、三層永久回退備份與隔離還原驗證、Stage 3D 深度工程分析整合與主 DEV 3030 協調部署（`edaeeac7`，全域五開關維持 `0`、後端受控試用帳號啟用）、離線／不可變映像保護回歸、實境前後對照（Stage 3D OFF vs ON）與自動化 Chromium 畫面驗收。來源 lineage、版本及 digest 仍是重用條件。

**追蹤清單（不阻擋核心收尾，但不得冒充已完成驗收；權限與安全項仍為正式上線前必要 Gate）：**跨帳號、跨角色及部門隔離真人驗收；停用與即時撤權驗收；Excel `測試架構` 內嵌向量架構圖支援；**本機長文與多模態分析效能優化（現行真人回答約 78 秒，目標壓降至 30 秒內）**；前端「開啟原文」點擊自動捲動／`?page=N` 頁碼跳轉（後端 `?page=N`、全段 `count=60` 與授權 PDF 下載均已補核通過）。

**完成條件：**代表格式的數值、單位、適用條件及位置核對原文；不相容條件不混排或排名；推論與建議附前提及缺口；增量更新、重試、中斷／換版／刪除在相關儲存體對帳，保留既有成功行為。

**依賴關係：**依賴第一階段來源版本／授權及第二階段證據正確性；重用 Qdrant、Neo4j、TimescaleDB，不另建整套 KM 或未授權批次重建資料。

## 第四階段：業務系統即時整合

**階段目標：**由權威即時 API 回覆業務狀態，與歷史文件知識清楚分開。

**工作項目：**設備資訊／即時使用狀態及預約時段；驗證申請／案件進度；產品認證進度；CSIT 即時業務查詢；Confluence 及原定 Jira／TestRail 等企業來源介接。

**目前狀態：PARTIAL（Stage 4A 核心實境驗收與精確設備編號修補已部署 `ceacf17c`；Stage 4B／4C 已完成 CSIT 唯讀盤點並產出可轉交 CSIT AI 介接規格；4D／4E 未啟動）。** 導覽入口或 capability Registry 存在，不代表權威資料已接入。

**已完成項目：**Stage 4A 設備名稱／型號／精確設備編號即時狀態查詢已透過真實 CSIT DEV `7444` 與主 DEV 3030 完整 Web 路徑驗證通過（`AuthorityClient.equipment_search`/`equipment_status`、`ToolExecutor`、`equipment_lookup`、`/api/equipment/search`、`/api/equipment/status`，全程 `model_calls=0`、台北時間對齊、逾期未還、多設備表與 503 Fail-Closed 零歷史文件回退）；修補 CSIT 搜尋僅比對名稱／型號致精確編號查無的實證缺陷（`ceacf17c`，區分明確 404 `equipment_not_found` 與 503 不可用）；內外部角色 7 欄／6 欄隔離具完整自動化驗證（真實 `RdApplicant` 中央帳號真人驗收列待辦，現行 CSIT `/live-status` 未含維護／校驗中狀態亦誠實列記並納入 4B 規格）；完成 `pattymou/CSIT-System` 唯讀盤點（`ApparatusReservationRules`、`ReservationOccupancyRules`、`IApparatusAvailabilityService`、`IEnvironmentAvailabilityService`、`VerificationApplication`、`VerificationWorkManagementService`）並交付 Stage 4B／4C CSIT AI 介接開發規格。

**分階段里程碑（皆採預設關閉獨立 Feature Flag `KM_STAGE4_*=0`，沿既有 `live_business` 工具鏈，不改動凍結之第二／三階段核心）：**
1. **Stage 4A｜既有設備即時狀態收尾（核心實境 PASS；待 Owner 簡短 UI 驗收與未來真實 `RdApplicant` 帳號跨角色補驗）**：已完成主 DEV 3030 Web `ceacf17c` 部署與實境驗證（單／多台、精確編號、逾期未還、台北時間、503 Fail-Closed、`0` 模型呼叫）；現行 CSIT `/live-status` 未涵蓋 `Apparatus.ReservationStatus`（維修／校驗中）列既知契約邊界，併入 4B 規格擴充。
2. **Stage 4B｜CSIT 設備與環境預約時段查詢（`reservation_availability`；唯讀盤點與 CSIT 規格已完成，待 CSIT 實作 M2M 端點）**：CSIT 尚未建立 `/api/integrations/km/v2/...` 預約時段 API，已交付可轉交之 CSIT AI 唯讀規格（復用 `ApparatusReservationRules`、`ReservationOccupancyRules`、`IApparatusAvailabilityService`、`IEnvironmentAvailabilityService`，預設內部 `CsitStaff` 限定），待 CSIT DEV 實作驗收後由 KM 接 `KM_STAGE4_RESERVATION_LIVE`。
3. **Stage 4C｜CSIT 驗證申請／案件即時進度（`case_progress`；唯讀盤點與 CSIT 規格已完成，待 CSIT 實作 M2M 端點）**：CSIT 尚未建立 `/api/integrations/km/v2/...` 案件進度 API，已交付可轉交之 CSIT AI 唯讀規格（復用 `VerificationApplication` 與 `VerificationWorkManagementService` 進度摘要，嚴格依 `RdApplicant` 僅限本人申請／`CsitStaff` 依部門與角色授權隔離），待 CSIT DEV 實作驗收後由 KM 接 `KM_STAGE4_CASE_PROGRESS_LIVE`。
4. **Stage 4D｜產品認證即時進度（`certification_progress`，未啟動）**：由 Owner 確認認證權威資料來源與契約；未具權威來源前維持 `KM_CERTIFICATION_AUTHORITY_UNAVAILABLE` Fail-Closed，絕不以驗證附件冒充。
5. **Stage 4E｜企業來源介接（Confluence／Jira／TestRail，`integration_records`，未啟動）**：先確認 Owner 優先順序、唯讀契約、個人／最小權限授權與**機密內容零外傳（`local_only`）政策擴充**，再接 `KM_STAGE4_ENTERPRISE_INTEGRATIONS`。

**未完成項目：**Stage 4A 真實 `RdApplicant` 帳號跨角色 UI 驗收與 Owner 最小 UI 複核；CSIT 端實作 4B／4C 唯讀 M2M 端點及後續 KM 端接線與聯測；4D–4E 之正式契約、權限、零外傳分類及接線。Confluence／Jira／TestRail 舊入口與 `cross_search_bridge.py` 不是完整連線驗收；未支援的能力維持明示限制。

**保護第三階段成果機制：**凍結 Stage 2/3 RAG、快速查表、多模態、Streaming、延伸知識與零外傳核心；Stage 4 僅於獨立 `live_business` 路徑以開關控制擴充；涉及機密業務資料優先確定性輸出（0 模型）或強制納入 `local_only` 零外傳；每次部署前強制通過 `web21=306`＋`stage3_conv_and_egress=44`＋Playwright `4/4`＋零外傳／雲端防退化，並保護全部 8 組永久映像（以成對 `22678c94`＋`3d6e4072` 為安全零外傳回退錨點）。

**完成條件：**Owner 核定契約／功能範圍後，實際即時結果、時間、最小欄位、來源權限、故障及過期處理均有驗收證據；不以歷史文件推估現在狀態，不把驗證附件冒充認證案件。

**依賴關係：**依賴第一階段合法身分、上游能力及權威政策；由第二階段既有查詢規劃呼叫已接工具。實作細節仍需既有契約，不能猜測 API 或擴大欄位。

## 第五階段：系統成熟化與長期穩定性

**階段目標：**讓已有功能可持續、安全地被多使用者操作與維護。

**工作項目：**回答速度及模型次數最佳化；多使用者／跨 Session／跨電腦；角色、部門及撤權；文件更新、換版、刪除與跨庫一致性；共用 UI、查詢恢復、錯誤提示；監控、異常回復、維護及既有備份／容量治理。

**目前狀態：PARTIAL。** 已有體驗與維運成果，不代表成熟度或壓力驗收通過。

**已完成項目：**共用導覽／文件／回答呈現；短期 task／request 恢復與冪等、防晚到結果；階段量測、模型預算及部分快答；來源及快取重驗；既有受控部署、journal／rollback、備份與隔離還原工具及歷史合成證據。

**未完成項目：**可比真實效能樣本、多使用者同時操作、真人角色／撤權矩陣、跨環境與完整文件生命週期；監控／排程實際啟用及異常恢復；正式備份、獨立金鑰、保存與隔離還原仍依既有核准條件，不沿用工具存在當完成。

**完成條件：**核定負載與操作矩陣有可重現證據；更新／刪除／撤權後舊答案不可取回；恢復不重複模型請求；量測、監控及備份／回復演練符合核定條件，未通過與例外清楚列管。

**依賴關係：**依賴第一至四階段實際交付範圍；效能優化不得降低來源、數值或引用標準；為第六階段提供可運維版本及安全證據。

## 第六階段：正式上線

**階段目標：**以已驗收版本建立獨立、可恢復且經 Owner 核准的正式 KM。

**工作項目：**Production 與 DEV 的入口、身分、政策、資料庫、索引及儲存隔離；正式 KM 從乾淨資料庫開始；核准的 CSIT Production 派送與 Callback；備份／還原及發布回復演練；正式使用者驗收與 Owner 上線核准。

**目前狀態：NOT_RUN（正式執行）。** 本路線圖不是正式環境建置或資料操作授權。

**已完成項目：**已有正式部署、安全、容量及維運規劃文件；乾淨資料庫起步及保留 DEV 為本次 Owner 確認方向。規劃完成不等於正式服務已建立。

**未完成項目：**獨立正式環境、空白資料層初始化、正式派送契約／資料來源、端到端對帳、真實角色／撤權及使用者驗收、正式備份／還原演練與上線核准。

**完成條件：**核准正式窗口及回復方案；隔離及乾淨起點可證明；只由核准正式來源進資料，完成文件生命週期與使用者安全驗收、備份／還原演練及 Owner 明確上線核准。

**依賴關係：**依賴前五階段核定上線範圍及未結風險收斂、正式 CSIT／Shared Identity 契約與授權。舊「將 DEV 快照移植正式作起點」已由本次乾淨資料庫決議取代；[正式部署方案](docs/KM_PRODUCTION_DEPLOYMENT_PLAN.md) 保留舊提案供追溯，不得直接執行。

## 長期維護

新增需求須有 Owner 確認，不能因工具可用或歷史實驗就加入產品範圍。階段轉換先依完成條件驗收，再更新本文件；目前版本、缺陷與下一步只更新 [KM_QA_STATUS.md](KM_QA_STATUS.md)。共通交接及發布規則以 [開發管理權威規範](docs/governance/KM_DEVELOPMENT_GOVERNANCE.md) 為準。
