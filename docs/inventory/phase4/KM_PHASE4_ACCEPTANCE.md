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
