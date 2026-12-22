# KM 專案公開接手資訊

## 長期接續入口（2026-12-22）

目前為 Owner 六階段路線圖的第二階段，整體 PARTIAL。僅在更換聊天室、AI、帳號或上下文遺失時，才完整讀取 [KM_ROADMAP.md](KM_ROADMAP.md)（方向／完成條件）、本機 `PROJECT_MEMORY.md`（架構／決策／歷史）及 [KM_QA_STATUS.md](KM_QA_STATUS.md)（目前版本／驗收／下一步），再遵守 [開發管理權威規範](docs/governance/KM_DEVELOPMENT_GOVERNANCE.md)。同一工作階段不反覆讀取三份管理文件；結束只增量更新有異動的相關文件，不重整歷史。下方有日期的功能及 Phase 紀錄是歷史範圍，不代表目前驗收或 Runtime。

完整專案記憶維持本機專用、不公開、不強制加入 Git。新 checkout 缺少該檔時，以本 README、上述兩份版控文件及權威規範建立本機記憶，至少記錄背景、原系統接續原則、架構／權限、Owner 決策、工作區／環境、發布約束及歷史索引；私有證據未取得就標記缺件，不從舊提交還原內部紀錄或猜測環境。公開文件只連結本機記憶，不能因此假定新 checkout 已具有完整私有歷史。

本次三份長期文件整理為文件專用提交；文件 HEAD 與應用 Runtime 可合理不同，不需重新部署。正式資料庫以 Owner 本次確認的乾淨起點為準，舊快照移植提案僅保留追溯。

## 目前開發狀態（2026-12-04）

接續既有 KM 架構、Shared Identity、CSIT 權威來源與既有資料庫。來源可驗證的舊圖譜、全域搜尋與匯出已適配共用來源 ACL；TestReport V2 支援既有註冊工作簿模板及標記式 PDF，跨庫寫入完成後原子切換應用可見版本。

上述程式已完成 141 項針對性檢查；這是原碼交付狀態，不代表新版本已部署或完成新的系統 E2E。缺完整來源 lineage 的舊摘要／回答及未註冊報告格式維持明確拒絕，不以推測補授權。

## 首頁流程與專區導覽

KM 入口沿 Shared Identity 與中央 KM Active 驗證工作階段，使用伺服器部署政策決定的單一資料區，不讀瀏覽器上次選區或要求個別 Control Grant。DEV 另需已核准開發人員 Subject Allowlist，中央 User／Admin 不自動取得 DEV／TEST。主畫面不提供資料區選擇 UI，來源與部門 ACL 維持；缺政策、撤權或服務異常明確拒絕。詳見[使用資格與專區隔離](docs/KM_ACCESS_CAPABILITIES.md)及[Production 最小部署方案](docs/KM_PRODUCTION_DEPLOYMENT_PLAN.md)。

知識中樞、專區、文件及既有功能頁使用同一個深青藍 Layout 元件，品牌固定為 KM／CSIT 知識管理系統／Knowledge Management。頁首只顯示目前頁名、精簡更新時間與重新讀取；完整左側主導覽保留節點及捲動位置。九專區預設進入原知識助理，水平 Tabs 依助理、文件、總覽、專屬功能排列；明確功能路由及書籤仍優先，測試報告差異分析等既有入口保留。

首頁只保留專區導引與最新知識動態。導引先辨識操作、對象、時間與資料類型，再依實際能力及專區使用權限選擇目的地；模型故障使用操作意圖備援，不以可讀文件數決定導引。目的端 API、RAG、引用與快取仍檢查完整資料 ACL；尚未介接的指定時段預約等即時功能會明示限制，不從文件推論狀態。單一明確結果帶原問題到該區助理，多候選或需釐清時由使用者選擇，不在首頁直接回答技術問題。首頁不提供附件或模型選擇，各專區原有能力保留。最新十筆知識列表、來源 Tabs、原安全收據與載入改善保持不變；首次載入不讀模型清單、完整分類或九區統計。

九專區共用既有 AI 核心，以後端時間與能力 Registry 規劃文件、圖譜、工程數據、即時 API 或系統時間；未接入的即時能力不改用歷史文件推論。一般公開技術知識可由伺服器 `KM_GENERAL_KNOWLEDGE_ENABLED` 控制（預設關閉），回答會標示未經 KM 文件驗證，不能代替企業資料或權限。`KM_BUSINESS_PERIODS_JSON` 可定義業務時段；未設定時不猜上午／下午範圍。依據狀態與查詢紀錄分開呈現，詳細診斷預設收合。

