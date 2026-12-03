# KM 固定接手階段與進度

> 2026-12-03 Owner 最新決議：取消額外接管驗收階段，直接接續 Anderson 原有 KM 功能開發；本表及後續檢查點全部保留為歷史，不再要求逐階段核准或另開驗收任務。原有 3030 為 Owner 指定 DEV，停止擴充額外隔離環境。依當次變更做必要 Build／針對性檢查與分批 Commit，遵守來源授權、Production 保護及私有發布限制；不重做既有完整系統驗收。

依 [權威規範](KM_DEVELOPMENT_GOVERNANCE.md) 管理。下列編號與順序由 Owner 指定，不得自行重編、合併、跳過或擴大。舊 OIDC Phase／WP 進度不替代本表。

| 階段 | 固定名稱 | 狀態 | 驗收與進入下一階段條件 |
|---|---|---|---|
| Phase 0 | 獨立開發環境建立 | 已完成（Owner 指定；本次核對 Workspace／Git） | 僅獨立 Workspace，不能推導 Runtime 隔離；先前 Smoke 的 TLS 限制仍保留 |
| Phase 1 | 建立 KM 開發管理規範 | 已完成，本地 commit `82b5b416` | 統一入口、治理／邊界／Gate／路線圖、文件檢查、無敏感新增、本地 commit；完成後停止 |
| Phase 2 | 正式系統完整盤點 | PARTIAL；最終收尾完成，個別證據保留受阻 | Owner 另行授權唯讀盤點；建立受控環境登錄、來源／runtime／依賴對帳、MISMATCH／STALE 清單 |
| Phase 3 | 版控與可重建部署 | 本地準備 PASS（缺件已同步縮斂）；實際可重建性 UNVERIFIED | 補足 source／Compose／override／image provenance，隔離重建驗證，不以 main 覆蓋現行系統 |
| Phase 4 | 備份與還原 | PARTIAL：工具已補信任分離 Gate；正式備份待金鑰／受保護執行身分／KM NAS | 與僅合成資料 Phase 5 可並行；Neo4j 停機另核准，不阻擋 DEV |
| Phase 5 | 建立真正的 KM DEV | 合成資料 DEV PASS／Ready；正式資料還原／正式部署未核准 | 正式資料還原與正式部署仍未核准；不得視為相同 Gate |
| Phase 6 | 自動化測試及部署 | PASS（僅合成資料隔離 DEV） | 120 測試、實際 Build／本地 Commit／部署／嚴格 HTTPS 登入 Smoke／Runtime SHA；故障 exit 78 與自動回復重驗 PASS；非正式部署或完整業務 E2E |
| Phase 7 | CSIT × KM 整合驗收 | PARTIAL（KM 端契約與隔離四庫 Stub E2E PASS；真實跨系統 CSIT DEV × 隔離 KM DEV E2E BLOCKED） | 雙方核定獨立 DEV 身分與網路放行後，執行真實跨系統合成資料 E2E 並共同驗收 |

Phase 2 Ready 只表示治理文件已可支援下一次受控盤點，不表示已執行 Phase 2，也不等於 DEV Ready 或部署授權。任何階段未通過，顯性記錄阻塞，不變更驗收定義。

## 接手與知識維護

根目錄 PROJECT_MEMORY.md 保存去敏進度與本次結論；最新適用聲明優先於附帶的歷史時間線。每次新任務重驗便宜且會變動的 Git／環境事實。架構與政策決策保存在決策登錄；執行結果保存在任務驗收紀錄，原始敏感 evidence 只留 repo 外受控位置。

後續任務驗收紀錄至少涵蓋：任務／Phase、授權範圍、Before／After SHA、變更檔案、根因與決策、驗證與限制、環境副作用、敏感掃描、未解決事項、下一階段狀態。不可將 historical PASS 沿用為現在 Runtime PASS。

## 2026-11-30 Phase 2 初始盤點檢查點（歷史判定）

