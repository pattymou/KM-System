# KM 開發管理權威規範

版本：1.0；建立日期：2026-11-30（Asia/Taipei）。適用：所有人員、Codex、Gemini CLI、Antigravity 與後續 AI Agent。

## 2026-12-22 Owner 工作階段與增量文件維護（優先適用）

僅在更換聊天室、AI、帳號或上下文遺失時，才完整讀取三份專案管理文件及接續規範。同一工作階段沿用已掌握的專案背景，不因新任務或新一輪修正反覆讀取三份文件；只查與當次工作相關的程式、規範異動及證據。Git／Remote／目標 Runtime 等會變動且可低成本核對的事實仍即時核對。

任務結束僅增量更新有異動的相關文件與本機記憶結論，不為湊齊三份而重寫未變的方向，不重新整理歷史。壓縮上下文前只補新增進度、證據位置、阻塞與下一步，接續已完成工作。完整本機記憶與原始證據仍不公開。

## 2026-12-21 Owner 長期文件與交接（優先適用）

產品開發方向改由 Owner 確認的六階段 [KM_ROADMAP.md](../../KM_ROADMAP.md) 管理，目前第二階段；舊接手 Phase 0–7、功能 Phase 及 OIDC WP 保留歷史，不能拿其編號覆蓋新產品路線。第一階段核心已完成但完整角色／撤權驗收未齊，第三至五階段已有部分成果，不得抹除或重新開發。

三份文件單一職責：路線圖管理階段／方向／完成條件；本機 `PROJECT_MEMORY.md` 管理背景／架構／決策／規範及重要歷史；[KM_QA_STATUS.md](../../KM_QA_STATUS.md) 管理目前版本／驗收／缺陷／下一步。驗收只用 PASS、PARTIAL、FAIL、BLOCKED、NOT_RUN，並分開離線、內部真實 RAG、真人 UI、跨帳號及撤權。原始證據及完整記憶留受控本機，公開文件只放去敏摘要與不透明證據 ID。

更換聊天室、AI、帳號或上下文遺失的接續邊界必須：

1. 先讀上述三份文件；新 checkout 無本機記憶時依 [README](../../README.md) 建立，保留缺失的私有歷史／證據為待接續，不從 Git 歷史還原內部文件。
2. 唯讀核對最新 workspace、branch、Git HEAD、Remote ref 及任務指定 Runtime。無法核對的欄位明示限制，不拿舊 SHA 當即時狀態。
3. 接續驗收狀態中的最優先未完成工作，保留既有成果；不得重新規劃 Owner 已確認事項或自行改變開發方向。
4. 任務完成及對話壓縮時更新相關文件；數值及待辦只在 QA 狀態維護，階段變更更新路線圖，重要決策／歷史更新本機記憶，互相連結而非各寫一套狀態。
5. 未經相應實際驗收不得標 PASS；候選、部署完成、單元通過及單次模型樣本不得外推成真人操作或完整功能通過。
6. 不繞過來源 ACL、DEV 准入、部署 Gate、Secret／公開發布規範或正式核准。缺 Session 只阻擋依賴該 Session 的工作；其他合法可執行項目繼續。
7. 文件使用繁體中文；不提交帳密、Token、Cookie、身分識別、原始內部答案／日誌或敏感環境位置。完整本機記憶仍受 Git 忽略，禁止強制加入。

本次 Owner 再次確認正式 KM 從乾淨資料庫開始，既有 DEV 保留；舊「DEV 快照作正式初始資料」提案不再作執行依據。此為第六階段方向，不授權本輪建立正式環境、清庫或變更派送。

本次僅整理長期文件，允許文件一致性／敏感資訊檢查、文件專用 Commit 與普通 Push；不執行新的 RAG／模型、回歸測試、DEV Ready 或重新部署，不操作資料、ACL、索引、CSIT、Shared Identity、Production。後續純文件任務若同樣明確排除部署，文件 Commit 與 Runtime 不同須如實標示，不得為了 SHA 相同而重部署；功能任務仍適用既有部署規範。

## 2026-12-09 Owner 問答穩定性、效能與上下文（優先適用）

九專區共用安全登入返回、問題與任務參照恢復及送出冪等；區分 Session 到期、中央撤權、來源拒絕與暫時故障，背景更新不得重建問答 DOM 或切換專區。對話依權威身分、部署、專區及 conversation ID 隔離，前端不持久化答案；沿用兩小時結果政策，不新增永久聊天資料庫。只有伺服器重新驗權的歷史能進受控摘要及模型 Context，即時續問重新查權威資料，新對話、登出及撤權阻擋舊內容及晚到結果。

允許本輪必要修改、相關合成與既有合法 DEV 身分測試、階段計時、公開 Gate 後 Commit／普通 Push 及原3030 DEV有修改元件部署。多設備搜尋與狀態查詢採有界批次，保留八步工具、兩次模型及90秒總預算；引用與數值單位須核對實際來源。無合法 Session 的真實操作為 NOT_RUN，不借用服務身分冒充使用者、不要求交付登入憑證；不重建環境、RAG、資料庫或測試資料，不改上游與 Production。

## 2026-12-09 Owner 共用 AI 核心與查詢規劃（優先適用）

九專區沿既有 Agentic RAG、Qdrant／Neo4j／TimescaleDB 與核准模型，依操作、對象、時間、資料類型及工程分析需求規劃既有工具；後端白名單驗證工具／參數／專區及來源權限，保留三次檢索、八步工具、三跳圖譜、兩次實體模型呼叫與原 Token／逾時預算。即時能力未接或故障不能轉歷史文件推論。系統日期與相對日期使用後端 Asia/Taipei Context，業務時段須受控設定，不能由模型猜。

