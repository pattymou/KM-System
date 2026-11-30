# KM 災難復原計畫

2026-11-30。**災難復原 UNVERIFIED**，本計畫不是事故操作授權；依 [治理規範](../../governance/KM_DEVELOPMENT_GOVERNANCE.md) 與 [備份政策](KM_BACKUP_POLICY.md)。工具與文件不能取代完整、可解密、異地且已實際還原的備份。

## 事故指揮與前置條件

Owner 指定 Incident Commander、資料庫／平台負責人、資料一致性 reviewer、Secret 保管人及復原驗收人；個人權限、替補與通知名單留受控位置，本次未假設已具備 root／Neo4j 管理權限。若主機失效、資料損毀或部署異常，先唯讀留證、界定來源與受影響範圍，不自動重啟／刪 volume／重建 DB／切換服務。

啟動前需具備：核定私有來源基準與 image identity、完整部署契約、備份清單及 checksum、獨立加密金鑰復原、受控 Secret／TLS 設定、已核准隔離資源及空間、明確回復點與資料損失評估。現有 Phase 3 缺件與 Phase 4 正式備份／異地／實際還原缺證據仍阻擋整體復原 VERIFIED。

## 復原順序與停止條件

1. 紀錄事故時間、最後可信備份窗口與受影響服務，不把 Git main 當正式 Runtime。保存舊來源與容器 metadata，確認 Owner 授權與隔離環境，禁止未核准共享 Engine 建容器。
2. 從核准目的地取回密文與 manifest、用獨立管道核對 provenance／SHA。驗證金鑰可復原；任何校驗、版本、容量、來源身分或授權不符立即停止對應執行，不以改 checksum／降低 Gate 繼續。
3. 在禁止正式 egress／worker／callback 的隔離目標，先預置相容 DB／extension、最小角色與獨立帳密。依 [還原程序](KM_RESTORE_RUNBOOK.md) 還原 SQL、Timescale、Qdrant、Neo4j 及經審查來源；並行與依賴順序由核定矩陣決定，預設逐項不並行。
4. 逐庫驗收與跨庫版本／SHA／Job-Outbox 對帳，保留 tombstone／重試／idempotency；不因單庫成功啟動 Worker。不同備份窗口無法對帳者維持 MISMATCH，Owner 決定合法補件或回復點，Agent 不自行修資料。
5. 依 Phase 3 可重建計畫在核准隔離環境驗 image／source SHA、health／代表性讀取、回復能力與對外副作用為零。記錄開始／結束及瓶頸，此時才有實測 RTO 輸入。
6. 整體復原與正式切換由 Owner 另行授權；nginx／TLS／Port／Firewall／正式 DB／Secret 都不在本次執行範圍。跨 CSIT 發布、權限與 E2E 需雙方驗證；不得把隔離復原當正式系統恢復。

主機毀損時只保存在同機的私有證據與來源物件不能保證可取回，必須有異地且可解密備份。資料誤刪／損毀時應保留原狀並在隔離副本驗回復點，不直接覆蓋正式資料。版本部署失敗時 image 回退不代表 DB migration 可逆；需 Owner 核定 schema 相容性與資料策略，禁止自動 downgrade。

## Rollback 與驗收層級

隔離還原失敗時停止本次執行、保留已載入目標／failure 記錄與上一份有效備份，維持隔離；不自動 drop、清理或重播。正式 rollback 依 [Phase 3 計畫](../phase3/KM_REBUILD_ROLLBACK_PLAN.md) 的核准條件，不在本次操作。Phase 3 的實際 Build／Run／rollback 仍 NOT_RUN。

| 層級 | 升級必要證據 | 本次狀態 |
|---|---|---|
| 工具測試 | 本地合成／Mock 成功與負向測試 | PASS |
| 備份檔案完整性 | 真正加密產物 SHA、manifest 與解密回圈 | PASS，僅合成檔案 |
| 單一 DB 實際還原 | 相容引擎、真實備份、完整 inventory 與代表查詢 | UNVERIFIED |
| 跨 DB 一致性 | 真實窗口與文件／工作／outbox／版本對帳 | UNVERIFIED |
| 整體 KM 復原 | 來源可重建、服務驗收、無副作用、實測耗時、Owner 簽核 | UNVERIFIED |

RPO／RTO 建議、保存與演練頻率見政策；未實測不作 SLA。告警自動化與排程接 Phase 6，CSIT × KM 正式 E2E 接 Phase 7。本次不啟用排程、不進 Phase 5。
