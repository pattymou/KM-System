> **2026-11-30 接手適用聲明：** 下方內容是歷史交接／操作紀錄，不構成目前 Runtime 狀態或操作授權。歷史「KM DEV」不等於接手 Phase 5 的獨立 KM DEV；目前已完成獨立 Workspace 與僅合成資料 Phase 5 DEV Runtime；不代表正式資料還原或正式部署獲准。開始操作前先讀 [KM 開發管理權威規範](docs/governance/KM_DEVELOPMENT_GOVERNANCE.md) 與 [固定接手階段](docs/governance/KM_HANDOVER_ROADMAP.md)，核對當次任務身分及授權。舊 Compose／sandbox 指令不得直接用於既有或共用環境；現況未重驗標 STALE，有矛盾證據標 MISMATCH。

## 2026-12-02：KM-System Private 去敏接管（目前適用）

Owner 已核准原始完整 Git 歷史留本機、新倉採去敏歷史與 SHA 對照，並實際以 pattymou 完成官方裝置授權。已建立 `https://github.com/pattymou/KM-System` 且實查 Private／Owner admin；沒有複製 CSIT Token／SSH 私鑰。原始 bundle 0400、受控目錄0700且校驗通過，原始159個 refs 另留 refs/original-history/，原物件、原作者與時間皆完整保留。去敏的1211個提交逐一核對 parent 順序／作者／時間，保留空提交與合併關係；對照在 docs/governance/KM_GIT_SHA_MAP.json，不以 squash 抹去歷史。

Workspace 原為 linked worktree，為避免連動原共用庫，已只將 Git 管理資訊隔離至獨立 gitdir，原共用庫159個 refs與原 origin已恢復，原 linked 管理資料一併受控保全；沒有重新 Clone 或搬動 Workspace。目前 patty/first-task 指向去敏來源，main 為接管基線，舊 main 以 archive/anderson/main 保留。origin 與私有 DEV Ready remote 契約改新倉，anderson-public 只讀且 push URL 禁用。必要的 pre-push 保護拒絕原始未去敏提交與封存 refs，禁止 mirror 或 no-verify；掃描例外僅為兩項精確誤報。AGENTS.md／GEMINI.md 引用同一權威規範，Antigravity 依既有入口接續，不增加另一套設定。

只改鑑權常值為環境／Secret 參照，並從去敏歷史排除正式 Runtime outputs、data、內部人工作報表；原始內容仍在本機封存。一般掃描原先兩項候選經覆核：image SHA 及空 Token 後的另一個環境欄位名稱皆為誤報；補充低熵檢查找到的 Neo4j 鑑權常值才是真正需去敏項目。去敏匯出完整歷史、Commit／Tag 訊息、物件／封裝及移除路徑已檢查，修改的 Python 通過語法驗證，不執行應用或完整功能測試。舊值是否仍有效 UNKNOWN，未使用或連正式 DB；本輪工具曾誤顯示，已列既有風險登錄待 Owner 後續處理，不擅自輪替正式帳密。

Runtime 仍為原始370f2af64edcb65727067a8dd15106266bff7a38，去敏新 SHA 未 Build／部署、未標示已部署。本地原 DEV Ready Tag 轉受控原史保存；新倉 runtime-evidence-20261202013127-370f2af6 僅關聯原 Runtime 驗收與去敏來源，不冒稱新 SHA Dev Ready。確認只有 Stub 具有兩個 Workspace bind，五個去敏入口與該掛載不相交，Runtime檔案不受 checkout 影響；本輪不修改既有容器、DB、正式環境、3030或 Anderson GitHub Repo。新倉 Actions 在歷史匯入期間停用，不觸發任何遠端部署。最終 Push／Private／遠端 SHA／Tag 對帳以實際 GitHub refs 與受控 acceptance 收據為準；本記憶記錄政策與已驗證遷移事實，不以文字替代遠端查詢。

## 2026-12-02：GitHub 版控接管準備（歷史阻擋，已由本次核准接續）

本次核對 spark-7546、既有 KM Workspace、patty/first-task 與 Runtime 基準 370f2af64edcb65727067a8dd15106266bff7a38 全部相符，起始乾淨。Owner 核准建立 Private `pattymou/KM-System`，保留原 PUBLIC 倉，不 Clone／搬 Workspace／部署。CSIT GitHub 唯讀實查為 main＋任務分支、lightweight dev-ready 時間戳 tag；其 visibility 為 PUBLIC、未查到 branch protection 或 rulesets，不把此狀態套用到 KM（KM 必須 Private）。

完整原始可達歷史為 1210 commits、4241 blobs、4786 trees、2 annotated tag objects，158 refs；原始 refs 及成果保留本機、不重寫。Gitleaks 官方校驗版本完成全歷史、Commit／Tag 訊息及 1828 個封裝內文項目掃描。2 個一般掃描命中：1 個是 image SHA 的誤報，另 1 個是非目前分支的歷史鑑權候選；未使用或輸出值。補充低熵檢查確認目前 src/main.py 及歷史 Compose／設定／啟動腳本有同一硬編碼 Neo4j 鑑權值，是否仍有效 UNKNOWN，不連正式 DB 驗證；目前 Runtime Commit 的祖先因此不能直接推送。歷史另有內部人工作報表及 Runtime outputs 需排除；沒有查到 SQLite／PostgreSQL dump／Redis snapshot 的二進位 magic，但不把這一點當成所有資料皆安全的保證。去敏原始掃描與遮蔽報告保存在 Git 外受控驗收目錄，Git 只記分類。

主機原有 GitHub CLI 身分為 kyocarlos，對 pattymou/CSIT-System 只有 pull，無法用該身分建立 pattymou 個人 Repository；已啟動官方裝置登入，待 Owner 以正確帳號完成，沒有複製 CSIT Token／SSH 私鑰。目標 Repo 尚未建立或確認 Private；目前 origin 與 DEV Ready remote 契約都保持原值，不先切到不存在的倉。另已集中詢問 Owner 是否核准「新倉去敏歷史＋舊新 SHA 對照、完整原始歷史留本機、Runtime 不變」；未回答不視為核准，暫不 Push。

依 CSIT 同一命名方式建立本地 DEV Ready Tag `dev-ready-20261202013127-370f2af6`，精確指向 370f2af64edcb65727067a8dd15106266bff7a38，來源是既有 PASS 的 Runtime 驗收與 Build 時間戳，不把管理文件的新 HEAD 標為已部署；Tag 尚未上傳。原 Runtime source／image／container identity、啟動時間與 restart count 已保存前快照，收尾須唯讀比對。這次只提交既有治理／記憶，不做功能測試、Build 或部署；Runtime 未改動。若後續完成登入與歷史處置，先確認新倉 Private 並防止匯入歷史 workflow 自動觸發部署，再推送合格 refs、對帳 GitHub SHA／Tag、更新 origin 與 DEV Ready 契約；舊公開 Remote 僅保留讀取且禁止 Push。全程不修改 CSIT 或原 PUBLIC Repository。

## 2026-12-02：Owner 核准沿用共用 LLM（目前適用）

本次基準 7a0642b10bc691d49a51fb185d718300d5972dbd；Owner 明確核准隔離 DEV 沿用 Anderson 既有 Gateway、生成式模型與受控唯讀 API Key，不再要求獨立 Key 或 Anderson 再確認。此授權取代下段「尚缺模型授權」的舊阻礙，但只放行指定 Worker 的精確模型目的地；不授權修改 Gateway、正式 KM／DB、CSIT Production 或 3030，也不擴大其他服務出站。

沿用既有 doclib_llm／語意 mapper／設備 evidence 聚合／outbox Callback；只增加 DEV 的精確出站及既有 Secret 唯讀 mount、模型範圍檢核與本地推論限制。並行 1、單次逾時 60 秒、單次最多 4096 輸出 tokens、單次輸入 20000 字元、每日 UTC 最多 12 次／100000 輸入字元；嘗試前計次，跨執行緒與程序鎖、重啟不歸零，紀錄損毀拒絕推論，失敗也計次。禁止未核准備援／Vision／正式 Queue；所有 DB、Volume、文件及佇列維持 DEV 專用。這些是本地限制，既有 Key 與 Gateway／算力／總配額仍共用，不能宣稱完全資源隔離；沒有查改 Gateway 管理設定。

實際部署後，原合成 PDF 的既有正常化文字與 SHA 核對通過；在真正 Worker namespace 使用原語意 mapper 呼叫核定 Gateway，單次推論成功產出 summary、19 個原文 keywords、7 筆有原文佐證的 specifications（含頻率、溫度、濕度、功率、校驗週期）。沒有模板／Stub 替代，沒有重新解析或覆寫已完成工作。另查明原 V1／V2 builder 將 title 固定為 null，已補現有欄位的最小抽取與傳遞：只接受原文標題，正規化空白及 PDF／Markdown 括號 escape，不從檔名猜測、不增 API 欄位。第二次真實候選驗證因括號 escape 比對而失敗，保留原始證據並補回歸；修正後第三次實際推論通過，title、summary、19 個 keywords、7 筆 specifications 與 V2 wire schema 都 PASS。本輪總共 3 次小量推論，含失敗驗證均計入同一持久化用量上限。最後以受測程式檔案 SHA 與實際部署逐檔比對，不重複推論。受控 proof 與本地用量紀錄均在 Git 外，Secret 內容未輸出或複製。

完整 Callback／設備跨文件聚合仍 UNVERIFIED：唯一既有事件已 Completed，同事件重投遞只會回傳原 kmJobId，同 source version 的新事件會被 CANONICAL_JOB_EXISTS 拒絕；不得直接改寫終態或偽造新的 CSIT job。起始沒有設備聚合 request；收尾快照已收到 CSIT 一筆真實單檔 manifest（原合成設備），既有 Worker 已完成聚合／Callback，結果為 0 筆規格且有缺少可用技術內容警告，DEV outbox 共 3 筆 Delivered、0 Pending。這引用的是舊 Completed 空語意結果，不可列為新模型 E2E PASS。沿用該真實 manifest，將本輪真正產生且已驗證 wire schema 的語意結果僅在測試程序記憶體交給原 analyze／V2JobMetadataSource，單檔聚合函式實測產出 14 筆規格、6 筆 evidence；沒有修改 DB 終態、捏造關聯或發送新 Callback，也不稱為跨文件或佇列全流程 PASS。需要 CSIT Agent 用既有合成設備／文件的正常 DEV 流程產生可追溯新版本與新合法工作，投遞 v2/document-jobs 並核對真實 Completed.result 及 callback；至少兩份已成功分析的授權合成附件就緒後，由 CSIT 產生 manifestHash／analysisResultId 並投遞 v1/equipment-aggregate-analyses，核對 v2/equipment-aggregate-analyses/status 與畫面。KM 不借用 CSIT 自持 inbound Secret，也沒有可建立 CSIT 業務工作／manifest 的服務權限，因此不能在本端代造；不要將模型直接回覆算成 Callback 或跨文件 E2E PASS。入口維持原網域 28443，CSIT Base URL 與所有 OIDC URI 不變；Internal Workspace 入口切換應在本人登入與雙方聯測通過後由 CSIT DEV 執行，不能修改 Production。

必要變更測試為 unified_dev 26 與 LLM retry／technical extraction／原文標題及 V1／V2 欄位回歸 20，共 46 PASS；只重驗受影響範圍，其他有效證據沿用。後續實際語意結果／設備 manifest／Callback 與最終 image／SHA、既有服務指紋由 Git 外受控驗收結果對帳。起始 DEV 只有一筆已完成合成文件工作，沒有已投遞的設備聚合 manifest；不得自行猜測 CSIT apparatus／analysisResultId／manifestHash，不能重設已完成工作或偽造上游權威關聯。若未取得合法投遞與 Callback 對帳，必須維持聯測待驗，不以直接模型回覆或空聚合宣稱完整 E2E PASS。

## 2026-12-02：OIDC 啟用與剩餘語意／設備功能（歷史，模型授權已由上段取代）

本次主機／Workspace／DEV Runtime 與 1593dea070c83aa04d02b8174d9f04bd74b0e09b 相符，起始乾淨。Owner 提供 CSIT Runtime 7398157fd9e8508957ec8bef87dcdc4368d8cb6b、832/832 及真實 PDF 投遞／下載／解析／向量化／Completed Callback 已成功，沿用該上游成果，不重跑。3030 不操作，既有 Secret 不重新產生／交付。

真實 Authorization Code＋PKCE S256 授權請求經核定 LAN／嚴格 TLS 已 HTTP 302 轉往 Shared Identity /account/login，確認指定 Client／Redirect 不再被拒絕。啟用 OIDC 並增加限核准 issuer／client／redirect／logout／Secret file 的 DEV Gate；release 保存 oidc_enabled，Smoke 依實際版本判斷，回復舊版時不把新狀態套在舊版。既有私有 handler 的管理列表、核准及首次驗證路由補 canonical alias，沿用同一受保護 handler，不改權限判斷、不自動綁定或授予 grant。瀏覽器驗證 Local Login／既有 dev grant／匿名管理拒絕／管理者列表，以及 /oidc/logout 回到 /signed-out 後資料面與 Control API 均 401，並真實轉往 IdP 登入畫面；互動式登入後的 code exchange／本人身分綁定／Local grants 與登出仍須 Owner 在既有 DEV Profile 操作一次，不索取帳密。合成測試不冒充本人實際登入。

既有語意抽取仍由 doclib_llm＋原語意 mapper 處理；目前受控 DEV 設定沒有核准的生成式端點、model ID 或 credential 參照，也無核准紀錄。已重用的 CPU embedding 不能生成 title／summary／keywords／specifications，不以模板或假內容填欄位，不借正式 LLM Gateway、不下載／部署生成式模型。唯一模型阻礙是取得可驗證已核准的 DEV 生成式模型接入資料及使用配額（現有資源的 endpoint／model／Secret 受控參照／網路與算力範圍）；未取得前語意分析與真實語意 Callback 保留 BLOCKED。

設備綜合 API／Worker 開關已啟用，沿用原 request／manifest／聚合／outbox／callback 實作，不重新設計。其資料源為既有 Completed.result 的技術證據；現在單檔語意內容為空，不能宣稱產出有效規格／真實綜合結果。不得自行猜測設備與文件關聯或重建 CSIT 權威 manifest；模型接入後由 CSIT 重送原授權合成 manifest 聯測即可，不重新盤點或手工篡改成功狀態。未將空聚合當成驗收 PASS。

本次受影響套件為 control_v1 30、dev_ready 32、unified_dev 19，共 81 PASS；未受影響的 recovery 67、dev_prep 26、phase7 6 共 99 沿用。最終 Build／Commit／DEV Ready／Smoke 與 Web／入口／Worker SHA 以私有本次驗收結果對帳，Worker 使用同一 image 更新並保留所有既有已完成工作／資料 Volume，未重新處理已完成 PDF。正式系統、正式 DB、CSIT Production 不變，無 Push／Merge。整體 PARTIAL：OIDC 啟用與功能開關交付，不把缺模型的項目標 PASS。

## 2026-12-01：統一 DEV 最終整合接續（28443 固定，真實 E2E 尚未通過）

本次核對基準 Runtime d097e54e2c9d6f8f413043e4257751b4c565d276、主機／Workspace／隔離環境相符。無完整 3030 釋出與來源限制新證據，保持舊入口及 DA40／TEST 不動，聯測固定既有網域 28443，不再準備切換到 3030、不申請新域名。既有 Secret 與真實 M2M PASS 證據沿用，不重新交付或產生 Secret。

已從 Anderson 既有 Worker 的模型 cache 選取完整 all-MiniLM-L6-v2 快照，只複製 JSON／詞表／safetensors 模型至獨立 DEV 受控目錄，來源與副本 SHA256 逐檔相符，不下載、不複製正式文件／資料／認證。既有 DEV image 在臨時容器（無網路、CPU 0.5、RAM 1 GiB、GPU 0、唯讀模型）使用原 V2Parser 真實解析合成 Markdown，並實際 CPU 向量化為 384 維，PASS；不是 Stub。臨時容器已移除，原 Worker／模型來源未改。

沿用原 Integration Worker／VectorStore，只增加 DEV 設定 adapter：驗證專用 DB／Qdrant／collection、選取本機唯讀模型，傳入現有 DEV API Key，不再落入原 VectorStore 不帶 API Key 的預設。原 parser／embedding／pipeline／callback 邏輯不重寫。Worker Compose 指向同版 DEV image，CPU 0.5／1 GiB，專用資料 Volume、唯讀模型與既有 Secret、精確 CSIT DEV 出站，不發布 Port、不接正式 Queue／LLM／GPU。舊私有 VectorStore 建構子使用非空預設模型，已以明確 model_name 參數指定核准離線模型，並取實際維度建立 DEV collection；先前離線載入錯誤的 Worker 已保留日誌並移除失敗容器（資料 Volume 保留），不以短暫 running 宣稱 Ready。常駐啟動、模型 ready marker、source SHA 與正式隔離的實際結果以受控驗收索引記錄；不可僅以 Compose 存在宣稱成功。

首輪候選因舊私有 binding decorator 重複 router prefix 而被新增 Smoke 擋下，服務已回復健康上版；又發現舊版回復誤用新版路由測試。已補唯一原受保護 handler 的 canonical alias，不更改其身分驗證；依 release feature flag 選擇 Smoke，避免把新需求套在舊版；私有 handler 的隔離 TestClient 已證實 200／200／401。另修正 Playwright APIRequestContext 不使用 Chromium 私有 DNS 映射的差異，改用既有 browser fetch，保持嚴格 TLS，補回歸測試並先完成 recover 重驗。

