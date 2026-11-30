# KM 隔離還原程序與安全 Gate

**本次未執行正式資料庫還原；只有合成檔案回圈與 Mock。** 依 [政策](KM_BACKUP_POLICY.md)、[矩陣](KM_BACKUP_RESTORE_MATRIX.md) 及 [備份程序](KM_BACKUP_RUNBOOK.md) 準備；不得將 Patty Workspace、既有 kb-* Test 或名字含 dev 的服務當成已核准隔離環境。

## 目標核定

Owner 先提供獨立 Runtime／Docker Project、Network、Volume、資料庫名稱、帳密與 Secret 管道，且不得共用正式 Port、正式 volume、正式 CSIT Token／Service Identity。必須封鎖正式 egress／callback／下載／分析路徑，所有可能消費工作之 Worker 保持關閉。共享 Docker Engine 建立容器需另核准，本工具不建立或啟動容器。

restore_target.environment 必須是 isolated_restore；environment_id 與 source 不同，source_resource_ids 與 target_resource_ids 必須明確且無交集。模板的十個隔離布林欄位需全 true 並有 isolation_evidence_sha256、每資源 target 與獨立 staging_root。staging 與 backup_root 不得重疊。Owner 簽署 config 及 manifest SHA。

**這些欄位是簽章綁定的隔離聲明，不是工具實際探測 Network／Volume／DNS alias／防火牆的證明。** 操作者必須人工核對證據與實際隔離；程式對不同 host/url 的比較不能識破同一正式服務的別名。無有效隔離證據不得執行，不能只把 false 改成 true 通關。

## 各目標設定與限制

| kind | target 必要項／前置要求 | 執行與限制 |
|---|---|---|
| postgresql／timescaledb | version、獨立 service／service_file／SHA、roles_preprovisioned=true；host 與 dbname 不同於來源；目標 user tables 為空 | exact server／extension、pg_restore major 16 檢查；不自動建立 DB、安裝 extension、提權或修改網路 |
| postgresql_globals | version、roles_preprovisioned=true、roles_evidence_sha256 | 原始 globals SQL 只解密校驗，不執行；角色／tablespace 映射由 Owner 預置並另驗 |
| qdrant | version、不同 url、不同 collection、獨立 api_key_file（如有）；GET collection 必須 404 | 同版本 upload snapshot；已有 collection 一律拒絕，不覆寫／刪除 |
| neo4j_offline | version、offline=true、不同 home／database、受控 dump_directory | 核定空目標、conf 及 data path；neo4j-admin load 不設 overwrite。未實測有效 binary／data-dir 隔離，不得只以 HOME 名稱推定安全 |
| files | version、獨立且空的 directory | 只解包 regular files；拒絕 traversal／symlink／危險 member，限制數量與展開大小，不還原 live volume |

SQL 權限／jobs／outbox 含高風險狀態：隔離網路與獨立 credentials 必須在還原前完成，不能先載入再阻擋 callback。Timescale 背景工作在 pre_restore 期間停用，匯入後 alter_job scheduled=false，再 post_restore；若中途失敗保持隔離，不自動啟用 job 或重試。SQL backup 內也可能有函式等可執行內容，只可對 Owner 信任且核對過來源的備份還原，不能把簽章當成內容安全掃描。

## 操作與記錄

將精確 target map 加入私有 config，容量至少涵蓋解密 staging、展開大小、DB 儲存與安全保留；工具只量指定 staging filesystem，目標 DB／Volume／來源 Snapshot 空間須由 Owner 另證。完整容量未知則拒絕放行。

```bash
python3 -B -m tools.km_recovery verify --backup "$KM_RECOVERY_BACKUP"
python3 -B -m tools.km_recovery restore --config "$KM_RECOVERY_CONFIG" --backup "$KM_RECOVERY_BACKUP"
```

以上 restore 預設 Dry Run，不連 DB／不解密／不寫入目標。核准 claims operation=restore、actions 含 restore_isolated，config_sha256 與本次 config 相符，manifest_sha256 綁備份 manifest；Owner 簽章／期限／信任 pin 同備份程序。以下是**未執行的正式操作形式**：

```bash
python3 -B -m tools.km_recovery restore --config "$KM_RECOVERY_CONFIG" --backup "$KM_RECOVERY_BACKUP" --approval "$KM_RECOVERY_APPROVAL" --execute
```

先驗密文、版本、範圍、環境、隔離與授權，取得 staging 執行鎖，逐件解密到 0600 本次 staging 檔、核 plaintext SHA／大小，才呼叫轉接器。完成／失敗刪本次明文輸入檔，留下 result／failure 記錄；不是安全抹除保證，磁碟加密與暫存生命週期須 Owner 核定。中斷可能留下部分目標資料，工具不提供自動 rollback／drop；必須保持隔離並留證，由 Owner 核准處理。禁止對正式環境試還原。

## 驗收與跨庫對帳

工具成功僅回 RESTORE_APPLIED_UNVERIFIED。操作者在已核准隔離目標唯讀收集還原後 inventory，與備份窗口的基準相較。各 kind 欄位契約見 core.ACCEPTANCE_FIELDS：Neo4j Database／Node／Relationship／Index／Constraint／document-entity／代表查詢；Qdrant collection／points／vectors／payload schema/index／查詢；Timescale Schema／extension／hypertables／aggregates／jobs／數量／時間範圍／查詢；PG Schema／Migration／表數量／Job／Outbox／roles／FK。缺失、null、UNKNOWN、UNVERIFIED 不可當 MATCH。

```bash
python3 -B -m tools.km_recovery validate-inventory --inventory "$KM_RECOVERY_INVENTORY"
python3 -B -m tools.km_recovery reconcile --inventory "$KM_RECOVERY_LINEAGE"
```