[Phase 2 驗收](../inventory/phase2/KM_PHASE2_ACCEPTANCE.md) 為 PARTIAL；[盤點索引](../inventory/phase2/KM_PHASE2_INVENTORY.md) 與私有證據保留三方比對。Neo4j 明細、root／異地備份、外部網路與個人權限仍缺關鍵證據，Phase 3 Not Ready；未進入 Phase 3。KM DEV Not Ready，真正 DEV 固定在 Phase 5。P0 候選需 Owner 緊急核定，未進行修復。

## 2026-11-30 Phase 2 最終收尾（歷史 Readiness）

[驗收 Gate](../inventory/phase2/KM_PHASE2_ACCEPTANCE.md) 已依 Owner 指定範圍重評：Phase 2 PARTIAL，**Phase 3 Ready 僅限安全本地來源保全、版本對帳及候選 Compose／部署來源準備**；沒有會阻擋此限定範圍的關鍵未知。Neo4j 高權限授權／明細與個別權限證據仍受阻，不改標完成。

Phase 4 才建立備份／異地／隔離還原；Phase 5 才建立真正 DEV；Phase 6 處理自動化／監控／部署 Gate 與其他 Agent 驗收；Phase 7 做雙方 E2E。上述未實作不一律阻擋本地 Phase 3。P0 候選未解除，網路／Runtime 動作仍須 Owner 裁定與另行授權。

本次已停止，**未進入 Phase 3**；Ready 不授權正式部署、容器重建／重啟、DB／網路／Secret 變更或 Push／Merge。KM DEV Not Ready。

## 2026-11-30 Phase 3 本地準備（歷史檢查點）

[候選來源基準](../inventory/phase3/KM_PHASE3_SOURCE_BASELINE.md) 與 [驗收](../inventory/phase3/KM_PHASE3_ACCEPTANCE.md) 已交付：六份文件、公開模板／契約、私有來源保全與四組八槽候選／39＋19 矩陣。保全疑似敏感檔、缺 Dockerfile／精確設定等阻塞明列，實際 Build／Run／Restore／Rollback 均 NOT_RUN。

Phase 4 Ready 只表示來源、依賴、持久化與風險資訊足以開始備份還原規劃與核定，不要求提前完成 Phase 4；未執行或授權其實作。本次已停止，不進 Phase 4。KM DEV Not Ready，Phase 5／6／7 順序不變；正式 Runtime／DB／網路／Secret 與遠端 Git 均未變更。


## 2026-11-30 Phase 4 本地實作與驗收（歷史檢查點）

[Phase 4 驗收](../inventory/phase4/KM_PHASE4_ACCEPTANCE.md)：PARTIAL；已接續中斷成果，完成備份／還原工具、安全 Gate、去敏模板、58 項合成／Mock 測試（含真實 age／tar 合成檔案回圈）、六份文件與私有證據索引、本地 Commit。不重做 Phase 2／3 完整盤點，不改原始證據。正式 dump／Qdrant Snapshot／Neo4j 管理登入／異地／實際 DB 還原未執行；DR UNVERIFIED，未啟正式排程。

Phase 5 Not Ready 指實際建立 DEV Runtime：原 Phase 3 的 7 個缺 Dockerfile／4 個輸入缺件、私有來源與敏感審查、完整容量／隔離證據等必要前置仍未滿足。後續可另行做安全本地 DEV 草案與合成資料準備，不代表可建共享容器或部署。KM DEV Not Ready。RPO／RTO、保存與金鑰復原只屬未核准提案；Owner 最小核准清單集中在驗收文件。本次停止，不進 Phase 5；Phase 0–7 原序完整保留。

## 2026-11-30 Phase 4 收尾暨 Phase 5 本地前置準備（歷史檢查點）

[Phase 4 驗收](../inventory/phase4/KM_PHASE4_ACCEPTANCE.md) 維持 **PARTIAL**、**災難復原 UNVERIFIED**，但已完成 27 Volume 與 8 SQL 實測容量確認、儲存與認證條件盤點、各資料庫可執行備份與 `km-restore-iso` 隔離還原方案（Neo4j Community 維持 BLOCKED）、Phase 3 缺件同步處理（4 COPY 缺件修復、7 缺 Dockerfile 根因閉環、2 UNKNOWN 歸屬確認、27 項業務差異留私有待審、4 候選 Compose 補證 7/8 healthcheck）及 P0 候選防火牆補證（UFW `ENABLED=no`／`nftables` 停用）。

