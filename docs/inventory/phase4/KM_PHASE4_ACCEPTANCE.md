# KM Phase 4 驗收與 Phase 5 Readiness

2026-11-30（Asia/Taipei）。**Phase 4 PARTIAL；災難復原 UNVERIFIED；Phase 5 Not Ready（實際建立 DEV Runtime）；KM DEV Not Ready。** 已完成目前可安全執行的本地工具、Gate、合成／Mock 測試與文件；未取得授權的正式備份／Snapshot／異地／實際還原不冒充 PASS。本次完成後停止，不進 Phase 5。

Before SHA：`bc2b88a51a1b07ba49530faa1d2933df802294e3`。本次 Commit SHA 由包含本檔的本地提交識別並於最終回報提供，避免提交內容自我引用。Workspace／分支／主機與原任務基準一致；恢復中斷時先確認 HEAD／工作樹，保留三個新目錄內的工具成果，再接續完成，不重新完整盤點。

## 逐項驗收

| 項目 | 結果 | 證據及限制 |
|---|---|---|
| 1 備份／還原範圍 | PASS（範圍定義） | 八 SQL 實例、兩 Graph、兩 Vector、Phase 3 來源／部署、Secret 分流；精確資源在私有矩陣，未代表資料已備份 |
| 2 版本相符方案 | PASS（方案與命令測試） | PG16、Timescale 2.17.2、Qdrant 1.16.2、Neo4j 2026.03.1 Community；真實 DB 備份／還原相容性 UNVERIFIED |
| 3 安全備份工具 | PASS（限定本地驗證） | 明確 config、Dry Run、鎖、UTC ID／元件窗口、加密／SHA／manifest、失敗保留舊備份、timeout／限速、retention 僅規劃 |
| 4 還原工具 | PASS（合成檔案／Mock） | 安全解包、隔離 Gate、SQL／Timescale／Qdrant／Neo4j 轉接器；globals 只驗預置角色，不執行原始角色 SQL；引擎實際還原未驗 |
| 5 Preflight／Restore Gate | PASS（合成正負測試） | 空間／負載／RAM／目標／版本／scope／簽章／隔離聲明、來源識別缺失均拒絕；不代表真實網路隔離已驗 |
| 6 合成／Mock 測試 | PASS | 獨立 unittest 58 項，0 失敗、0 錯誤、0 略過；ResourceWarning 視為錯誤；無 DB 連線或容器啟動 |
| 7 正式備份實際執行 | NOT_RUN／BLOCKED_OWNER_APPROVAL | PG／Timescale dump、Neo4j dump、Qdrant Snapshot 均未執行；容量與最小權限尚待核定 |
| 8 備份檔案完整性 | PASS_SYNTHETIC_ONLY | 真實 age／tar、SHA、解密回圈與原檔相同；正式備份完整性 NOT_RUN |
| 9 異地備份 | NOT_RUN | 核准目的地／介質／金鑰保管／額度未具備，不假設 NAS 可用 |
| 10 實際隔離 DB 還原 | UNVERIFIED | 沒有核准隔離 Runtime；未在共享 Engine 建容器；合成檔案回圈不是 DB 還原 |
| 11 跨 DB 一致性 | UNVERIFIED | 離線對帳工具／缺失與 orphan 測試 PASS；正式資料未對帳；非跨庫原子備份 |
| 12 RPO／RTO | 提案已建立；實測 UNVERIFIED | 24h RPO、4h／8h 單服務 RTO 僅建議，Neo4j 待窗口；全系統 UNKNOWN，未 Owner 核准 |
| 13 正式服務保護 | PASS（本次操作邊界） | 39 個原有 KM running 容器的 ID／image／state／StartedAt／RestartCount 與既有證據一致；未改服務、DB、Secret、Network／volume；不是完整功能 Smoke／效能驗收 |
| 14 PUBLIC 內容安全 | PASS（限定掃描及審閱） | 只有通用工具、合成測試、安全模板及去敏文件；私有證據、正式資料／設定／Secret 不 stage；規則不能保證識別所有未知 Secret 形式 |
| 15 本地提交／乾淨工作樹 | 本地 Commit 交付，提交後核對 | 明確檔案範圍、父 SHA／工作樹與安全檢查結果在私有證據；無 Push／Merge／部署 |