OIDC Secret 放入既有 DEV 唯讀 Secret 掛載，設定固定為既有網域 28443 的 /oidc/callback、/signed-out；仍 disabled，直到 CSIT 修正 Client 註冊並驗證。補齊 /signed-out 與 /oidc/binding.html 的 DEV 代理／頁面路由；頁面可載入，但 binding API 仍須身分憑證，匿名保持 401，不放寬人工綁定／Local grants。

既有 Shared Identity /account/login 經核定 LAN 與嚴格 TLS 為 HTTP 200；CSIT Callback service root 為 404，不能推論 CSIT 工作台壞掉，也不能宣稱 CSIT 工作台正常。需 CSIT 端在既有實際工作台 URL 以同一 DEV 瀏覽器 Profile 驗證，僅映射 KM 域名到已核定 LAN IP，不改既有正常 Profile、系統 hosts／DNS 或 TLS 驗證。CSIT 必須修正既有 Client URI（不輪替 Secret）、以既有程式建立合成文件與設備、提供 ID／投遞事件及 Callback trace，並核對實際畫面結果。未知上游上傳／設備 API 不猜測；沿用其既有 DEV UI／測試入口。

Integration API 保留舊 v1 測試報告拒收；文庫 v1/v2 僅供核准 CSIT DEV Client／Audience／Scope／來源接受工作，CSIT 聯測必須自行建立且只投遞合成文件；真實登入、CSIT 上傳→KM 接收分析→結果回傳→CSIT 顯示整條 E2E 尚待雙方實測。不能以離線解析／M2M／單元 PASS 冒稱通過。新增變更測試與 DEV Ready Build／Commit／部署／Smoke 完成後以私有結果與 Runtime SHA 對帳，未受影響的 67 recovery＋26 dev_prep＋30 control 測試沿用既有證據，不無關重跑。正式 KM／DB／CSIT Production 不改，無 Push／Merge。

本次最終實測：Web／Ingress／Worker 同版、模型 ready marker 為 384、Worker 持續運行且 M2M strict PASS，文庫 v1/v2 已啟用，正式隔離／資源／掛載及 Local Login／公開登出／受保護綁定邊界 Smoke PASS。50 項受影響測試通過，129 項未受影響測試沿用；工作樹及最終 SHA 由最後部署核對。原 CSIT 工作台、真實 SID→KM 登入、CSIT 上傳→KM 分析→回呼→CSIT 顯示仍未取得雙方證據，整體 PARTIAL，不改標 PASS。

CSIT 最後一次配合：固定同一既有域名 28443；精確新增該獨立 Client 的 Redirect /oidc/callback、Post-logout /signed-out，保留既有 Secret、Scope 與原 CSIT 登入／Production。測試瀏覽器使用同一開發 Profile，保留原規則並只加 KM 名稱到核准 LAN 的映射。**瀏覽器 DNS 映射不適用後端**：CSIT 的 DEV 專用 Named HttpClient 亦須把該 hostname:28443 的 TCP 連線定向到核定 LAN（例如 SocketsHttpHandler.ConnectCallback，限 HTTP/1.1／2），Request URI／SNI／hostname 與憑證驗證保持原名，不用 IP URL 或跳過驗證，不改系統 DNS／hosts／公共 DNS。此為 DEV per-client 設定，不是新架構。核對現有 sender 使用標準文庫 v1/v2 路徑、callback 既有 v2 document-jobs/status、兩方向既有 Client／Audience／Scope；health 的 documentIntegrationEnabled 才代表文庫已啟用，舊 v1 integrationEnabled=false 不代表文庫停用。CSIT Agent 自動建立合成文件／設備與測試身分，提供 ID、版本、SHA、event／trace，不傳 Secret／Token；由既有 KM 綁定／Local grant 管理流程核准後驗實際 SSO，投遞並核對 Completed、真實解析／索引、Callback 2xx 及 CSIT 畫面，不得以 202 或 Stub 代替。之後以既有冪等／刪除契約清理本次合成資源，原有資料不刪。

## 2026-12-01：實際 DEV Secret 交付匯入（目前適用，3030 不動）

Owner 將實際密文放在 Workspace 根目錄，已立即移至 Git 外既有 0700 受控交付目錄、檔案 0600；確認未被 Git 追蹤。實測 2250 bytes 與 Owner 指定 SHA256 完全吻合，既有專用 age 金鑰解密及 JSON 解析成功。兩個核定 Client 的 Secret 個別寫入獨立 0600 檔，明文整包未落盤、未進 Git／日誌／對話；沒有交付／索取 CSIT 自持 inbound Secret。Issuer／Token endpoint／Client ID／grant／PKCE S256／client_secret_basic／Audience／全部必要 Scope 已核對。受控匯入收據及 Secret 檔參照保存在原交付目錄，不在公開文件列出值或位置。

使用真實 outbound Client 經核定 CSIT DEV LAN 與嚴格 TLS 取得 Token，既有 ClientCredentialsProvider 的 strict 驗證（簽章、Issuer、Audience、client_id、service marker、Scope、時效）PASS；Token 僅在程序記憶體，未持久化，未連正式 DB／Queue。這不是使用者互動式 OIDC 或 E2E PASS。

交付的互動式 Client Redirect／Post-logout 仍使用已取消的獨立域名與 28443，與目前核定入口及預定 3030 不符；不自行改 DNS、不繞過 URI 驗證、不啟用 OIDC。需 CSIT 修正既有 Client 的 URI allowlist，且 3030 完整釋出／存取邊界確認前不切換 Launcher。預定 Redirect 為既有 KM 域名 :3030/oidc/callback，Post-logout /signed-out；28443 可作暫時測試但也須精確註冊，不能混用。

Worker 已備妥實際 Secret 的受控 host/container 參照，pending 設定保持 disabled，CPU／離線模型、LLM／Vision 關閉；目前 Runtime 無模型快取，官方既有模型預設位置未找到所檢查的 safetensors 檔，仍須釘選相容安全模型 artifact、驗證依賴／最小權限及專用資料層後才可啟動，沒有任意下載／載入 pickle 或啟用正式 GPU／LLM。

延續上一輪四個 staged 候選修改，三個程式／測試檔與已通過 173 項測試及 provisional Build 的 candidate tree 位元組相同，依 Owner 不重跑要求沿用證據。只發布受原始／候選 SHA pin 保護的 OIDC helper 相容修正至既有 28443 DEV，使用共用 Gate／Build／Commit／deploy／verify 元件；仍 OIDC disabled、inbound-only、Worker 未啟動，不操作 3030。最終 Commit／Runtime、Health／Local Login／拒絕／隔離結果由共用私有 result.json 與本次收據核對；回復仍沿用可用上版，不自動 DB 還原。完整 SSO／Worker／真實 E2E 維持 Not Ready，不能以單元或 Token PASS 替代。正式服務／DB／CSIT Production／既有知識資料不變，無 Push／Merge。

## 2026-12-01：Secret 附件接續（等待實際檔案，未解密／匯入）

本次核對主機／Workspace、HEAD 055e0a17c79f521e4763e2b44c71d51f4d2e476e、四個 staged 檔及上一輪候選證據，全部保留。三個程式／測試檔與 3030-preparation.json 的候選 tree 位元組相同；沿用 173 項測試與 BUILD_ONLY_PASS，未重跑。既有 delivery age 金鑰公鑰指紋吻合核准收件人，私鑰 0600、目錄 0700；未輸出私鑰或 Secret。既有 Worker 草案之唯讀 Secret／拒絕自建缺失路徑、唯讀 rootfs、不發布 Port、禁止正式 Queue 靜態檢查通過，不等於 Worker Runtime PASS。

Owner 指定附件 km-dev-iso-secrets.json.age，預期 2250 bytes、SHA256 cab0ff7b180ba965d5af79a3d4f1148ea681afb4daedfe76e9812a32fb3697d3；這是提供的預期值，並非已實測。當次訊息無可讀附件路徑；限定查找附件／下載／受控 state／Workspace／暫存位置未找到該密文，只有先前 synthetic-delivery.age。不能把合成檔當正式交付，不能聲稱完整性已核對或 Secret 已匯入。需 Owner 重新附上密文檔，或提供現有受控絕對路徑，不需明文 Secret。

3030 完整釋出與存取邊界仍未確認，維持不停止／不切換；28443 Web／入口仍 healthy 且 SHA 為基準。沒有 Commit／部署、沒有啟用 OIDC／Worker，沒有正式 DB／CSIT Production 寫入或刪除資料。其餘候選及金鑰留待附件可讀後直接接續，無需重做已完成測試／Build。

## 2026-12-01：3030 接管安全前置（BLOCKED，未切換）

Owner 表示 Anderson 可釋出 3030，但明確要求先確認包含 DA40／TEST 與依賴，仍有正式用途或未確認依賴不得強切。主機／Workspace／Repository／km-dev-isolated 核對相符，Before HEAD 055e0a17c79f521e4763e2b44c71d51f4d2e476e，起始乾淨。唯讀確認既有 kb-nginx 仍發布所有介面 3030，Control enabled_instances=test,da40，仍承接兩區登入／上傳／匯出／搜尋與七條 CSIT Integration 路由。當次沒有 established socket 不能證明無使用者或無自動呼叫端；沒有查個人資料或正式 DB。已集中詢問完整釋出與舊呼叫端處置範圍，確認前保留入口。

既有公開憑證仍有效，公開 SAN 只有原 KM 名稱；km-dev-da40-renew.timer 有排程及最近執行時間，HTTP ACME challenge 路由仍存在。未讀取續期服務的 Secret／私鑰／Token，也未觸發續期；不能據此冒稱已實際演練自動續期。未新申請網域或憑證。

現有受控交付目錄只有 synthetic-delivery.age，並非兩個 DEV Client Secret 交付包；指定附件／下載位置也未發現密文候選。已詢問受控密文與校驗／可信交付證據位置，不接受聊天明文，不假造或借用憑證。

安全前置：發現核准私有 Runtime OIDC helper 尚未支援 KM_OIDC_CLIENT_SECRET_FILE，而 Git 既有 helper 已有 file-first、0600、拒絕換行／遺失時不 fallback、client_secret_basic、TLS／Issuer／PKCE 檢查。既有七項 handoff 測試通過，兩版本 OIDCSettings 欄位一致。新增逐檔原始／候選 SHA pin 的受審 override，僅允許 OIDC helper；不改原核准來源包或其他私有授權模組，任一 SHA 漂移拒絕，另補負向測試。此為候選相容修正，不代表已部署或 SSO PASS。Worker 草案仍需 Secret／安全 Gate，未啟動。本次候選已通過 173 項離線測試（67＋26＋32＋6＋12＋30）與實際 provisional Build／Compose／來源／安全 Gate，證據存既有 DEV Ready state 的 3030-preparation.json；不等同 Runtime 或 SSO 驗收。唯讀彙總亦確認原 Control 仍有啟用帳號，未讀個人資料或寫入正式 DB。原 3030 與 28443 Runtime 維持原 SHA；四個候選檔案留在本地暫存區等待前置條件，未 Commit。

依本次「雙方認證及安全條件就緒後再 Commit／部署」條件，本次安全前置可測試與 Build，但完整釋出、交付包與 3030 存取邊界未釐清前不 Commit／部署／切換，不放寬登入或網路限制；28443 維持既有驗收與回復路徑。待切換核准後 CSIT 目標 Base URL 為原網域 :3030、Redirect /oidc/callback、KM Local Logout /oidc/logout、Post-logout /signed-out；RP-Initiated Logout 非本次前置。以上目前僅待對齊目標，不通知上游提前切換。正式 DB、原容器／Volume／資料、CSIT Production 與正式網路規則均不修改。

## 2026-12-01：統一 CSIT＋KM DEV（本次交付 PARTIAL）

Before SHA `249b4f2dda7303af007cdb0c43bfa1b5ab611c5e`，主機／Workspace／Repository／分支與 Web／入口 Runtime 已核對相符，起始乾淨。Owner 本次核准公司 LAN 的隔離 HTTPS、獨立 Integration API／Worker 及指定 CSIT DEV 出站；取代舊 Tailnet 必要性，但不授權正式網路、3030 KM、正式 DB／服務或公共 DNS 變更。真實位址、Client 設定、age 金鑰與證據一律放 Git 外受控位置。

沿用既有 OIDC／Integration／Phase 6 流程。新增 LAN 模式之精確 /32 來源 ACL，容器 namespace INPUT 與 Nginx 雙重限制；不以非 RFC1918 的公司網段推論外網不可達，不信任 X-Forwarded-For。CSIT DEV IdP 只以核定 hostname→IP 與 HTTPS Port 出站，仍預設 DROP；資料層／Stub 不開放 Port。Discovery 經 LAN 嚴格 TLS 實測成功，Issuer、端點、S256 與已公布 Scope 符合 Owner 指令。各 inbound v1/v2／metadata／deletion／aggregate API 既有規則已接受 km.ingestion.submit，未放寬 Scope；完整真實簽發 Token 的 client_id／principal_type／aud／scope 尚待端到端驗證。

在既有隔離 DEV PG 內建立獨立 integration metadata DB，五個既有 migration 實際成功；未改既有正式 DB 或 DEV 已存資料表。DEV Web 增掛既有 Integration API，反向代理保留標準 API 路徑；保持 enabled=false／doclib_enabled=false，僅可做公開 JWKS 驗證及拒絕測試，不接收工作、不消費正式 Queue。既有私有 Web 來源只有同名 Integration package 的 zones／入口檔且含資料區授權差異；部署前來源 Gate 正確拒絕覆蓋。改將 Git 候選樹的完整既有套件放入 km_dev_integration 獨立 namespace，以相對匯入沿用原實作，不混用版本、不覆蓋私有登入／資料區隔離；原檔仍納入 Runtime manifest 核對。Worker Compose 沿用既有 runtime，使用專用資料 Volume、核定映像、Secret 唯讀 mount 且禁止自動建立不存在 Secret 路徑；尚未啟動，不能標 Worker PASS。

保留 Local Login 與現有身分／帳密。OIDC 交易 Cookie 的公開 /oidc/ 路徑由代理轉送控制面，Redirect URI 以最終入口 /oidc/callback 登錄；沒有借用既有服務憑證或填入假 Secret，未啟用 OIDC。已產生僅 DEV Client Secret 加密交付用途之臨時 age 金鑰，私鑰 0600／目錄 0700，合成加解密回圈 PASS；與正式備份金鑰完全分離，沒有將私鑰提交或回報。

真實跨系統 E2E 暫受三項前置限制：KM outbound 與互動式 OIDC Client Secret 尚未經 age 交付；公司內網 DNS 尚需將固定入口名稱解析至核定 LAN 位址（本機 DNS 仍指公開位址，不改公共 DNS／hosts／特殊捷徑）；真實 CSIT Launcher、身分首次人工綁定及 KM Local grant 須實際驗證。CSIT Runtime SHA 與 831/831 為 Owner 提供的上游基準，本次不冒稱重跑 CSIT 測試或取得 CSIT 部署證據。安全可執行部分已完成：142 項測試（recovery 67＋dev_prep 26＋dev_ready 31＋phase7_csit_dev 6＋unified_dev 12）全 PASS，首輪共用 DEV Ready 實際 Build／Commit／部署成功（`089d756ae7f8daa43851d3e367632c13d82ba393`），Web／入口／API source SHA 與 Runtime manifest 對帳 PASS。嚴格 HTTPS 真實表單登入／登出後 401、七個 Integration API 的匿名與偽造 Token 合計 14 次 401、獨立 metadata health 200、IdP Discovery／JWKS、0 page error／0 非預期 failed request 均 PASS，已目視確認三張截圖。DEV Web 只可出站核定 IdP 7443，未開給 Web 的 Callback 7444 實測阻擋；五個既有正式目標仍阻擋。

未核准 DEV probe 經 Docker 發布埠與容器直接埠的 TLS／HTTP 均逾時，probe 已移除；Docker userland proxy 可能先完成 TCP 握手，不能只據 TCP connect 成功宣稱 ACL 被繞過。已核對 Nginx 實際 /32 allow／deny all 與 nginx -t，沒有改主機／正式防火牆。最終收尾文件仍用同一流程 Commit、部署並進行故障回復演練；精確最終 SHA 與回復結果由受控 result.json、rollback-rehearsal.json 及本次驗收索引對帳，不自我嵌入尚未產生的 Commit。Secret、原始設定與證據不進 Git，未 Push／Merge。

**判定：Local Login／inbound-only 的隔離 DEV Ready；統一 DEV／OIDC／Worker／真實 E2E Not Ready，Phase 7 PARTIAL。** 不能將上述 PASS 擴大為 SSO／真實 E2E 完成。Worker 已交付隔離 Compose 與 disabled 設定草案，完整既有程式已納入 DEV image，但未啟動／未完成 Worker Runtime 驗收；交付 Secret 後仍須依賴、最小權限與部署 Gate，不得直接把草案改 true 當成驗收。CSIT 專用入站 Client Secret 由 CSIT 自持，KM 不索取；KM 僅需要互動式與 outbound 兩個 Client Secret 的 age 加密交付。內部 DNS、CSIT 來源實際可達、Launcher、首次 `(iss, sub)` 人工綁定／Local grant 與合成文件全鏈路尚待雙方驗證。Phase 4 正式備份仍 PARTIAL／DR UNVERIFIED，不影響本次安全 DEV 前置。

