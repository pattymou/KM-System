# KM 備份與還原範圍矩陣

2026-11-30。依 Phase 2／3 原證據建立；下表使用去敏槽位，實際實例、Database／Schema／Collection 清單與角色映射在 Phase 4 受控私有矩陣，不能依名稱推斷授權。正式資料列的實際備份均為 **NOT_RUN／BLOCKED_OWNER_APPROVAL**，實際還原均為 **UNVERIFIED**。

## 八個 SQL 實例

| 槽位 | 既有用途／邊界 | 既有版本 | 必要備份範圍與驗收 |
|---|---|---|---|
| SQL-01 | RCA 實驗，非本次新 DEV | PostgreSQL 16.15 | 每 DB 完整 custom dump、Schema／Migration／Index／Constraint／資料；不假設實驗可寫 |
| SQL-02 | ACL 實驗，非本次新 DEV | PostgreSQL 16.14 | 帳號映射／授權與角色相依，另列 globals |
| SQL-03 | Test 報告登錄 | PostgreSQL 16.14 | 文件 metadata／版本／SHA、關聯及主要表計數 |
| SQL-04 | CSIT 整合測試 | PostgreSQL 16.14 | Job／Callback Outbox／Retry／Idempotency、文件及權限相依 |
| SQL-05 | 正式數值資料 | PostgreSQL 16.6＋TimescaleDB 2.17.2 | 整 DB、hypertable／chunk／continuous aggregate／background jobs／extension／時間範圍 |
| SQL-06 | 正式報告登錄 | PostgreSQL 16.14 | 報告／文件 metadata、版本／SHA／關聯／索引與約束 |
| SQL-07 | 共享控制資料，正式與模擬 Schema 共存 | PostgreSQL 16.14 | KM 帳號／Local grants／Shared Identity 相關映射／Migration／Job 等依現有 Schema 逐列核定，不能把模擬 Schema 當獨立實例 |
| SQL-08 | Test 數值資料 | PostgreSQL 16.6＋TimescaleDB 2.17.2 | 與 SQL-05 同類全 DB 範圍；環境與帳密獨立驗收 |

每實例須列出需備份的每個 Database 及對應 globals，不只一個預設 DB；具體角色與表名以私有證據及 Owner 核定清單為準。本地 pg_dump／pg_restore 為 16.13，工具限制 PG major 16，來源與目標 exact server version、Timescale extension 另核對。工具套件 cryptography 本機測試版本為 41.0.7，Repository 既有 lock 版本 50.0.2 未在本工具環境重測，未改既有依賴。