測試命令：`python3 -B -W error::ResourceWarning -m unittest discover -s tests/recovery -v`。此獨立 discovery 不載入其他 conftest 或可能套 migration 的既有 fixture。執行環境 Python 3.12.3、age 1.3.1、cryptography 41.0.7；既有 lock 的 cryptography 50.0.2 未重新安裝驗證，不宣稱完整依賴 CI 已通過。

關鍵負向情境：缺／過期／竄改／scope 不符核准、缺 Snapshot 額外核准／容量／拓撲、live Neo4j、資料大小未知、空間不足、高負載、低 RAM、路徑／權限／symlink、正式或重疊還原目標、未列來源資源、缺隔離條件、manifest 綁定／版本漂移、既有 Qdrant collection、checksum 破壞、tar traversal、逾時／中斷、不刪舊備份、禁止 retention 刪除、raw error 遮罩、inventory null／UNKNOWN 不得 MATCH。SQL／Timescale／Neo4j／Qdrant 命令順序採 Mock；唯一實際還原的是本次產生的合成檔案。

## 容量與私有證據

受控 Phase 4 索引（evidence ID `P4-RECOVERY`）保留原 Phase 2、收尾及 Phase 3 索引 SHA、版本來源參照、低負載容量 metadata／不足項、精確範圍矩陣、工具版本／hash／測試摘要、合成回圈與最後容器指紋。索引與原始證據在 Git 外 0700 目錄、0600 檔案；加密測試私鑰另放、不納索引或 Git。不覆寫原 Phase 2／3 索引／物件。

SQL 大小可得、27 Volume 大小無讀權，Graph／完整 Vector／來源 Snapshot／隔離還原預算未知。可用主機空間不等於全備份容量已充分；正式容量 Gate 仍 BLOCKED。合成檔案約 0.05 秒回圈只屬測試，不是 DB／正式 RTO。原來源保全不是完整資料備份或異地副本。

## Phase 3 缺口與原風險持續追蹤

保留 7 個 Build Context 缺 Dockerfile、4 筆 COPY／ADD 缺件、27 項內容未見於可達 Git、2 項原因未知、14 項程式觀測因疑似敏感停止複製（3 個唯一內容）、15 項部署來源排除、4 份候選 Compose 未重建、PUBLIC 私有版本控制方案未核定。歷史 47 項 manifest 不改成一致。P0 候選、Neo4j 管理登入 BLOCKED、Firewall／個人權限／其他 Agent 未驗證均未解除；[Risk Register](../phase2/KM_RISK_REGISTER.md) 原 13 風險不重編。

## 一次核定的最小 Owner 事項

1. 核定每個 Database／Collection／角色／來源檔的精確範圍與責任人、可用最小權限及受控 credential references；不要提供明文密碼。Neo4j 管理權限仍須獨立核准；優先提供核准離線副本／既有備份與必要管理查詢結果，**本任務不要求停止正式 Neo4j**。
2. 核定全資源大小、來源 Snapshot 與目標／還原空間、安全裕度及低負載窗口；Qdrant single-node 證據與 source_snapshot 操作須明確核准，不以一般唯讀授權代替。
3. 核定 Owner 信任公鑰／config／manifest SHA 簽章程序、age 公開收件人、獨立金鑰保管與復原、Secret／TLS 另路加密保全，不把真實 Secret 寫入 Git 或命令列。
4. 核定企業受控異地目的地、兩種介質、傳輸與保留政策、存取及容量額度；未核准不傳送任何公司資料。
5. 提供核准的真正隔離還原 Runtime／Network／Volume／空 DB／獨立帳密與 no-worker／no-CSIT-egress 證據；必要時另核准共享 Engine 建立容器，但本次不自行進入 Phase 5。
6. 指定 Phase 3 缺件／敏感來源 reviewer 及私有版控方案；核准後再執行正式備份、目的端 checksum、實際單庫還原／跨庫對帳／DR 演練。RPO／RTO 以演練實測後核定；本次不請求部署或修復 P0 的默示授權。

## Phase 5 Readiness Gate