## 2026-12-01：Phase 7 CSIT × KM DEV 整合（目前適用）

**Phase 7 PARTIAL；KM 端與隔離四庫 Stub E2E 全數 PASS；真實跨系統 CSIT DEV × 新隔離 KM DEV E2E BLOCKED。** Before SHA `7aa56e36e86b71c9ad1650eca3af6f06f60f853f`，Workspace／patty/first-task 起始乾淨；本次 Commit 與部署驗收由共用 `tools.km_dev_ready run` 執行並與外部 `result.json` 對帳，不在文件自我嵌入尚未產生的 SHA。

1. **既有資產與實作修正**：沿用 `src/csit_integration_v1`（v1 / v1.3 / v1.4 / v1.4.1 / Equipment Aggregate）與 `tools/csit_simulator`，不重寫既有架構。四份 canonical schema 與固定 CSIT commit 同步 PASS。修正 `tools/csit_simulator/km_local.py`（補 `20261117_csit_equipment_aggregate_analysis.sql`、`deletion_callback_scopes`、`equipment_aggregate_enabled`、`StaticAuth.headers(scopes=None)`）與 `drill.py` #17（對齊 `v2_pipeline.py` 對 v2 TestReport 換版之 `REPLACEMENT_NOT_SUPPORTED` 安全拒絕）；升級 `deploy/dev-isolated/csit_stub.py` 支援記憶體臨時 RS256 JWKS、`client_credentials`、scope 檢核、v1/v2 下載與全部 Callback 路由、Idempotency-Key 去重與 503/409 故障注入（100% 向下相容 Phase 5/6 測試）；新增 `tests/phase7_csit_dev`（6 PASS）與 `tools/phase7_stub_e2e.py`。
2. **Stub E2E 與真實跨系統 DEV E2E 分離判定**：
   - **Stub E2E（PASS）**：於完全獨立、無外網、零正式資源的臨時四庫隔離環境（PG 16 + TimescaleDB 2.17.2 + Qdrant 1.16.2 + Neo4j 2026.03.1，GPU 0、無正式 LLM）實測：`tests/csit_v1` + `tests/csit_simulator` 724 PASS、真實 Neo4j/TimescaleDB 寫入測試 15/15 PASS、`tools.csit_simulator.drill` 85/85 PASS、`tools.phase7_stub_e2e`（真實 HTTPS RS256 Shared Identity、401/403 拒簽、獨立 deletion scope token、設備跨文件綜合分析 7-key/11-key 嚴格契約、衝突偵測、未匹配文件排除、503 重試、409 `stale_manifest` 停止、四庫寫入與同步刪除歸零 `cleanupVerified=true`、v1 冪等不復活與 v2 410 直接拒絕）**32/32 PASS**。演練結束已全數銷毀臨時容器與網路，零殘留。
   - **真實跨系統 DEV E2E（BLOCKED）**：既有運作中之 `km-csit-integration-api`／`km-csit-v1-dev-worker-1` 掛接既有 DA40 資料層與正式 LLM Gateway，屬受保護既有服務且嚴禁借用其憑證或資料層；新隔離 `km-dev-isolated` 尚待 CSIT 端註冊獨立 DEV Client Credentials／Audience、配置獨立 KM DEV 目標位址與 Correlation Resolver，並獲授權配置受控出站白名單與獨立隔離 DEV Integration API／Worker 後再行雙方聯測。已集中交付最小且完整的 CSIT 端開發／設定配合指令（未在 KM Workspace 修改任何 CSIT 程式碼）。
3. **本機測試與 DEV 部署**：本機離線測試合計 126 PASS（recovery 67 + dev_prep 26 + dev_ready 27 + phase7_csit_dev 6，零 `ResourceWarning`），並透過 `tools.km_dev_ready run` 完成本地提交、DEV Web／Ingress 部署與嚴格 HTTPS Smoke Test；65 個受保護容器、帳密與合成資料狀態不變，無 Push／Merge／正式異動。

## 2026-12-01：Phase 6 自動 DEV Ready（歷史基準，DEV 自動化機制續用）

**Phase 6 PASS；KM DEV Ready 僅限既有合成資料隔離 DEV。** Before SHA `096aa36da8f6ee6c3284d35b177d728a83011da5`，Workspace／patty/first-task 起始乾淨。首輪完整部署 Commit `c08645732ec0b478037adbcb7722a8b601fd2f1c` 已實際成功，117 項測試（recovery 67、dev_prep 26、dev_ready 24）、真實 Build／安全 Gate／本地 Commit／部署／Health／嚴格 HTTPS 表單登入與登出／Runtime source manifest 與 API SHA 均 PASS。本段收尾文件也透過同一流程提交並部署；最終 SHA 以包含本段的提交與 Git 外 result.json／Runtime 對帳，不在文件內自我嵌入尚未產生的 SHA。

共用入口 `python3 -B -m tools.km_dev_ready run --message "任務說明" --files <全部本次變更>`，詳細使用及設定契約見既有測試發布政策。Codex／Gemini 入口仍指同一權威規範，每次完成開發必須使用此流程，不可僅 Commit 就宣稱 DEV Ready。功能修改須增加相關安全測試套件，核心三套件不可省略。此輪未變更業務功能。工作樹／主機／分支／Remote／Docker Engine／固定 Project 核對、跨工作樹單一鎖、完整私有來源 manifest、Compose profiles／掛載／資源／Port／認證 Gate、測試後來源防漂移與明確暫存檔案均會拒絕不符條件。首次實跑曾於部署前發現 Compose profile 未帶入，已修正共用命令並補兩項回歸測試，沒有放寬 Gate。收尾另補「有未完成 journal 且 Web 已停止」之恢復前置路徑；仍查靜態隔離邊界，恢復後必驗實際 PID 1 capability。新增 3 項回歸測試，最終套件合計 120 項（67＋26＋27），再次跑完整流程及真實故障回復。

**實際 Rollback PASS**：建置專用故障映像並僅替換 DEV Web，驗得容器 `exited`／exit 78；健康失敗自動回復先前可用 Web／入口映像與凍結設定，重驗 Health、登入／登出、API Commit、來源、資料／帳密及隔離後 PASS。不是 Mock 取代演練。journal 在異動前持久化，失敗後不能標 Ready；遇 SIGKILL／主機中斷須下次 recover／run 根據 journal 先恢復，不宣稱能在斷電當下復原。回復範圍是映像與部署設定，**不自動回復或降版資料庫**；本次 migration_mode=none，Schema 任務必須另核准相容策略。

只更新 DEV Web／獨立入口，資料層與 Stub 不重建；65 個受保護容器（58 個既有 KM 與 7 個 DEV 資料／Stub）指紋一致，既有登入帳密／設定檔雜湊與合成資料狀態不變。5 個既有正式目標 TCP 阻擋實測 PASS，不登入正式資料庫；維持 6 CPU／10 GiB 配置預算、GPU 0、Worker 0、不接正式 LLM／CSIT。瀏覽器以專用名稱映射連既有 Tailnet，TLS 1.3／憑證鏈與名稱嚴格驗證、匿名 401、登入成功、Secure／HttpOnly Cookie、登出後 401，0 page error／0 非預期 failed request；導頁取消另列。已目視確認登入、登入後首頁、登出拒絕頁截圖，首頁展示資料不可當成正式資料或完整業務回歸證據。

私有來源包維持原核准 Runtime 保全基準加 Git 候選變更；source manifest、dependency image ID、Git tree／Commit 與實際 image／container／API identity 皆留 Git 外 0700／0600 受控證據，不偽稱全部程式來自 PUBLIC main。私有來源衝突或依賴變動會拒絕自動覆蓋，須先審查更新基準。Secret／環境設定／登入資料未提交；工作僅本地 Commit，無 Push／Merge。Owner 回報 Windows 專用捷徑已完成，本次不新增 Windows 遠端權限，瀏覽器驗證在本主機模擬相同專用解析方式，不冒稱新執行 ATP 跨機測試。

Phase 4 正式備份仍 PARTIAL／DR UNVERIFIED，NAS、獨立金鑰保管、受保護執行身分及 Neo4j 窗口沿用原待決事項，不阻擋合成 DEV；正式資料還原與正式部署未核准。正式 KM、CSIT Production、正式 DB、既有 Firewall／DNS／TLS 信任未修改。不進 Phase 7，不宣稱 CSIT × KM E2E 或正式部署 Ready。固定 DEV 網址沿用受控入口交付，不重建 DEV。


## 2026-12-01：固定私有 HTTPS 入口（目前適用）

Before SHA a3689532fdd156a0fef755022d521664c1898d38，patty/first-task，起始乾淨；本次 Commit 以包含本段提交識別。Owner 暫不啟用 Tailscale Serve、不建立 Windows 遠端權限，要求沿用既有 Tailnet／TLS，不公開 Internet、不改 Firewall／正式服務。**獨立私有 HTTPS 伺服器已啟動；ATP／Owner 自行跨機驗收，未測項目不標 PASS。** 原合成資料 DEV 基準維持，無 Push／Merge。

已建立 deploy/dev-isolated/ingress，獨立 nginx Project／容器；HTTPS 28443 僅綁既有 Tailscale IP，HTTP 28081 僅同機。沿用既有有效 KM 憑證／唯讀目錄，不讀出私鑰；既有憑證輪替由容器內 watcher 只 reload 自身 nginx，不動正式 nginx。代理至 Web 的 TLS／hostname／公開憑證驗證開啟，不用 insecure bypass。沿用 namespace guard 僅允許 dev_web，主程序移除 NET_ADMIN，正式五目標與 Stub TCP 阻擋；無新 DB／Stub Port。資源 0.15 CPU／96 MiB。固定 callback 只修改受控 DEV Web 公開 origin 並重載該容器，沒有重新 Build Web 或建立資料服務。

既有憑證網域的公共 DNS 指公開 IP，而私有入口只聽 Tailnet IP。不能直接用 IP URL 再忽略 hostname 警告。採 Edge／Chrome 專用使用者設定與桌面捷徑，只在該設定使用 host-resolver-rules 將憑證名稱映射既有 Tailscale IP；不改系統 hosts／DNS／TLS 信任、不裝工具／匯入 CA、不需管理者或每次 SSH Tunnel。通用 PowerShell 輔助檔參數化且先測既有 Tailnet 路徑，無路徑就停止，不創建路由或 ACL。Owner 可在內建 PowerShell 互動建立捷徑，不要求更改 ExecutionPolicy。腳本未在 ATP 實跑，不標 Windows PASS。

驗證：26 項 DEV／入口單元測試 PASS、nginx -t、curl 嚴格憑證鏈與 hostname；Chromium 使用相同名稱映射、ignoreHTTPSErrors=false，連到 Tailscale 私有 IP，固定網域登入／一次性 callback／DEV 身分／登出後 401、page error 0、非預期 failed request 0（導頁取消另列）。曾定位 Chromium 將已登出頁從快取顯示 200，但 Cookie 已清且 API 401，已在代理加 no-store／移除 ETag 與 Last-Modified，再以真實瀏覽器重驗；沒有降低認證標準。此為 DGX 端實際私有介面測試，不代表 ATP 或 Owner 電腦已實測。

Tailscale Serve 工具起初回覆未啟用且需管理者登入；Owner 明確拒絕後已取消等待行程，Serve 設定仍空，無 Funnel。ATP 名稱不可由 DGX 解析、現有 SSH Config 無可用別名、Owner 瀏覽器 connector 無連線；不再要求新增權限，Owner 自行開網址驗收。若 ATP 無既有 Tailnet 路徑，需 Owner 確認／登入既有 Tailscale，不能在不擴權下憑空建立路徑；不假定 ATP 必定可達。實際網址、節點位址、憑證與 DEV 認證路徑只在私有證據／受控回報，不入公開 Git。帳號沿用 km-dev-owner，密碼在原 0600 私有檔，不顯示或送往其他系統。

入口 image revision／nginx config／guard／watcher 實際 SHA 與本地提交核對；Web 程式 image revision 保持原 Runtime 基準，不偽稱業務來源改版。正式 58 個 KM 容器及原 DEV 資料／Stub 服務指紋維持，只有本次必要 DEV Web origin 重載與新入口變更。後續若 Web IP 改變，受控重建代理重新解析白名單與 upstream；不永久設定 Container IP。最新精確結果見既有 Phase 5 文件及私有索引。

## 2026-12-01：Owner 簡化決議與獨立 DEV 實作（合成資料 Runtime 基準）

Before SHA 2d113027ff8e111aee793b41b06da51bc7995103，patty/first-task，起始工作樹乾淨；Commit SHA 以包含本段的本地提交識別。Owner 核准 Phase 4／5 在隔離下並行：**Phase 4 PARTIAL；Phase 5 僅合成資料 DEV PASS／Ready；正式資料還原 Not Ready；正式部署未核准；DR UNVERIFIED。** 沿用既有證據／Compose／工具，不重做完整盤點，不進 Phase 6／7，無 Push／Merge。

實際 Build／啟動八個 km-dev-isolated 容器；兩 Worker profile 未啟動。全配置 6 CPU／10 GiB、GPU 0、Disk 20 GiB 初期預算（非硬配額），目前八服務上限 5.25 CPU／8.5 GiB。乾淨 Python base 只從既有本地 image 重用依賴，不帶入原 /app、資料或設定；受控來源包採已保全正式 Runtime 登入基線，Web SHA 與 Phase 3 證據一致，必要通用模組沿用 Workspace，來源包只保留私有區。採既有 Control Auth、獨立 signing key／DEV 帳號／grant，程序只接受 dev；Control Auth 自身 SQLite 與三個 DEV SQL 庫均獨立，不接正式 km_control。

匿名 chat／me 401、DEV 登入／資料區／me 200、登出 401 實際瀏覽器通過；現有 Node Playwright／Firefox 執行 Webwright 工作契約，三張截圖已目視檢查，0 page error／failed request。Web HTTPS 127.0.0.1:28080、Stub HTTP 127.0.0.1:28765；DEV self-signed TLS、Secure Cookie 保留。資料網路 internal＋isolated gateway，Web／Stub 另有入口網路與固定 namespace egress guard，應用啟動後移除 NET_ADMIN／SETPCAP bounding capability。對五個正式目標的 TCP 實測全阻擋，沒有登入／DB 請求／寫入；不改正式或主機 Firewall。後續 DEV 服務 IP 變更須受控重建 Web／Stub 重新解析白名單並重驗，不以 Container IP 作永久設定。

合成 Smoke 七組通過：PG 控制、報告、Timescale extension／hypertable／數值、Qdrant Key 401＋向量查詢、Neo4j graph、Redis namespace、CSIT Stub 下載／callback；修正 Stub 既有 fixture 掛載／預設路徑不一致，未降低驗收。85 項單元測試（recovery 67＋dev_prep 18）通過。LLM／GPU／正式 Gateway／Workers 不接入，不代表完整業務回歸或雙方 E2E PASS。Runtime source Commit／image identity／私有 source manifest SHA 另核對，不把私有 Runtime 差異冒稱公開 main 內容。

備份安全根因：舊 controlled_policy 同帳號可改 policy 與 config pin，O_APPEND 不是真正權限控制。現改為固定 root 信任錨綁 policy／pin／scope／UID／audit，執行者不得改檔或父目錄、稽核須核心 append-only 且管理身分不同；可寫 Docker socket 的執行者拒絕。當前會話屬 Docker 管理者，不可充當正式備份執行身分。正式信任／稽核與無 Docker／sudo 專用身分尚未配置，沒有自行提權或偽稱確認隔離。另無有效核准 age 公開收件人／獨立私鑰保管證據及 KM 專用 NAS 認證，所以本機正式 dump／Snapshot／NAS KM_Backup 均 NOT_RUN；未借其他系統掛載、未在正式主機存正式私鑰。Neo4j 停機另排，不阻擋 DEV。

CSIT 為唯一原始文件／業務權威，KM 不建第二套長期原件庫；正式攝入／暫存兩根目錄有限觀測為零檔，未推論全系統無重複、未刪原件。正式備份只納處理結果／必要控制／不可重建外部技術資訊與程式部署設定，排除 CSIT 原件副本、壓測、歷史 CI／非必要實驗。乾淨去敏新 Private Repo 為 Owner 核定方向，舊 Git 歷史加密保全待核准金鑰；沒有改 PUBLIC 設定或上傳公司來源。Test Qdrant 內網化沿用 APP-01 現成方案，既有容器未重建，P0 候選續列管。

Owner 最少需提供／安排：核准 age 收件人與獨立保管管道；KM_Backup 精確 NAS 共享／KM 專用最小權限認證；由平台管理者一次配置不具 Docker／sudo 權限的備份身分與 root 信任／append-only 稽核（不需 Owner 安裝工具或逐次簽章）。Neo4j 維護窗另案。DEV 登入資料存私有 0600 檔，未在公開文件或回報顯示密碼。最新驗收／SSH tunnel 見既有 Phase 5 文件；Roadmap 與治理決議已更新，無新增大型管理文件。


## 2026-11-30：備份授權簡化（`controlled_policy` 替代控制）（歷史檢查點）