本輪 Owner 核准可控的一般技術知識模式，取代舊純文件 prompt 對此明確公開技術範圍的禁止；預設關閉，原 DEV 明確啟用，Production 不變。只可回答公開概念／術語／通用方法，標示「模型一般知識，未經KM文件驗證」，不得假造引用、企業資料、部門數值或即時狀態；精確規範需權威核對。來源拒絕不揭露文件存在，不降低 ACL、外送或既有身分政策。前後端依據狀態一致、診斷預設收合，空警告不代表通過。本輪允許必要相關測試、小批真模型、公開 Gate 後 Commit／普通 Push 及原 DEV 有修改的兩 Web／靜態入口；不新增 RAG／資料庫、全階段回歸或修改上游／Production。

## 2026-12-09 Owner Keeper 意圖與能力導引（優先適用）

Keeper 先辨識操作、對象、時間及資料類型，再依實際專區能力與中央專區使用權限導引；文件名稱及索引僅輔助，不能覆蓋操作或用可讀文件數決定准入。取代舊「僅可讀來源才推薦專區」要求，目的端 API／RAG／引用／快取仍完整執行原資料 ACL。指定時段預約與現在使用狀態分開，未實作能力明示缺口，不從歷史文件推論即時業務。外部 RD 設備入口仍僅核准名稱型號、現在使用狀態與保管人，不提供預約明細。明確意圖單一跳轉並帶原問題，歧義澄清，拒絕時不代推無關專區；模型故障採操作意圖備援。本輪允許小批真實模型、針對性檢查、公開 Gate 後 Commit／普通 Push 及原 DEV 有修改的兩 Web 與靜態入口增量部署；不全回歸、不改上游、RAG、Production 或既有權限架構。

## 2026-12-09 Owner 設備搜尋與 DEV 管理者候選（優先適用）

沿指定 CSIT DEV source 契約接入設備名稱／型號搜尋與分頁，只接受四欄搜尋投影，選定設備後沿既有六欄 live-status；subject 取當前合法 Session，不接受前端覆寫。權威故障不得當成查無或未使用。DEV 候選僅依 Owner 私有指定的精確 issuer／subject 核對當前中央 Active／Admin 後才可加入受控 Allowlist，不按姓名、帳號字串比對授權，不帶入 Production；未啟用則維持拒絕並完成其餘接線、測試、公開 Gate、Commit／普通 Push 及原 DEV 有修改元件部署。候選身分及原始回應不入公開 Git，不改中央授權、不啟用本地帳號或 fallback，不另建正式網站、不改上游或進行完整回歸。

## 2026-12-08 Owner 部署範圍與使用資格分離（優先適用）

中央 KM Active 與 User／Admin 為唯一使用資格及角色來源；資料區改由受控伺服器部署政策決定，每一部署固定一個資料區，不再要求逐人 DA40／TEST 或 Control Grant。底層 Registry／Grant 僅自動技術投影；不讀舊 Grant 授權、不由前端、URL 或瀏覽器儲存值選區。DEV 必須另有可信任開發人員准入政策，中央正式資格、內部分類或 Admin 不自動取得 DEV／TEST；缺政策維持拒絕並集中回報。TEST 保留開發用途，Production 禁止使用 TEST 資料區。部署政策、准入或中央版本變更拒絕舊 Session／背景結果，來源與部門 ACL、外部七入口及內部十一入口維持。允許本輪相關開發、針對性檢查、公開 Gate 後 Commit／普通 Push、原 DEV 有修改元件部署與主機唯讀資源盤點。Production 僅規劃，未經 Owner 核准不得建立正式網站、容器、資料庫、Client 或改上游。

## 2026-12-08 Owner 統一帳號來源最終決議（優先適用）

原本地帳號全部不遷移，取消帳號核身及舊管理者中央核准準備。Shared Identity 是唯一使用者帳號來源，中央 KM Access 是唯一系統資格及 User／Admin 角色來源；Disabled、Pending、NotConfigured 與權威故障拒絕，CSIT eligibility fallback 永久停用。底層 Registry／Grant 只作權威身分與核准 instance 政策的技術投影，不由舊本地帳號、角色或 Grant 授權；不要求第二次創帳號或手動身分綁定，不建立新管理頁。缺少資料區權威契約／核准政策則拒絕資料區，不擅授 DA40／TEST。停止本地密碼登入、註冊及重複帳號管理入口，舊 Session 失效；保留歷史帳號、稽核、文件 owner 與關聯，不刪表／資料、不影響服務 M2M。允許本輪必要程式／安全檢查、公開發布 Gate 後 Commit／普通 Push、原 3030 DEV 有修改的 Web／Control 同步部署；不重建環境、全回歸或修改上游與 Production。真實登入與範圍缺口須如實回報，不再安排舊帳號遷移。

## 2026-12-08 Owner 中央 KM Access 接線（優先適用）

沿指定 CSIT／Shared Identity SHA 契約接入中央 KM 狀態、獨立角色與版本，同時保留既有 Control 綁定及 instance Grant；撤權、停用、過期、權威故障及身分不一致拒絕。DEV 僅保留契約允許的 NotConfigured 相容路徑，正式前須核准逐筆遷移並停用 fallback，不自行批量授權或修改真實角色。設備只接核准六欄即時投影、Session subject 不接受前端指定；KM 外部技術資訊重用來源 metadata／ACL，無共享核准或 lineage 拒絕。保留認證及歷史版本拒絕與已定案 UI。允許本次必要檢查、公開 Gate 後 Commit／普通 Push、原 3030 DEV 實際修改元件及必要 Control 執行路徑同步部署；不修改 CSIT、Shared Identity、Production、28443、不另建環境、不完整回歸。無合法 Session 時完成其餘工作並一次回報真實登入待辦，不以合成資料宣稱正式安全通過；憑證事件仍由管理方確認。

## 2026-12-08 Owner 正式上線前 DEV 權限隔離（優先適用）