| 前置項目 | 狀態 |
|---|---|
| 私有來源基準與敏感審查 | 已保全部分；私有版本庫與排除內容待核定 |
| Compose／Build Context／Dockerfile／COPY 輸入 | 候選有；7＋4 缺件及實際可重建性未解決 |
| 容量與資源規劃 | 工具 Gate 有；完整儲存／來源 Snapshot／DEV 額度未知 |
| Network／Volume／credentials／egress 隔離 | 設計與簽核 Gate 有；未建立／未實際驗證 |
| 合成資料／備份還原工具／正式保護 | 本地測試通過；實際 DB／整體復原未驗 |

**可進行：** 未連正式服務的本地 DEV 配置草案、缺件與來源差異分析、合成資料方案與核定準備；須在後續另行啟動任務，並遵守固定 Phase 順序。**不可宣稱：** 實際建立 DEV Runtime 已 Ready、KM DEV Ready 或災難復原 VERIFIED。本次不自動進入 Phase 5。Phase 6 排程／告警／CI 與 Phase 7 E2E 尚未實作，不單獨當作安全本地準備的 blocker。

## 交付入口

- [備份政策](KM_BACKUP_POLICY.md)／[範圍矩陣](KM_BACKUP_RESTORE_MATRIX.md)
- [備份程序](KM_BACKUP_RUNBOOK.md)／[隔離還原程序](KM_RESTORE_RUNBOOK.md)／[災難復原計畫](KM_DISASTER_RECOVERY_PLAN.md)
- [工具入口](../../../tools/km_recovery/__main__.py)／[安全核心](../../../tools/km_recovery/core.py)／[轉接器](../../../tools/km_recovery/adapters.py)
- [58 項測試](../../../tests/recovery/test_recovery.py)／[去敏 config](../../../config/recovery/config.example.json)／[核准格式](../../../config/recovery/approval.example.json)
- [固定 Roadmap](../../governance/KM_HANDOVER_ROADMAP.md)／[PROJECT_MEMORY](../../../PROJECT_MEMORY.md)

最終公開交付檢查：16 個授權檔案、30 個本地文件連結有效、8 類敏感模式掃描與人工審閱完成；1 個命中為使用 example.invalid 的合成 userinfo 拒絕案例，已分類為測試資料，未解決敏感命中 0。未配置模板如預期 BLOCKED；固定 Phase 0–7 順序完整、git diff --check 通過。此檢查不包含完整歷史掃描。

---

## 2026-11-30 Phase 4 收尾暨 Phase 5 本地前置補充驗收

Before SHA：`852a0c6ce8a8f2bbf4358ace05ecea07a6bfbf14`；證據 ID：`P4-CLOSEOUT-P5PREP`。最終狀態：**Phase 4 PARTIAL（容量與可執行方案前置已就緒，實際正式備份與隔離還原仍 NOT_RUN／UNVERIFIED）；災難復原 UNVERIFIED；Phase 5 本地準備 PASS；Phase 5 Runtime Readiness Not Ready（KM DEV Not Ready）。**

### 收尾完成項目