Before SHA `3a852ba07e13b42d525e60403ee523395b7058bd`；Commit SHA 由包含本段的本地提交識別。依 Owner 決議移除個人電腦工具安裝與每次手動離線 Ed25519 簽章摩擦，在 `tools/km_recovery/core.py` 新增 **`controlled_policy` 受控政策授權模式**（完整保留既有 `ed25519_signed` 模式與全部容量／負載／來源識別／Qdrant `source_snapshot`／Neo4j 離線／10 項還原隔離 Gate）：以 `0600` policy SHA 鎖定、無循環 `config_scope_sha256`、`allowed_hostname`／`allowed_uid`／環境識別綁定、`allowed_resource_ids` 白名單、最長 365 天審閱效期與 `O_APPEND 0600` JSONL 稽核日誌取代每次手動簽章；新增去敏範本 `config/recovery/policy.example.json`。驗證：`tests/recovery` **64 PASS**、`tests/dev_prep` **14 PASS**（合計 78 PASS）、39 正式容器指紋 100% 一致、0 敏感命中。Phase 4 維持 PARTIAL、DR UNVERIFIED、KM DEV Not Ready；人工前置收斂為解密金鑰獨立保管位置、KM 專用 NAS 位置與 Neo4j 維護窗口三項，無 Push／Merge／正式異動。

## 2026-11-30：Owner 核准決議（APP-01 至 APP-07）接續執行（歷史檢查點）

最終判定：**Phase 4 PARTIAL；Phase 5 本地準備 PASS／Runtime 實作 BLOCKED；Disaster Recovery UNVERIFIED；KM DEV Not Ready；P0-01 維持 P0 候選。** Before SHA `85c332654ac8044d29c130e0564e48d7df3f2cf2`，Commit SHA 由包含本段的本地提交識別並於最終回報提供；Gemini／Antigravity 已實機讀取並載入 `GEMINI.md`、`AGENTS.md` 與共同權威規範；39 個正式容器前後指紋 100% 一致，無 Push／Merge／正式部署／正式服務異動。

1. **APP-01（Test Qdrant P0-01）**：盤點 8 個測試／輔助呼叫端（5 個經內網直連、3 個經 `host.docker.internal:6335` 連線，8 個均無 API Key；正式 DA40 與非 KM 系統零依賴）。產出兩階段最小影響方案（方案 1 內網化或方案 2 綁定 `127.0.0.1`＋Docker bridge gateway；第二階段同步啟用 API Key）與 Rollback 計畫；因須重建既有容器且未獲上游 Firewall／NAT 證據，未擅自執行，維持 P0 候選。
2. **APP-02（情境 B 與容量 Gate 修正）**：核定正式核心優先（排除 `km_load_seed`、歷史 CI、非必要實驗與非 KM），本機 7 份、異地 7D／4W／12M 初期政策、RPO 24h、RTO 4h／8h 規劃目標。修正 65 GiB 誤算為無重複計算之 **79–80 GiB**（`30 GiB + 7~8 GiB Snapshot + 22 GiB 還原 + 20 GiB 單次最低保留`）；修補 `tools/km_recovery/core.py` 容量 Gate 並補測試（59 PASS）。
3. **APP-03（首次正式核心備份前置）**：唯讀實測正式 DA40 Qdrant `/cluster` 回傳 `disabled`（`single_node_verified`）；備妥受控私有備份草案、`PGSERVICEFILE` 最小權限範本與 Owner 可信獨立電腦一次完成之 Ed25519／age 金鑰建立及簽章操作包；未取得 Owner 離線簽章前絕不繞過 Gate，首次正式備份維持 BLOCKED。
4. **APP-04（Neo4j 授權唯讀盤點＋維護窗方案）**：以 `Access-Mode: READ` 補齊 Phase 2 兩實例缺漏（正式 DA40：6,335 nodes、22,502 rels、15 indexes、13 constraints；Test：1,170,050 壓測 nodes、1,170,000 rels、36 indexes、27 constraints；零密碼輸出或保存）。完成 6 依賴服務、10–15 分鐘低峰維護窗與同版 `2026.03.1` 離線 Runbook（含實測確認之 `--user 7474:7474 --entrypoint neo4j-admin` 與 `database_lock` 要點）；未獲實際窗口前不停止正式 Neo4j。
5. **APP-05（`km-restore-iso` 隔離還原實測）**：建立 `deploy/restore-isolated/docker-compose.restore.yml` 並依授權於共享 Docker Engine 啟動 4 容器隔離環境（`internal: true`、0 主機 Port、3 CPU／4 GiB RAM／0 GPU、本地快取映像零 pull），以合成資料完成 PG16、TimescaleDB 2.17.2、Qdrant 1.16.2（含 API Key 401 驗證與 Snapshot 上傳還原）、Neo4j 2026.03.1 離線 dump/load 與跨庫 `reconcile` CLI 全套 **PASS**，演練完已 `down -v` 清理零殘留；正式資料還原仍待 APP-03 完成（DR UNVERIFIED）。
6. **APP-06（私有版控與來源技術安全審查）**：交付 `docs/inventory/phase3/KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md`，將 27 項未見 Git（分 G1–G4 四組）、2 項 ACL 實驗差異、3 個敏感停止複製 `src/main.py` 與 15 排除部署檔完成技術安全分類，並提出 Private Repo 七大遷移評估；未變更原有 PUBLIC Repo 或上傳程式。
7. **APP-07（KM DEV 前置 Gate 核對）**：完成 Build Context、Port 零衝突、資源餘裕、CSIT Stub 實機 loopback HTTP 測試（14 PASS）與 SSH Tunnel 存取規劃；因 APP-03／05／06 必要前置未齊，嚴守安全 Gate 未提前建立 `km-dev-isolated`，不進 Phase 6。

## 2026-11-30：Phase 4 收尾暨 Phase 5 本地前置準備（歷史檢查點）

最終判定：**Phase 4 PARTIAL；災難復原 UNVERIFIED；Phase 5 本地準備 PASS；Phase 5 Runtime Readiness Not Ready（KM DEV Not Ready）；P0-01 保留 P0 候選（升級警示）。** Before SHA `852a0c6ce8a8f2bbf4358ace05ecea07a6bfbf14`，Commit SHA 由包含本段的本地提交識別並於最終回報提供；無 Push／Merge／正式部署／容器啟停／共享 Engine Build 或 Run。

1. **正式備份容量與執行條件（P4-CLOSEOUT-P5PREP）**：透過低負載唯讀 Docker 容量查詢取得全部 27/27 KM Volume 實測容量合計 ~33.06 GB（30.79 GiB）：正式核心（DA40＋Control）~7.47 GB、Test 實例 ~24.78 GB（含 Test Qdrant 單獨佔 18.92 GB，其中壓測 collection 320 萬點）、實驗與已停 CI ~0.81 GB；8 個 SQL 實例邏輯總量 ~1.85 GB。主機 3.7 TB NVMe 可用 ~1.1 TB、128 GiB RAM（可用 ~80.5 GiB）、20 CPU（load/CPU 0.286）、GPU 實測使用率 94%。本機無 KM 專用 NAS 或異地備份掛載，尚未建立 `.pg_service.conf`／`.pgpass`、Owner Ed25519 簽章公鑰 pin 與 KM 專用 age 金鑰對。情境 B（正式核心 ~10 GiB）單次＋還原僅需 ~65 GiB、23 份 ~230 GiB 空間充裕；情境 A（全量 ~35 GiB）單次＋還原 ~202 GiB，但本機存 23 份 (~805 GiB) 風險高，建議本機僅留 7 份＋異地存完整 23 份。Test Qdrant 已測 `/cluster` disabled（single-node）；正式 Qdrant 執行前須補測內部 `/cluster`。
2. **可執行備份與隔離還原方案**：已於 `docs/inventory/phase4/` 補齊 PG/Timescale（`pg_dump -Fc`＋`pg_dumpall --globals-only --no-role-passwords`＋Timescale pre/post restore）、Qdrant（需獨立 `source_snapshot` 授權）、Neo4j 2026.03.1 Community（維持 BLOCKED，不停正式服務，禁止複製運作中目錄或邏輯匯出充數；主機 `neo4j-admin` 為 2026.03.0 須改用同版容器於核准維護窗執行）、Git `bundle --all`＋Phase 3 allowlist、雙保管人 age 金鑰與 `km-restore-iso` 隔離還原配置。
3. **Phase 3 遺留缺件處理**：根目錄 `Dockerfile` 移除受 `.dockerignore` 排除的 `COPY data/ ./data/` 並改為 `RUN mkdir -p data logs`，4 筆 COPY 缺件全數安全修復；7 個缺 Dockerfile 確認全為外部副本脫離原 context（repo 與正式基線原檔皆存在）；2 項 UNKNOWN 確認歸屬本機 ACL 實驗分支 `feature/zone-acl-experiment-20261121`（`a4c5327d`）；27 項未見 Git（14 唯一內容）全涉業務邏輯差異，留私有保全不入公開 Git；4 候選 Compose 補證 7/8 無密鑰 healthcheck（Neo4j 建議改無密鑰檢查），實際可重建性維持 UNVERIFIED。
4. **Phase 5 KM DEV 本地前置**：交付 `deploy/dev-isolated/`（`km-dev-isolated` Compose 候選、DEV Secret 契約、合成測試資料、離線 CSIT Stub）、`tools/km_dev_prep/`（正式 DB／CSIT 連線阻擋、Worker `dev-workers-opt-in` Gate、Port 28000–28999 零衝突與 6 CPU／10 GiB RAM／0 GPU 預算檢查）與 `docs/inventory/phase5/KM_DEV_LOCAL_PREP.md`。驗證：`tools.km_dev_prep.validate` PASS、13 項 DEV 前置測試＋58 項 recovery 測試（合計 71 PASS）、隔離無 daemon socket 的 `docker compose config` 退出碼 0；未啟動任何 DEV 容器。
5. **P0 候選補證與集中核准**：補證 `/etc/ufw/ufw.conf` 為 `ENABLED=no`、`nftables` 為 `inactive`，確認 Test Qdrant 全介面無讀 Key 之區網／同網段暴露（外網路徑仍 UNKNOWN），未修改網路設定。全部待 Owner 決定項目集中整理於 `docs/inventory/phase4/KM_PHASE4_ACCEPTANCE.md`（**APP-01 至 APP-07**）。本次完成後停止，正式環境完全未修改。

## 2026-11-30：Phase 4 備份與還原（歷史檢查點）

最終判定：**Phase 4 PARTIAL；災難復原 UNVERIFIED；Phase 5 實際 Runtime Not Ready；KM DEV Not Ready。** 本次依使用者要求接續中斷成果，Before SHA bc2b88a51a1b07ba49530faa1d2933df802294e3，保留未提交工具、沿用 Phase 2／3 私有證據，不重新完整盤點。Commit SHA 由包含本段的本地提交識別，最終回報提供；無 Push／Merge／部署。本次完成後停止，不進 Phase 5。

已交付 tools/km_recovery 的 Preflight、預設 Dry Run、Ed25519 簽章／scope／manifest 授權、容量／負載／RAM／版本與隔離 Gate、低負載鎖定執行、age 串流加密、SHA／UTC 元件窗口／manifest、失敗保留舊備份、retention 只規劃、PG／Timescale／Qdrant／Neo4j 離線轉接器、安全檔案封裝及還原、離線 inventory／跨庫對帳。config/recovery 為不可直接執行的去敏模板，沒有正式 Secret／部署設定。globals 原始角色 SQL 不執行，僅驗 Owner 預置角色；Secret／TLS 另路受控保全，未讀取或備份。

驗證：獨立 unittest 58 項通過、0 失敗／錯誤／略過，ResourceWarning 視為錯誤；真實 age／tar 合成檔案加密、checksum、隔離目錄還原回圈通過。DB 命令只 Mock，不能宣稱實際 DB 還原或整體 DR。Python 3.12.3／age 1.3.1／cryptography 41.0.7，既有 lock 50.0.2 未重裝驗證。另對原有 39 個 KM running 容器唯讀核對 ID／image／state／啟動時間／重啟數一致，未重做完整盤點或觸發真實業務 Smoke。

版本方案：PG16 custom full DB＋globals no-role-passwords；Timescale 2.17.2 保留 hypertable／aggregate／jobs、相同 extension、pre_restore→單執行緒 restore→停用 jobs→post_restore；Qdrant 1.16.2 每 collection Snapshot 需獨立來源狀態變更授權、容量及 single-node 證據，還原僅空隔離 collection；Neo4j 2026.03.1 Community 只能核准離線來源 dump／load，不停正式服務，管理登入仍 BLOCKED。Neo4j 實際 binary／data-dir 隔離未測，簽章隔離聲明也不是網路／volume 的技術隔離證明。

容量：唯讀取得八 SQL 實例大小與主機資源 metadata，但 27 Volume 無讀權、完整 Graph／Vector 與來源 Snapshot／還原空間未知；正式容量 Gate BLOCKED。RPO 24 小時與單服務 RTO 4／8 小時僅未核准演練目標，Neo4j 依離線來源／窗口另定，全系統 UNKNOWN；7 daily／4 weekly／12 monthly 與 3-2-1 為提案，沒有正式排程、異地目的地或金鑰復原驗收。

公開交付檢查完成：16 個授權檔案、30 個本地連結、8 類敏感模式與人工審閱；1 個 example.invalid 合成負向案例已分類，未解決敏感命中 0。未配置模板如預期 BLOCKED，固定八階段順序及 whitespace 檢查通過。

六份文件入口 docs/inventory/phase4/KM_PHASE4_ACCEPTANCE.md，含政策／矩陣／備份／還原／DR 計畫；同步更新 Roadmap 與原 Risk Register，不重建治理規範、不改歷史 47 項 manifest。原 P0 候選及 Phase 3 的 7 缺 Dockerfile／4 輸入缺件／27 內容未見 Git／2 UNKNOWN／14 敏感程式觀測（3 唯一內容）／15 部署來源排除／4 候選未重建／私有版控方案保留。

剩餘事項集中請 Owner 核定：精確範圍及最小權限 credential references、完整容量／低負載窗口／Qdrant Snapshot 額外核准、Neo4j 核准離線副本或管理者結果、簽章信任與獨立加密金鑰／Secret 保全、企業異地目的地與保存、真正隔離還原資源與 no-worker／no-CSIT-egress 證據、來源缺件／敏感 reviewer 與私有版控。正式備份／Snapshot／異地／實際 DB 還原全部 NOT_RUN／UNVERIFIED，不因上述未授權而停止安全工具與文件工作。

允許後續另行做本地 DEV 配置與合成資料準備，實際建立 DEV Runtime 必須先解決來源、容量與隔離前置，不得只因工具測試通過而稱 Phase 5 Ready。正式 Runtime／DB／Secret／Compose／網路未修改，無共享 Engine 容器建立、停止、重啟或重建，未操作非 KM 系統。本次完成後停止。


## 2026-11-30：Phase 3 版控與候選部署來源準備（歷史 Gate）

LLM 說明與結論：Before SHA `8e0c7736a78dd6c03fb6edefea012ea694a8de8e`；Workspace／主機／branch／remote 與任務一致，起始乾淨。已讀治理／Phase 2 文件及校驗原 26 份與收尾私有證據，未覆寫、未重做完整盤點。新的原始碼保全、來源 hash／mode／時間、候選 baseline、39 running／19 stopped 矩陣、完整環境候選及靜態結果均保留於新 owner-only 私有區，實際路徑只在受控交付回報，PUBLIC Git 只納入去敏文件與模板／契約。

舊快照 1442 checksum 全 MATCH（含四清單共1446檔）。原1872程式觀測中1858保全、14觀測對應3唯一內容疑似敏感而停止複製；257靜態觀測全保全，必要補保全沒有hash漂移。69部署來源觀測54保全／15因疑似敏感及補充YAML審查而排除；補充審查排除的物件從新保全區移除，原始來源不動，沒有輸出值或提交Git。所有raw來源即使通過規則掃描仍為PRIVATE_REVIEW_REQUIRED，不宣稱全面無Secret或Runtime變更應全採納。原始碼保全不是Phase4完整備份。

來源關係分類1872：1254完全一致、174僅換行、415由Git tree／commit解釋、27觀測（14唯一內容）未見可達Git、2UNKNOWN。1512反向服務×檔名存在性、8筆pyc metadata、設定類及敏感類另維度，不混加。nginx main／fdb224b／Runtime三版本私有保全，歷史對應不變，未merge／覆蓋。47歷史manifest分類保留44＋3及10／6／31，沒有改manifest或冒充目前全Repo驗證。

4個缺Compose各有私有候選，8容器逐一映射，實際image ID／可用digest、DNS／network、mount／volume及restart保留，沒有Port變更或新publishing。公開模板8抽象槽、42必要變數，profiles candidate-only／deployment_allowed=false只是提示與輸入限制不是強制sandbox。env值不複製，未還原精確引數／health／完整override與image recipe則UNKNOWN，不虛構原檔。

5份YAML／Compose config離線通過，用合成env、隔離Docker config／HOME及不存在socket，沒有接共享Engine。16可讀Dockerfile靜態摘要、19 context目錄存在但7個所指Dockerfile不存在，明列阻塞；COPY／ADD輸入另有64筆存在性觀測，60存在／4缺少，未下載遠端ADD；dockerignore／完整approved context／layers未全驗。18程式服務取得只含Name／Version的package metadata，不載入應用／Worker。39＋19矩陣欄位完整，精確依賴target／source revision未全證明，不宣稱所有服務可重建。

