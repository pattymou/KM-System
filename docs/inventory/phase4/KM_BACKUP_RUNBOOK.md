# KM 備份工具操作程序

本程序只描述核准後操作；本次只執行合成資料測試。先讀 [政策](KM_BACKUP_POLICY.md)、[範圍矩陣](KM_BACKUP_RESTORE_MATRIX.md) 與 [驗收結果](KM_PHASE4_ACCEPTANCE.md)。不得執行舊備份腳本取代本程序，不建立正式排程。

## 工具與前置條件

入口：[tools/km_recovery](../../../tools/km_recovery/__main__.py)。Linux／Python 3.12、age、nice／ionice／tar；PG 類另需 major 16 的 pg_dump／pg_dumpall／psql；離線 Neo4j 需核定 exact version 的 neo4j-admin。簽章驗證使用 cryptography。沒有 Docker run、任意 shell、Secret 輸出或自動部署介面。

模板：[config](../../../config/recovery/config.example.json)、[approval](../../../config/recovery/approval.example.json)。**模板故意不可直接執行**：容量、目的地、收件人、信任公鑰與隔離欄位留空／false，預期 BLOCKED。Operator 在 Git 之外的受控 0700 目錄建立 0600 config／credential references，不把實際值寫回模板或貼到命令列。

每個 resource 設 kind／id／exact version／estimated_bytes／timeout_s 與範圍；不要複製示例就宣稱完整涵蓋實例。SQL 的 source 需 service、service_file 與其 SHA；servicefile 內提供 host／port／dbname 與核准認證，service 名不得含任意 connstr。工具不從 Docker inspect、環境 dump 或交接文件自動取密碼。Qdrant source 需 HTTPS URL（無路徑／userinfo）、必要 api_key_file；明確核准前不可開 allow_plain_http。

files 需 source_root、明確 files 清單，拒絕 symlink、目錄遞迴、危險路徑與疑似 Secret。此功能只適用審查過的程式／設定，不適用正式資料目錄。加密 recipient 是公開 age 收件人；identity 私鑰不放備份根目錄。Neo4j source_offline 與隔離 data 設定須有 Owner 證據，工具不幫忙停止服務。

## Dry Run、核准與執行

以下命令中的變數由操作者設定為核准的受控檔案路徑；不含密碼或實際部署位置。前兩步只驗 config／本機容量及顯示安全計畫，不連來源、不建立備份：

```bash
python3 -B -m tools.km_recovery preflight --config "$KM_RECOVERY_CONFIG"
python3 -B -m tools.km_recovery backup --config "$KM_RECOVERY_CONFIG"
```

Owner 透過獨立管道核對 canonical config SHA256（UTF-8、sort_keys=True、separators=(',', ':'), ensure_ascii=False）與固定 Ed25519 公鑰 SHA。核准 JSON 的 claims 含 operation=backup、config_sha256、approved_by、expires_at_epoch（未來且不超過 24 小時）、actions；簽章為 canonical claims 的 Ed25519 簽章再 base64。工具不提供自動簽出正式核准功能，模板不是核准。

涉及 Qdrant 必須另列 source_snapshot action，來源容量 evidence SHA、source_snapshot_capacity_verified=true、deployment_mode=single_node_verified；涉及 Neo4j 必須 offline_source action 及已核准離線來源。Owner 同意一般工具開發不等於同意正式 Snapshot。

核准完成、窗口與健康前測確認後，才可使用以下**本次未執行的正式操作形式**：

```bash
python3 -B -m tools.km_recovery backup --config "$KM_RECOVERY_CONFIG" --approval "$KM_RECOVERY_APPROVAL" --execute
```

工具先驗授權與加密，再取得執行鎖、建立 UTC＋UUID Backup ID，逐元件匯出／加密／計算 SHA；只有全部成功且密文核對通過才以原子 rename 發布 COMPLETE 目錄。Manifest 含元件版本、大小、明密文 SHA、元件開始／結束時間、config SHA；只保存受控位置。Qdrant 來源 Snapshot 不自動刪除，佔用管理另由 Owner 核准。

完成後對新目錄驗密文、記錄 Owner 核准與 SHA、來源健康後測、該次 Before／After image/container identity；不能以 return code 0 宣稱 DB 可還原：