| 項目 | 結果 | 實測證據與剩餘限制 |
|---|---|---|
| 1. 27 Volume 與 8 SQL 實測容量確認 | **PASS** | 透過低負載唯讀 Docker 容量查詢取得 27/27 Volume 大小與容器歸屬，合計 ~33.06 GB（30.79 GiB）；正式核心 ~7.47 GB、Test 實例 ~24.78 GB（含 Test Qdrant 18.92 GB）、實驗／已停 CI ~0.81 GB；8 SQL 邏輯總量 ~1.85 GB；本機可用 ~1.1 TB（詳細對照於受控私有證據） |
| 2. 儲存、認證與金鑰執行條件盤點 | **PASS（盤點完成；前置待核准）** | 本機無 KM 專用 NAS／異地掛載；尚未建立 `.pg_service.conf`／`.pgpass`；尚未建置正式 Ed25519 簽章公鑰 pin 與 KM 專用 age 加密金鑰對；Test Qdrant 已測 `/cluster` disabled（single-node），正式 Qdrant 執行前須補測內部 `/cluster` |
| 3. 各資料庫與來源可執行備份／還原方案 | **PASS（方案定案）** | 已於 [備份矩陣](KM_BACKUP_RESTORE_MATRIX.md)、[備份程序](KM_BACKUP_RUNBOOK.md)、[隔離還原程序](KM_RESTORE_RUNBOOK.md) 補齊 PG/Timescale、Qdrant、Neo4j（維持 BLOCKED，不停正式服務）、Git bundle＋Phase 3 allowlist、加密／異地與 `km-restore-iso` 隔離還原配置 |
| 4. Phase 3 遺留缺件同步處理 | **PASS（可安全處理項完成）** | 4 筆 COPY `data/` 缺件已修正根目錄 [Dockerfile](../../../Dockerfile) 並離線驗證通過；7 個缺 Dockerfile 已確認全為外部副本脫離原 context（原 repo／正式基線皆存在）；2 項 UNKNOWN 確認歸屬 ACL 實驗分支；27 項業務差異保留私有保全不入公開 Git；4 候選 Compose 補證 7/8 無密鑰 healthcheck，詳見 [Phase 3 驗收](../phase3/KM_PHASE3_ACCEPTANCE.md) |
| 5. Phase 5 KM DEV 本地前置準備 | **PASS（本地準備）** | 已交付 [Phase 5 本地前置文件](../phase5/KM_DEV_LOCAL_PREP.md)、`deploy/dev-isolated/`（Compose、Secret 契約、合成資料、離線 CSIT Stub）與 `tools/km_dev_prep/` 安全阻擋 Gate；13 項新測試＋58 項原有 recovery 測試全 PASS＋離線 `compose config` 退出碼 0；未啟動任何容器 |
| 6. P0 候選補證 | **保留 P0 候選（升級警示）** | 本機 UFW 靜態設定 `ENABLED=no` 且 `nftables` 為 `inactive`，結合 Test Qdrant 綁定通配介面且唯讀路徑未強制 API Key，LAN／同網段暴露已確認，外網路徑仍 UNKNOWN，詳見 [網路安全盤點](../phase2/KM_NETWORK_SECURITY_INVENTORY.md) |

### 集中式 Owner 核准清單（可直接決策）