全部文件與九專區文件瀏覽沿用同一元件：搜尋與常用篩選、預設收合的進階篩選、獨立列表工具列、六欄文件表格與底部分頁。比較按鈕只在選取 2–6 份可分析文件時啟用；原段落檢索、歷史版本、理解、來源追溯及工程分析保留。差異分析 Tab 使用版型版本識別；既有入口的 HTTP HTML 快取規則由共用轉換器補齊，避免未版本 HTML 持續引用舊資產。合成 API 操作與真實登入驗證須分開報告。

主選單名稱不等待來源資料，初次載入使用 skeleton。返回頁面時，瀏覽器以工作階段內的查詢收據重用先前結果；每次仍由伺服器核對帳號、資料區、來源授權與版本，瀏覽器不保存可直接解封的文件副本。結果超過兩分鐘在背景更新，手動重新讀取會取得最新資料；授權失效時清除舊結果。

來源權限查核區分「權威明確找不到該文件政策」及「權威服務不可用」：只有已驗證連線、禁止快取的標準政策 Not Found 才拒絕該來源並保留其他獨立授權結果；身分查核失敗、401／403、服務錯誤、快取回應或不相容政策仍明確拒絕。錯誤以中文提示並保留維護代碼，不以空資料掩蓋服務失敗。

## 操作介面與知識分類（功能 Phase 2）

既有知識首頁與各專區文件頁整合 CSIT 測試報告、CSIT 技術文件及已配置的外部技術資訊。分類由來源 Metadata 投影，支援技術領域、主題、設備型號、測項、文件類型、知識來源及相關技術；統計與篩選只計入目前資料區可讀來源，不以分類推定權限。

「全部文件與分類」與專區文件頁提供來源篩選、分類瀏覽、分頁、文件詳情／原始來源，以及關鍵字、語意、混合與來源圖譜段落搜尋。重用既有索引與 API，不另建文件庫；GraphRAG 瀏覽不額外生成回答。未配置的外部專區及缺少的歷史分類欄位如實呈現，不補造資料。既有問答、分析、附件及匯出入口保留。

修改相關程式檢查與候選介面的瀏覽器契約測試已通過；瀏覽器測試使用合成 API 資料，不代表已部署或真實系統 E2E。既有未解決的來源／身分撤銷問題仍須追蹤，不因本輪介面更新標示修復。

## 文件理解與跨文件證據（功能 Phase 3）

文件列表的「文件理解」依目前可讀的索引原文呈現章節、型號、設備、測項、條件、數值／單位、結果、問題及處理方法；勾選 2 至 6 份目前版本可比較共同技術與同名數值。每項事實附原文與位置，來源下載入口保留，模型摘要單獨標示為推論。來源在分析前及回傳前均核對權限，不新增生成模型呼叫。

入庫沿用既有 normalized artifact、Qdrant chunk Metadata 與來源版本限定的 Neo4j Entity／Relation；重試只替換同一來源版本的圖譜資料。解析器能確證的位置才保留 PDF 頁、Office part 或工作表；未知頁碼不推算。量測的名稱、值、單位必須在同一原文行佐證，單位區分大小寫；限制及能力描述須引用原文，未佐證內容排除。

註冊測試報告沿用既有測項、條件、數值與 TimescaleDB 流程；不為無時間戳的規格捏造時序資料。歷史文件使用目前授權片段作唯讀分析，不批次重入庫；超出片段／字數上限會標示部分分析。每日外部資訊只分析既有原始標題與摘錄，不宣稱取得全文。跨文件比較區分單位與明列條件，不換算、不推斷性能優劣或因果；既有設備綜合分析與來源 ACL 保留。

## 進階 RAG 與智慧查詢（功能 Phase 4）

既有專區問答使用程式選定的查詢策略，簡單問題直接檢索；複合問題最多拆成三筆 Hybrid 子查詢，以 RRF 排序去重，依需求重用來源圖譜、固定測試數值查詢及唯讀文件版本／處理狀態查詢。原文引用與版本狀態可直接回覆，不必呼叫生成模型。數值仍由資料庫計算，歷史趨勢只使用報告明列的測試日期，缺日期不以入庫時間代替。