沿用 Shared Identity、既有 Control 啟用帳號／資料區 Grant 與 CSIT 權威身分、來源 ACL；補齊系統、專區、功能、部門及欄位限制。內部人員九專區，外部 RD 僅首頁及六專區；設備僅允許權威即時使用狀態與保管人投影，認證／歷史版本／中央 KM Access 等缺少契約時明確拒絕並集中回報。不憑帳號字串分類、不繼承 CSIT 管理員權限、不放寬來源與測試報告部門規則、不另建帳號庫。允許本次必要檢查、既有公開 Gate 後 Commit／普通 Push、原 3030 DEV 有修改的 Web 與既有入口配置部署；不切換 Production、不改上游系統、資料庫、其他 Runtime 或完整 E2E。合成測試與無合法 Session 的真實驗證限制須分別呈現，不宣稱正式上線條件已滿足。

## 2026-12-07 Owner 恢復原有專區導引（優先適用）

本輪只從 Git 歷史恢復首頁 Keeper 導引入口及原問題帶入，移除首頁綜合問答、附件與模型 UI；共用後端及各專區助理保留。沿原分類器與來源 ACL，僅提供目前可確認可讀來源的導引目標；不明確時選擇、不任意跳轉。最新動態、共用 Layout、文件功能及載入改善不回退。允許本次必要檢查、公開 Gate 後 Commit／普通 Push 與原 DEV Web 部署；不修改 CSIT、Shared Identity、其他 Runtime 或執行完整 E2E，真實登入限制仍須明列。

## 2026-12-07 Owner 首頁精簡與助理入口授權（優先適用）

本輪只精簡首頁為既有問答引擎的全專區入口與最新十筆知識列表，移除重複來源／專區卡片及不必要的分類統計計算。允許最小 Web API 配合、來源 ACL／模型外送政策／owner 與 instance 附件限制相關檢查、公開 Gate 後 Commit／普通 Push 及原 DEV Web 部署；不改其他專區版面、Shared Identity、CSIT、資料庫、Worker、Integration API 或 Control。問答及附件沿原引擎／暫存機制，不新增 RAG 模組或假資料；無合法登入 Session 時明列驗證限制，不呼叫非必要真實模型或完整 E2E。

## 2026-12-07 Owner 舊路由與共用文件瀏覽授權（優先適用）

本輪只追查實際產品驗證助理 Tab 的 HTML／資產／快取路徑，補齊入口版本與既有 ingress 的 HTML 快取規則，整理全部文件及九專區共用瀏覽元件。保留原搜尋、來源追溯、理解、比較、工程分析、身分、資料區隔離及 ACL；不改業務 API／資料庫／CSIT／模型。允許必要操作檢查、公開 Gate 後 Commit／普通 Push 及原 DEV Web／靜態入口更新。無合法登入 Session 時核對實際部署來源，合成操作不能宣稱真實登入驗收；不重跑完整 E2E。完整記憶及實際部署設定留本地受控位置。

## 2026-12-07 Owner 共用 Layout 與產品驗證 Bug 授權（優先適用）

本輪統一固定品牌、主導覽、精簡頁首與共用深青藍樣式，移除資料區選擇 UI 但保留底層授權與隔離；九專區預設進入既有助理，保留明確深層路由及專屬功能。沿共同元件適配既有功能頁，不複製版型或重寫框架。依實際證據最小修正產品驗證及差異分析來源錯誤，不放寬 ACL、不偽造身分或把權威故障當空資料。Owner 已同意無可用真實登入 Session 時先完成其他工作並明列驗證限制。允許本次範圍檢查、公開 Gate 後 Commit／普通 Push 與原 DEV 實際修改元件部署；不改 CSIT、資料庫結構、Shared Identity 本質或進行完整 E2E／非必要模型問答。

## 2026-12-07 Owner 首頁流程與專區 UI/UX 授權（優先適用）

本輪僅移除阻擋式 KM 中間入口及帳號授權管理連結、自動選擇上次仍獲授權或第一個已授權資料區、在主畫面保留切換器、改善首頁與分類讀取、統一深青藍配色及將 WiFi 子選單移到上方。沿用原登入、授權與來源結果驗權機制，可做最小必要 Web／API 配合、相關操作檢查、公開發布 Gate 後 Commit／普通 Push 及原 DEV 修改元件部署。不改 CSIT、資料庫結構、Shared Identity 流程本質，不新增環境、完整 E2E 或非必要模型問答；完整記憶只留本地。

## 2026-12-07 Owner 功能 Phase 5 工程智慧應用授權（優先適用）

沿用既有設備彙整、數值比較、RCA、文件理解與來源限定 RAG，補強可比較性、設備歷史、原文經驗與具依據的驗證建議；不另建設備主檔或案例資料庫。只以可靠 ID 或來源明確關聯識別設備，不以名稱相似度合併。來源 ACL 先於計算、案例與模型；條件或規格不足時不排名、不把關聯當根因。允許相關針對性檢查、既有 Public Gate 後普通 Push 與原 DEV 修改元件部署。保留資料與共用服務，不批次重入庫、完整回歸／E2E、改 CSIT 流程、設備控制或開始功能 Phase 6；完整操作記憶只留本機。

## 2026-12-07 Owner 功能 Phase 4 進階 RAG 授權（優先適用）

接續既有 Agent／Hybrid／GraphRAG、數值工具與來源 ACL，補齊受限查詢策略、多輪來源重驗、入庫知識預處理及證據整合；不另建 RAG／Agent framework 或更改 Gateway。允許相關針對性檢查、Public 發布 Gate 後普通 Push 及原 DEV 有修改的元件部署；不批次重入庫、清空知識、完整 E2E／回歸、重建環境或開始功能 Phase 5。歷史頁碼及排程警告維持原追蹤，完整操作記憶留本機。