| 編號 | 核准主題與操作目標 | 建議執行方式 | 所需權限與認證參照 | 來源與目的地 | 預估容量與資源影響 | 改變來源端狀態／影響正式服務 | 建議窗口 | 安全停止條件 | 驗收方式 |
|---|---|---|---|---|---|---|---|---|---|
| **APP-01** | **P0-01 緊急網路與存取邊界裁定**（Test Qdrant 6335/6336 綁定 `0.0.0.0` 無讀 Key；本機 UFW `ENABLED=no`） | (A) 優先改綁 `127.0.0.1` 或移入內部網路＋啟用 API Key；(B) 同步由網路管理者核對上游企業 Firewall／NAT 規則 | 網路／主機管理者（提權檢視 kernel `nft`/`iptables`）與 KM Owner 核准變更 | 對象：Test Qdrant 發布介面與主機防火牆規則 | 無磁碟影響；僅重綁該容器介面 | **是**（變更該 Test 容器綁定／驗證；不影響正式 DA40 服務） | 緊急優先／隨時（低風險窗口） | 若確認有未登記外部客戶端依賴即停止並轉白名單 | `ss -tln` 無 `0.0.0.0:6335/6336`、未帶 key 請求回 401、核對上游 Firewall 證據 |
| **APP-02** | **Phase 4 正式備份範圍、簽章／加密金鑰與異地儲存核定** | 核定採 **情境 B（正式核心 ~10 GiB）** 或 **情境 A（全量 ~35 GiB，是否排除 18.92 GB 壓測 collection）**；由 Owner 離線產出 Ed25519 簽章公鑰＋KM 專用 age 收件人（雙保管人保存私鑰）；配置企業 NAS 獨立 KM 共享或受控物件儲存 | KM Owner（金鑰／範圍簽核）＋企業儲存管理者（KM 專屬異地帳號） | 來源：8 SQL＋2 Qdrant＋程式設定／Git bundle → 本機 0700 備份根目錄 → 企業異地儲存 | 情境 B 單次＋還原 ~65 GiB（23 份 ~230 GiB）；情境 A 單次＋還原 ~202 GiB（23 份 ~805 GiB，本機只建議留 7 份） | **否**（前置核定與金鑰部署不影響正式服務） | 平日上班時段簽核 | 若異地空間不足、金鑰私鑰出現在執行機或權限非 0700/0600 立即停止 | 公鑰／config SHA 核對一致、異地可寫且獨立於非 KM 系統、雙保管人確認私鑰離線可復原 |
| **APP-03** | **PostgreSQL／TimescaleDB＋Qdrant＋Git／來源正式備份首次執行** | 由 Owner 建立最小唯讀 `PGSERVICEFILE`（0600）並簽發效期 <=24h Ed25519 核准檔（含 Qdrant `source_snapshot`）；先補測正式 Qdrant 內部 `/cluster` 為 single-node，再以 `tools/km_recovery --execute` 限速加密備份 | Owner 簽發核准檔＋最小唯讀 SQL 角色＋受控 Qdrant API 存取 | 來源：核定 SQL 實例、Qdrant collections、Git bundle 與 Phase 3 allowlist → 本機 0700 加密區 → 異地回傳 SHA | Load/CPU < 0.7、MemAvailable > 2 GiB、讀流 <= 8 MiB/s；Qdrant 來源端暫存 ~7–31 GiB | SQL／Git：**否（純唯讀）**；Qdrant：**是（於來源建立 Snapshot 檔案）**；不停止正式服務 | 低負載離峰窗口（例如夜間 00:00–05:00） | Load/CPU >= 0.7、剩餘空間低於 Gate、任何正式 health 異常或逾時即終止子行程群組並保留舊備份 | `km_recovery verify` 全數密文 SHA 通過、異地回條一致、前後 39 容器健康與指紋無異動 |
| **APP-04** | **Neo4j 2026.03.1 Community 完整離線備份決策** | Community 無線上熱備份，請擇一：(A) 核定 5–10 分鐘低峰維護窗停止單一 Neo4j 容器以同版 `2026.03.1` 執行 `neo4j-admin database dump`；(B) 提供受控既有離線副本；(C) 核准升級規劃。同步核准唯讀管理查詢補齊 Phase 2 DB 明細 | KM Owner＋Neo4j 管理者（維護窗與離線操作授權） | 來源：正式 Neo4j（~554 MB）／Test Neo4j（~2.90 GB）→ 加密備份區 | 合計 < 4 GiB，低 CPU/RAM 影響 | 選項 (A) **短暫停止單一 Neo4j 服務 5–10 分鐘**；選項 (B) 不影響正式服務 | 核准之低峰維護窗 | 若停止前有進行中攝入工作（in-flight > 0）或啟動後 health 異常立即回滾／停止 | 產出有效離線 dump＋加密 SHA；恢復後 Neo4j 正常服務且於隔離環境驗證 load 成功 |
| **APP-05** | **Phase 4 隔離還原演練環境建立與實測（解除 DR UNVERIFIED）** | 核准於共享 Docker Engine 建立獨立 `km-restore-iso`（`internal: true` 網路、空 Volume、零 Worker、零正式 Port），使用 `tools/km_recovery restore --execute` 實際還原並跑 `validate-inventory` 與 `reconcile` | Owner 授權共享 Docker Engine 建立隔離專案＋離線解密私鑰受控取回 | 來源：APP-03／04 加密備份 → 獨立 `km-restore-iso` 隔離容器 | 預留 22–77 GiB 磁碟、<= 6 GiB RAM、0 GPU | **否**（完全獨立專案、網路與 Volume，零正式連線） | 低負載時段 | 任何十項隔離 Gate 未過、目標非空、版本漂移或出現對外連線即拒絕執行 | 單庫實際還原 PASS、跨庫 `reconcile` 無未預期孤兒、記錄實測 RTO、演練後留證清理隔離資源 |
| **APP-06** | **Phase 3 業務差異審查與私有版控方案裁定** | 指派業務／安全 Reviewer 審查 14 個唯一未見 Git 檔案（27 觀測）、2 個 ACL 實驗差異（`feature/zone-acl-experiment-20261121`）、3 個唯一敏感停止複製檔與 15 個排除部署檔；核定私有 Git Repository 存放正式部署與敏感審查後基線 | KM Owner＋安全／業務 Reviewer＋GitHub 組織管理者 | 來源：Phase 3 受控私有物件區 → 核定私有 Repo 或回併分支 | 純版本管理，無 Runtime 資源影響 | **否**（不變動正式 Runtime） | 隨時（於 Phase 5 建置前完成） | 未經安全審查前禁止將任何私有物件或部署設定併入 PUBLIC Repo | 產出逐檔採納／棄用清單與核定私有版控位址 |
| **APP-07** | **Phase 5 獨立 KM DEV Runtime 建置與啟動授權** | 待 APP-03／05（至少正式核心備份與隔離還原演練完成）及 APP-06 來源確認後，核准在受控目錄建立 DEV 專用 0600 `.env`，於共享 Docker Engine 執行 `km-dev-isolated` 建置與啟動（僅連合成資料與離線 CSIT Stub） | Owner 核准共享 Docker Engine 建置／啟動 `km-dev-isolated` | 來源：本 Workspace `deploy/dev-isolated/` 與審查後 Dockerfile → 獨立 `km-dev-isolated` | 硬上限：6.0 CPU、10.0 GiB RAM、**0 GPU**、~20 GiB Disk；僅 `127.0.0.1:28080/28765` | **否**（完全獨立 Project/Network/Volume/DB，Worker 預設關閉） | 任何非高峰時段（前置 APP-03/05 完成後） | `tools.km_dev_prep.validate` 未過、Port 衝突、或 GPU/RAM 超限立即停止 | 容器全數 healthy、DEV 合成資料與 CSIT Stub Smoke PASS、零正式 DB／CSIT 連線證據 |