來源圖譜沿既有 Schema，增加固定至多三跳、同來源版本且每條關係帶原文證據的查詢，並對每個節點及關係核對完整 lineage，拒絕來源類型／身分衝突；跨文件分析保留各來源引用，不把推論寫回圖譜。新入庫在原 artifact／chunk Metadata 保留可重用的原文摘要、主題、來源版本／依賴、處理版本及時間；查詢重用時再核對來源與 chunk digest，歷史片段沿用原流程，不批次重入庫。

每筆專區查詢設 90 秒執行階段／I/O 預算、最多兩次實體生成請求、每次最多 4096／總計最多 8192 輸出 Token，Prompt 以 UTF-8 bytes 作保守上限（單次 32768／累計 65536）；沒有額外 Agent 重試迴圈或任意 SQL／Cypher／主機工具。預算只限制當次請求，不更改共用模型與 Gateway 設定。資料庫與外部呼叫仍使用各自的逾時，階段及來源迴圈在返回／下一步檢查 deadline。

多輪只重用同一帳號、同專區且經當下 ACL／來源版本核對的伺服器 task；舊瀏覽器回答不當證據。快取保留權限 generation，撤權、換版或刪除後失效；缺舊 manifest 需重新查詢。還原對話先重新取伺服器結果，無法驗證則顯示失效提示。問答頁呈現查詢策略、使用資料庫、原文／計算／圖譜／推論區別及預算資訊；執行中只先提供不含來源內容的狀態。

## 工程智慧應用（功能 Phase 5）

原文件頁與問答證據區的「工程分析」沿用既有報告、設備綜合分析與 RCA：選 1 至 6 份來源報告查看設備／版本、條件、規格、結果、數值分布與日期趨勢；也可按來源精確產品 ID 查看最多 20 份歷史報告。相似名稱不合併實體設備，來源沒有 apparatus ID 時僅代表產品分組。跨設備／版本比較保留各自身分與來源。

測項定義、單位、條件、版本與規格先確認；缺漏或不同時只描述原數值，不排名、不判定改善／退化。歷史波動只使用相同設備 ID（若有）、產品、版本、條件、規格與測項定義；候選異常採 IQR，保留原始樣本，不自動剔除。日期未知不以入庫時間補造，最早與最新測試日期使用各日樣本中位數比較。

原文案例重用目前授權的文件理解、外部標題／摘錄與來源限定 GraphRAG。明確型號欄關聯與主題相似候選分開標示；問題、處理方法與關聯不能當作已確認因果。驗證策略由來源失敗測項、資料缺口、混雜變因與程式差異規則產生，不改動 CSIT 流程、規格或設備控制。

模型只在使用者選擇 RCA 時使用既有核准 Gateway，重用既有數值證據檢查與 Phase 4 預算（最多兩次實體模型 attempt、90 秒階段預算）。原文 T 引用、支持／反對證據、待驗證假設及驗證步驟分開呈現；使用者問題裡的數字不當量測證據。相同分析的已完成工作可在來源、身分版本與 generation 重驗後重用，撤權或換版不能沿用舊結果。介面與服務檢查使用明示 fixtures，不冒充真實模型或完整系統驗收。

## 既有 DEV 的身分與部署相容性

Configured DA40／TEST 沿用既有 Control OIDC Client、管理員核准綁定及同一個 `(issuer, subject)` 對應。來源角色與身分版本只能由已驗證 OIDC Token 更新；既有綁定若缺欄位，須正常重新登入，不由 Metadata、M2M 查核或常值補權限。權威欄位變更仍使舊 KM Session 失效。

原有內網 Qdrant 沿用已配置的認證方式；已配置的 API key 保留，隔離部署仍要求 key。部署須保留各資料區目前有效的 overrides、資料掛載及模型／Gateway 設定，不直接套用隔離環境的 Client、憑證或資料庫。

## 本機記憶與公開發布

完整 `PROJECT_MEMORY.md` 是本機接續記憶，受 Git 忽略，不納入公開提交。既有主機保留完整檔供後續 Agent 先讀；新 checkout 若沒有該檔，先讀本節與 [KM 開發管理權威規範](docs/governance/KM_DEVELOPMENT_GOVERNANCE.md)，再建立本機專用記憶，不從歷史提交還原內部操作文件。

公開文件只保存可公開的架構、功能、驗證範圍與限制；部署位置、環境對照、完整操作紀錄、原始稽核與原始歷史備份留在受控本機。不得強制加入本機記憶或推送內部備份 refs。每次發布仍須通過既有 Secret／來源發布 Gate；Git SHA 整理不代表 Runtime 更新。

