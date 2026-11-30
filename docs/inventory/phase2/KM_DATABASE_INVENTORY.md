# KM 資料庫盤點（公開去敏版）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-DB、P2-RUNTIME、P2-HANDOFF。H1 資料快照及 H2 各技術管理要求是比對依據。實際 DB／collection／schema／table／index 名稱、筆數、mount、版本及狀態數字只在私有 metadata 表，不將正式資料內容或向量放進 Git。

| 技術／範圍 | Source／交接 | Runtime 證據與方法 | 判定 | 風險／階段 |
|---|---|---|---|---|
| PostgreSQL 系列 | metadata／registry／實驗 DB 與 migration 定義 | 8 個 PostgreSQL／Timescale 實例均取得唯讀 metadata；server 16.x，精確版本見私有表；READ ONLY=on | MATCH（metadata 可讀） | Phase 3／4 |
| TimescaleDB | H2：正式數值 schema 名稱含 test，不等於測試資料 | 兩個 Timescale 的 extension、hypertable、policy、主要 schema／索引及估計筆數取得；正式數值 schema 的七張表可見 | MATCH（結構）；UNKNOWN（跨庫完整性） | Phase 4／5／7 |
| PostgreSQL km_control | Source 的 public／模擬／上傳工作表與 outbox | 主要表、column 型別、index、工作／回呼／設備分析狀態分組取得；正式及模擬 schema 共存，不能視為物理隔離 | MATCH（結構）；UNKNOWN（完整授權隔離） | Phase 5／7 |
| Qdrant | H2：兩個實例用途不同，不依 Container IP 作永久設定 | 兩個實例版本 1.16.2，collection 名稱、point count、向量設定、payload index、snapshot metadata 已取得；沒有 scroll／query／向量或 payload 內容 | MATCH（metadata） | 存取控制另列 P0 候選；Phase 4／5 |
| Neo4j | H1／H2：應核對 DB、label、relationship、index／constraint 與筆數 | 兩個實例版本 2026.03.1 community；無登入 RETURN 1 被 401 拒絕；沒有核准的唯讀登入方式，未取用正式 Secret | BLOCKED（DB 明細） | P2；補證後 Phase 4／7 |
| pgAdmin | H2：僅核准的受限管理存取 | ping 200；named volume 與網路／Port binding metadata 已記錄；未登入，不宣稱個人帳號／註冊連線驗收完成 | UNKNOWN（實際管理授權） | P2；Owner 補證 |
| 身分驗證 | 治理要求最小權限，不猜測密碼 | PostgreSQL 以容器本機 Unix socket 與既有非秘密角色識別查詢；取得 HBA 驗證方法摘要。Neo4j 匿名被拒。Qdrant 未帶認證可讀 metadata | MISMATCH（存取控制缺口）；UNKNOWN（完整最小權限） | P0 候選／P2 |

## 低負載與取樣限制

SQL 使用單次 READ ONLY 預設、statement timeout 3 秒、主要查詢 lock timeout 1 秒、無密碼互動模式；僅查 catalog、估計筆數與受限狀態分組，沒有讀正式文件、error message、Token 或客戶欄位。大型表不做逐列 count／全庫 join；table／index／column 明細有上限，另取得完整 schema 層級統計避免把截斷誤認為全庫大小。n_live_tup 是估計值，可能過期。

工作／callback 彙總包含歷史 Failed 狀態；本次正式核心工作表未觀測 Accepted／Processing，但僅為時間點摘要，不保證沒有外部工作到達。未 retry、resume、派送 callback、重新分析或刪除任何資料。歷史 Failed 不能未查原因就當作當前服務故障，也不能默默視為成功。

## 持久化、備份、隔離及一致性

named volume／bind mount 對應已盤點；Qdrant 的既有 snapshot metadata 不等同災難備份或已驗證可還原。DEV／TEST／正式有不同實例與 namespace，但部分共用控制 DB／入口／網路；尚未證明端到端物理與授權隔離，更不是接手 Phase 5 的新 DEV。

Source 以事件／文件／版本／SHA256、lineage、storage references 及 numeric_ref 等建立 metadata／vector／graph／numeric 關聯；這是結構證據。本次未作大型跨庫一致性掃描，Neo4j 明細受阻，也沒有查正式 payload，故「無孤兒／刪除完全一致」均為 **UNKNOWN**。需後續核准唯讀抽樣與 Phase 7 雙方對帳，不得以計數表或 health 冒充證明。