### 需 Owner 提供資訊之原因說明

1. **上游企業防火牆／NAT 規則與主機有效 kernel 規則**：目前非提權身分無權執行 `nft list ruleset`／`iptables -S`／`ufw status`，且上游網路設備不在本主機內，必須由網路管理者提供。
2. **KM 專屬異地備份目的地與配額**：本機目前僅掛載非 KM 系統專用共享，無任何 KM 核准之 NAS、異地主機或物件儲存憑證／配額資訊。
3. **正式備份最小唯讀帳號、Ed25519 簽章公鑰與獨立 age 收件人**：依治理規範禁止自行簽發授權、禁止重用 PoC 金鑰或自行讀取既有正式 `.env` 明文密碼，須由 Owner 透過獨立受控管道建立並簽核。
4. **Neo4j 2026.03.1 Community 離線維護窗與管理唯讀查詢核准**：Community 版技術上無線上熱備份，且管理帳號具高權限，無明確核准前不得登入或停機。
5. **Phase 3 27 項未見 Git 與 2 項 ACL 差異之業務取捨**：現有證據可證明其檔案雜湊與來源位置，但是否應成為新基線屬產品與安全決策，需由業務／安全 Reviewer 裁定。

### 補充公開交付入口

- [Phase 5 本地前置文件](../phase5/KM_DEV_LOCAL_PREP.md)／[DEV Compose 候選](../../../deploy/dev-isolated/docker-compose.dev.yml)／[DEV Env 契約](../../../deploy/dev-isolated/dev.env.example)／[離線 CSIT Stub](../../../deploy/dev-isolated/csit_stub.py)
- [DEV 前置 Guard](../../../tools/km_dev_prep/guard.py)／[離線檢查 CLI](../../../tools/km_dev_prep/validate.py)／[13 項 DEV 前置測試](../../../tests/dev_prep/test_dev_prep.py)

---

## 2026-11-30 APP-01 至 APP-07 接續執行驗收紀錄

Before SHA：`85c332654ac8044d29c130e0564e48d7df3f2cf2`；證據 ID：`APP01-07-EXEC`。執行者：Gemini／Antigravity（已實際讀取並載入 `GEMINI.md`、`AGENTS.md`、共同權威規範與 `PROJECT_MEMORY.md`）。