[Phase 5 本地前置](../inventory/phase5/KM_DEV_LOCAL_PREP.md)：**本地準備 PASS；Runtime Readiness Not Ready（KM DEV Not Ready）**。已完成獨立 `km-dev-isolated` Compose 候選、Secret 契約、Port 衝突檢查、6 CPU／10 GiB RAM／0 GPU 資源預算、合成測試資料、離線 CSIT Stub 及正式連線／Worker 阻擋 Gate（新增 13 項測試＋原有 58 項全 PASS＋離線 `compose config` PASS）；未啟動任何 DEV 容器或操作共享 Engine。全部待決事項已集中為 **APP-01 至 APP-07** 可直接決策之 Owner 核准清單。本次完成後停止，Phase 0–7 原序完整保留。

## 2026-11-30 APP-01 至 APP-07 接續執行（歷史檢查點）

依 Owner 核准決議由 Gemini／Antigravity 實機載入共同治理規範並接續執行：[Phase 4 驗收](../inventory/phase4/KM_PHASE4_ACCEPTANCE.md) 維持 **PARTIAL**、**DR UNVERIFIED**；已完成 APP-01 Test Qdrant 8 呼叫端依賴與最小影響方案、APP-02 情境 B 與 79–80 GiB 無重複計算容量 Safety Gate 修正、APP-03 正式 DA40 Qdrant `/cluster` `disabled` 驗證與 Owner 離線金鑰／簽章單次操作包、APP-04 兩個 Neo4j 實例授權唯讀盤點補齊與同版 `2026.03.1` 離線 Runbook、APP-05 `km-restore-iso` 四大真實資料庫引擎合成隔離還原全 PASS（演練後零殘留清理）、APP-06 [私有版控與來源審查](../inventory/phase3/KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md) 與 APP-07 非繞過 Gate 安全準備（59 recovery ＋ 14 dev_prep 測試全 PASS）。因 APP-03／05／06 必要前置尚待 Owner 親自操作與裁定，嚴守 Gate 未提前建立 `km-dev-isolated`，**Phase 5 本地準備 PASS／Runtime BLOCKED／KM DEV Not Ready**；39 個正式容器前後指紋完全一致，不進 Phase 6。

2026-11-30 後續（Owner 授權簡化決議）：`tools/km_recovery` 新增 `controlled_policy` 受控備份授權與 `0600` JSONL 稽核日誌作為離線 Ed25519 手動簽章之替代控制（免個人電腦工具，保留全數安全 Gate 與既有 `ed25519_signed` 模式），測試升至 **64 recovery＋14 dev_prep 全 PASS**。人工前置收斂為解密金鑰獨立保管位置、KM 專用 NAS 位置與 Neo4j 維護窗口三項；正式環境未修改。

## 2026-12-01 Owner 簡化執行決議（目前有效，取代先前相依 Gate）

Owner 明確核准 Phase 4／5 安全隔離並行；僅合成資料的 DEV 不再以正式全備份／異地／正式資料還原為前置。固定 Phase 編號不變。正式資料還原環境、正式 KM 部署仍是獨立核准事項。沿用既有 Compose／工具，已實際 Build／啟動獨立 DEV；登入基線採私有保全之 Runtime 來源，不以匿名 main 舊基線取代。當次實測、限制與存取方式見 [既有 Phase 5 文件](../inventory/phase5/KM_DEV_LOCAL_PREP.md) 最新節；未進 Phase 6／7。

CSIT 唯一權威原始文件／業務來源；KM 不建立第二套長期原件庫，備份排除 CSIT 已存原件、壓測、歷史 CI 與非必要實驗。既有正式攝入／暫存兩根目錄的有限檔案觀測為零，不推論全系統完全沒有重複副本；未讀檔內容、未刪除。KM 僅保全處理結果／必要控制／不可重建外部技術資訊與程式部署來源。