---

> **2026-11-30 接手適用聲明：** 下方內容是歷史交接／操作紀錄，不構成目前 Runtime 狀態或操作授權。歷史「KM DEV」不等於接手 Phase 5 的獨立 KM DEV；目前只完成獨立 Workspace。開始操作前先讀 [KM 開發管理權威規範](docs/governance/KM_DEVELOPMENT_GOVERNANCE.md) 與 [固定接手階段](docs/governance/KM_HANDOVER_ROADMAP.md)，核對當次任務身分及授權。舊 Compose／sandbox 指令不得直接用於既有或共用環境；現況未重驗標 STALE，有矛盾證據標 MISMATCH。

# Patty KM DEV 開發交接

本分支整理 DGX 最新第一方 source，納入 CSIT Integration v1、Human OIDC/passwordless binding、tests、migrations 與可公開重建的 Docker targets。目前 Integration v1 canonical adoption 已部署至 KM DEV；仍非 Production release 或 Live E2E 完成。

開始前先讀 [交接與重建指南](docs/handoff/PATTY_DEVELOPMENT_HANDOFF.md)。原平台介紹移至 [legacy platform README](docs/handoff/LEGACY_README.md)。

## 快速驗證（新電腦，Docker Engine + Compose v2）

```bash
git clone --branch codex/km-dev-handoff-20261014 --single-branch https://github.com/kyocarlos/knowledge-base-agent-source.git
cd knowledge-base-agent-source
python3 scripts/verify-handoff-source.py
bash scripts/test-csit-handoff.sh
```

此命令建立唯一命名的獨立內部網路與 disposable PostgreSQL/Timescale、Neo4j，只使用測試 fixtures／fake HTTP transport，不連 CSIT 或 live writers；執行後清除該測試專案。

## Disabled API sandbox

```bash
docker compose -p km-patty-sandbox -f deploy/csit-integration-v1/compose.yaml up -d --build --wait
endpoint="$(docker compose -p km-patty-sandbox -f deploy/csit-integration-v1/compose.yaml port api 8000)"
curl "http://$endpoint/health"
docker compose -p km-patty-sandbox -f deploy/csit-integration-v1/compose.yaml down
```

預期 health: `status=ok`、`integrationEnabled=false`。Worker 維持 OFF。本機初始化新的空白 sandbox DB，不會匯入 DGX 的 job/文件/帳號。若要移除 sandbox 資料，僅對此 project 使用 `down --volumes`。

Processing 的 `timestamps.startedAt` 與 Failed 的 `timestamps.failedAt` 修正已包含於本分支，並以 CSIT 固定 commit 的四份 canonical schema 驗證。實際出站 callback builder 也以 vendored schema 驗證，拒絕空白 Failed error.code/message。已於 KM DEV 受控部署並完成實際 container 的離線驗證；integration 維持 disabled、worker OFF。詳見 [canonical adoption 驗證與部署證據](docs/handoff/CSIT_CANONICAL_ADOPTION_20261014.md)。

## Build 驗證補充

API 與 worker 都有 resolved dependency lock；worker 使用 PyTorch 官方 CPU index 的固定 2.13.0，model loader 原本即使用 CPU。已確認該版 CPython 3.12 ARM64／AMD64 wheel 存在，本輪實際建置／測試環境為 DGX ARM64。AMD64 尚未實際執行本輪 suite；CI workflow 可重現。

Worker build／module import PASS 不代表已下載 embedding model 或連外部 writers 做新的 live E2E；model weights、核定 revision、DEV service credential 與 downstream provisioning 仍由接手維運方準備。LangChain 未安裝的訊息來自既有 optional GraphRAG import；本分支 focused pipeline 不使用該 optional 路徑。

### KM 使用資格與內外部隔離

Web 共通權限閘門、RD 精簡設備入口及權威介接限制見 [KM 使用資格與專區隔離](docs/KM_ACCESS_CAPABILITIES.md)。現有 KM Grant 與來源 ACL 持續獨立驗證；離線測試不代表已完成真實身分的正式上線安全驗證。

問答穩定性：各專區以短期任務參照恢復對話，重新登入保留安全專區路由；背景更新不重建問答畫面。歷史上下文每次重新驗權，採有界摘要；設備即時批次與文件問答分流，診斷顯示階段耗時，維持既有 ACL 與查詢預算。