**整體判定**：**Phase 4 `PARTIAL`；Phase 5 本地準備 `PASS`／Phase 5 Runtime 實作 `BLOCKED`（前置未齊，未繞過 Gate）；災難復原 `UNVERIFIED`；KM DEV `Not Ready`。**

| 項目 | 狀態 | 本次完成內容與剩餘阻擋 |
|---|---|---|
| **APP-01（Qdrant P0-01）** | **分析與方案 PASS；變更待核准** | 盤點 8 個測試／輔助呼叫端（含 3 個經 `host.docker.internal:6335` 連線之關鍵依賴、8 個均無 API Key；0 正式 DA40／非 KM 依賴）；完成兩階段最小影響方案與 Rollback；未擅自重建容器；上游 Firewall 未知，維持 P0 候選 |
| **APP-02（正式備份範圍與容量修正）** | **PASS（政策與 Gate 修正）** | 鎖定情境 B（正式核心優先，排除 `km_load_seed` 等）、本機 7 份、異地 7D／4W／12M 初期政策、RPO 24h、RTO 4h／8h 規劃目標；修正前次 65 GiB 誤算為無重複計算之 **79–80 GiB**（含 20 GiB 保留）；更新 [core.py](../../../tools/km_recovery/core.py) 容量 Safety Gate 並新增測試（59 PASS） |
| **APP-03（首次正式核心備份）** | **前置 PASS；執行 BLOCKED** | 完成正式 DA40 Qdrant `/cluster` 實測 `disabled`（`single_node_verified`）、受控私有備份草案、最小權限 `PGSERVICEFILE` 範本與 Owner 獨立可信電腦一次完成之 Ed25519／age 金鑰與簽章操作包；待 Owner 提供公鑰／簽章／age 收件人／`PGSERVICEFILE` 後執行 |
| **APP-04（Neo4j 備份與唯讀盤點）** | **唯讀盤點 PASS；停機備份 BLOCKED** | 依授權以 `Access-Mode: READ` 補齊 Phase 2 兩個 Neo4j 缺漏（正式 6,335 nodes／22,502 rels／15 indexes／13 constraints；Test 1,170,050 load-test nodes）；完成 6 依賴服務、10–15 分鐘維護窗與同版 `2026.03.1` 離線 Runbook；待 Owner 指定實際維護窗口 |
| **APP-05（隔離還原 `km-restore-iso`）** | **合成實測 PASS；正式還原 BLOCKED** | 建立 [docker-compose.restore.yml](../../../deploy/restore-isolated/docker-compose.restore.yml) 並於共享 Engine 實測四大真實資料庫引擎（PG16、Timescale 2.17.2、Qdrant 1.16.2、Neo4j 2026.03.1）完整隔離＋加密＋還原＋對帳全 PASS，演練後清理零殘留；正式資料還原待 APP-03 完成 |
| **APP-06（私有版控與來源審查）** | **技術審查與遷移評估 PASS；決策待 Owner** | 交付 [KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md](../phase3/KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md)，完成 27 項（4 組）＋2 項 ACL＋3 敏感 `src/main.py`＋15 部署排除檔技術安全分類與 Private Repo 七大評估；未更動原有 PUBLIC Repo 或上傳程式 |
| **APP-07（建立真正 KM DEV）** | **安全準備 PASS；Runtime BLOCKED** | 完成 Build Context、39 容器指紋、Port 零衝突、資源餘裕、CSIT Stub 實機 loopback HTTP 測試（14 PASS）與 SSH Tunnel 規劃；因 APP-03／05／06 必要前置未齊，嚴守安全 Gate 未提前啟動 `km-dev-isolated` |

### 最小必要 Owner 人工操作清單