六份交付位於docs/inventory/phase3，另有deploy/candidates/phase3公開模板／candidate-manifest；更新Roadmap、原Risk Register與本記憶。已定未來來源核定、Phase4備份／異地／隔離還原、Phase5新DEV與建置、Phase6 health／Smoke／RuntimeSHA／rollback Gate、Phase7雙方E2E的條件式計畫，沒有執行。原13風險全部保留；需Owner指定來源／業務／安全review、核准私有版本庫方案、補Dockerfile／context／health／env與既有Neo4j等授權，沒有自行建遠端或改visibility。

最終判定：Phase3本地準備PASS（限定保全範圍／缺口、分類、候選或阻塞、離線檢查與計畫交付），實際可重建性UNVERIFIED，Phase4 Ready（只代表有足夠輸入開始規劃核定，不代表提前完成或授權實作），KM DEV Not Ready。Block／Unknown未改標解決，沒有業務程式修改、Build／Run／Pull／Compose啟停、正式DB／Runtime／網路／Secret改動、Push／Merge／部署。完成文件安全檢查與本地Commit後工作樹乾淨；精確SHA由包含本段的commit取得並在最終回報。本次停止，不進Phase4。

## 2026-11-30：Phase 2 最終收尾與 Phase 3 Readiness（歷史 Gate）

LLM 說明與結論：本次 Before SHA `88ab7e97cd64aaa1dc8572407afc73251e5551c0`，指定 Workspace／branch／remote／主機吻合、工作樹乾淨。已實際讀取 Phase 1 權威規範及既有 Phase 2 文件。原 26 份私有證據 SHA256 全數校驗成功，保留原檔／索引，沒有重新完整盤點、重跑程式 hash 或 collections；補證置於原受控私有位置的獨立收尾區，不提交敏感 metadata 或 Secret。

Neo4j 已重新閱讀兩份原始交接的管理章節，確認帳號、受控密碼來源、環境與管理方式均有記載，不是缺少連線設定。既有實測為 Community Edition，官方文件說明使用者具有管理權限；沒有本次使用高權限身分的明確核准／受限唯讀機制。故未讀密碼／未登入，Database／Label／Type／筆數／Index／Constraint 仍 BLOCKED。最小 Owner 事項是核准指定既有身分僅執行預列的唯讀 metadata／聚合查詢，或由現有獲授權管理者提供帶時間及環境識別的去敏結果；不需新帳號、改權限或重設密碼。

P0 候選重新評估後仍保留，未確認目前外網暴露或外洩。少數資料服務 identity／image／start／ports 與原證據相符，補網路成員與認證規則。Qdrant 受測 metadata 讀取路徑未強制 key；完整啟動設定／寫入路徑不宣稱已驗。PostgreSQL local／loopback trust 與非 loopback SCRAM 分開確認；Neo4j 匿名遭拒沿用既有證據。Firewall 有效規則仍無讀權，沒有外部掃描／跨系統探測／修改網路。

目前 OS／SSH 會話、GitHub 認證身分 admin 能力與 Docker socket 存取已記錄，但不等於 Patty 個人 key、KM 應用 admin 或任意變更授權。root／異地備份仍無完整證據；建立備份、正式備份、異地／隔離還原歸 Phase 4，不要求 Phase 2 提前完成。Codex 本次讀規範有證據，其他 Agent 仍 UNVERIFIED，後續 Phase 6 驗收，不重建治理文件。

Phase 3 七項 Gate 已對原證據逐項確認：4 份 Compose／8 容器映射、1872 程式觀測與靜態差異清單、nginx 歷史／runtime 差異、47 項 manifest 分類及原證據、來源位置／hash可供保全準備、P0 重評、限定安全範圍。缺件與版本差異是 Phase 3 的輸入，不必先修好才可開始本地準備。沒有會直接阻擋限定範圍的關鍵未知。

最終判定：**Phase 2 PARTIAL；Phase 3 Ready（僅安全本地準備）；KM DEV Not Ready。** 可在後續另行啟動的 Phase 3 做本地／私有來源保全與敏感審查、版本對帳、候選 Compose／override／相依矩陣及離線占位設定靜態檢查、重建／回復計畫與核定範圍本地 commit；不允許正式部署、共享 Engine 實際 build／run／create、容器重建／重啟、正式 DB／網路／Secret 變更或 Push／Merge。需要未知權限的動作另經 Owner 授權，Ready 不是風險接受或擴權。

已更新既有盤點分冊、Risk Register、Acceptance、Roadmap 與本記憶，保留初始 Not Ready 為歷史判定並明確新 Gate 優先。風險仍為 P0 候選 1、P1 6、P2 4、P3 2，未修復。僅修改文件，完成敏感掃描／連結／狀態／Gate／固定階段檢查與本地 commit；精確 SHA 由包含本段的提交查得並於最終對話回報。本次完成後停止，未進 Phase 3；未修改正式服務／資料／權限，未執行備份還原或任何部署。

## 2026-11-30：KM 接手 Phase 2 正式系統完整盤點（歷史檢查點）

LLM 說明與結論：Before SHA `82b5b41639ed3990d9cd29007f264b7cdf51ae9c`；實際 Workspace、主機、remote、branch 與 Owner 指定相符，工作樹乾淨。已讀全部 Phase 1 治理與兩份指定原始 DOCX（審訂版及資料服務手冊），來源 hash／段落存於 Repository 外已確認 owner-only 的受控位置；沒有保存或輸出 Secret／正式文件或向量內容。PUBLIC Git 只交付角色圖與去敏摘要，私有證據的確切位置只在受控交付對話回報。

本次完成 GitHub 即時 refs／main／PUBLIC／workflow／保護、58 個 KM 容器 metadata、18 個服務選定程式目錄與靜態資源、8 個 SQL 實例強制 READ ONLY metadata、兩個 Qdrant metadata、兩個 Neo4j 版本／匿名拒絕、pgAdmin ping、兩層 nginx／TLS／續期 timer、排程／同主機 snapshot 與 Agent／Workspace 靜態盤點。沒有修改或重啟服務、操作 Compose、寫入 DB、觸發攝入／刪除／分析／callback、執行具初始化副作用測試、操作非 KM 系統或 Push／Merge／部署。少數容器內標準工具僅用於直接核定唯讀查詢與目錄識別，沒有建立或擴權 broker／collector。

主要事實：4 個 Compose 唯一缺檔仍影響 8 個 running 容器；39 running 中 15 healthy、24 無 healthcheck，另有 19 歷史 exited。1872 個 container×file 程式觀測為 1254 相同、613 raw 不同、5 相對路徑缺檔；613 內 174 僅換行。選定程式範圍有 14 個唯一內容在 LF／CRLF 比對後仍未見可達本地 Git；257 個選定靜態資源有 132 個內容未見可達歷史。這些是有範圍限制的觀測，不等於全系統所有程式數。API 真正工作目錄與基底 legacy 目錄不同，已分開識別。

Manifest 47 項保留：來源 44 歷史既有＋3 Phase 1 文件；Runtime 關係 10 不同／6 在觀測範圍相符／31 UNKNOWN，兩維不可混加，未改 manifest。47 項均可追溯最近 main change commit。GitHub main 仍為 `d5712f8…`，PUBLIC，main protected=false，rulesets 空；129 個即時遠端 branch，11 active workflows／main 4 檔。nginx 提交 fdb224b 仍不在目前遠端 branches，runtime 正規化換行後與它相符；現行 repo 除 Phase 1 外另有此本地獨有提交。舊 repo cached refs 的 61 commits／5 stash 未刷新，不能當成即時 GitHub 結果。

TLS 網域預設驗證通過，到期 2026-12-30；IP 方式失敗原因為 SAN 名稱不符。續期 timer active、最近 service success。已立即回報 P0 候選：資料服務存取控制與網路邊界組合；外部可達／Firewall UNKNOWN，未掃描或修復。其餘 P1 6、P2 4、P3 2，共 13 風險。備份只證明同主機 snapshot／部分 metadata 存在，root／異地／隔離還原仍缺證據；daily health 與 quality watch cron 仍停用。RPO／RTO 是交接建議，未取得正式核准。

兩個 Neo4j DB 明細因沒有核准唯讀登入方式 BLOCKED；未讀取正式密碼。SQL／Qdrant metadata 不證明跨庫無孤兒或雙方 E2E 正確。Codex 本次明確讀取治理；Gemini／Antigravity 實機載入 UNVERIFIED。Workspace 仍不是新 KM DEV；TEST_DATABASE_URL fixture 會套用 migration，已靜態定位，未執行。

最終結果：Phase 2 PARTIAL；已完成所有目前可安全盤點項目並交付 11 份去敏文件、六張 Mermaid 圖、逐項驗收與本地 Commit；Commit SHA 由包含本段的提交取得並於最終對話回報。Phase 3 Not Ready（關鍵補證及 Owner 裁定待完成），KM DEV Not Ready；本次停止，不進 Phase 3，不修復 Runtime。入口：`docs/inventory/phase2/KM_PHASE2_INVENTORY.md`，詳見驗收與風險登錄。

## 2026-11-30：KM 接手 Phase 1 治理制度建立（歷史檢查點）

LLM 說明與結論：本次是 KM 專屬 Workspace 的文件治理任務，不是 CSIT 開發或舊 OIDC Phase 1。開始核對主機、Workspace、Git root／remote／branch 與 Owner 指定一致；Before SHA 為 `d5712f807786d76d01911d0782e91e26b774a1d7`，branch `patty/first-task`，工作樹乾淨。GitHub 唯讀 metadata 確認 PUBLIC。本次明確授權僅治理文件修改及本地 Commit，不含 Push、Merge 或部署。

已將既有 AGENTS 規則整合到 `docs/governance/KM_DEVELOPMENT_GOVERNANCE.md`，保留事故證據判斷、Webwright／Playwright、跨電腦／session／runtime 回歸、繁體中文、OIDC WP0–WP9 等約束；新增 Git、單一 Worktree 寫入者、正式環境保護、五類 DB、Migration／Backup／Restore／Delete／Secret、CSIT 邊界與核准矩陣。AGENTS.md／GEMINI.md 均為共同規範的薄入口，沒有另立互相矛盾的政策。Antigravity 官方目前支援根目錄入口，不新建猜測的設定路徑；Gemini 有相對 import 並要求讀取未展開的分冊。本機未有 Gemini／Antigravity 命令，未宣稱工具實機載入 PASS。

環境、測試發布、Phase 0–7、決策風險與任務驗收各有治理分冊。Phase 0 只完成獨立 Workspace；歷史 dev／test 服務不構成新隔離 DEV，真正 DEV 固定在 Phase 5。保留原 README／交接指南／記憶的歷史內容，補時效與授權聲明；舊入口位置改由受控登錄管理，事故恢復仍須授權。所有新增內容僅公開安全摘要，實際網路與部署識別不得寫入 PUBLIC Git。

驗收包含本地連結、共同引用、階段順序、必備 Gate／技術、Markdown 空白格式、新增行敏感模式掃描、人工差異及變更範圍審閱。只有 Markdown 文件修改，未修改業務程式、workflow、設定或歷史 manifest；未讀取 Runtime／資料庫／Secret，未操作 Docker、SSH、CSIT 或其他服務，未 Push。Commit SHA 由包含本段的提交查得，並在最終對話回報，避免自我引用 hash。

歷史 source manifest 本次對照 Before 已有 44 項不符，文件修改後 47 項，標 MISMATCH 且不改舊 manifest。不聲稱完整 source verifier、安全 Gate 或可重建部署 PASS；未跑業務測試／build／Runtime Smoke／E2E。先前入口 TLS 驗證失敗屬歷史待重驗資訊，未在本階段修復。其他待辦：全歷史敏感資料稽核、工具實機載入、技術強制 Gate，均明列風險與後續驗證。

最終方案：文件驗收與本地提交完成後 Phase 1 PASS；Phase 2 Ready 僅指制度可支援後續核准的盤點，本次立即停止，不進 Phase 2。DEV Not Ready。完整驗收與限制見 `docs/governance/KM_PHASE1_ACCEPTANCE.md`。

# KM DEV developer handoff memory

Baseline date: 2026-10-14. Branch: codex/km-dev-handoff-20261014.
Read README.md and docs/handoff/PATTY_DEVELOPMENT_HANDOFF.md first.
Source comes from the latest DGX first-party working tree plus deployed DEV Control source; source-origins.json and source-manifest.json provide hashes and provenance.
Focused integration/Human OIDC/binding suite: 240 passed in the new public-base test build. Disabled API sandbox rebuilt from an empty database: health ok, integrationEnabled=false, worker not started.
Processing timestamps.startedAt fix is included in this source; it remains undeployed in the existing DGX runtime. Failed timestamps.failedAt stays a separately authorized follow-up.
Existing live same-v3 job is Completed; preserve historical callback failures and never re-resume or resend it to validate new source.
This branch contains no live credentials, runtime data or model cache. Build/development readiness is not Production release or whole Phase 1 acceptance. Read validation.json for exact build/test coverage.
The original DGX working tree/runtime was not changed by this isolated handoff. Credentials are supplied through external protected files, never committed.

## 2026-10-16：WiFi 知識專區版面移植與 TEST／DA40 完成驗收

使用者最後確認 WiFi 專區應沿用 `https://61.216.9.52:3030/chat-v2.html` 的深色網格、薄荷綠／青色與半透明卡片風格，而不是 localhost 8766 的淺色參考風格。在 branch `codex/cross-search-source-credentials-20261015` 完成 `/wifi8/` SPA；`chat-v2.html` 只將原 WiFi 入口改為同頁導向 `#/overview`，其畫面、WebSocket、搜尋與其他專區行為不變。

LLM 說明與結論：

- SPA 用單一設定表產生導覽，完成 overview、documents、AI Agent、jobs，串接文件分頁／篩選、目前／歷史版本、metadata、chunks、版本關係、BM25＋向量 RRF、Agent 引用／tool trace／stop reason 與具權限匯入。其他六頁明確標示「功能待移植」，無假資料或誤觸動作；舊 `/wifi8-import.html` 導向 `#/jobs`。
- 新增 session-protected overview、documents/detail/chunks、search、jobs API，保留 status、agent、packages 與 job detail；有長度／分頁／回傳量限制，不接受任意 SQL／path／collection，上傳 UI 以目前帳號權限判定。真實瀏覽器發現的 stale hash render 競態已用 render token 修正。
- Tests：WiFi import/search/agent/routes `24 passed`；JS syntax 與 diff check PASS。TEST Webwright 全綠：503／368／135／31,395、ELR 文件、detail/chunks/versions、NPCA 混合搜尋、Agent 與 5 引用、jobs、佔位頁、其他專區回歸、390/760/1024/1440 無溢位，console error/failed request 皆 0。DA40 job `wifi8-import-20261016T062515Z-282e90db` 已完成並切換 current：503 documents、368 current、94,528 segments、31,395/31,395 ready，active job none；DA40 獨立 Webwright overview 與 ELR Agent PASS。
- Source commits：`b67c223`、`98a01fc`、`2eee1ef`。TEST image ID `sha256:43efcaa708f...`，DA40 `sha256:01b62b8adfdb...`；runtime route SHA `c2ba0c5fc067...`。靜態使用 hash CSS/JS 並與 source SHA 一致。原 workers/Nginx 保持 running，Production 未修改。詳細 source/runtime/備份/回復記錄見 `docs/handoff/WIFI8_WORKSPACE_20261016.md`；evidence 位於 `/home/da40_ai_gb10/.km-control/wifi8-deploy-20261016/`。

最終狀態：**WiFi 知識專區已在 KM DEV TEST 與 DA40 完成版面、功能、部署與驗收；Production 未觸及。**

## 2026-10-14 canonical contract adoption source checkpoint

User authorized the exact CSIT-System commit 3a9ae52f04625aeee5fd01e7a3565f5972fc9122 as the only current Integration v1 wire authority, requested all listed drift fixes, KM DEV deployment, deployed-runtime deterministic offline verification, integration disabled, and no new Live E2E. Remote identity spark-7546/da40_ai_gb10 and clean branch baseline b3aa002556c7905e3d91691420dbcdc7b7f19ba1 were confirmed. No password is retained.

Four exact schemas were fetched from the pinned raw commit; SHA-256/byte parity passed. Source now uses UUID types, required nullable reference number/name, positive sizeBytes, a single production callback builder with Failed.failedAt=last_error_at, a six-column nullable migration, principal_type=service defaults, a canonical schema test suite, valid UUID fixtures, legacy/current contract labels, push-triggered CI gate, and an offline verifier module packaged into the API image. Final complete isolated suite passed 261 tests plus the packaged offline verifier. The real DEV API is still the old image sha256:396b9c03... with KM_CSIT_ENABLED=false and healthy; worker image sha256:da1178eb... is OFF. Real KM Control DB public.km_csit_ingestion_jobs has one Completed job; six lineage columns are NOT NULL. No new job, callback, Live E2E, or DEV deployment has occurred yet. Next: source commit/push/CI, then controlled DB migration/API+stopped worker image deployment with rollback evidence and actual runtime offline verification.

## 2026-10-14：KM ↔ CSIT Integration v1 canonical contract adoption 與 KM DEV 部署完成

