# KM 環境識別與操作邊界

本檔是 [權威規範](KM_DEVELOPMENT_GOVERNANCE.md) 的環境分冊。名稱、前綴或位於同一主機均不能構成授權。

> 2026-12-03 Owner 更正：指定的原有 3030 KM 入口為 DEV；後文接手階段及「既有 DEV 未確認」是歷史分類，不得繼續誤認該指定入口為 Production，也不得繼續擴充額外隔離入口。本輪接續原有程式，僅做必要 Build／針對性檢查；真正 Production、其他服務與未核准資料操作仍受保護，不因 DEV 名稱推導刪除或任意部署權限。

## 環境分類

| 環境 | 本次認定與用途 | 預設邊界 |
|---|---|---|
| Patty 獨立開發 Workspace | Phase 0 已完成，僅原始碼／文件 checkout；不是獨立 Runtime | 本次僅治理文件與本地 commit |
| 未來獨立 KM DEV | Phase 5 才建立，尚未驗收 | 不得沿用現存服務／資料庫宣稱已完成 |
| 現有正式 KM Runtime | 提供現行服務；以 Owner 與 Phase 2 盤點為準 | 全部受保護，未核准不變更 |
| kb-* Test Instance | 既有命名／歷史用途；可能共用入口、資料或正式依賴 | Test 名稱不表示 disposable；逐項證明隔離前受保護 |
| 既有標為 dev／test 的其他 KM 服務 | 歷史部署，不等於本次 Phase 5 的獨立 DEV | 未確認依賴與授權不得修改 |
| CSIT DEV | 外部業務系統開發環境，由 CSIT Owner 管理 | KM 不自行操作；整合測試須雙方核准 |
| CSIT Production | 外部正式業務權威 | 禁止以 KM 任務操作或測試 |
| 同主機其他非 KM 系統 | 含 SAM、Zeus、AnythingLLM、sub2api | 不在 KM 授權範圍 |

## 每次操作的識別程序

1. 對照 Owner 任務指定的 Workspace、repository、branch、HEAD 與主機；現況有差異即停，不自行找另一個目錄取代。
2. Runtime 任務另核對環境 Owner、service、image digest／revision、container、Compose project 與完整設定來源、mount、network、DB／storage／queue namespace、身分與目標 endpoint。公開文件只記抽象身分與去敏證據 ID，不記內網／正式部署細節。
3. 確認是否共用正式 volume、network、DB、queue、gateway、Secret 或 background worker；任何一項未知就不得執行變更或具副作用測試。
4. 核對權限、備份、rollback、可用窗口及 Gate。權限未涵蓋就停止該步，繼續其他可安全項目。

歷史指定的主使用者入口應於受控環境登錄表保留。已授權測試現行入口時優先核對該入口；未核准不得因舊 AGENTS 曾寫入口而對正式服務跑登入、上傳、搜尋或負載測試。Phase 5 建立獨立 DEV 後，以核定 DEV 入口測試，正式入口另依授權驗證。

## 受控登錄表最低欄位（範本，尚未填入真實設定）

| 欄位 | 要求 |
|---|---|
| environment_id／classification／Owner | 明確區分上述環境及核准人 |
| source_commit／image_digest／container_identity | 可與 runtime 交叉比對，不以 image tag 單獨當證據 |
| compose_source／override_chain／config_hash | 完整、可追溯、可重建；遺失則 MISMATCH 或 UNKNOWN |
| endpoint／network／namespace／storage | 受控記錄，不使用固定 Container IP；每次操作核對目標 |
| credentials_reference／access_policy | 只記 Secret 參照，不寫 Secret 值 |
| evidence_id／observed_at／validity | 區分事實、推論與歷史；過期標 STALE |
| permitted_actions／approval／rollback_reference | 不以名稱推導操作權限 |

本表是真正環境盤點的未來輸入規格，不代表 Phase 2 已執行。Phase 1 未讀取 Runtime 或資料庫，也未重新確認服務拓樸。