## 2026-12-04 Owner 功能 Phase 3 Document Intelligence 授權（優先適用）

最新核准範圍為既有文件理解、可追溯技術擷取、結構化呈現與來源 ACL 下的跨文件分析。沿用九專區與既有解析、模型 Gateway、儲存及 CSIT 契約；只補實際缺口，不另建分類、資料庫或架構。修改涉及入庫時同步更新原有 Worker 及相關 DEV 元件，不以 Web 更新代稱入庫生效。允許必要針對性檢查、Commit、既有 Public 發布 Gate 後 Push 與原 3030 DEV 部署；不批次重入庫／清空索引、不重建環境／Client、不完整 E2E／重複驗收、不擴充額外隔離入口或修改真正 Production。完整記憶與部署證據持續本機專用。

## 2026-12-04 Owner 功能 Phase 2 與既有 DEV 更新授權（優先適用）

接續既有操作介面與知識分類，重用現有專區、CSIT 權威分類、Shared Identity、來源 ACL、資料庫與核准 Gateway。補齊三類知識來源的整合瀏覽、動態分類及搜尋；不另建固定分類樹、資料副本、環境或服務。完成必要的增量前端 Build、修改相關檢查、Commit 及既有 Public Repository 的普通 Push，完整本機記憶持續忽略。

Owner 最新追加核准沿既有 3030 DEV 部署方式更新與必要啟動檢查，取代前則本輪不部署的限制。保留資料、身分、CSIT 介接、HTTPS 與 Gateway；不重跑已通過測試、完整 E2E、接管或 Rollback 演練，不擴充額外隔離入口、不開始功能 Phase 3、不修改真正 Production。實際部署若有不相容或來源核准阻礙，具體回報，不重建環境、改 Port 或繞過來源與安全 Gate。歷史接手階段不是本輪新前置。

## 2026-12-04 Owner Git 公開發布整理授權（優先適用）

本次僅整理既有發布阻礙，不修改功能、不執行Build／E2E／回歸、不改Runtime。沿用既有Public Repository與任務branch，不新建Repository或改可見性。已核准在保全原始Commit與完整本機記憶後，只重建尚未發布的Commit，排除內部操作文件，逐檔確認其餘程式內容不變，通過既有公開發布Gate後普通fast-forward push；不重寫Remote、不force push、不繞過hook。

完整 `PROJECT_MEMORY.md` 改為本機專用、受Git忽略且保留原檔，後續結論及操作證據寫入本機記憶；公開接手摘要維護於README。Agent優先讀本機記憶，新checkout缺檔時讀README及本規範後建立本機記憶，不從歷史還原內部文件。禁止強制加入任何PROJECT_MEMORY副本或推送原始備份refs。已知敏感blob若存在Remote歷史、或仍有未核准公開的公司原碼，停止受影響發布並回報，不擅自放寬規範。

## 2026-12-04 Owner 公開發布與功能接續指示（優先適用）

Owner已明確指定沿用現有Public Repository，不建立新Repository、不改可見性。Public本身不再是Push阻礙；須先檢查原碼及完整待發布Git歷史，確保無機密原碼、Secret、內部文件或敏感資訊，符合公司公開發布規範才Push。發現不宜公開內容時保留本地Commit並繼續開發；不得自行重寫歷史或繞過hook，僅回報具體內容阻礙。本次已授權舊圖譜／全域搜尋／匯出來源ACL適配及TestReport V2原子換版的必要程式修改、針對性檢查及本地提交，取代舊階段對換版功能的暫停要求；不構成Runtime部署、資料搬移或新的完整驗收任務。

## 2026-12-03 Owner 最新開發指示（優先適用）

接續 Anderson 原有 KM、既有架構與功能；Owner 已明確認定原有 3030 入口為 DEV。取消額外接管驗收階段，停止擴充額外隔離入口，不再以後文歷史 Phase／DEV Ready 流程阻擋功能開發。本次只依實際修改做必要 Build、針對性程式與安全檢查，不重做完整回歸、系統 E2E、OIDC／ACL／入庫驗收、生命週期聯測或 Rollback 演練；不因此放寬來源授權。每批完成的功能須本地 Commit，沒有明確 Runtime 更新就不得宣稱已部署。

維持 Shared Identity 驗身分、CSIT 作業務／來源文件／審核／權限權威、NAS 作正式來源、KM 重用既有 Qdrant／Neo4j／TimescaleDB 與核准 Gateway。保留有效近期修正，隔離環境專用設定不直接移植到原 KM。不新建環境、身分系統、模型服務或資料庫架構；真正 Production 與其他系統仍受保護。Push 只限 Owner 核准且符合私有來源發布規範的目標；若仍 PUBLIC 且發布 Gate 未滿足，完成開發與本地提交後集中回報，不變更 visibility、不公開私有來源。後文歷史階段與既有證據保留供追溯，不構成新的任務前置。

## 1. 權威、範圍與閱讀順序

本檔是 KM 開發治理的單一權威來源，下列文件是本規範的分冊，分工維護而不複製共通規則：

- [環境識別與操作邊界](KM_ENVIRONMENT_BOUNDARIES.md)
- [測試、資料遷移與發布政策](KM_TEST_AND_RELEASE_POLICY.md)
- [固定接手階段與進度](KM_HANDOVER_ROADMAP.md)
- [決策、衝突與風險登錄](KM_GOVERNANCE_DECISIONS.md)
- [Phase 1 驗收紀錄](KM_PHASE1_ACCEPTANCE.md)