使用者指定 CSIT-System commit `3a9ae52f04625aeee5fd01e7a3565f5972fc9122` 的 `contracts/csit-km-integration-v1/` 四份 JSON Schema 為唯一 current Integration v1 wire authority，要求修正全部列出的 drift、CI hard gate、full tests、DEV 部署與實際 runtime code deterministic offline verification；integration 必須 disabled，不能執行新 Live E2E。SSH 使用者 `da40_ai_gb10`，主機 `spark-7546`，使用者本次提供密碼驗證；密碼未寫入任何檔案或記憶。

LLM 說明與結論：
1. 在隔離 checkout `/home/da40_ai_gb10/.km-control/patty-dev-handoff-20261014/source` 的 `codex/km-dev-handoff-20261014` branch，從 baseline `b3aa002556c7905e3d91691420dbcdc7b7f19ba1` 完成 source。四份 schema 直接從 CSIT 固定 commit 取得，保留原始位元組；`UPSTREAM.json` 記錄 repository/commit/path/四份 SHA-256。sync script 對固定 commit 原件做 byte/hash parity，四份 PASS，不使用 latest/main。
2. IngestionRequest 的 eventId/documentId/project.id/case.id/task.id 改為 Pydantic UUID，JSON dump 是 UUID string；Reference number/name 是 required nullable，允許空字串；Document.sizeBytes 最小 1，原有 filename/path/MIME 安全驗證保留。六個內部 lineage `*_code`/`*_name` 欄位透過正式 migration 改為 nullable；wire 仍為 `number`。測試證明 null 從 schema/model validation 經 repository 到 request_payload 和 lineage 均原樣保存。
3. 新增唯一 `build_callback_payload`，實際 Repository._outbox 與 tests 共用。Processing 維持 `updatedAt`/`startedAt`，Completed 維持 `updatedAt`/`completedAt`，Failed 改為 `updatedAt`/真實 `last_error_at` 的 `failedAt` 並帶 error.code/message。移除先前期待缺少 failedAt 的錯誤測試。Shared Identity 預設只修 `principal_type=service`，未改 credential、client 註冊、scope、audience 或 token endpoint。舊 Manifest contract 檔案與路徑保留並明確標示 LEGACY；current tests/CI 不引用它。
4. Source code commit `bbc6039a142a8359fe7a3361deb7e715e12092f2` 已推送至指定 branch。完整隔離 CSIT v1/Human OIDC/Binding/相關 KM regression **261 passed**，packaged offline verifier PASS；GitHub push CI run `https://github.com/kyocarlos/knowledge-base-agent-source/actions/runs/38524774749` success。交接 source manifest 420 files 在 code commit 通過；本次最終文檔與記憶更新後再刷新驗證。
5. 由該 source commit 建立 API image `sha256:1555da50b77c7609cb82d9d8246c2a029689deabae677227698105fb5c001d84` 與 worker image `sha256:57157596cc082146e0c30730ae65d7edf99d264afe054a4f1c30bd1255aa05d9`，皆有 image revision label。兩個 image 在 `--network none` 的 offline verifier PASS。DEV metadata DB `km_control.public` 已套用六欄 nullable migration，原有 1 Completed job 與 callbacks Delivered 1/Failed 3 均保留不變。
6. 實際 DEV API container `fb635e28c242f58a14b49cad058e99878df4ced57c3f8745c2fd4a3d4859c68e` 運行中/healthy，health 為 `status=ok, integrationEnabled=false`，KM_CSIT_ENABLED=false。worker container `ce7f0d85564a6fa3ff960ed210df1fb53c250388808c9f16468e9075feef8230` 使用新 image，狀態 created/OFF，KM_CSIT_ENABLED=false。running API container 直接執行 production offline verifier PASS，10 個 deployed source/schema 檔案 hash 與 branch source 相同。原 DEV Compose 僅替換兩個 image tag，受保護 override、原 Compose 備份、前後 runtime/DB/health/CI evidence、rollback 指引存放 `/home/da40_ai_gb10/.km-control/csit-canonical-20261014/`，未記錄 secret。
7. 沒有發出新 ingestion/document pull/callback、沒有新 job、沒有重送或 resume 既有 Completed job、沒有執行 Live E2E。Human OIDC 真實登入、CSIT live callback 與 graph/numeric 業務場景仍待後續受控驗收；本次不能宣稱 Integration v1 完成或 Production acceptance。

**最終狀態：READY FOR CLEAN LIVE E2E。** 這代表 KM DEV code/schema/migration/image/disabled runtime/CI 已準備好做下一次受控的新事件驗收；integration 繼續 disabled，worker OFF。公開詳細證據：`docs/handoff/CSIT_CANONICAL_ADOPTION_20261014.md`。正式 source commit `bbc6039a...` 與實際 image revision 一致；之後的文檔記憶 commit 不改變 deployed code identity。

### 2026-10-14 callback builder canonical guard follow-up — source verified, deployment pending
Final audit found the production callback builder could serialize a Failed payload with blank error.code or error.message if handed an invalid internal IntegrationError. The builder now validates every built callback with its exact vendored canonical JSON Schema before Repository._outbox writes it. Four new tests prove blank/whitespace Failed fields are rejected at the production builder. Full isolated suite and packaged verifier reran: 265 passed, offline PASS. Existing deployed DEV images remain revision bbc6039 pending this follow-up code commit, CI and controlled image replacement. No Live E2E or new job/callback was executed.

### 2026-10-14 follow-up final: production callback builder schema gate deployed
The four new negative tests exposed malformed internal Failed error fields before outbox insertion. Production `build_callback_payload` now validates every callback payload with the exact vendored canonical schema and FormatChecker, including nonblank Failed error fields. Code commit `45108b1fb4a4672945d99238080f75069929f2ec` was pushed; full isolated suite 265 passed and packaged offline verifier PASS; GitHub CI run 38527129749 success. New API image sha256:64c88c2b463a798034a6e18ff45d9665cfcd48cdc7da65ec270d480f9aa6df33 and worker image sha256:d9613774ed05764314f2cce85f370fe1b3e34f4c30688d892ed15d2bddcb2c58f passed network-none offline verification and are deployed to KM DEV. API container 137abd9c24cbb5635084a8d4bcc05e0e285099ca4c4eea67645d8933291fccf71 is running/healthy, health status=ok/integrationEnabled=false; worker container 6f02a948ec07505c4daeb90048544b74d3195711839712b8feb62c88be4217a91 is created/OFF. Both have KM_CSIT_ENABLED=false and the code revision label 45108b1. The actual running API offline verifier PASS and ten source/schema SHA-256 values match checkout. `km_control.public` still has 1 Completed job, callbacks 1 Delivered/3 historical Failed, and all six lineage columns nullable. No new Live E2E, job, callback, or completed-job replay. Protected evidence and rollback paths are at `/home/da40_ai_gb10/.km-control/csit-canonical-20261014/`. Final status: READY FOR CLEAN LIVE E2E, with integration disabled and worker OFF; no Production acceptance claim.

## 2026-10-26：WiFi 專區深色介面優化分支

依使用者確認的深色網格、薄荷綠／青色方向，建立 `codex/wifi8-ui-polish-20261026`，以 `codex/wifi8-ui-20261026` 為基礎，調整 WiFi 專區共用樣式、窄螢幕導覽與 AI 面板繁中標籤。只修改 `frontend/wifi8/` 的 index、JS、CSS；`frontend/chat-v2.html` 與後端未變更。串流、回饋、新對話、分頁 sessionStorage 還原、LaTeX 轉純文字、引用與圖片縮圖程式及 `/api/wifi8/*` 路由均保留。新資產名稱為 `wifi8.267a4eaaedb8.js`、`wifi8.cf74a2f34cff.css`，雜湊按 Git blob bytes 計算，`index.html` 已更新。

驗證：`node --check` 通過；新檔名 SHA-256 前 12 碼與 Git blob 相符；API 路由字串和基線一致；既有功能標記齊全；`git diff --check` 通過。GitHub 分支已建立並推送，程式碼提交 `c49eaa543fbea8556c6679e9c79ca48988793cf1`。未部署至 TEST／DA40；後續由使用者部署並進行瀏覽器實測。
### 2026-10-26 後續：移除研發中樞左側技術知識專區

使用者要求移除截圖紅框中的左側導覽項目。已在 `frontend/chat-v2.html` 移除 `data-knowledge-zone="technical"` 導覽連結一行，其餘 CSIT、WiFi、4G/5G 子專區與設備預約入口未動。檢視差異確認只有該導覽連結被移除；`git diff --check` 通過。待提交並推送至 `codex/wifi8-ui-polish-20261026`，不觸及 TEST／DA40 部署。
### 2026-10-26 後續：新增 Confluence／Jira／TestRail 查詢專區

使用者要求在 chat-v2 左側 Knowledge zones 主功能列表加入「Confluence / Jira / TestRail 查詢專區」。已新增可點選入口、專區查詢上下文與 TestRail 範例提問；選取機制沿用既有 `data-knowledge-zone` 事件處理，既有聊天請求會包含該專區的名稱與 context。未改後端或新增外部連線，實際可查資料仍取決於既有 KM 助理與知識庫來源。靜態程式檢查確認入口、設定與上下文流程接通，`git diff --check` 通過。待推送至既有 `codex/wifi8-ui-polish-20261026` 分支；尚未部署。
### 2026-10-26 後續：頁首標題同步目前知識專區

使用者指出頁首仍顯示「研發知識中樞」，希望隨左側 Knowledge zones 選擇同步。已為 h1 加入 `knowledgePageTitle`，並在既有 `selectKnowledgeZone` 中以所選 zone 的 label 更新 textContent；DOMContentLoaded 的初始 CSIT 選取也會設定為「CSIT雜項專區」。因此其他使用既有知識區切換流程的專區同樣會顯示各自名稱，WiFi 入口仍依既有流程導向 WiFi SPA。靜態檢查確認所有 zone label 與頁首更新接點存在，`git diff --check` 通過。待推送至 `codex/wifi8-ui-polish-20261026`；未部署。
## 2026-11-17：CSIT 設備 AI 綜合分析完整實作（CSIT requirement doc）

Patty 轉交的 CSIT 需求文件要求一次完成單檔技術擷取、LLM 錯誤處理、設備跨文件綜合分析、可靠工作流程與 callback、測試與驗收，並在有核准部署程序時直接部署到 KM DEV。CSIT 指定的工作分支 `feature/csit-spec-v14-20261105` 實際上是 11/5 的舊 zone 分類需求、已併入 main，與本次無關；改用新分支 `feature/equipment-aggregate-analysis-20261117`，從 CSIT-System 在 Patty 指定的 baseline commit `d4d11f05486efe2be2ca74f8ab4f3808060500a1` 直接取得 `EquipmentAggregateAnalysisContracts.cs`、`EquipmentAggregateAnalysisService.cs`、`KmAnalysisCallbackController.cs`、`KmAnalysisContracts.cs`（含 `KmAnalysisMetadataValidator`）、`EquipmentKmMetadataProjection.cs` 等真實契約逐欄核對，不是自行設計的格式。

LLM 說明與結論：

1. 單檔技術擷取（doclib_metadata.py / v2_pipeline.py / v2_worker.py）：`technical` 的 11 個字串陣列欄位與 `measurements`、以及 EquipmentAttachment 的 `sourceSpecific.specifications/capabilitySummary/limitations` 改為實際從文件內容擷取，每一項技術事實都要求在原文中逐字出現才保留（不得猜測）。過程中發現兩個會被 CSIT 拒收的格式問題並修正：`measurements[].value` 依 CSIT 的 `KmAnalysisMetadataValidator.ValidTechnical` 必須是字串而非數字；`sourceSpecific.specifications` 依 CSIT 的 `EquipmentKmMetadataProjection` 必須是 `{field,value}` 物件而非句子字串（句子字串會被其 `Specification()` 直接丟棄）。
2. LLM 錯誤處理（doclib_llm.py / doclib_metadata.py）：新增 HTTP 429/5xx/timeout/連線錯誤的重試與退避（含 Retry-After），區分可重試與不可重試錯誤；重試用盡後拋出 `IntegrationError`，交給既有 job 層重試機制（`fail_job`/`retry_delays`），不再被 `except Exception` 整個吞掉後靜默回報空陣列成功。回覆無法解析成 JSON 時加一次修正提示重試，仍失敗則用明確標記讓 warnings 說出真正原因。
3. 設備跨文件綜合分析（equipment_aggregate.py / equipment_aggregate_models.py）：新增 `POST /api/integrations/csit/v1/equipment-aggregate-analyses`（預設關閉，`KM_CSIT_EQUIPMENT_AGGREGATE_ENABLED=true` 才啟用），依 CSIT manifest 的 FileId/Version/Sha256/KmJobId 核對 KM 自己已完成的單檔分析結果，識別不符就排除、從不假裝匹配；文件描述一致就合併並帶上所有來源 evidence，不一致就列入 conflicts 從不自行挑值；AnalysisResultId 原樣回報 CSIT 給的值，EvidenceId 由 KM 自行產生；沒有任何文件有技術內容時結果為空，不會裝成分析成功。
4. 可靠工作流程與 callback（equipment_aggregate_repository.py，新表 `km_csit_equipment_aggregate_requests`）：沿用既有 lease/attempt_count/next_retry_at 去重與重試模式，callback 透過既有 `km_csit_v13_callbacks` outbox 發送（Idempotency-Key=callbackId），沒有另建機制。`doclib_client.py` 新增 CSIT 409 回覆的五種分類（feature_disabled/callback_id_conflict/stale_or_mismatched_manifest/request_already_failed/stale_manifest），全部判定不可重試。
5. 測試：`tests/csit_v1/` 在隔離容器（無網路、用完即丟的測試 Postgres）跑了 **614 passed**，另 5 個既有失敗（neo4j/timescale 需要真實服務、test_zone_regression 缺少模組）已確認在 main 上同樣存在，與本次改動無關。涵蓋三份文件整合、跨文件矛盾、無技術內容文件、SHA256/KmJobId 不符排除、429/5xx/timeout/無效JSON 重試與退避、409 五種分類、worker lease 過期後被接手重啟恢復、lease 被搶走後 LeaseLost、重試耗盡轉 Failed、M2M 未授權(401)與 scope 不符(403)。**未做**：需要 CSIT 實際部署其契約才能跑的真實 CSIT×KM E2E（不屬於 KM 單方可完成的範圍，依規範不得用 Mock PASS 宣稱已完成）。
6. KM DEV 部署：對真實 `km_control` 資料庫 `public` schema 執行受控 migration（新表/序號/索引，callback outbox 的 kind check 增加 `equipment_aggregate`），確認既有 22 筆 v2 jobs、220 筆 callbacks 不受影響；`csit-mode.sh status` 確認部署前 `real` 模式 in-flight=0 才動手。用既有 Dockerfile（`~/knowledge-base/deploy/csit-integration-v1/Dockerfile`、`Dockerfile.worker`）以 commit `556643b` 建置新影像 `km-csit-integration:556643b-equipment-aggregate-20261117`、`km-csit-worker:556643b-equipment-aggregate-20261117`，更新 `~/.km-control/csit-mode/images.env`（舊值備份於 `images.env.before-556643b-equipment-aggregate-20261117`，容器 inspect 備份於 `~/.km-control/equipment-aggregate-deploy-20261117/`），用既有 `csit-mode.sh reapply` 換上新影像。部署後 health 正常、既有 `/api/integrations/csit/v1/ingestion-jobs`、`/api/integrations/csit/v2/document-jobs` 行為與之前完全一致（401 無效 token），新入口已存在且走同一套認證（401），in-flight 仍是 0，worker/api 日誌無新錯誤。新功能因預設關閉，對現有真實 CSIT 對接流量零行為改變。

Source commit：`556643b6f04083b3fd2cd1eded295fa26a0cc429`，分支 `feature/equipment-aggregate-analysis-20261117`（已推送 origin，**尚未**併入 main）。

**最終狀態：KM DEV 的 `km-csit-integration-api`/`km-csit-v1-dev-worker-1` 已換上含設備跨文件綜合分析功能的新影像並驗證無回歸，功能本身預設關閉待雙方驗收。尚未併入 main、尚未與真實 CSIT 做過這個新功能的真實端對端測試。**

## 2026-11-17：RCA 指標好壞方向（km_test.metric_dictionary.higher_is_better）
- 正式 DA40 的 km_test.metric_dictionary 原本 24 筆 higher_is_better 全為 NULL（比較只能標示 changed）。已填入 23 筆，total_count 刻意維持 NULL（只是筆數）。
- True：throughput、throughput_before_ho、throughput_after_ho、throughput_variation、rsrp、rsrq、rssi、sinr、ho_success、ho_success_rate、pass_count、pass_rate。
- False：fail_count、handover_duration、latency_rtt、latency_rtt_before_ho、latency_rtt_after_ho、latency_variation、max_latency_variation、max_ping_loss_count、max_throughput_variation、ping_loss_count、udp_lost_ratio。
- 這是工程慣例預設值，尚未經 CSIT 領域人員確認（尤其 latency_variation／throughput_variation 這類換手前後差值）。值只存在資料庫，重建資料庫需重新套用。
- 驗證：用唯讀 RCA 連線比較 2 份 wifi_throughput 報告，directions_defined=23，diffs 出現 improvement／regression（regression 85 筆）。CSIT 連動不受影響（in flight=0，api／worker healthy）。
- 還原：UPDATE km_test.metric_dictionary SET higher_is_better = NULL;
- 後續：src/report_numeric/query.py:150 仍寫死「higher_is_better 尚未定義」提示，尚未調整。