```bash
python3 -B -m tools.km_recovery verify --backup "$KM_RECOVERY_BACKUP"
python3 -B -m tools.km_recovery retention-plan --config "$KM_RECOVERY_CONFIG" --days 30
```

30 天只是呼叫示例，不取代政策核定。retention-plan 永遠不刪除，搭配 --execute 明確拒絕。verify 只驗本地密文檔案與 manifest 的相符性，不證明 manifest 的來源授權、可解密或 DB 可用性；正式 restore 核准另綁 manifest SHA，異地目的端另留驗證回條。異地傳送本次沒有執行工具，目的地未核准。

## 失敗、中斷與結果

固定錯誤碼、非零退出，不顯示來源命令 raw stderr。退出碼 2 表示 BLOCKED／FAILED；130 表示中斷；3 表示對帳 UNVERIFIED／MISMATCH；0 仍須依結果的驗收層級解讀。不要把 RESTORE_APPLIED_UNVERIFIED 或 PREFLIGHT_PASS 改成 DR PASS。

逾時／中斷終止本次子行程群組，保留未完成目錄與 failure.json，不發 COMPLETE，不刪前次有效備份。保留證據後由 Owner 判定重新執行與殘留處理；不要直接手動 rename 未完成目錄。工具不保證 kill -9／主機斷電可寫 failure.json，恢復後需人工查 incomplete 及現有有效備份。不得為解鎖刪別人的執行中檔案或停止正式服務。

## 可直接執行的正式備份分項方案（核准後套用）

以下各分項方案皆沿用 [tools/km_recovery](../../../tools/km_recovery/__main__.py)，本次僅完成方案與前置條件定案，**尚未授權實際執行**。

### 1. PostgreSQL／TimescaleDB 正式備份方案

- **涵蓋範圍**：SQL-01 至 SQL-08 全部非樣板 Database（8 實例邏輯總量 ~1.85 GB，其中正式核心 3 實例 ~62.3 MB、Test Timescale ~1.72 GB）及對應 `postgresql_globals`。
- **認證與工具**：由 Owner 於 Git 之外受控 0700 目錄建立 0600 `PGSERVICEFILE`（目前主機尚未建立 `.pg_service.conf`／`.pgpass`），配置最小唯讀備份角色；以 `pg_dump -Fc`（custom format）搭配 `pg_dumpall --globals-only --no-role-passwords` 經 pipe 直接送入 `age` 加密。
- **版本核對**：主機現有 `pg_dump`/`pg_restore`/`pg_dumpall` 為 `16.13`；對 16.6／16.14／16.15 實例須在核准前確認次版本相容性或於相符 PG16 隔離工具環境執行；Timescale 2.17.2 實例必須整庫 dump 並於還原遵循 `pre_restore → 單執行緒 pg_restore → 停用背景 job → post_restore`。

### 2. Qdrant Snapshot 與下載方案

- **涵蓋範圍**：正式 Qdrant（7 collections，磁碟 ~6.56 GB）與 Test Qdrant（9 collections，磁碟 ~18.92 GB；Owner 須裁定是否排除 320 萬點壓測 collection）。
- **前置條件**：Owner 須簽發獨立 `source_snapshot` action 授權；Test Qdrant 已透過唯讀 `GET /cluster` 確認 `status=disabled`（single-node），正式 Qdrant 執行前須補做受控唯讀 `GET /cluster` 驗證。
- **流程**：由 `tools/km_recovery` 逐 collection 觸發 Snapshot → 以限速串流下載並即時 `age` 加密寫入 0600 檔 → 計算明密文 SHA256 寫入 manifest。工具不自動刪除來源 Snapshot，來源暫存清理另依 Owner 核准程序處理。

### 3. Neo4j Community 不停止正式服務之可行方案與限制（維持 BLOCKED）