入口只負責導讀，不維護第二套規則。僅在上述接續邊界完整讀取根目錄 PROJECT_MEMORY.md 的目前適用聲明、本檔、各分冊及三份管理文件；同一工作階段沿既有上下文僅查任務相關異動及程式／設計，不反覆讀文件，歷史記憶只供定位必要證據。上層平台約束與 Owner 本次明確指令優先；本規範優先於舊交接指南、歷史 runbook 與工具自行推導的慣例。發現衝突應明確記錄、停止受影響操作並完成其他安全工作；不得自行折衷放寬安全條件。規範修改須記錄理由、影響與驗證；變更規則不等於取得操作授權。

本次接手 Phase 1 是治理制度建立，與舊 Control Auth/OIDC Phase 1、WP 及 runtime status manifest 的同名階段不同。Phase 0 只完成獨立 Workspace，真正隔離 KM DEV 要到接手 Phase 5；目前不得宣稱 DEV Ready。

## 2. 任務開始、協作與完成

1. 每次任務先唯讀確認目前目錄、Git top-level、remote（輸出遮蔽 credentials）、branch、HEAD SHA、Git Status 與核定主機；與任務預期不符就停止，不自行改到正式目錄、切分支或覆蓋修改。
2. 修改前回顧既有修改與前次修正，讀相關實作、呼叫方、共用工具、設計及契約；先說明成功標準、假設、權衡與不確定點。禁止猜測架構、DB Schema、API 或部署方式；缺證據就標示 UNKNOWN。
3. Bug 先蒐證並定位根因；評估不同電腦、session、runtime、架構與部署路徑。採最小必要修改、沿用命名及模組；預設不用硬編碼，採共用規則、可配置或資料驅動方式。使用者明確指定的例外須記錄。
4. 不順手重構、重複實作或加入想像功能；確定性路由、狀態及重試由程式處理。既有模式互相矛盾時選定可證明的方案並記錄理由。
5. 禁止不同 Agent 同時修改相同 Worktree。每一位寫入者使用獨立 Worktree／分支與明確檔案責任；讀取證據的協作者不得寫入。切換寫入者前先交接 Git Status。不得 revert、stash、clean、reset 或覆蓋他人尚未提交內容。
6. 委派僅限已獲授權且邊界、輸入、產物、停止條件、驗收均清楚的工作。Luna 可搜尋入口、執行既有測試、擷取固定欄位、比較證據或按明確規格作小範圍修改；架構、產品、正式發布與高風險權限由主 Agent 判斷。超界、資訊不足或無法驗收即停止回報，不擴大範圍。
7. 安全且已授權的工作一次完成；個別非必要步驟需人工處理，不得阻塞全部。長任務設檢查點與任務 token 上限；接近上限先保存狀態，不硬撐。壓縮對話及最終交付時更新 PROJECT_MEMORY.md，僅寫可公開摘要；不得自動重啟 Agent 或 Runtime。
8. 修改包含與風險相稱的測試及文件更新。不得為通過測試而降低安全限制、刪除失敗測試或改低驗收標準。每次修正先驗證業務行為與回歸，未驗證不宣稱修好。
9. 結束回報 Workspace、branch、Before SHA、Commit SHA（未提交就明說）、變更檔案、測試命令／結果、範圍、限制、風險與下一步。保留前後 Git Status；未執行、略過及失敗分別記錄，不能標 PASS。
10. 人可讀內容全程繁體中文：對話、計畫、工具描述、委派、記憶、報告、通知、commit 與 PR。程式碼、命令、識別字、API 欄位及原始錯誤保持原樣；註解沿用原檔慣例。

## 3. Git、公開資訊與 Secret

- 禁止直接在 main 開發；每次確認 branch 與 HEAD。本次工作限 Patty 獨立 Workspace，不碰 CSIT checkout。
- 禁止未授權 push、merge、force push、發布或 GitHub 設定變更；本地 commit 也須在任務授權內。本次 Owner 已授權 Phase 1 文件的本地 commit，沒有授權 push。
- 使用明確檔案清單 stage，逐檔審查 staged diff，不使用全目錄 stage 收入其他工作。提交前確認差異只在授權範圍，提交後檢查 HEAD、檔案與工作樹。
- Repository visibility 每次需要時唯讀查證；未確認前視為 PUBLIC。2026-11-30 GitHub metadata 查詢為 PUBLIC，未來不得假設永遠不變。
- 禁止提交帳密、Token、API Key、私鑰、客戶資料、正式測試報告、內網設定、真實 DSN、敏感部署位置／網路拓樸、原始 production logs 或未遮蔽 evidence。不得讀出或顯示密碼以證明可用。
- Secret 存於 Owner 核定的 repo 外受控位置或 Secret 管理系統，最小權限、唯讀 mount、定期檢閱；範例用明確占位符。輪替、權限變更需 Owner 授權。日誌、截圖與例外輸出同樣需遮蔽。
- 新增／變更內容及 staged diff 必須做敏感資訊檢查，列出工具與限制；regex 無命中不等於完整歷史無洩漏。若發現疑似洩漏，停止散播與發布，僅回報受控位置和類型，由 Owner 決定處置／輪替，不自行重寫歷史。

## 4. 自動執行權限與正式環境保護

| 操作 | 權限與條件 |
|---|---|
| 核定 Workspace 閱讀、Git 狀態、無正式連線的靜態分析與安全測試 | 可自動完成，先確認不會透過 import、fixtures 或預設設定連上真實服務 |
| 本次治理文件修改與本地 commit | 本次已授權；不含 push、merge、Runtime 或業務功能 |
| 後續程式修改、獨立 DEV 部署 | 依當次任務授權及 Gate；Phase 5 前沒有本次獨立 DEV 部署目標 |
| 真實 Runtime／資料庫唯讀盤點 | 另依 Owner 核定範圍；禁止順便讀 Secret、執行有副作用的查詢或修復 |
| 正式系統、正式 DB 寫入、服務停止／重啟／重建 | 必須有 Owner 明確核定目標、動作、窗口與 rollback |
| 權限／網路變更、Secret 輪替、不可逆操作 | 必須另經 Owner 明確授權；一般功能需求不構成此授權 |
| 對外發布、Repository 設定、push、merge、正式部署 | 必須明確授權，通過對應 Gate；不得因持有工具權限就執行 |

