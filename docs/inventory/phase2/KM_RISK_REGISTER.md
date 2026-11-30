# KM Phase 2 風險登錄（去敏）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。原始盤點表各列採用此時間窗；後加收尾小節以該節標示時間為準；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

優先級：P0 可能立即造成重大安全／資料損失；P1 服務穩定／可重建／災難復原；P2 開發／測試／維運；P3 文件與一般技術債。優先級不是已發生事故的斷言。

**統計：P0 候選 1、P1 6、P2 4、P3 2，共 13 項。** P0 候選已在盤點過程立即回報；尚未證明網際網路路徑或外洩，不擅自修復。每項 disposition 都是待 Owner 核定的後續工作，不構成本次變更授權。

| ID | 優先級 | 問題 | 證據強度／限制 | 證據 | 建議處理階段 |
|---|---|---|---|---|---|
| P0-01 | P0 候選 | 資料服務存取控制與網路邊界組合需緊急 Owner 核定 | 收尾仍為候選：metadata 讀取驗證缺口已知；外部路徑 UNKNOWN，未證實外洩 | P2-NET／P2-DB | Owner 優先裁定；不阻擋純本地 Phase 3 準備；變更另核准 |
| P1-01 | P1 | 現行部署鏈有 Compose 缺件 | 4 檔／8 running 容器；未做重建 | P2-RUNTIME | Phase 3 |
| P1-02 | P1 | Runtime 與 main 漂移及未版控程式／靜態內容 | 已確認；不能以 main 直接覆蓋 | P2-CODE | Phase 3 |
| P1-03 | P1 | 災難備份、異地與隔離還原缺驗收證據 | root／主機外範圍 BLOCKED／UNKNOWN；同機快照不是 DR | P2-BACKUP | Phase 4 |
| P1-04 | P1 | 日常健康／品質監控停用及告警未閉環 | 停用排程 MATCH；告警收件 UNKNOWN | P2-BACKUP | Phase 6 |
| P1-05 | P1 | 歷史對外服務邊界與風險核准未閉環 | 本次仍監聽；外部可達及 Firewall UNKNOWN | P2-NET | Owner 補證；Phase 5／6 |
| P1-06 | P1 | PUBLIC main 未保護、本地獨有設定提交與舊 repo refs 風險 | main protected=false；nginx 提交未在遠端 branches | P2-GIT | Phase 3／6 |
| P2-01 | P2 | 尚無本次真正隔離 KM DEV | 只有 Workspace；既有環境不是新 DEV | P2-RUNTIME／P2-AGENT | Phase 5 |
| P2-02 | P2 | 測試 fixture 可對 TEST_DATABASE_URL 套用 Migration | 靜態確認，未執行；需核定隔離 guard | P2-AGENT | Phase 5／6 |
| P2-03 | P2 | Neo4j 明細、個人存取與跨庫一致性缺證據 | Neo4j 管理來源已知但高權限核准不足；個人權限／跨庫驗收未閉環 | P2-DB／P2-NET | 補證保留；不阻擋純本地 Phase 3；實作 Phase 5／7 |
| P2-04 | P2 | 其他 Agent 的實機載入與權限 enforcement 未驗證 | UNVERIFIED；不以入口檔存在當 PASS | P2-AGENT | Phase 6 |
| P3-01 | P3 | 歷史 manifest 與目前來源不同 | 47 項逐項兩維分類；不改 manifest | P2-MANIFEST | Phase 3 |
| P3-02 | P3 | 歷史交接狀態、責任與 RPO／RTO 尚未全部核准收斂 | 建議目標不是正式 SLA；不以舊日期當現況 | P2-HANDOFF／P2-BACKUP | Phase 3／4／6 |

所有風險目前均未在本任務修復。固定 Phase 0–7 不重編、不跳階；緊急風險若需例外處置，應由 Owner 另行明確授權，Agent 不能自行切入修復或 Phase 3。

## Phase 2 收尾：風險與 Readiness 分開判定（歷史 Gate）