1. **離線金鑰與簽章（APP-03）**：於可信獨立電腦執行 [KM_BACKUP_RUNBOOK.md](KM_BACKUP_RUNBOOK.md) 之單次腳本，產生 KM 專用 age 金鑰對（雙保管人保存私鑰）與 Ed25519 簽章金鑰對，將公鑰、age recipient、最小權限 0600 `PGSERVICEFILE` 與針對核定 config 之 `approval-backup.json`（含 `source_snapshot`）交付執行機。
2. **APP-01 變更核准與上游防火牆證據**：核准 Test Qdrant 採方案 1（內網化）或方案 2（僅綁 `127.0.0.1`＋Docker bridge gateway）重建容器，並請網路管理者提供提權 kernel 與上游 Firewall／NAT 規則證據。
3. **Neo4j 維護窗口（APP-04）**：指定正式 Neo4j 10–15 分鐘低峰停機維護時間與執行授權。
4. **異地儲存目的地（APP-02／03）**：提供 KM 專屬企業 NAS 共享或物件儲存目的地、最小權限認證與容量配額（初期估算 230 GiB 以上）。
5. **Private Repository 歸屬與業務來源拍板（APP-06）**：確認公司／核准帳號 Private Repo 位址、Git 歷史策略（A／B），以及 G2／G3／G4／ACL 差異與 3 個敏感 `src/main.py` 之業務安全裁定。

### 新增公開交付入口

- [隔離還原 Compose](../../../deploy/restore-isolated/docker-compose.restore.yml)／[隔離還原 Env 範本](../../../deploy/restore-isolated/restore.env.example)
- [私有版控與來源審查報告](../phase3/KM_PRIVATE_REPO_AND_SOURCE_REVIEW.md)／[14 項 DEV 前置測試](../../../tests/dev_prep/test_dev_prep.py)／[59 項 Recovery 測試](../../../tests/recovery/test_recovery.py)

---

## 2026-11-30 備份授權簡化決議與替代控制驗收

Before SHA：`3a852ba07e13b42d525e60403ee523395b7058bd`。依 Owner 決議移除個人電腦工具安裝與每次手動離線 Ed25519 簽章摩擦，改於 [tools/km_recovery/core.py](../../../tools/km_recovery/core.py) 新增 **`controlled_policy` 受控備份授權模式**（完整保留既有 `ed25519_signed` 模式與所有容量、負載、來源識別、Qdrant `source_snapshot`、Neo4j 離線及 10 項還原隔離 Gate）：

- **替代控制驗收**：新增 5 組正負單元測試（`tests/recovery` 升至 **64 PASS**，`tests/dev_prep` **14 PASS**，合計 **78 PASS**），實證覆蓋受控政策檔 SHA 鎖定、主機名／UID／環境識別綁定、資源白名單、365 天審閱效期、`O_APPEND 0600` JSONL 稽核紀錄（核准與拒絕皆留痕）、Qdrant `source_snapshot` 與還原 `manifest_sha256` 鎖定；新增去敏範本 [policy.example.json](../../../config/recovery/policy.example.json)。
- **簡化後僅餘 3 項人工提供事項**：(1) 獨立於正式主機與備份資料的 `age` 解密私鑰保管位置；(2) KM 專屬獨立 NAS 共享位置與最小權限帳號（初期 300 GiB）；(3) 正式 Neo4j 30 分鐘低峰停機維護窗口（及是否一併核准 APP-01 `kb-qdrant` 方案 1 重建與 APP-06 Private Repo 歸屬）。正式環境 39 容器指紋無任何異動。

## 2026-12-01 並行簡化決議收尾（目前有效）

Phase 4 維持 PARTIAL，正式 Neo4j／Qdrant／TimescaleDB／PostgreSQL 備份、本機正式加密產物與 NAS 備份均 NOT_RUN；無有效核准加密收件人與獨立私鑰保管、KM 專用 NAS 認證，且目前會話可操作 Docker，不可充當無擴權能力的備份執行身分。工具已補固定 root 信任錨／不可改政策與 pin／核心 append-only 稽核檢查，舊同帳號 SHA 方案不能作權限控制，詳見最新 Runbook。沒有自行提權、借帳號或存正式私鑰。

依 Owner 新決議，以上不阻擋僅合成資料獨立 DEV；Phase 5 實測另見既有 Phase 5 文件，不代表正式資料還原或正式部署核准。CSIT 原件不重複長期備份；保留必要知識處理結果、控制、不可重建外部技術資訊及部署來源，排除壓測／CI／非必要實驗。正式兩個攝入／暫存根目錄有限觀測零檔，不宣稱全系統無重複原件，不刪除資料。Neo4j 維護窗另排；正式災難復原仍 UNVERIFIED。
