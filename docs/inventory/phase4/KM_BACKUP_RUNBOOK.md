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