收尾補證時間（UTC）：2026-11-30T05:54:14.594671+00:00。沿用並校驗原 26 份私有證據，不重做完整盤點；新證據 ID：P2-CLOSEOUT。

風險數量不變：P0 候選 1、P1 6、P2 4、P3 2。未確認 P0／未修復風險不能被改寫成安全 PASS；同時也不能把 Phase 4–7 的未實作事項全部當作 Phase 3 本地準備的 blocker。

Phase 3 處理來源保全、版本一致性與 Compose 候選重建；Phase 4 處理備份／異地／隔離還原；Phase 5 才建立真正 DEV；Phase 6 處理自動化／監控／部署 Gate；Phase 7 進行 CSIT × KM E2E。Neo4j 補證、個人權限與外部存取未知只阻擋依賴它們的操作，未授權的操作繼續禁止。

**Phase 3 Ready，限定範圍見 [收尾 Gate](KM_PHASE2_ACCEPTANCE.md)。** 這不是 Owner 接受 P0 風險，也不是正式部署／容器重建／資料庫變更許可；本次沒有進入 Phase 3。

## Phase 3 本地準備檢查點（2026-11-30）

原 P0 候選 1、P1 6、P2 4、P3 2 共 13 項不變，沒有因候選或語法通過而解除。來源保全遇到的 3 個唯一程式疑似敏感內容、15 個部署來源排除，以及 7 個缺 Dockerfile、4 筆 COPY／ADD 輸入缺件／未知啟動契約，歸入 P1-01／P1-02 的具體準備缺口；不另建重複風險或把未還原設定填成猜測。

[Phase 3 驗收](../phase3/KM_PHASE3_ACCEPTANCE.md)：本地準備 PASS、實際可重建性 UNVERIFIED、Phase 4 Ready（來源／依賴／volume／風險足以開始規劃與核定），不代表正式備份／還原已授權或完成。敏感檔、原 context／image lineage、health／env、私有版本控制及業務差異須 Owner 指定 reviewer；原 Neo4j／P0／Firewall／權限／備份與 Agent 風險仍保留。


## Phase 4 本地實作檢查點（2026-11-30）

原 13 項風險與歷史 manifest 分類不變，沒有關閉 P0 候選或 Neo4j／Firewall／權限／來源缺件。P1-03／P3-02 已補備份還原工具、安全 Gate、容量不足／授權／隔離負向測試、加密合成檔案回圈、RPO／RTO 與保存提案，但正式備份／異地／實際 DB 還原／跨庫與金鑰復原仍未驗證，不能認定已具災難復原能力。

完整 Graph／Vector／27 Volume 大小與來源 Snapshot／還原容量未知，正式容量 Gate 阻擋；SQL 大小可得不代表全系統足夠。隔離布林欄位與 Owner 簽章是聲明檢查，不是實際 Network／Volume 隔離的自動證明。P2-01 的真正 DEV 尚未建立；P2-03 的 Neo4j 管理授權仍 BLOCKED，不讀密碼、不停正式服務取 dump。

P1-01／P1-02 繼續保留 7 個缺 Dockerfile、4 筆 COPY／ADD 缺件、27 項內容未見可達 Git、2 項 UNKNOWN、14 項程式觀測因敏感停複製（3 唯一內容）、15 項部署來源排除、4 候選未重建及私有版控未核定。[Phase 4 驗收](../phase4/KM_PHASE4_ACCEPTANCE.md) PARTIAL，災難復原 UNVERIFIED，Phase 5 實際 Runtime Not Ready；可安全本地準備不等於執行授權。本次不啟排程、不做正式操作、不進 Phase 5。

## Phase 4 收尾暨 Phase 5 本地前置檢查點（2026-11-30）

證據 ID：`P4-CLOSEOUT-P5PREP`。原 13 項風險編號與歷史判定完整保留，未將任何未實測或待授權風險改標關閉：