未獲上述正式授權前，禁止修改或重新部署正式 KM、停止／重啟／重建正式容器、執行整個正式專案 Compose up/down、修改 nginx／TLS／Firewall／Port／Tailscale、正式 DB Schema／資料／索引／Collection、刪除 Docker Volume、修改帳密／Secret／服務權限。禁止操作 SAM、Zeus、AnythingLLM、sub2api 或同主機其他系統。不得使用 GitHub main 覆蓋現行系統：既有交接指出遺失 Compose 與未版控 runtime 程式，完整性尚待 Phase 2／3 證明。

規範是操作約束，不是 OS sandbox。真正權限隔離、唯讀角色、網路限制及 CI branch protection 須後續核定實作；本階段沒有假裝已強制執行。

## 5. 資料庫治理

所有 DB 先識別環境、Owner、版本、namespace、權限與依賴；未識別視為受保護。正式資料庫禁止作 DEV 測試庫。

| 技術 | 唯讀邊界 | 寫入／管理邊界 |
|---|---|---|
| Neo4j | 唯讀角色及純讀 Cypher，限制結果數、逾時；不得呼叫可寫程序 | 節點／關係、constraint、index、database 變更皆視為 migration／寫入 |
| Qdrant | 核定 collection 的資訊、受限查詢／scroll；注意文件 payload 洩漏 | upsert、delete、alias 切換、collection／index／snapshot 還原皆須授權 |
| TimescaleDB | 唯讀 PostgreSQL transaction／角色、statement timeout | hypertable、retention／compression policy、continuous aggregate、index 及資料變更皆納入 migration |
| PostgreSQL km_control | 唯讀角色與 READ ONLY transaction；禁止有寫入副作用的函式與管理命令 | Schema、binding、grants、job、audit、outbox 等變更須 migration 或核定操作；不得直接造成功狀態 |
| pgAdmin | 管理介面也沿用目標 DB 權限，查詢前確認連線身分及環境 | 不因 GUI 方便而取得寫入權、開放 Port 或儲存正式密碼至 Repo；server 註冊與權限變更須核定 |

唯讀不等於可無限掃描：限制筆數、負載與個資輸出，不讀 Secret table 或下載真實資料作測試。DEV 使用合成 fixtures；真實資料只有取得核准、去識別化及保留／刪除計畫後才能進受控環境，禁止進 PUBLIC Git。

Schema Migration 必須版控、具唯一順序與前後版本、相依／相容性及鎖定評估；先在隔離 DB 驗證乾淨安裝、升級與重複執行處理、失敗中斷、rollback 或向前修復。破壞性修改採可相容的分階段策略。執行前核對目標、備份、恢復證據及核准，禁止 Agent 對正式 DB 隨手 DDL。

備份須涵蓋 metadata、graph、vector、numeric、blob 及版本／模型設定的一致時間點，保護加密、存取、保留期限與完整性。備份成功不等於可還原；必須於隔離目標實際還原並核對筆數、hash、文件身分、索引及跨庫參照，記錄 RPO／RTO 與操作者。Phase 4 才執行正式備份還原專項。

刪除前列出目標身分、範圍、跨庫／blob／cache／queue／callback 關聯、保留政策與可回復性；核准後依契約執行，驗證無孤兒、無未授權副本、重試冪等且 metadata／vector／graph／numeric／blob 一致。不能只刪單一 collection 就宣稱完成。

DEV 使用獨立 DB、帳號、volume、network、queue、collection 與 storage namespace；不得重用正式 credentials 或掛載。永久連線設定使用核定 DNS／service discovery 與可配置 DSN，禁止依賴 Container IP。不因管理便利開放 DB Port；確有需要須核准、最小綁定與網路 ACL。

## 6. CSIT × KM 系統邊界與身分

CSIT 是業務資料、正式文件、權限、審核與發布的權威；KM 負責解析、切段、向量化、知識圖譜、數值資料與檢索。KM 不自行更動 CSIT 審核、發布或來源權限，不將技術處理完成視為業務核准。

跨系統 API 修改須鎖定雙方同意的契約版本／source commit，評估兩端相容性、Schema、錯誤碼、身分、scope、audience、Callback、Retry、Idempotency、版本取代與刪除一致性。重試須有界、可追蹤、可取消且不重複副作用；不得重送既有真實工作充當測試。Shared Identity 驗身分，服務身分最小 scope；使用者綁定與授權不得借用服務 Token 或管理 bypass。雙方環境、契約及證據未驗證前不宣稱 E2E PASS。

保留既有 **Control Auth/OIDC Phase 1** 的專用 WP 順序：WP0 Config + DEV HTTPS → WP1 OIDC Login（state／nonce／PKCE S256）→ WP2 Callback + Authorization Code／Token Exchange（client_secret_basic）→ WP3 Token Validation → WP4 Configurable Claim Mapping → WP5 `(iss, sub)` Identity Binding + manual approval → WP6 保留 Local grants 的 Control DB Authorization → WP7 KM Local Logout → WP8 Audit + Metrics → WP9 Integration／CI／Evidence。Shared Identity 未正式建立 KM Client 前 OIDC 維持 disabled，禁止 provisional client id、secret 或 callback；private_key_jwt、UserInfo、RP-Initiated Logout 不阻塞此專項。此處不宣稱目前註冊或 Runtime 狀態。

## 7. 事故、驗證及證據

exit=137 不得直接當 OOM；應交叉檢查 OOMKilled、memory limit、restart policy、kernel OOM 及可取得的 Docker／systemd／audit 時間窗。OOMKilled=false 且無 kernel 證據時記「SIGKILL／強制終止來源未確定」，不得猜測終止者。恢復服務仍須遵守授權邊界，不因事故自動取得重啟權。

