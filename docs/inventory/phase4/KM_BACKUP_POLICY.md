# KM 備份政策（Phase 4）

2026-11-30（Asia/Taipei）。本文件受 [權威治理規範](../../governance/KM_DEVELOPMENT_GOVERNANCE.md) 約束；實際結果以 [Phase 4 驗收](KM_PHASE4_ACCEPTANCE.md) 為準。沿用 Phase 2／3 有效證據，不重新完整盤點。**工具準備已實作；正式備份、異地與實際資料庫還原尚未執行，災難復原 UNVERIFIED。**

## 範圍與責任

依 [備份矩陣](KM_BACKUP_RESTORE_MATRIX.md) 明確區分每個正式、Test、實驗與共享控制實例。名稱含 dev／test 不構成可操作授權，Workspace 不是隔離 Runtime。每個 Database 與 Qdrant Collection 必須各列資源，不以一個範例涵蓋所有資料；roles／tablespaces 是另列的 globals 範圍。pgAdmin 是管理介面，其受控連線設定另行保全，不將連線密碼當一般程式檔。

Owner 核定資料範圍、責任人、保存目的地、低負載窗口、可信簽章公鑰、加密收件人與隔離環境證據；執行者只能使用核准的最小權限。此工具不是權限管理服務：能任意改動程式／信任公鑰／配置的人，也能更換信任來源；正式使用必須由 Owner 以獨立受控管道核定 config 與公鑰 SHA，限制檔案與執行帳號權限。

未核准不得執行正式 dump、來源 Snapshot、異地傳輸、還原、Secret 保全或共享 Engine 建容器。禁止停重啟、live data directory 複製、正式寫入、清理舊備份或自行修復 P0 候選。不得沿用舊腳本中讀取整份環境／硬編碼目的地的行為；本次未執行既有備份腳本，也未修改它們。

## 容量與低負載 Gate

本次補取得主機容量／負載與八個 SQL 實例的唯讀大小 metadata；SQL 總量只代表觀測範圍，不代表 dump 大小或全系統大小。27 個 Volume mountpoint 無讀取權限，未以提權或掃描 live 目錄補足；Qdrant dense 點數乘維度的估計不含 payload、index、replica 與 snapshot 暫存；Neo4j 完整大小未知。精確數值、實例名稱與查詢結果只在私有證據。

因此總備份大小 B、來源 Snapshot 所需空間與隔離還原預算仍 UNKNOWN，**不得因主機尚有空間而放行正式操作**。正式執行前需核定每資源 estimated_bytes、來源端空間與還原儲存區；工具對未填估計、空間不足、高負載、RAM 不足、錯誤目標一律拒絕。每次啟動與每個備份元件之前檢查；不是持續監控器，磁碟／RAM 應保留安全裕度。

模板 reserve_factor=3（最低 2）、最低剩餘空間 20 GiB、load/CPU 上限 0.7、MemAvailable 最低 2 GiB、讀流上限 8 MiB/s 都是**未核准建議值**，須依機器與窗口調整。子行程採 nice 19／ionice idle、逾時終止行程群組、單一執行鎖。讀流節流不保證來源 DB／Snapshot 的 CPU、RAM 或 I/O 峰值；Qdrant Snapshot 在來源建立檔案，另需來源容量證據及明確核准。正式無影響驗收需觀測既有健康指標，不以 nice 當資源隔離。

## 加密、權限與保全

- 備份資料經 pipe 直接 age 加密，備份根目錄 0700、產物／manifest 0600；拒絕 symlink、非本人擁有或公開可讀的受控檔案。manifest 含 SHA256、UTC 元件時間窗、版本、大小與來源 config SHA，視為私有 metadata。
- 解密私鑰不得放在備份根目錄；Owner 應使用獨立金鑰保管／離線復原管道與第二位保管人，測試可在核准乾淨環境取回並解密。獨立金鑰復原本次未驗證。合成測試臨時金鑰不是正式保管方案。
- SQL 用受控 PGSERVICEFILE；API Key 用受控檔案，不使用含密碼 DSN 或命令列參數，不顯示 raw stderr／例外。工具輸出固定錯誤碼與有限遮罩；遮罩與檔名掃描不能取代 Owner 的內容審查。
- Secret／TLS 私鑰／服務身分不得混入一般 files allowlist。制定獨立加密保全：最小清單、來源 Owner、存取稽核、金鑰／密文分離、到期及復原程序；本次不讀取、不輸出、不備份正式 Secret。角色 globals 採 no-role-passwords，不含登入密碼，復原帳密由受控程序提供。
- 成功產物以新 Backup ID 發布；失敗留固定 failure 記錄與未完成目錄，不標 COMPLETE、不刪上一份有效備份、不自動重試。人工處理殘留檔需另核准，不提供刪除介面。

## 保存、異地與建議服務目標

| 範圍 | 建議 RPO | 建議 RTO／限制 | 實測／核准 |
|---|---|---|---|
| 控制、授權、Integration Job／Outbox SQL | 24 小時 | 單服務 4 小時演練目標 | 未實測、未核准 |
| TimescaleDB／Qdrant | 24 小時 | 單服務 8 小時演練目標 | 未實測、未核准 |
| Neo4j Community | 待核准離線副本與窗口後訂定 | 8 小時演練目標；不能承諾不中斷每日完整備份 | 未實測、未核准 |
| 程式與部署來源 | 每次核准變更保存基準 | 依 Phase 3 缺件與可重建驗證訂定 | 全系統 RPO／RTO UNKNOWN |

RPO 應由最後一份可還原的一致性資料時間計算；RTO 從災難宣告至對使用者恢復服務、驗收與准許開啟副作用的時間計算。合成檔案毫秒級回圈不是 DB 或正式系統 RTO。

建議每日完整邏輯 dump／核准 Snapshot，保留 7 份每日、4 份每週完整、12 份每月長期；不假設增量支援。最多 23 份完整副本／站點，至少兩站儲存需求約 2×23×B，另加來源 Snapshot、解密 staging、還原 DB 與保留裕度；B 未知所以尚未核定實際容量。retention-plan 只列候選，不會刪檔。

3-2-1 的三份（含原始資料）、兩種介質、一份異地目前**尚未達成**。同機備份／Phase 3 來源保全不是異地；不假設 NAS／雲端已核准。正式使用前 Owner 核定企業受控目的地、傳輸加密、存取權限、區域／資料政策、儲存額度與目的端 checksum 回條；本工具不自動傳送外部資料。

建議每次備份核對密文 SHA、每月抽樣隔離還原、每季完整演練及重大版本變更後演練；失敗告警包含 Backup ID／固定錯誤碼，不附 Secret／原始資料。實際排程、告警與監控整合歸 Phase 6，**未通過還原驗收前不啟用正式自動排程**。