PostgreSQL 使用 [PG16 pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) custom format 保留資料、Schema 與 ACL；[pg_dumpall globals](https://www.postgresql.org/docs/16/app-pg-dumpall.html) 另保全角色／tablespaces，採 --no-role-passwords。角色與 tablespace 映射須 Owner 審查後在隔離環境預置，工具**不直接執行原始 globals SQL**。單 DB transaction 一致，不代表跨 DB 原子一致。

TimescaleDB 依 [官方 logical backup／restore](https://www.tigerdata.com/docs/deploy/self-hosted/backup-and-restore/logical-backup)：完整 Database dump、相同 extension 版本，隔離目標先安裝相容 extension，pre_restore → 單執行緒 pg_restore → 停用還原出的 jobs → post_restore。禁止 -j；不能以一般 Schema 匯入代表 hypertable／aggregate／背景工作已正確復原。權限、tablespace、extension 安裝由 Owner 預置，工具不提權。

## 圖譜、向量與其他來源

| 範圍 | 既有觀測 | 支援方案／限制 | 必要還原驗收 |
|---|---|---|---|
| Graph-P／Graph-T | 正式與 Test 各一；2026.03.1 Community | 只接受核准的離線副本／既有 dump；正式不停機。管理登入 BLOCKED，不取密碼；Node／Relationship／Index／Constraint 明細仍未取得 | Database 可讀、label／type 計數、Index／Constraint、document/entity 關聯、代表查詢；全部未實測 |
| Vector-P | 正式；Qdrant 1.16.2，7 collections | 每 collection Snapshot → 加密下載；來源狀態變更另授權，需來源容量與 single-node 拓撲證據 | collection／points／vectors（維度、Distance）／payload schema／index／代表性向量查詢 |
| Vector-T | Test；Qdrant 1.16.2，9 collections | 同上；不因 Test 名稱自動放行，不刪來源 Snapshot | 同上；實際 snapshot／restore NOT_RUN |
| 程式／靜態／部署 | 沿用 Phase 3 私有物件與 manifests | 只對審查過的明確檔案 allowlist 加密封裝，不複製 live DB volume；不重新下載公司來源 | SHA、provenance、權限與 approved source／image identity 關聯 |
| Secret／TLS 私鑰／管理介面設定 | 不讀取明文；另有受控來源參照 | 獨立加密／金鑰保管方案待 Owner 核定，不混入通用 files 模式 | 權限／保管／獨立金鑰復原／登入能力，UNVERIFIED |

[Neo4j offline dump 官方規範](https://neo4j.com/docs/operations-manual/current/backup-restore/offline-backup/) 要求離線 Database；Community 沒有 Enterprise online backup 能力，dump 不含使用者／角色 metadata，須另受控保全。工具只有離線 dump／load 命令與 Mock 測試，未執行實際 binary；不能假設 HOME 改名即有正確隔離 data directory。若無核准離線來源，保持 BLOCKED，不停正式服務、不複製運作中的 data directory。

Qdrant 使用 [Snapshot 機制](https://qdrant.tech/documentation/snapshots/) 與 [1.16 upload restore API](https://api.qdrant.tech/v-1-16-x/api-reference/snapshots/recover-from-uploaded-snapshot)，在不同隔離 endpoint、不同且不存在的 collection 還原，priority=snapshot。工具先 GET 404 才 upload；此版本只支援經核定 single-node，不宣稱涵蓋 distributed／shard 完整復原。API Key／Network P0 候選仍未解除，不更改 key 或 Port。

## 來源保全與一致性邊界

沿用 Phase 3 的 Git／未 Push commits、Runtime 特有程式、Web、Compose／Override、Dockerfile／Entrypoint／lock、nginx、TLS 必要配置參照、image identity、volume／network 契約及排程／監控 metadata；不將未保全敏感檔當成已備份。歷史 47 項 manifest 分類保留。

每個元件記錄 started_at／ended_at。以 `(CSIT Document ID, version, Content SHA256)` 作對帳鍵，從權威 metadata 判定 expected_stores，再核對 Qdrant point/chunk、Neo4j document/entity/relationship、Timescale 數值、Integration Job、Callback Outbox。Graph／數值可合法為空，不能硬要求每文件都有圖或數值。

工具 reconcile 只比較受控離線 JSON、輸出不一致與未觀測數量，不主動查正式 DB；缺任一 store 是 UNVERIFIED。Job／Outbox 的精確狀態以 validate-inventory 及人工查核補驗；不是只比文件 ID 就算整體 PASS。不中斷備份時保留窗口、記錄期間事件／版本／刪除墓碑，在隔離環境按核定策略對帳，必要補件只能由 Owner 核准。**本方案不提供跨服務原子快照，沒有自行暫停 ingestion／worker 或重播 callback。**

## Phase 4 收尾補證：實測容量與儲存預算（2026-11-30）

證據 ID：`P4-CLOSEOUT-P5PREP`。透過 Docker daemon 唯讀容量查詢（低負載、無提權、無 live 目錄遍歷、無容器操作），已補齊全部 27 個 KM 相關 Docker Volume 的實測容量與容器歸屬，並核對 8 個 SQL 實例邏輯大小與主機剩餘空間：

| 群組／項目 | 涵蓋槽位與用途 | 邏輯／實測磁碟容量 | 備註與容量特性 |
|---|---|---:|---|
| 8 個 SQL 實例邏輯總量 | SQL-01 至 SQL-08 全 non-template DB | **~1.85 GB**（1.72 GiB） | 正式核心 3 實例合計僅 ~62.3 MB；Test Timescale 單獨佔 ~1.72 GB |
| 正式核心持久 Volume（DA40＋Control） | 正式 Qdrant、Neo4j、Timescale、Report Registry、Control DB、Redis、instance data | **~7.47 GB**（6.96 GiB） | 正式 Qdrant 佔 ~6.56 GB、正式 Neo4j 佔 ~554 MB |
| Test 實例持久 Volume | Test Qdrant、Neo4j、Timescale、Report Registry、CSIT Test PG/data、Redis | **~24.78 GB**（23.08 GiB） | Test Qdrant 單獨佔 **18.92 GB**（含 320 萬點壓測 collection） |
| 實驗與已停止 CI Volume | RCA eval、ACL test、pgAdmin、已停止 CI 4 volumes | **~0.81 GB**（0.76 GiB） | 4 個匿名 Volume 歸屬已全數對照確認 |
| **27 個 Volume 總計** | 全部 KM 相關持久化儲存（27/27 匹配） | **~33.06 GB**（30.79 GiB） | 原 Volume 容量 UNKNOWN 已解除 |

### 空間預算與主機餘裕評估

主機單一 NVMe 分割區 `/`（3.7 TB）目前可用約 **1.1 TB（~1,100 GiB）**，RAM 128 GiB（MemAvailable ~80.5 GiB），CPU 20 cores（load avg 5.72 / 3.94 / 3.86；load/CPU = 0.286 < 0.7）。**目前本機無任何 KM 專用 NAS 或獨立異地備份設備掛載**（僅可見非 KM 系統專用掛載，嚴禁借用）。

| 備份範圍情境 | 保守原始基準 B | Qdrant 來源 Snapshot 暫存 | 單次備份 3× Gate＋20 GiB 保留 | 隔離還原（解密＋目標 DB） | 單站 23 份保留（7D/4W/12M） | 本機空間安全結論 |
|---|---:|---:|---:|---:|---:|---|
| 情境 A：全量（含 Test 320 萬點壓測 collection，初期不納入） | ~35 GiB | ~26–31 GiB | ~125 GiB | ~77 GiB | ~805 GiB | 單次＋還原峰值 ~228–233 GiB；本機存 23 份逼近 90% 上限（風險高） |
| **情境 B（Owner 核定）：正式核心優先**（正式 DA40＋Control＋程式／Git／Phase 3 私有來源；排除 `km_load_seed`、歷史 CI、非必要實驗與非 KM） | **~10 GiB** | **~7–8 GiB** | **~50 GiB**（含 20 GiB 最低系統保留） | **~22 GiB**（10 GiB 解密＋12 GiB 隔離目標） | **~230 GiB**（異地 7D/4W/12M；本機留 7 份 ~70 GiB） | **三項同機保守峰值合計 79–80 GiB**（修正前次 65 GiB 誤算；不含重複 20 GiB 保留）；加上本機 7 份共 ~150 GiB，相對可用 1.1 TB 空間充裕 |

### Owner APP-02 核定政策與無重複計算驗證（2026-11-30）

- **核定範圍**：情境 B（正式核心優先）；本機保留最近 7 份每日加密備份；異地保存初期政策採 7D／4W／12M（待目的地與配額核定後啟用）；RPO 目標 24 小時；RTO 暫採既有 4／8 小時**規劃目標**（非實測承諾）。
- **無重複計算容量拆解（同機單一 NVMe `/`）**：
  - 純作業暫存與資料需求：`3×B_prod (30 GiB)` ＋ `Qdrant 同機來源 Snapshot (7–8 GiB)` ＋ `隔離還原解密與目標 DB (22 GiB)` ＝ **59–60 GiB**。
  - 單次計入系統最低安全保留（不重複計算）：`+ 20 GiB (min_free_bytes)` ＝ **79–80 GiB 保守峰值需求**。
  - Safety Gate 修正：[core.py](../../../tools/km_recovery/core.py) 已更新 `preflight()`，對 `source_snapshot_same_filesystem=true` 之 Qdrant 資源顯式計入 `source_snapshot_bytes` 並輸出 `capacity_breakdown`，確保單次計入 `min_free_bytes`、絕不漏算或重複計算。
- **拓撲補證完成**：Test Qdrant 與 **正式 DA40 Qdrant** 均已透過唯讀 `GET /cluster` 實測回傳 `status=disabled`（`single_node_verified`）。
- 正式容量與拓撲技術條件已就緒，**實際正式備份執行仍待 Owner 提供 Ed25519 簽章、KM 專用 age 收件人與最小權限認證參照**。