inventory JSON 為 kind、expected、actual；欄位名稱與型別以契約為準，具體值留私有區。lineage JSON 含 metadata（document_id、version、sha256、expected_stores）與 qdrant／neo4j／timescale／jobs／outbox 陣列，每列同一對帳鍵；未觀測不能填空陣列冒充零資料。工具只比較使用者提供的觀測，不證明其真實來源／完整性；需保留唯讀採樣時間及 SHA／簽核。

最後核對 backup SHA、原始碼與 image provenance、所有跨庫 ID／版本／SHA／刪除狀態／Job-Outbox 狀態、代表性讀取、耗時、無正式副作用。依次區分工具 PASS、檔案完整性 PASS、單庫實際還原 PASS、跨庫一致性 PASS、整體 KM 服務復原 PASS；每層有真實證據才可升級。CSIT E2E 仍屬 Phase 7，不能在隔離還原觸發正式 CSIT 流程。

## 隔離還原環境配置方案（核准後建置）

為滿足 `tools/km_recovery restore` 全部十項隔離 Gate 且不與正式服務或 Phase 5 DEV 重疊，建議採用以下獨立隔離還原配置（尚未建立容器）：

| 項目 | 隔離還原配置規格 | 對應安全 Gate |
|---|---|---|
| Docker Project Name | `km-restore-iso` | `environment: isolated_restore`、`independent_runtime: true` |
| Network | 單一 `km_restore_iso_internal`（`driver: bridge`、`internal: true`） | `independent_network: true`、`egress_blocked: true` |
| Volumes | `km_restore_iso_*` 拋棄式獨立 Volume，演練前必須為空 | `independent_volumes: true`、`target_empty: true` |
| 資料庫與容器版本 | 與來源一致：PG 16.14/16.15、Timescale 2.17.2-pg16、Qdrant 1.16.2、Neo4j 2026.03.1 Community | `independent_database: true`＋exact version 核對 |
| 認證與 Secret | 隔離演練專用一次性帳密與 0600 `PGSERVICEFILE`，不重用正式或 DEV 帳密 | `independent_credentials: true`、`no_formal_identity: true` |
| Port 與 Worker | 禁止發布正式 Port；僅在演練期間由操作者受控內部檢核，**零 Worker／Beat／Callback 服務** | `no_formal_ports: true`、`workers_disabled: true` |
| 空間與 Staging | 獨立 0700 staging 目錄（與 `backup_root` 分離），依情境預留 22–77 GiB（解密 1×＋隔離 DB 1.2×） | `staging_root` 非重疊與空間 Gate |
| 驗收收斂 | 還原後以唯讀查詢輸出 inventory 與 lineage JSON，執行 `validate-inventory` 與 `reconcile`，量測實測 RTO | 區分 `RESTORE_APPLIED_UNVERIFIED` 與單庫／跨庫 PASS |

## 2026-11-30 APP-05 隔離還原環境實測紀錄（合成資料）

配置檔：[docker-compose.restore.yml](../../../deploy/restore-isolated/docker-compose.restore.yml)、環境範本：[restore.env.example](../../../deploy/restore-isolated/restore.env.example)。證據 ID：`APP05-ISOLATED-RESTORE-SYNTHETIC-DRILL`。

依 Owner APP-05 授權，於共享 Docker Engine 建立專用 `km-restore-iso`（使用本地已快取映像，零 pull，3.0 CPU／4.0 GiB RAM／0 GPU），以 100% 合成資料完成四大資料庫引擎真實加密備份→隔離還原演練，演練結束後已以 `down -v` 完整清理（零殘留容器／網路／Volume）：

| 實測項目 | 結果 | 實測證據與耗時 |
|---|---|---|
| 隔離環境啟動與健康檢查 | **PASS** | 4/4 容器 `healthy`（16.77s） |
| 網路／Port／DNS／Egress 隔離 | **PASS** | `km_restore_iso_internal` `Internal=true`、0 主機 Port、正式容器 DNS 解析阻擋、外部 egress 阻擋 |
| PostgreSQL 16 實機備份→加密→還原 | **PASS** | `pg_dump -Fc`＋`pg_dumpall --globals-only --no-role-passwords` → `age` 加密／SHA256 → 解密 `pg_restore` 至空庫，2 筆資料與 3 個索引還原一致（0.55s） |
| TimescaleDB 2.17.2 實機還原 | **PASS** | `timescaledb_pre_restore()` → 單執行緒 `pg_restore`（無 `-j`）→ `timescaledb_post_restore()`，extension `2.17.2`、1 hypertable、2 筆時序資料一致（0.71s） |
| Qdrant 1.16.2 API Key＋Snapshot 還原 | **PASS** | 未帶 Key 遭拒（HTTP 401）、`/cluster` `disabled`、Snapshot 下載→`age` 加密→空 collection (404) `snapshots/upload?priority=snapshot` 還原 2 向量點一致（0.60s） |
| Neo4j 2026.03.1 離線 dump→load 還原 | **PASS** | 同版容器 `--user 7474:7474 --entrypoint neo4j-admin --network none` 離線 dump→`age` 加密→清空隔離資料後離線 load，2 節點／1 關係／1 約束一致（29.24s）；實測確認 `database_lock` 須非 root 讀寫掛載已停止容器之 `/data` |
| 跨庫 `reconcile` 工具驗證 | **PASS** | 6-store 合成 lineage 對帳回傳 `MATCH`（退出碼 0） |

**嚴格分層判定**：隔離環境建立與四大引擎合成資料實測 **PASS**；因 APP-03 正式核心備份尚未取得 Owner 離線簽章而未執行，**正式資料實際還原與整體災難復原（DR）仍維持 `UNVERIFIED`**。
