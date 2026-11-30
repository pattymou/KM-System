# CSIT × KM 整合現況盤點

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-HANDOFF、P2-CODE、P2-DB、P2-RUNTIME、P2-NET；Source 主要入口是 src/csit_integration_v1/、src/oidc_control.py、src/km_control.py 及相關 control 模組。分類是「程式／現況證據成熟度」，不是新執行的功能 Gate。

| 功能 | 交接／Source | Runtime 證據 | 分類／判定 | 後續 |
|---|---|---|---|---|
| Shared Identity／使用者登入 | H1 身分章節；OIDC、state／nonce／PKCE、claim mapping 與本地 binding／grant 程式 | Control healthy、OIDC enabled、核定相關 env 鍵存在；未取 Token／登入／讀 Secret；client 註冊核准不明 | 部分完成／UNKNOWN（真實身分驗收） | Phase 7 |
| Service Identity／Claims | auth.py：JWKS、簽章、issuer／audience／期限／scope／service claims；出站 client credentials | API／worker auth.py 與 main hash 相同；integration enabled；無 live Token 測試 | 已實作且有 Runtime code 證據；行為未驗證 | Phase 7 |
| API 契約 | current v1／v2 與 legacy manifest 路徑共存；契約／型別／去重規則可讀 | 服務與主要 repository code／DB 表存在；不是雙方重新認可的契約版本證據 | 部分完成／UNKNOWN（雙方 authority） | Phase 7 |
| 文件下載及 SHA256 | client／pipeline 有長度、內容／格式及 checksum 驗證 | 下載與 pipeline code 有 runtime hash；部分 pipeline 與 main 不同 | 已實作但本次未驗證／MISMATCH（部分 Source） | Phase 3／7 |
| 解析／切段／Embedding | parser、doclib／v2 pipeline、向量 writer | worker image、cache mount、Qdrant metadata 及歷史完成狀態可見；未送文件 | 已實作且有 Runtime metadata；未驗新事件 | Phase 7 |
| Graph | Neo4j writer 與 lineage／entity／relation 程式 | 服務可達且有驗證；label／relationship／筆數受阻 | 已實作但未驗證／BLOCKED | Phase 2 補證／Phase 7 |
| Numeric Store | Timescale writer 與 numeric reference | extension／主要 schema／表／hypertable 可讀；無文件內容或跨庫 join | 已實作且有結構證據；語義一致性 UNKNOWN | Phase 7 |
| 工作佇列／lease | SQL claim、SKIP LOCKED、lease／heartbeat，另有 Celery search／ingest | 工作／狀態表與 worker metadata 存在；未啟動或派送工作 | 已實作且有 Runtime metadata | Phase 6／7 |
| Callback／Retry | outbox、delivery、backoff、狀態／錯誤記錄 | 有 Delivered／歷史 Failed 彙總；沒有派送、重試或修改失敗列 | 已實作且有歷史執行結果；本次成功路徑未驗證 | Phase 6／7 |
| Idempotency／版本取代 | event／source identity、唯一規則與 supersede 流程 | 對應 repository code 與 columns／indexes 存在；未送重複事件 | 已實作但未驗證 | Phase 7 |
| 文件刪除／索引一致性 | tombstone、刪除工作、metadata residue 與 writer 清理程式 | 有歷史刪除狀態；沒有跨庫 payload／Graph 查核或刪除操作 | 部分完成／UNKNOWN（端到端一致性） | Phase 7 |
| 設備跨文件綜合分析 | equipment aggregate／source metadata／evidence 規則 | worker 的該模組與 main hash 相同、API 版本不同；工作表有歷史結果彙總 | 已實作且有 Runtime metadata；MISMATCH（API／worker） | Phase 3／7 |
| 新接手環境的雙方 E2E | Phase 7 明定共同驗收 | 本次未執行，不以既有 Completed／200 當新驗收 | 尚未在新環境實作驗收／UNKNOWN | Phase 7 |

## 責任與限制

CSIT 仍是業務資料、正式文件、權限、審核與發布權威；KM 負責解析、切段、向量、Graph、Numeric 及檢索。KM 分析完成不等於 CSIT 正式發布或人工審核完成。沒有變更契約、claims、callback、權限或 CSIT 規則。

Historical completed／delivered rows 只證明歷史資料庫狀態；本次沒有雙方 live trace，因此不得宣稱 CSIT × KM E2E PASS。功能表中的「已實作」不代表無缺陷，健康摘要也不能證明檢索權限、刪除一致性或 Retry 正確。