NAS 限既有公司設備之獨立 KM_Backup 與 KM 專用認證；不得借其他系統掛載／帳號。沒有核准公開加密收件人／獨立金鑰保管證據前，本機正式備份也不執行。Neo4j 停機另排。controlled_policy 保留但改為真正執行身分／root 信任錨／政策與 append-only 稽核權限分離，不以同帳號 SHA pin 宣稱安全。乾淨去敏新 Private Repository 為核定方向，舊 Git 歷史加密保全仍待金鑰；無 Push／Merge／遠端設定變更。Test Qdrant 內網化沿用 APP-01 方案，未重建既有容器，P0 候選持續列管。

## 2026-12-01 Phase 6 實際驗收（目前有效）

共用 `tools.km_dev_ready` 已完成真實流程與故障映像回復驗收；120 項測試全 PASS。限定 Web／獨立入口，跨工作樹鎖、錯誤環境拒絕、來源衝突／Build／安全 Gate、journal／自動回復與真實瀏覽器 Smoke；Commit、image identity、Runtime manifest 與 API SHA 對帳，65 個受保護容器、帳密及資料狀態不變。每次開發完成必跑，所有 Agent 依同一權威規範。結果與限制見 PROJECT_MEMORY 及 [既有 DEV 文件](../inventory/phase5/KM_DEV_LOCAL_PREP.md) 最新節；最終文件亦由同流程發布。

Phase 4 PARTIAL／DR UNVERIFIED 與 NAS／金鑰等待決並行，Phase 5 合成資料 DEV Ready；正式資料還原與正式部署仍未核准。Rollback 限映像／設定，不自動降版 DB；依賴／私有來源衝突與 Schema 修改必須先審查，不降低安全 Gate。

## 2026-12-01 Phase 7｜CSIT × KM DEV 整合檢查點（目前有效）

Phase 7 狀態：**PARTIAL**（不將 Stub E2E 冒充真實跨系統 DEV E2E PASS）。既有 `src/csit_integration_v1` 已具備 v1 / v1.3 / v1.4 / v1.4.1（Correlation Resolver + `analysis-results`）與設備跨文件綜合分析實作；四份 canonical schema SHA256 同步 PASS。本次修正 `tools/csit_simulator/km_local.py` 與 `drill.py`（補 `20261117` migration、`deletion_callback_scopes`、`equipment_aggregate_enabled`、v1 刪除 scope 與 v2 TestReport 換版 `REPLACEMENT_NOT_SUPPORTED` 保護對齊），升級 `deploy/dev-isolated/csit_stub.py`（記憶體內臨時 RS256 JWKS、`client_credentials`、scope 驗證、v1/v2 下載與 8 條 Callback 路由、Idempotency-Key 去重與故障注入，100% 向下相容），並新增 `tests/phase7_csit_dev` 與 `tools/phase7_stub_e2e.py`。

Stub 端對端全數 PASS：既有單元／整合測試 724 PASS、真實臨時 Neo4j／TimescaleDB 寫入測試 15/15 PASS、`tools.csit_simulator.drill` 85/85 PASS、獨立四庫 RS256 Shared Identity 端對端演練（含設備跨文件綜合分析、503 重試、409 `stale_manifest` 停止、四庫同步刪除歸零與 tombstone 防復活）32/32 PASS；演練臨時容器與網路均已完全清除。真實跨系統 CSIT DEV × 隔離 KM DEV E2E 明確標示 **BLOCKED**：既有 `km-csit-integration-api` 綁定於既有 DA40 資料層與正式 LLM，不可共用其憑證或資料層；須待 CSIT 端為新隔離 KM DEV 註冊獨立 DEV Client Credentials／Audience、設定獨立 KM DEV 目標路由並獲授權開啟受控出站白名單與隔離 DEV Worker 後再行雙方聯測。本次透過共用 `tools.km_dev_ready run` 完成本地提交、DEV 部署與 Smoke 驗收，無 Push／Merge，65 個受保護容器不變。

## 2026-12-01 統一 DEV 接續（PARTIAL）