持續服務的 stateless ingress 規劃可配置 restart: unless-stopped 與不含 Secret 的 healthcheck；healthcheck 僅供辨識／告警，不會自動重啟。read-only broker／collector 不得持有 Docker socket、讀 production secrets、docker exec 或執行 restart／recreate／down／up。自動恢復只由核准 policy 或特權服務負責。

套用 Runtime 變更後須核對 image identity、source revision、policy、healthcheck、服務狀態、health endpoint 與主入口；Compose 原始碼或 unit test 不能代表已部署。狀態須連結 approved source commit、image digest／container identity、runtime validation、deployment／rollback evidence、採樣時間與核定環境。GitHub 與真實系統不一致標 MISMATCH，過期／無新證據標 STALE，未知就標 UNKNOWN；不得憑文件或手動勾選宣稱同步或 PASS。

證據分「實測事實／歷史紀錄／推論／待驗證」；公開版本只含去敏摘要，原始網路、部署對照與日誌置於 repo 外受控位置，以核准的不透明 evidence ID 關聯。無法公開的結論不得藉由暴露敏感值來佐證。

## 2026-12-01 Owner 決議補充

接手 Phase 4／5 可在安全隔離下並行；已授權僅合成資料的 km-dev-isolated Build／Runtime，不再以正式備份／異地／正式還原全部完成作前置。實際授權與測試 Gate 依最新 Roadmap；不授權正式資料還原、正式部署或既有容器變更。CSIT 為原始文件／業務資料唯一權威，KM 不維護第二套長期原件庫，只保留技術處理結果、必要控制及無法由 CSIT 重建的外部技術資訊；既有副本先記錄、不擅刪。備份排除重複原件、壓測、歷史 CI 與非必要實驗；只用核准 KM 專用 NAS／金鑰身分，不借其他系統帳號。

## 2026-12-01 Phase 6：開發完成必跑 DEV Ready

Owner 已授權沿用僅合成資料 KM DEV，自動執行必要測試、安全／Build Gate、本地 Commit、限定 DEV 部署、Health／真實登入 Smoke、Commit／image／Runtime 檔案 SHA 對帳及失敗自動回復。**Codex、Gemini 及其他 Agent 完成每次已授權開發任務前，必須使用共用 `python3 -B -m tools.km_dev_ready run` 流程；不能只提交文件或把未部署標為 Ready。** `--files` 必須列本次全部明確變更，`--message` 使用繁體中文；受控設定預設於使用者 repo 外 state 目錄，不在入口各維護另一套規則。

流程沿用現有 Compose／Guard／依賴與核准私有 Runtime 來源，只部署 DEV Web／獨立入口，不啟用 Worker／GPU／正式 LLM、不重建 DB／不變更憑證或帳密。固定 Project／Engine／Workspace／branch 與單一跨工作樹部署鎖；禁止 main、PUBLIC Push／Merge、正式環境操作。功能改動需在受控 test_suites 登錄相關、已審查不連正式服務的測試；不得為通過 Gate 刪除核心測試或降低 TLS／登入／隔離標準。私有來源與 Git 基準衝突／依賴基底變更須停下受影響部署並完成審查，不盲目覆蓋舊登入基線。

部署異動前持久化上版 image ID／設定；失敗回復原版並再次驗證固定 HTTPS、帳號、資料與正式隔離。回復失敗不得標 Ready，保留 journal；中斷後先 recover，不直接覆蓋未知半套狀態。無授權資料遷移不自動 DDL／資料回退，Phase 4 正式備份持續並行且不阻擋本次合成 DEV。實際驗收紀錄以 Roadmap／PROJECT_MEMORY 與私有結果對帳，不以腳本存在宣稱 Phase 6 PASS。

## 2026-12-01 統一 DEV 授權補充

本次 Owner 核准獨立 LAN HTTPS 與指定 CSIT DEV Integration／Worker／OIDC，並不授權正式環境或其他 Worker。精確來源 ACL 必須在發布之容器 namespace 與代理實際生效，明確設定 DEV hostname、IP 及 HTTPS Port；不以 LAN 名稱或非 RFC1918 位址推論安全。Client Secret 只經專用 age 交付，OIDC／會消費工作的 Worker 在 Secret、身分／授權及測試齊備前保持關閉，保留 Local Login。舊「禁止 Worker／只用 Stub」限制只對本次明確核准之 DEV 整合有條件調整；正式 Queue／DB／NAS／LLM／GPU 仍禁止。每次修改仍走共用 DEV Ready，受阻項目獨立標示，不可標真實 E2E PASS。

## 2026-12-02 GitHub 正式接管授權（遷移 Gate 未解除前不得推送）

Owner 指定唯一接管目標為 `pattymou/KM-System`，必須先實際確認 Private 與適當帳號權限，才可將經掃描的來源及 DEV Ready refs 推送至該倉；不再沿用舊文件「任何 Private 建立／Push 均未授權」作為一律停止的理由。Anderson 的 `kyocarlos/knowledge-base-agent-source` 維持原狀，禁止對其 Push、刪除或更改設定。Codex、Gemini、Antigravity 及後續 Agent 均沿本權威來源判斷，不建立各工具獨立規則。

此次只做版控管理，Owner 明確禁止重 Clone、搬移 Workspace、重部署或修改 Runtime；因此本次管理文件提交不觸發 DEV 部署。Runtime／DEV Ready Tag 必須仍指向實際已驗證的來源 Commit，不能把新管理文件提交或去敏後的新 SHA 假稱為已部署。CSIT 實際模式為 main＋任務分支＋`dev-ready-YYYYMMDDHHMMSS-<short-sha>` lightweight tag；沒有查到 branch protection／rulesets，不能宣稱已有保護。