- **版本限制**：正式（~554 MB）與 Test（~2.90 GB）皆為 **Neo4j 2026.03.1 Community Edition**。官方 Community 版**不提供線上熱備份（online backup）**，且主機 `neo4j-admin` 為 `2026.03.0`（與容器 `2026.03.1` 存在 patch 差異）。
- **硬性禁令**：**不得以複製運作中的 data directory 或一般邏輯匯出（Cypher/JSON export）假冒完整可還原備份**；在未獲核准前，**正式 Neo4j 維持 BLOCKED 且不停止正式服務**。
- **Owner 可選核准路徑**：
  1. **建議方案（受控短停機維護窗）**：由 Owner 核定低峰維護窗（預期 5–10 分鐘內，視 554 MB／2.90 GB dump 速度），使用同版 `neo4j:2026.03.1` 執行離線 `neo4j-admin database dump`，並另以受控程序保全角色與設定。
  2. **核准既有離線副本**：若 Owner 提供經驗證之離線副本或快照檔案，可透過 `tools/km_recovery` 的 `neo4j_offline` 轉接器進行加密封裝與隔離 `neo4j-admin database load` 演練。
  3. **不中斷備份替代條件**：僅在未來升級為具備受支援線上備份之版本／架構後，方可移除停機窗口前提。

### 4. 程式、部署設定與本地 Git Commit 保全方案

- **未推送本地 Git 保全**：使用 `git bundle create <受控加密暫存>/km-repo-all-<UTC>.bundle --all` 保全包含 Phase 1–5 本地提交與所有本地 refs，經 `age` 加密與 SHA256 驗證。
- **Phase 3 私有來源與部署設定**：沿用 Phase 3 已保全之內容定址物件（不含敏感排除檔）與審查後 allowlist，透過 `tools/km_recovery` `files` 轉接器封裝為加密備份檔；Secret 與 TLS 私鑰依獨立受控保全通道管理，不混入通用備份包。

### 5. 加密、本機保存、異地備份與金鑰復原方案

- **簽章與加密金鑰管理**：
  - Owner 透過獨立離線管道產生 **Ed25519 授權簽章金鑰對**，僅將公鑰與其 SHA256 寫入執行機 `approval_trust`；每次正式執行由 Owner 離線簽發效期 <= 24 小時且綁定 canonical `config_sha256` 與明確 `actions` 之核准檔。
  - Owner 產生專屬 **KM 正式備份 age 金鑰對**（現有 repo 內 PoC recipient 不得重用）；執行機僅持有公開 `age1...` recipient，**解密私鑰嚴禁存放於執行機或備份根目錄**，採雙保管人離線保管，並於核准隔離演練前驗證乾淨環境取回解密。
- **本機與異地保存**：
  - 本機暫存與近期備份置於專用 0700 受控目錄（建議僅本機留存最近 7 份每日完整備份，以保護 `/` 磁碟使用率低於 80%）。
  - **異地備份**：本機目前無 KM 專用 NAS 或外接異地掛載；建議由 Owner 核配企業 NAS 獨立 KM 共享（最小權限帳號、與他系統隔離）或受控企業物件儲存作為第二介質／異地站點，完成傳輸加密、目的端 SHA256 回條與 7D／4W／12M 保存，達標 3-2-1 後再檢討自動化排程。

## APP-03 Owner 獨立可信電腦一次完成金鑰建立與授權簽章操作包

以下操作須由 **Owner 親自於可信任獨立電腦執行**（私鑰嚴禁上傳至執行主機、Git 或聊天室）：

```bash
# 1. 產生 KM 正式備份專用 age 加密金鑰對（私鑰離線雙保管人保存，僅將 age1... 公鑰交付執行機）
age-keygen -o km-prod-backup-age-private.key
chmod 600 km-prod-backup-age-private.key
age-keygen -y km-prod-backup-age-private.key > km-prod-backup-age-recipient.txt

# 2. 產生 Owner Ed25519 授權簽章金鑰對（僅將公鑰與其 SHA256 交付執行機）
openssl genpkey -algorithm ED25519 -out km-owner-approval-private.pem
chmod 600 km-owner-approval-private.pem
openssl pkey -in km-owner-approval-private.pem -pubout -out km-owner-approval-public.pem
sha256sum km-owner-approval-public.pem

# 3. 核對執行機回報之 canonical config_sha256 後，離線簽發效期 <= 24 小時之 approval.json
# （actions 含 Qdrant 時必須包含 "source_snapshot"；含 Neo4j 離線來源時包含 "offline_source"）
python3 - <<'PY'
import base64, json, time
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key

claims = {
    "operation": "backup",
    "config_sha256": "<貼上核對一致的_64碼_CONFIG_SHA256>",
    "approved_by": "<OWNER_IDENTIFIER>",
    "expires_at_epoch": int(time.time()) + 8 * 3600,
    "actions": ["backup_core", "source_snapshot"],
}
canonical = json.dumps(claims, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
priv = load_pem_private_key(Path("km-owner-approval-private.pem").read_bytes(), password=None)
sig = base64.b64encode(priv.sign(canonical)).decode("ascii")
Path("approval-backup.json").write_text(json.dumps({"claims": claims, "signature": sig}, ensure_ascii=False, indent=2))
print("已產生 approval-backup.json，請僅將公鑰、age recipient 與 approval-backup.json 交付執行機。")
PY
```