Owner 核准獨立 LAN 入口與指定 CSIT DEV 整合，不改 Phase 0–7 編號。沿用既有程式、隔離 DB 與 Phase 6 部署；inbound-only API、/32 雙重來源限制、精確 HTTPS 出站、專用 age 交付及 Worker 設定已準備。正式環境與原 PUBLIC 遠端不動。OIDC／Worker 仍待加密 Secret、內部 DNS 與雙方真實驗證，Phase 7 保持 PARTIAL；不得把個別安全前置 PASS 擴大為統一 DEV E2E PASS。

本次安全交付：142 測試、實際 Build／DEV Ready 部署／嚴格 HTTPS Local Login／登出、7 API × 2 拒絕案例、獨立 metadata DB health、IdP Discovery／JWKS、入口來源 ACL 與精確出站實測 PASS。Worker 尚未啟動，OIDC 維持 disabled；缺加密 Secret、內部 DNS 及雙方真實驗證。最終收尾同流程部署並驗故障回復，精確 SHA／結果留 Git 外驗收；正式環境未改，無 Push／Merge。


## 2026-12-02 功能開發 Phase 1：統一權限與一致性（候選，未部署）

接手 Phase 0–7 編號與歷史狀態保留；本節是 Owner 新增的功能階段。基準 Git `a89ad6c6f31b391f4e80fdf3aa4804892bc0d606`，既有 Runtime `370f2af64edcb65727067a8dd15106266bff7a38`。

已完成本地候選：共用資料授權投影與 fail-closed 邊界、DEV Collection Registry、環境區隔 Job ID、檢索及引用／快取／LLM Context 檢查；沿用既有離線 CPU 模型、Build、Secret 與部署工具。未新增帳號或部門權威來源。新測試使用合成資料；來源 ACL 缺失時不能以 fixture 權限代替真實 CSIT 權威。

驗收目前為 PARTIAL／DEV Ready BLOCKED。必要 unittest 213 項通過；獨立臨時 schema 的相關 PostgreSQL 測試 12 項、新增 Job ID／實際 DEV Qdrant 測試 3 項通過。既有專區回歸 62 PASS／33 FAIL，已納入共用 DEV Ready Gate，未改舊測試預期來取得 PASS。原 Runtime 的 HTTPS／登入／登出 Smoke 與正式連線阻擋驗證通過，不能視為新權限功能驗收。

剩餘必要事項：CSIT 提供可驗證的每份文件／版本共享核准、部門、使用者授權及撤銷契約，確認 KM 自有 Client 的身分版本驗證權限；KM 完成真正來源 adapter、數值／圖譜／匯出等適配及既有專區回歸。V2 TestReport 尚無 V1 數值、圖譜、向量共同換版與復原流程，保留 `REPLACEMENT_NOT_SUPPORTED`，不能僅移除 Guard。本人 SSO／入口切換未驗收 Gate 保留。

正式環境、3030、現行 Runtime、既有資料與正式資料庫不改；本次不部署、不 Push／Merge。候選設定、Build manifest、真實來源對照、原始失敗報告與敏感測試證據均在工作區外受控保存。

## 2026-12-02 功能開發 Phase 1：權威 ACL 接續驗收與隔離 DEV 部署（PARTIAL）

接續候選 `3bdc5a89` 與 CSIT 權威契約 `67ec06e5`，保留 Codex 既有 36 檔成果並補齊 5 檔雙 SHA 覆蓋審查、`dev_web` 7444 權威 ACL 出站、字串型設備編號支援與隔離 DEV `km_csit_access_policy_fences` 冪等遷移。全量測試 326 項（231 unittest＋95 專區 pytest，原 33 項失敗全數修正）與隔離四庫資料／生命週期實測 103 項（23＋80，保留 TestReport V2 `REPLACEMENT_NOT_SUPPORTED`）全數 PASS；並透過共用 `tools.km_dev_ready run --rehearse-rollback` 完成 Web／Ingress／Worker 實際部署、Runtime SHA 對帳、Smoke 與失敗回復演練。真實 CSIT DEV 4 份合成文件 ACL 均回 200（均為 `CsitInternal`），但 4 個合成測試 Subject ID 回 404 且缺少跨部門測試文件與身分，故真實跨部門 E2E 待 CSIT 補充資源，Phase 1 維持 **PARTIAL**，不進入 Phase 2。