## 2026-11-17：RCA 歷史雜訊門檻（分支 rca-noise-threshold，commit ef63784 + 95e19d0，尚未併入 main）
- 比較與重點範圍的「顯著差異」門檻，改為「固定門檻」與「同產品、同報告類型歷史報告自然波動的 3 倍（中位數／MAD）」中較大者；歷史只會讓判斷更保守。少於 5 份歷史報告時沿用固定門檻，並在 pack.noise 與 findings.noise 說明。新增 src/report_numeric/noise.py，改 compare.py／findings.py／rca.py（提示新增 noise 說明）／rca_service.py／rca_routes.py（共用 compare.build_pack）。
- 部署：疊加映像 km-da40-web:rca-noise-95e19d0（底 km-da40-web:llm-usage-0e9a163）、km-test-web:rca-noise-95e19d0（底 km-test-web:llm-backup-86afb14），override 檔 ~/.km-control/compose/km-da40.rca-noise.image.override.yml，只重建 web 與 celery_search_worker。
- 驗證：新測試 11 筆通過；正式報告實測結果與部署前完全相同（132 筆顯著差異）。目前每個產品只有 1 份報告，所以此功能暫不會生效，等同一產品累積到 6 份以上才啟動。
- 還原：以 llm-profiles（web）與 llm-backup（worker）override 為最後一個檔重新 up 即回到 llm-usage-0e9a163／llm-backup-86afb14。
- 已知既有問題：tests/zone_pages/test_zone_pages.py::test_the_page_endpoints_answer_in_the_wifi_pages_shapes 在 main 上本來就失敗，與本次無關。

## 2026-11-18：CSIT v2 equipmentId 改為文字編號（修正設備附件刪除 HTTP 400，分支 agent/csit-v2-equipment-id-string-20261118，commit 4aa54cc，已推送 origin，尚未併入 main）
- 原因：`v2_models.py` 的 `V2Source.equipmentId` 與 `V2Resource.equipmentId` 是 `Optional[UUID]`，但 CSIT 送的是既有設備編號（`ApparatusFile.ApparatusId`，例如 A202611010810254176647，22 字元，不是 UUID）。重現結果：`resource.equipmentId`、`uuid_parsing`，API 回 400 `INVALID_CSIT_CONTRACT`。API 日誌與 kb-nginx 日誌在保留期間內沒有該筆真實請求，所以欄位是用同一份 payload 在部署前的程式碼重現確認，不是讀日誌。
- 修正：`equipmentId` 改為文字（1 到 128 字元、不得含控制字元），原樣保存在 request_payload、resource、清理執行檢視與 callback 回聲，不轉成 UUID；UUID 形狀的值仍可用（當文字）。其他欄位與文件類型不變。DB 的 `km_csit_deletion_jobs.source_type` 約束（DEV 實測）已包含 VendorFile／EquipmentAttachment，無需 migration。
- 測試：拋棄式 Postgres 上跑 tests/csit_v1、tests/csit_simulator、tests/test_csit_equipment_synthesis.py，713 通過；新增 3 組測試（含編號 A202611010810254176647 經 document-jobs 與 document-deletions 回 202 且儲存值不變）。另外 6 筆失敗（test_timescale_real_retry_no_duplicates、test_invalid_required_timestamp_rejected、CORRUPT_FILE 一筆、test_existing_zone_grant_selection 三筆）在未修改的 main 上同樣失敗，與本次無關。
- 部署（KM DEV）：部署前 in flight=0。用既有 Dockerfile（~/knowledge-base/deploy/csit-integration-v1）以 4aa54cc 建 `km-csit-integration:4aa54cc-equipment-id-20261118`（sha256:d3a95ad2cbffbdf2b4783b9925bf11bcd10d089a94bdcd4ab67a0e954bd8cfff）、`km-csit-worker:4aa54cc-equipment-id-20261118`（sha256:ff592373d0627d753a1ffa32b1ab973077334cb98a7dc1f2d55157bdd81ab201）。images.env 舊值備份 `~/.km-control/csit-mode/images.env.before-4aa54cc-equipment-id-20261118`，容器 inspect 備份 `~/.km-control/equipment-id-deploy-20261118/`，用 `csit-mode.sh reapply` 換上。注意：映像由 main 後續 commit 建成，所以 worker 影像也帶入 RCA 雜訊門檻的 report_numeric 檔案（只影響 RCA 讀取端，不在 CSIT 入庫路徑）。
- 驗證：API／Worker healthy、in flight 0；兩個容器內以 A202611010810254176647 驗證 v2 刪除請求皆通過；經 kb-nginx 所有 csit 路由無 token 皆回 401；`KM_CSIT_EQUIPMENT_AGGREGATE_ENABLED` 仍為 false。沒有重送 CSIT 那筆真實刪除工作。
- 還原：`cp ~/.km-control/csit-mode/images.env.before-4aa54cc-equipment-id-20261118 ~/.km-control/csit-mode/images.env && ~/.km-control/csit-mode/csit-mode.sh reapply`（回到 556643b-equipment-aggregate-20261117）。

## 2026-11-19 CSIT 回呼 409 日誌補強（KM-DEL-000061 調查後）
- KM-DEL-000061：KM 端 Completed/Completed、七項清理已驗證；兩筆 deletion2 callback（序號 221 Processing、222 Completed）收到 CSIT 409，依既定設計不重試，狀態 Failed（CSIT_CALLBACK_CONFLICT）。409 原因當時未被記錄，無法判定。
- 修改（commit 9d5805d，分支 agent/csit-callback-409-detail-20261119）：doclib_client.py 新增 conflict_detail()，409 時把回應 body 的 error/code/title/detail/message（各 120 字、僅可列印字元）放進 IntegrationError.message；doclib_worker.py 在失敗的 WARNING 日誌加上 detail。錯誤碼、重試規則、資料表不變。測試 tests/csit_v1/test_v2_spec141.py 新增 1 項，55 項通過；csit_v1 全套 629 通過，7 項為既有失敗（與修改前相同）。
- 部署（KM DEV）：in flight=0；用 ~/knowledge-base/deploy/csit-integration-v1 的 Dockerfile 與 Dockerfile.worker 以 src 為 context 建 km-csit-integration / km-csit-worker:9d5805d-callback-409-detail-20261119；舊 images.env 備份為 images.env.before-9d5805d-callback-409-detail-20261119，csit-mode.sh reapply。
- 未做：沒有重送、沒有改動 221/222；受控恢復需 CSIT 回報 409 原因後再決定。

## 2026-11-23 設備綜合分析:多值欄位不再當作衝突(設備 6666 調查後)
- 原因:`equipment_aggregate.py` 舊規則是「同一欄位出現兩個以上不同的值就是衝突」。設備 6666(兩份 Anritsu MT8821C 文件)因此得到 7 項衝突(MIMO、frequency、Supported 3GPP/3GPP2 Standards、產品名稱、型號、技術、標準),其實都不是互相矛盾:型號/技術/標準是清單,frequency 是基本範圍加選配,MIMO 是 4x4 與 8x8 的不同情境,且 frequency、MIMO 的兩個值來自同一份文件。
- 修改(分支 feature/equipment-aggregate-conflicts-20261123,工作目錄 ~/km-agg-fix,未 commit):依 Patty(CSIT)2026-11-23 的建議分三類。(1) 產品名稱/型號/技術/標準/軟硬體版本是清單,合併成一個值列出;(2) 同一份文件對同一欄位給多個值,或值後面寫了 (Option) 之類條件,不算衝突,條件拆成「欄位（條件）」;(3) 只有兩份不同文件對同一欄位、同一條件給出完全沒有交集的值才列為衝突。廠牌不同仍是衝突。多個型號時 warnings 改寫為「已全部列出,未判斷哪一個才是這台設備」。回傳格式(十個鍵與各欄位名稱)不變。
- 測試:新增 tests/csit_v1/test_equipment_aggregate_conflicts.py,7 項通過(含 6666 案例、不同文件互斥值仍為衝突、廠牌衝突仍在)。用 KM 資料庫實際儲存的 6666 兩份文件資料(唯讀)重算:舊規則 7 項衝突,新規則 0 項衝突,規格項目 15 變 22(這是當時那批舊入庫資料的數字;該批已刪除重新入庫,對目前資料應為 16 變 21,見 2026-11-25 一節)。沒有重跑需要 Postgres 的既有 test_equipment_aggregate.py。
- 部署(KM DEV):in flight=0;只重建 worker(分析在 worker 執行):`docker build -f ~/knowledge-base/deploy/csit-integration-v1/Dockerfile.worker -t km-csit-worker:agg-conflicts-20261123 ~/km-agg-fix`(sha256:c2cb6b45664e...,含 Tesseract OCR),API 映像不變(km-csit-integration:9d5805d-callback-409-detail-20261119)。舊 images.env 備份 `images.env.before-aggregate-conflicts-20261123`,容器 inspect 與修改內容備份在 `~/.km-control/aggregate-conflicts-deploy-20261123/`(含 patch,sha256 d9ed1f31...),用 `csit-mode.sh reapply` 換上。
- 驗證:worker 與 API healthy,in flight 0,KM_CSIT_EQUIPMENT_AGGREGATE_ENABLED 仍為 true,新映像內 Tesseract 在、新規則存在。沒有主動送出任何 CSIT 分析請求;CSIT 端要在重新觸發 6666 的分析後才會看到新結果,也還沒確認 CSIT 對合併後較長字串(技術欄約 500 字)的接受情形。
- 還原:`cp ~/.km-control/csit-mode/images.env.before-aggregate-conflicts-20261123 ~/.km-control/csit-mode/images.env && ~/.km-control/csit-mode/csit-mode.sh reapply`(回到 km-csit-worker:9d5805d-ocr-20261120)。

## 2026-11-23 設備儀器專區問不到 MT8821C 頻率:嵌入向量去掉頁面快照/圖片連結行
- 現象:KM DEV da40 實例的設備儀器專區問「MT8821C 支援哪些頻率範圍?」回「找不到相關內容」,但型錄封面寫著 30 MHz to 3.8 GHz / 3.8 GHz to 6.0 GHz (Option)。原因:PDF 轉文字每頁加「頁面快照引用/內嵌圖片/圖片 n」的 asset:// 行,這些行被一起切段、一起算向量,封面段落的向量被稀釋,搜尋排名第 22,而專區問答只把前 8 段給模型。
- 另一個容易混淆的原因:nginx 依 cookie `km_instance_route` 分流,default/test → kb-web(test 實例,資料庫 km_csit_docs_test,只有壓力測試假文件),da40 → km-da40-web-1(km_csit_docs,CSIT 真實文件)。連到 test 實例問 MT8821C 一定找不到。
- 修改(分支 feature/equipment-aggregate-conflicts-20261123,工作目錄 ~/km-agg-fix,未 commit):新增 src/csit_integration_v1/embedding_text.py(去掉參考行,整段只剩參考時退回原文);doclib_pipeline.py 與 v2_pipeline.py 的 Qdrant writer 只對「算向量的文字」套用,存下來的 content、段落編號、id、引用都不變。v1 writer(Test Report)不動。新增 tests/csit_v1/test_embedding_text.py,6 項通過。
- 現有資料:tools/reembed_zone_documents.py(預設 dry run;--apply 先備份舊向量再更新;--restore 還原)。km_csit_docs 150 段中 26 段(2 份 PDF:MT8821C_Product Brochure.pdf 19 段、Askey_SIT_ MT8821C 修改檔 V1.pdf 7 段)重算向量,新舊向量餘弦相似度 min 0.526 / mean 0.896 / max 0.992;集合仍為 150 段,沒有重新下載文件,沒有連 CSIT。備份:~/.km-control/embed-clean-deploy-20261123/km_csit_docs-vectors-before-20261123-054824.json。
- 部署(KM DEV):in flight=0;只重建 worker 映像 km-csit-worker:embed-clean-20261123(含前一個衝突判斷修改與 Tesseract OCR),API 不變。舊 images.env 備份 images.env.before-embed-clean-20261123;容器 inspect、diff(sha256 a1bc10c1aa73...)備份在 ~/.km-control/embed-clean-deploy-20261123/。
- 驗證(da40 實例,專區問答程式實測):「MT8821C 支援哪些頻率範圍?」「基本機和選配的頻率範圍分別是多少?」「MT8821C Radio Communication Analyzer 的頻率範圍是多少?」皆答對並附引用;MT8821C 與 MT8820C 差別、Combiner、選配 RF 硬體也答得出來。IxVeriWave、Telefonica Veriwave 回找不到是因為這些文件不在 da40 的真實資料裡(只在測試堆疊)。只驗證了這組問題,不是完整的檢索品質評測。
- 還原:`cp ~/.km-control/csit-mode/images.env.before-embed-clean-20261123 ~/.km-control/csit-mode/images.env && ~/.km-control/csit-mode/csit-mode.sh reapply`;向量還原:用舊 worker 映像或同一映像執行 `python /tools/reembed_zone_documents.py --backup-dir DIR --restore <備份檔>`。
- 未做:先清掉參考行再切段(會改變段落編號,要重新匯入);zone 問答仍會把參考行當成段落內容給模型與使用者看。