### 受控 `PGSERVICEFILE` 最小權限設定範本（存於執行機 Git 外 0700 目錄，權限 0600）

```ini
# 僅配置正式核心 3 實例之最小唯讀備份角色（不入 Git、不設於環境變數或命令列）
[km_prod_control]
host=<受控內網或核准位址>
port=5432
dbname=km_control
user=<OWNER_READONLY_BACKUP_ROLE>
passfile=<受控0600_pgpass路徑>

[km_prod_reports_da40]
host=<受控內網或核准位址>
port=5432
dbname=kb_reports_da40
user=<OWNER_READONLY_BACKUP_ROLE>
passfile=<受控0600_pgpass路徑>

[km_prod_timeseries_da40]
host=<受控內網或核准位址>
port=5432
dbname=kb_timeseries_da40
user=<OWNER_READONLY_BACKUP_ROLE>
passfile=<受控0600_pgpass路徑>
```

## APP-04 正式 Neo4j 2026.03.1 Community 低峰維護窗口離線備份完整 Runbook

**狀態：方案與指令已於隔離環境實測驗證；正式停機執行維持 BLOCKED，待 Owner 指定具體維護日期與窗口授權。不升級 Neo4j 版本。**

1. **正式依賴與停機影響分析**：
   - 正式 Neo4j（553.8 MB、6,335 nodes、22,502 rels、15 indexes、13 constraints）服務 6 個正式相關容器（DA40 Web、Search／Ingest Workers、CSIT Integration API／Worker、DA40 Upload）。
   - 停機期間：依賴知識圖譜查詢與文件寫入圖譜之請求將暫時失敗或重試；PostgreSQL／TimescaleDB／Qdrant 與靜態入口不受影響。
   - **預估維護窗口**：**10–15 分鐘**（553.8 MB 實測離線 dump 約 <30 秒，餘為停機前 in-flight 歸零檢查、加密驗證與恢復後 Smoke）。
2. **停機前置安全檢查**：確認 CSIT 與 Ingest 進行中工作（in-flight）為 `0`，記錄 `Before` 容器指紋與磁碟空間餘裕。
3. **離線備份核心指令（已於 APP-05 隔離環境實測驗證，採同版 `neo4j:2026.03.1`）**：
   ```bash
   # 僅於 Owner 核定維護窗停止單一正式 Neo4j 容器後執行：
   docker run --rm --network none \
     --user 7474:7474 --entrypoint neo4j-admin \
     -v <核定正式Neo4j資料Volume>:/data \
     neo4j:2026.03.1 \
     database dump neo4j --to-stdout \
     | age -r "$(cat <受控age_recipient檔>)" -o "<受控0600加密輸出.dump.age>"
   ```
   *(關鍵實測要點：(1) 必須使用 `--user 7474:7474 --entrypoint neo4j-admin` 繞過官方 entrypoint 對 `/data` 的 `chown`；(2) Neo4j 2026.03.1 `database dump` 須寫入 `/data/databases/neo4j/database_lock` 取得離線鎖，掛 `:ro` 會被 Neo4j 拒絕，因此必須先確認容器完全停止再以非 root 掛載 `/data` 執行。)*
4. **完整性檢查**：計算 `.dump.age` 之 SHA256 寫入 manifest；於 `km-restore-iso` 隔離環境執行離線 `neo4j-admin database load` 與唯讀計數核對（6,335 nodes / 22,502 rels / 15 indexes / 13 constraints）。
5. **服務恢復、Rollback 與恢復後 Smoke**：
   - 立即啟動原正式 Neo4j 容器（`neo4j-admin database dump` 僅取得並釋放 `database_lock` 而不修改圖資料，**重啟即原狀 Rollback**）。
   - 驗證容器狀態 `healthy`、主入口 `/health` 回 200、以 `Access-Mode: READ` 確認 `SHOW DATABASES` `online` 與節點／關係數不變、6 個依賴容器無新增錯誤日誌。