- **P0-01（P0 候選，升級警示）**：補證主機 `/etc/ufw/ufw.conf` 為 `ENABLED=no` 且 `nftables` 為 `inactive`，確認 Test Qdrant 全介面無讀 Key 之區網／同網段暴露；外網可達性仍待網路管理者核對上游 Firewall／NAT，已列為 Owner 核准項 **APP-01** 優先處理，未擅自改動網路。
- **P1-01／P1-02（Phase 3 缺件縮斂）**：4 筆 COPY `data/` 缺件已於獨立 Workspace 根目錄 `Dockerfile` 安全修復；7 缺 Dockerfile 確認全為外部副本脫離原 context；2 項 UNKNOWN 確認歸屬本機 ACL 實驗分支（`feature/zone-acl-experiment-20261121`）；27 項業務差異、3 敏感停止複製檔、15 排除部署檔與私有版控方案持續保留至 **APP-06**；4 候選 Compose 補證 7/8 無密鑰 healthcheck，實際可重建性維持 UNVERIFIED。
- **P1-03／P3-02（Phase 4 容量解除 UNKNOWN，DR 維持 UNVERIFIED）**：已透過低負載唯讀方式補齊全部 27 Volume 實測容量（~33.06 GB）與 8 SQL 邏輯大小（~1.85 GB），完成各庫可執行備份／隔離還原方案與空間模型；正式備份、異地（無 KM 專用 NAS 掛載）、Neo4j Community 離線維護窗（維持 BLOCKED）與隔離還原實測集中列為 **APP-02 至 APP-05**。
- **P2-01／P2-02（Phase 5 本地準備 PASS，Runtime Not Ready）**：已交付獨立 `km-dev-isolated` Compose 候選、Secret 契約、零衝突 Port 配置、6 CPU／10 GiB RAM／0 GPU 資源預算、合成測試資料、離線 CSIT Stub 及正式連線／Worker 阻擋 Gate（13 項測試 PASS）；實際建立 DEV Runtime 仍待 **APP-07** 與 Phase 4 前置完成。

## APP-01 至 APP-07 接續執行檢查點（2026-11-30）

證據 ID：`APP01-07-EXEC`。原 13 項風險編號維持不變：

- **P0-01（維持 P0 候選）**：APP-01 完成 Test Qdrant 8 個呼叫端依賴分析（含 3 個 `host.docker.internal:6335` 依賴與全數無 API Key）及兩階段最小影響＋Rollback 方案；未擅自重建容器、未取得上游 Firewall／NAT 證據，外網暴露仍 UNKNOWN。
- **P1-01／P1-02（APP-06 技術安全審查完成）**：交付 [KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md](../phase3/KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md)，完成 27＋2＋3＋15 項目技術分類與 Private Repo 遷移評估，待 Owner 拍板業務取捨與 Repo 歸屬。
- **P1-03／P3-02（APP-02/03/04/05 重大進展，DR 維持 UNVERIFIED）**：核定情境 B 與 79–80 GiB 無重複計算容量模型並修正 Safety Gate；正式 DA40 Qdrant `/cluster` 實測 `disabled`；`km-restore-iso` 完成四大真實資料庫引擎合成隔離還原實測 PASS（清理零殘留）；正式首次備份、Neo4j 停機維護窗、異地儲存與正式資料還原仍待 Owner 人工操作與授權。
- **P2-03（部分解除）**：依 APP-04 授權完成正式與 Test Neo4j 唯讀盤點（Database／Node／Rel／Label／Type／Index／Constraint 補齊）；跨庫正式對帳與個人權限驗收仍保留。
- **P2-04（部分更新）**：本次 Gemini／Antigravity 已實機讀取並載入 `GEMINI.md`、`AGENTS.md` 與共同權威規範；其他未實機測試工具及 OS／CI 技術強制權限仍留 UNVERIFIED。
- **P2-01（Phase 5 Runtime 嚴守 Gate）**：APP-07 非繞過 Gate 安全準備完成（14 項測試 PASS 含 CSIT Stub 實機 loopback HTTP 測試），因 APP-03／05／06 必要前置未齊，未提前建立 `km-dev-isolated`，KM DEV 維持 Not Ready。