## 2026-11-24 PR #64 各 commit 與 KM DEV 執行中映像的對照(逐檔 md5 比對)
- 方法:用暫時容器讀映像內 `src/`、`migrations/` 檔案的 md5,與 #64(24572a5..b39d329)每個 commit 當時的檔案版本比對;沒有動執行中的容器。程式路徑:worker 映像在 /app,API 映像在 /integration。
- 對照(PR #64 已於 2026-11-24 合併進 main,合併本身不改變執行中的系統,CI 只跑測試、沒有部署步驟):

| commit | 內容 | CSIT worker `km-csit-worker:embed-clean-20261123` | CSIT API `km-csit-integration:9d5805d-callback-409-detail-20261119` |
|---|---|---|---|
| 4aa54cc | v2 equipmentId 接受 CSIT 文字編號 | 已上線 | 已上線 |
| 9d5805d | 409 回應原因寫進日誌 | 已上線 | 已上線 |
| cf06d87 | worker 還原 Tesseract OCR 疊層與自我測試 | 映像內有 tesseract,應已上線(只確認執行檔,沒比對疊層內容) | 沒有這一層 |
| 30476da | 設備彙總:多值事實不算衝突 | 已上線 | 未上線(仍是舊版) |
| 4a6c330 | embedding 去掉頁面快照/圖片參考行 | 已上線 | 未上線(仍是舊版) |
| 8f92994 | PDF OCR(KM_CSIT_PDF_OCR=1 才啟用,預設關) | 未上線(pdf_ocr.py 不在映像內) | 未上線 |
| b39d329 | CI 測試映像補 pypdf==5.9.0(requirements.txt 與 lock) | 未上線(只改相依檔;worker 映像本來就有 pypdf) | 未上線;下次重建 API 映像會多裝 pypdf,加密 PDF 會被辨識為 ENCRYPTED_DOCUMENT |
| 0008911、99f3675、10c6e09 | 只有 PROJECT_MEMORY 紀錄 | 無程式 | 無程式 |

- 限制:只比對 CSIT 的兩個映像;km-da40-web 等其他映像未比對(#64 改到的檔案都在 csit_integration_v1/ 底下,預期不影響)。Dockerfile.worker-ocr 這類部署檔不在映像檔案裡,無法逐檔驗證。
- 同日發現(尚未修,需先討論):RCA 的驗收器(src/report_numeric/rca.py 的 `allowed_numbers`/驗收)會把韌體版本 `V0.0.7` 拆出 `0.7` 誤判為「證據包以外的數字」,基準測試 12 個案例中 10 個第一次回答被打回、多一輪修正。建議方案 B:證據裡出現過的三段以上點分版本字串,連同相鄰片段一併登記為允許數字(只擴大允許集合)。RCA 評估案例與結果在主機 ~/km-rca-eval/(合成案例,未進 git)。
- 原則(2026-11-24 使用者指示):RCA 的任何設計與修改,都不能碰到或影響真實 KM 與 CSIT 的現有功能與程式碼;若會影響,必須先討論。

## 2026-11-24 RCA 驗收器修正(PR #67)部署到 KM DEV
- 修改:`src/report_numeric/rca.py` 加 `_dotted_pairs`(+14 行),證據包或使用者問題裡出現的三段以上點分版本字串,相鄰片段登記為允許數字;只擴大允許集合,模型自己編造的版本仍會被抓到。新增 `tests/csit_v1/test_rca_verify_versions.py`(6 項)。PR #67 已合併進 main(合併提交 d002d3a),CI 腳本 695 通過、5 略過、0 失敗。
- 映像:以 `km-da40-web:rca-noise-95e19d0` / `km-test-web:rca-noise-95e19d0` 為底,只多一層 `COPY rca.py`,新標籤 `rca-verify-d002d3a`(兩個映像各一)。檔案內容取自修正提交 1435632,md5 `7aaa5e17…`;映像標籤用合併提交 d002d3a 命名,未另外核對合併提交裡此檔的內容。
- 部署(KM DEV,使用者授權):換前 CSIT 進行中任務 real/live=0、sim=0,搜尋 worker 兩個節點皆無執行中任務。只重建 `km-da40-web-1` 與 `km-da40-celery_search_worker-1`(`docker compose -p km-da40 --env-file ~/.km-control/planes/da40.env` 加原設定檔鏈,最後加 `~/.km-control/compose/km-da40.rca-verify.image.override.yml`,`up -d --no-deps`)。換後兩容器內 rca.py md5 皆為 7aaa5e17…,Celery 回應 pong,CSIT API、worker 仍 healthy 且映像未變。正式 KM(kb-*)與所有 CSIT 容器未動。
- 還原:設定檔鏈最後改成 `km-da40.rca-noise.image.override.yml`(舊檔未動),再對這兩個服務執行 `up -d --no-deps`。
- 限制:尚未用真實 RCA 請求做端到端測試;基準重跑只有 3 個案例加 c01 兩次,只代表方向。單位誤寫(dB 寫成 %)與數量詞(「其中一個」對 3)兩類驗收缺口尚未處理。

## 2026-11-24 RCA 頁面文字改為「測試報告差異分析」(靜態檔,不在 git)
- 原因:現行 RCA 實際是「差異比對加待驗證假設」,不是真正的根因分析,為避免讓使用者期待過高,使用者要求把名稱改為「測試報告差異分析」。
- 位置:`/srv/knowledge-base-production-rebaseline-20260829-v3/.frontend-build-runtime-user8/zones/csit/`(只被 kb-nginx 唯讀掛載;改主機檔案即生效,沒有重啟容器)。這兩個檔案不在 git,沒有 PR。
- `rca.html`:分頁標題、左側選單項目、頁面副標題、狀態列(`RCA 報告分析`/`RCA 分析` → `測試報告差異分析`);頁尾 `RCA 結果為待驗證的假設…` → `差異分析結果為待驗證的假設…`;區塊標題 `③ 可能的原因分析` → `③ 差異的可能原因`(新名稱由我擬定);後端未啟用的錯誤訊息 `RCA 後端尚未啟用…` → `差異分析後端尚未啟用…`。程式用的字串 `RCA is not enabled`、變數名 RCA_TITLE/RCA_NOTE、API 路徑 /api/rca/v1 沒動。
- `rca-nav.78869cc29c6f.js`:專區其他頁面的左側選單 `RCA 分析` → `測試報告差異分析`。檔名帶雜湊碼沒改,瀏覽器可能快取舊文字,需強制重新整理。
- 備份(同目錄):`rca.html.before-title-20261124`(改標題前)、`rca.html.before-footer-20261124`(改頁尾與區塊標題前)、`rca.html.before-errmsg-20261124`(改錯誤訊息前)、`rca-nav.78869cc29c6f.js.before-title-20261124`。還原:把需要的備份複製回原檔名;要完全還原則複製 `before-title` 的兩份。
- 限制:錯誤訊息平常看不到,只確認檔案內容,沒有在畫面實際觸發。API 路徑、後端模組與程式名稱仍叫 rca,沒有改。

## 2026-11-24 報告差異分析頁面:加入摘要與「能不能直接比」檢查(靜態檔,不在 git)
- 位置與備份:同上資料夾的 `rca.html`;換版前備份為 `rca.html.before-readability-20261124`(換版前已確認線上檔與修改底稿 md5 相同)。新檔 32,809 位元組,md5 `c640091fde1015e11792e3981d45c4ba`。不需重啟,瀏覽器需 Ctrl+F5。
- 內容:純前端,用比較結果現成欄位產生,不呼叫模型、不改後端、不動 API。結果區新增「摘要」與「這幾份報告能直接比嗎?」兩區塊;排序改為摘要 → 能不能比 → Pass/Fail 變化 → 重點範圍(依變化幅度由大到小)→ 原有統計/變因/明細/門檻/資料缺口。
- 判斷規則為我擬定、未經領域人員確認:測試日期相差超過 30 天算「不同」;韌體不同只標「不同」不計為前提問題;範圍層級的百分比只寫正負,不標退步/進步。
- 方向資料:此次真實比較結果顯示 `directions_defined` 有 23 個指標(退步 85、進步 47),先前「全為空」的說法已過時;誰何時填、是否經領域人員確認,沒有紀錄可證實。
- 驗證:用 KM 主機兩份真實 Throughput 報告的比較結果,在本機頁面(網路請求以測試資料取代)渲染,各區塊正常、主控台無錯誤;換版後以發布埠 3030 讀取回應 200 且含新區塊文字。只測過這一組;RvR、三份以上、單一變因情形未渲染;線上頁面尚未實際用瀏覽器看過。
- 還原:把備份複製回 `rca.html`。
- 未做:RvR 曲線疊圖、圖表、篩選、離門檻距離等第二、三優先項目;此檔案仍不在 git。

## 2026-11-25 設備 6666 分析結果 21 筆 vs 先前預期 22 筆(唯讀根因確認,Patty 要求)
- 結論:21 筆是目前資料的正確結果,KM 程式沒有 Bug,不需修改。22 筆是舊入庫資料的重算數字,不是目前資料該有的。
- Worker:KM-EQAGG-000007(2026-11-23 17:15 台北)與 000008(2026-11-25 09:21)同一個 worker_id、同一個容器(km-csit-v1-dev-worker-1,2026-11-23 13:47 啟動後 RestartCount 0),映像 km-csit-worker:embed-clean-20261123(sha256:1a7223b1...)。舊 Job 執行時新的衝突判斷已生效。
- 輸入:兩個 Job 的請求只有 requestId、requestedAt 不同;documents、kmJobId(KM-ING-000031/32)、analysisResultId、SHA256 完全相同;Result JSON 完全相同。用同一請求與資料離線重算(目前映像與 ~/km-agg-fix 原始碼各一次)得 21 筆,與實際回傳逐項相同,所以不是快取。
- 21/22 差異原因:資料差異。2026-11-23 17:13 兩個附件被重新送入,舊 KM-ING-000029/30(舊文件 ID 00d178a7…、443e6e2c…)狀態 Deleted、結果已清空,新文件 ID 5ba51829…、6e43ed00… 產生了不同的單檔分析(檔案 SHA256 相同,抽出欄位不同,例如廠牌 ANRITSU 變 Anritsu)。舊批:舊規則 15 筆規格+7 項衝突,新規則 22;新批:舊規則(映像 556643b)16 筆+5 項衝突,新規則 21。舊批多出的兩項衝突是 frequency 與 Supported 3GPP/3GPP2 Standards,新批沒有。舊批資料已不存在,22 無法重現。
- 單檔分析由模型抽取,推測同一檔案重新入庫會讓抽出欄位略有不同(推測,單檔結果沒有記錄所用模型)。
- 驗收建議:不要以規格筆數為準;看 0 項衝突,以及基本頻率、選配頻率、MIMO、多型號警告是否正確。
- 沒有做:未改任何資料庫、程式或 CSIT,未重送文件、未重跑 E2E、未啟用 OCR。

## 2026-11-25 相同內容文件:KM 只偵測、不阻擋(PR #69)與權限模擬的相關實測
- 決定:CSIT 送來「不同紀錄、內容相同(SHA256 相同)」的文件時,KM 先偵測、不阻擋、不合併。規格 v1.4.1 3.1 明寫不得以檔名或 SHA256 合併不同來源紀錄(同一檔案可能合法附在兩張申請單),且 KM 不是文件的權威。
- KM 現況(讀 KM DEV 的 v2 收件程式,未實際送請求驗證):只以識別碼去重,不看內容。同 eventId 重送回原 kmJobId;同 (sourceType, sourceEntityId, version) 已有 Accepted/Processing/Completed 工作回 CANONICAL_JOB_EXISTS;Failed 或 Deleted 的會被當成新的接受;已刪除版本回 DOCUMENT_DELETED。SHA256 只用於下載後比對 CSIT 宣告值(CHECKSUM_MISMATCH),不用於找重複。
- 版本取代(規格 v1.4/v1.4.1 第 6.1 節):新版帶 supersedes(舊文件 ID、舊版本、舊 SHA256);KM 先完成新版索引,再把舊版標 Superseded、不可供現行檢索;新版失敗舊版不動;永久刪除另走第 7 節精確刪除。KM 實作:標記向量片段 index_state=Superseded 與工作紀錄,不刪除;專區預設搜尋排除,問題含歷史字眼時才一併找(此為 KM 自加行為,規格未要求)。KM 不比較版本號大小,只檢查 supersedes 不得指向自己;沒帶 supersedes 的同內容新文件 ID 會成為另一份現行文件。TestReport 新版本不支援(REPLACEMENT_NOT_SUPPORTED)。規格沒定義權限在取代時是否繼承。
- PR #69(已合併,main 8c29d8e):新增 `src/csit_integration_v1/duplicate_content.py` 與 `tests/csit_v1/test_duplicate_content.py`。唯讀報告:掃 v1 測試報告、v1 文件專區、v2 三張工作表,依 SHA256 分組;同一文件的重試、Failed、Deleted、Superseded 不算;SHA256 相同但大小不同會標出;連線在伺服器端設為唯讀。不改既有檔案、不碰收件流程、無資料庫遷移。用法(worker 容器內):`python -m src.csit_integration_v1.duplicate_content [--json]`。CI:704 通過、5 略過(原 695)。**未部署**:KM DEV 目前映像沒有此檔,要用需重建 worker 映像並重啟 worker。
- KM DEV 真實資料試跑(唯讀):6 組內容相同文件,其中 5 組 TestReport(4、3、2、2 份,檔名如 SIT-SR-SC-NR-Handover-SCU2050-EV-V004.xlsx)、1 組 3 份 VendorFile(同一張螢幕截圖);最後一組檔名不同、內容相同(live-drill-report.xlsx 與 zone-report.xlsx)。不知道是真實重複上傳還是測試演練。先前只掃 v2 與文件專區而說「只有 1 組」是錯的,當時漏掃 v1 測試報告表。內容相同的兩份測試報告,差異分析比較結果會全為 0。
- 權限模擬實測(隔離測試堆疊,未碰 KM DEV 與正式 KM):內容相同、文件 ID 不同的兩份文件,KM 各自入庫(各有 kmJobId、各自權限),改其中一份權限不影響另一份。缺口:(1) 一份限制、一份公開時,公開副本讓無權限者讀到內容(規格決定的結果,要由 CSIT 在來源端保證相同檔案權限一致);(2) 專區問答先檢查「最符合問題的段落」使用者能否讀,不能就整題拒絕,相同內容時排序偏向較晚入庫的副本,導致有權限讀另一份的人被誤拒(實驗碼缺口,尚未修)。測試集合留有 4 份 twin-* 測試文件;測試腳本在主機 /tmp,未入庫。
- 未做:收件時日誌警告(會動共用的 v2_repository.py)、回報 CSIT、資料庫欄位(需契約變更與遷移);報告顯示權限一致性(主線無權限概念,僅實驗分支 #65 有);向 CSIT 確認權限繼承、歷史查詢、保留期限。

## 2026-11-25 重複偵測工具(PR #69)部署到 KM DEV
- 部署前:in flight 真實/模擬皆 0。只換 worker,API 不變(仍 km-csit-integration:9d5805d-callback-409-detail-20261119,啟動時間 11/20)。
- 做法:疊加映像,以現行 km-csit-worker:embed-clean-20261123 為底,只 COPY 一個檔案 `src/csit_integration_v1/duplicate_content.py`(取自 main 8c29d8e,md5 f73f4f79…,與審過版本相同),標籤 km-csit-worker:dup-report-20261125(sha256:72a61981fea356c66d5df2449aede7f2a788665222e2e923a2863d44fc0535d0)。改 `~/.km-control/csit-mode/images.env` 的 KM_CSIT_WORKER_IMAGE 後執行 `csit-mode.sh reapply`。
- 驗證:worker healthy,容器使用新映像,容器內檔案 md5 正確;worker 環境變數換版前後逐項相同;工具在容器內可執行並報出 6 組內容相同文件(與試跑一致),只讀。沒有送文件測試收件,也沒有看換版後 worker 日誌內容。
- 使用:`ssh da40_ai_gb10@100.65.63.58 "docker exec -w /app km-csit-v1-dev-worker-1 python -m src.csit_integration_v1.duplicate_content"`,加 `--json` 輸出 JSON。
- 備份與還原:`~/.km-control/dup-report-deploy-20261125/`(含 worker-inspect-before.json、建置內容)與 `images.env.before-dup-report-20261125`。還原:`cp ~/.km-control/csit-mode/images.env.before-dup-report-20261125 ~/.km-control/csit-mode/images.env && ~/.km-control/csit-mode/csit-mode.sh reapply`(回到 embed-clean-20261123)。
- 範圍:只在 KM DEV,不碰正式 KM、CSIT;收件流程沒改,文件仍照常接受、不阻擋。

## 2026-11-25 BUG-003 修正(PR #71)與收件時重複警告(PR #72)部署到 KM DEV
- PR #71(已合併,main 5c1cd69):`src/graphrag/__init__.py` 的 `GraphRAGPipeline.extract_entities` 原本把關係的來源實體名稱 `rel["source"]` 覆寫成文件名,`build_graph` 因此找不到實體、關係寫不進圖譜。改為實體名稱留在 `source`,文件名放 `doc_source`,寫入邊時 `r.source = rel.doc_source`(與 `extract_entities.py` 慣例一致)。`GraphRAGPipeline` 全專案沒有呼叫端,屬潛在缺陷,線上行為不變。新增 `tests/test_graphrag_relationship_source.py`(2 項,修正前失敗、後通過);該檔不在 CI 腳本收集範圍,不會自動執行。**未部署**(無呼叫端,不需要)。
- PR #72(已合併,main 8549b10):v2 收件(`V2Repository.submit_job`)交易提交後,另開唯讀連線(`SET TRANSACTION READ ONLY`)查三張工作表中 SHA256 相同、文件身分不同的有效工作,記一筆 WARNING(記錄器 `km.csit.duplicate_content`,內容含新舊 kmJobId 與 SHA256 前 12 碼)。只偵測不阻擋:工作照常接受、回應不變、不回報 CSIT。檢查在提交之後並以 try/except 包住,出錯(含資料庫錯誤)不會讓收件失敗或回滾;同 eventId 重播不重複警告。新增 `tests/csit_v1/test_duplicate_intake_warning.py`(6 項)。CI:710 通過、5 略過(原 704)。只涵蓋 v2 路徑,v1 測試報告與文件庫舊路徑沒有警告。未做反向驗證(移除實作看測試是否失敗)。
- 部署前唯讀檢查:三表筆數 24/26/32,SHA256 欄位無索引(全表掃描),新查詢實測 0.14 毫秒;資料到數十萬筆以上才需要補索引。
- 部署(KM DEV):部署前 in flight 真實/模擬皆 0,模式 real。API 與 worker 都換:疊加映像,各自以現行映像為底(API 底 km-csit-integration:9d5805d-callback-409-detail-20261119,worker 底 km-csit-worker:dup-report-20261125),只 COPY `v2_repository.py` 與 `duplicate_content.py`(取自 main 8549b10)。先確認兩底映像的 v2_repository.py 等於 #72 之前的 main(md5 309014c0…)才疊加。新標籤 km-csit-integration:dup-intake-20261125(811538c90177)、km-csit-worker:dup-intake-20261125(a042b1ce35ba)。改 `images.env` 後 `csit-mode.sh reapply`。API 重啟有短暫空窗(CSIT 是否重試未確認)。
- 驗證:兩容器 healthy、API 重啟 0 次、日誌無 error;容器內 v2_repository.py md5 87b7f06f… 與 main 相同。**沒有送測試事件,警告尚未在 KM DEV 實際出現**;要等下一個內容相同的 CSIT 文件進來才會看到。
- 備份與還原:`~/.km-control/dup-intake-deploy-20261125/`(api/worker-inspect-before.json、建置內容)、`images.env.before-dup-intake-20261125`。還原:`cp ~/.km-control/csit-mode/images.env.before-dup-intake-20261125 ~/.km-control/csit-mode/images.env && ~/.km-control/csit-mode/csit-mode.sh reapply`(回到 API 9d5805d-callback-409-detail、worker dup-report-20261125)。
- 範圍:只在 KM DEV,不碰正式 KM、CSIT、Shared Identity;契約、回應、資料表結構都沒改。
- 對照上一段:「未做」清單中的「收件時日誌警告」現已完成(僅 v2 路徑);回報 CSIT 與資料庫欄位仍未做。

## 2026-11-30 Phase 4 接續執行檢查點（尚未提交）

目前仍在 Patty 獨立 Workspace 與 patty/first-task，HEAD 為 bc2b88a51a1b07ba49530faa1d2933df802294e3。保留中斷前 tools/km_recovery、tests/recovery、config/recovery 的有效成果，未覆蓋既有業務程式。已完成版本方案、低負載唯讀容量 metadata、備份／還原工具核心、安全 Gate 與 age 合成檔案回圈；接續確認最終測試、完成六份 Phase 4 文件、Risk／Roadmap／記憶與本地 Commit。沿用 Phase 2／3 私有證據，不重新完整盤點。

正式備份、Qdrant Snapshot、Neo4j 管理登入、異地傳送、實際資料庫隔離還原均未執行或標為 PASS。未知完整容量、隔離證據與 Owner 核准只阻擋依賴它們的執行，不停止本地安全工具與文件工作。預期最終 Phase 4 PARTIAL、DR UNVERIFIED、KM DEV Not Ready；待驗證後記錄最後結果。本次不進入 Phase 5、不 Push／Merge／部署、不停止重啟或修改正式服務。