接管前須檢查全部可達 Git 物件、Commit／Tag 訊息、封裝內文、待上傳 refs 及一般掃描器可能漏掉的低熵密碼。現已發現目前來源及歷史的硬編碼資料庫鑑權值、歷史實驗認證候選、內部報表與 Runtime 產物；不得因新倉為 Private 就原樣上傳。原始完整歷史及有效成果維持本機，不自行 rewrite、刪除 refs 或上傳不合格來源；去敏歷史會改變 SHA，需保留舊新 SHA 與原 Runtime 驗收對照，不能隱藏不同步。GitHub 登入或此項歷史處置未就緒時，Repository／Remote 狀態保留 BLOCKED，不得宣稱完成切換。

## 2026-12-02 KM-System Private 接管生效規則

Owner 已核准去敏歷史及原 SHA → 新 SHA 對照，並完成 pattymou 官方 GitHub CLI 授權。唯一現行 Repository 為 `https://github.com/pattymou/KM-System`，已實查 Private；本機 origin 與 DEV Ready remote 契約指向該倉。Anderson PUBLIC 倉只保留讀取，禁止 Push／改設定。Codex、Gemini、Antigravity 均沿本共同規範，不使用歷史交接的舊倉當成新發布目標。

原 Workspace 曾為 linked worktree；本次只將 Git metadata 隔離，沒有 Clone 或搬動 Workspace，原共用庫 refs／origin 已恢復。完整原始歷史以受控唯讀 bundle、原 linked 管理資料與 `refs/original-history/` 保存，不重寫、不刪除；所有原始提交皆有 [SHA 對照](KM_GIT_SHA_MAP.json)，保留作者、時間、空提交與 merge parent 順序。去敏歷史移除鑑權常值及敏感產物；密碼入口改讀 `NEO4J_PASSWORD` 等環境參照，不提交 Secret。舊原始封存不可推送，禁止 `--mirror`／`--no-verify`；本機 pre-push 限定新倉並拒絕原始未去敏提交，搭配內建規則與低熵 Neo4j 檢查。兩個窄範圍誤報例外僅限已核對的 image 摘要與空白 Token 後的設定欄位，不放寬真實憑證掃描。

新倉採 main＋原有任務／歷史分支與 Tag；Anderson 原 main 另保留為歷史分支。去敏後的 SHA **未部署**。原 Runtime 與 DEV Ready 均仍是原始 370f2af64edcb65727067a8dd15106266bff7a38；新倉 `runtime-evidence-20261202013127-370f2af6` 只記錄原驗收與去敏來源對照，不能當成新 SHA 已部署或完整 E2E PASS。新版本回溯須明確區分原 Runtime 映像回復與去敏來源 checkout，正式操作仍另需核准。

此次明確不 Build／部署、不跑完整功能測試；匯入期間新倉 Actions 停用，避免歷史 workflow 自動執行。遠端 SHA、Private、Tag 與 Runtime 狀態須用實際 GitHub refs／受控驗收對帳，不能僅依本文宣稱同步。本機全面 --all 會包含原始封存；發布檢查須針對待推送的去敏 refs，原始封存即使在 Private 也不得上傳。


## 2026-12-02 功能開發 Phase 1：統一資料授權

此功能階段不重新編號接手 Phase 0–7。Owner 核准共享技術供所有已授權 KM 部門使用；共享必須由來源明確核准，技術分類、模型抽出的部門及 KM 手動部門表均不構成授權。測試報告、數據、Benchmark、RCA 與其衍生結果只限來源所屬部門，Admin、Team Leader、系統管理者不得繞過；CSIT 內部資料另須符合 CSIT 的來源授權。未知部門、來源授權、刪除、過期版本或撤銷狀態一律拒絕。

權威契約已核對 CSIT DEV Ready source `7398157fd9e8508957ec8bef87dcdc4368d8cb6b` 的 SharedIdentityClaimsAdapter、SharedIdentitySessionValidator、SystemAuthorization、DocumentLibraryController 與 KmIntegration DTO；CSIT main 與此 DEV source 不相同。實際身分欄位為 `sub`、`account`、`department`、`csit_roles`、`security_version`、`authorization_version`、`data_access_level`。身分綁定仍採 `(iss, sub)` 與既有人工核准／Local Grants；不得自動新增授權。

目前 CSIT 投遞 DTO 沒有足夠的來源文件 ACL、明確共享核准及部門授權／撤銷契約。`ResourceGrant` 僅為 KM 內部授權投影，不是新增 CSIT wire field；不得把索引 payload 或分析輸出的 department 當成來源 ACL。KM 自有 Client 對既有 session-status 機制的使用權限亦未確認，不得借用 CSIT Client 認證。來源 adapter 尚未完成前，候選版知識入口維持 fail-closed；未適配的 SQL／圖譜／匯出／全域聊天／附件與 WebSocket 入口拒絕。

檢索、Chunk、引用與送入 LLM 前皆須檢查同一份來源授權；向量搜尋限制在已授權的文件版本，再對回傳結果重驗。快取及工作結果保存完整來源依賴與身分版本，取回時重驗；不把客戶端舊對話、未授權數值來源或附件當成可直接送入模型的內容。此處是候選實作及安全標準，不能解讀為真實 CSIT 功能已驗收。

沿用 Collection Registry 統一入庫／檢索／換版／刪除設定，隔離 DEV 禁止舊正式 Collection fallback。新跨系統 Job ID 保留種類前綴，加入可配置環境 namespace 與 UUID；既有 ID、Completed 紀錄及冪等鍵不改寫。DEV Ready 必須執行既有專區 pytest 回歸，回歸失敗禁止部署；不能只以新單元測試或登入 Smoke 通過宣稱本功能 Ready。Public Repository 發布限制持續生效，本次不 Push。