## 受控政策授權模式（`controlled_policy`，預設長期自動運行方案）

依 2026-11-30 Owner 決議簡化維運流程，工具預設優先支援 **`controlled_policy`** 替代控制機制（原有 `ed25519_signed` 模式完整保留為進階選配），**無需 Owner 於個人電腦安裝任何工具，亦不要求每次備份手動離線簽章**：

- **去敏範本**：[config/recovery/policy.example.json](../../../config/recovery/policy.example.json)（未配置狀態必回 `BLOCKED`）。
- **五重替代控制 Gate（不降低任何安全邊界）**：
  1. **檔案權限與完整性鎖定**：`policy_file` 須為 Git 外受控 `0600` 檔（owner-only、無 symlink），SHA256 須與 `config.approval_trust.policy_sha256` 一致；`config_sha256` 以無循環之 `config_scope_sha256` 鎖定所有資源、路徑、容量、加密與隔離目標。
  2. **環境識別與最小權限白名單**：強制比對 `environment`、`environment_id`、`allowed_operations`、`allowed_resource_ids` 與 `allowed_actions`（Qdrant 仍必驗 `source_snapshot` 與 `single_node_verified`；Neo4j 仍必驗 `offline_source`；還原仍必驗 10 項隔離 Gate 與單次 `manifest_sha256`）。
  3. **主機與執行帳號綁定**：強制比對 `allowed_hostname` 與 `allowed_uid`，防止設定誤搬移至他機或遭非授權帳號執行。
  4. **長期定期審閱效期**：`review_expires_at_epoch` 最長 365 天，支援每日自動排程而不致永久失控，到期自動拒絕並要求複審。
  5. **強制結構化稽核紀錄**：每次核准或拒絕均以 `0600` append-only 寫入 `audit_log_file`（JSONL，記錄 UTC 時間、操作、環境、主機、UID、核准者、政策與設定 SHA、資源清單與結果，不含任何密鑰或密碼）。
- **加密與解密金鑰簡化保管**：執行機僅保留公開 `age1...` recipient（`encryption.identity_file: null`）；解密私鑰於建立後移交至獨立於備份資料與正式主機之企業受控保管位置（例如企業密碼庫或獨立安全儲存），隨即從正式主機刪除，不寫入 Git；還原演練時才短暫掛載至 `/dev/shm` 並於結束後立即刪除。

## 2026-12-01 受控政策權限修正（目前適用）

舊版同帳號 0600 policy＋config SHA pin＋O_APPEND log 並無權限分離，不能作正式備份授權安全證明。本次 controlled_policy 先拒絕可寫 Docker socket 的執行身分，並要求另一管理身分控制的固定 `/etc/km-recovery/trust.json`；root 擁有、執行者不可改檔案及任何父目錄。信任錨綁 allowed_uid、policy_file／policy_sha256、config_scope_sha256 與 audit_log_file；政策同樣 root 管理唯讀，執行者不能改 pin 另指自行簽發政策。

稽核檔須 root 擁有、無 others 權限、父目錄不可替換，核心 FS_APPEND_FL 強制 append-only；不是只用 O_APPEND 或 SHA256。平台管理者一次配置專用無 Docker／sudo 的備份執行帳號與信任／稽核權限，後續沿用核准政策，不需每次人工簽章。工具不自行提權或建立 root 信任檔。目前執行會話可操作 Docker，不符合備份執行身分分離，故正式備份 fail-closed；這不阻擋 Owner 已核准的 DEV 容器操作。

Owner 已同意公司 NAS 獨立 KM_Backup，但具體 KM 專用路徑／認證與核准 age 收件人／獨立私鑰保管證據尚缺。不得使用 PoC 私鑰、其他系統掛載或另在正式主機產生並保存私鑰。滿足條件後先本機加密備份亦可；目的地按 YYYY-MM-DD 分類即可，不另啟正式排程。Neo4j 停機另核准，不阻擋 DEV。
