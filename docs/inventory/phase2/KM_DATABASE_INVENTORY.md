# KM 資料庫盤點（公開去敏版）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。原始盤點表各列採用此時間窗；後加收尾小節以該節標示時間為準；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-DB、P2-RUNTIME、P2-HANDOFF。H1 資料快照及 H2 各技術管理要求是比對依據。實際 DB／collection／schema／table／index 名稱、筆數、mount、版本及狀態數字只在私有 metadata 表，不將正式資料內容或向量放進 Git。

| 技術／範圍 | Source／交接 | Runtime 證據與方法 | 判定 | 風險／階段 |
|---|---|---|---|---|
| PostgreSQL 系列 | metadata／registry／實驗 DB 與 migration 定義 | 8 個 PostgreSQL／Timescale 實例均取得唯讀 metadata；server 16.x，精確版本見私有表；READ ONLY=on | MATCH（metadata 可讀） | Phase 3／4 |
| TimescaleDB | H2：正式數值 schema 名稱含 test，不等於測試資料 | 兩個 Timescale 的 extension、hypertable、policy、主要 schema／索引及估計筆數取得；正式數值 schema 的七張表可見 | MATCH（結構）；UNKNOWN（跨庫完整性） | Phase 4／5／7 |
| PostgreSQL km_control | Source 的 public／模擬／上傳工作表與 outbox | 主要表、column 型別、index、工作／回呼／設備分析狀態分組取得；正式及模擬 schema 共存，不能視為物理隔離 | MATCH（結構）；UNKNOWN（完整授權隔離） | Phase 5／7 |
| Qdrant | H2：兩個實例用途不同，不依 Container IP 作永久設定 | 兩個實例版本 1.16.2，collection 名稱、point count、向量設定、payload index、snapshot metadata 已取得；沒有 scroll／query／向量或 payload 內容 | MATCH（metadata） | 存取控制另列 P0 候選；Phase 4／5 |
| Neo4j | H1／H2：應核對 DB、label、relationship、index／constraint 與筆數 | 兩個實例版本 2026.03.1 community；無登入 RETURN 1 被 401 拒絕；交接已有管理帳號與密碼來源，但未確認可用於本次查詢的高權限授權；未取用正式 Secret | BLOCKED（DB 明細） | P2；補證後 Phase 4／7 |
| pgAdmin | H2：僅核准的受限管理存取 | ping 200；named volume 與網路／Port binding metadata 已記錄；未登入，不宣稱個人帳號／註冊連線驗收完成 | UNKNOWN（實際管理授權） | P2；Owner 補證 |
| 身分驗證 | 治理要求最小權限，不猜測密碼 | PostgreSQL 以容器本機 Unix socket 與既有非秘密角色識別查詢；取得 HBA 驗證方法摘要。Neo4j 匿名被拒。Qdrant 未帶認證可讀 metadata | MISMATCH（存取控制缺口）；UNKNOWN（完整最小權限） | P0 候選／P2 |

## 低負載與取樣限制

SQL 使用單次 READ ONLY 預設、statement timeout 3 秒、主要查詢 lock timeout 1 秒、無密碼互動模式；僅查 catalog、估計筆數與受限狀態分組，沒有讀正式文件、error message、Token 或客戶欄位。大型表不做逐列 count／全庫 join；table／index／column 明細有上限，另取得完整 schema 層級統計避免把截斷誤認為全庫大小。n_live_tup 是估計值，可能過期。

工作／callback 彙總包含歷史 Failed 狀態；本次正式核心工作表未觀測 Accepted／Processing，但僅為時間點摘要，不保證沒有外部工作到達。未 retry、resume、派送 callback、重新分析或刪除任何資料。歷史 Failed 不能未查原因就當作當前服務故障，也不能默默視為成功。

## 持久化、備份、隔離及一致性

named volume／bind mount 對應已盤點；Qdrant 的既有 snapshot metadata 不等同災難備份或已驗證可還原。DEV／TEST／正式有不同實例與 namespace，但部分共用控制 DB／入口／網路；尚未證明端到端物理與授權隔離，更不是接手 Phase 5 的新 DEV。

Source 以事件／文件／版本／SHA256、lineage、storage references 及 numeric_ref 等建立 metadata／vector／graph／numeric 關聯；這是結構證據。本次未作大型跨庫一致性掃描，Neo4j 明細受阻，也沒有查正式 payload，故「無孤兒／刪除完全一致」均為 **UNKNOWN**。需後續核准唯讀抽樣與 Phase 7 雙方對帳，不得以計數表或 health 冒充證明。

## 最終收尾：Neo4j 登入授權與環境界線

收尾補證時間（UTC）：2026-11-30T05:54:14.594671+00:00。沿用並校驗原 26 份私有證據，不重做完整盤點；新證據 ID：P2-CLOSEOUT。

已重新讀取兩份原始交接的 Neo4j 管理章節並驗證原文件 SHA256。H2 管理章節明列既有管理帳號、受控密碼來源、Docker network／SSH Tunnel 與唯讀驗證查詢；H1 附錄也保留個人存取驗收待完成事項。因此前次 BLOCKED 不能解釋為「沒有帳號或不知道密碼來源」，正確原因是「尚未取得用既有高權限身分執行本次唯讀清單的明確授權或受限代理機制」。本次沒有讀取、顯示、保存或使用該密碼。

沿用實測：正式與 TEST Neo4j 為兩個不同容器／網路／持久化 volume，不能互換；兩者版本均為 Community Edition，匿名查詢已遭拒。Community 使用者具有隱含管理權限，不能把交接內「執行唯讀語句」當成 DB 強制的唯讀角色，也不應建議直接新建 reader role 來解決。[Neo4j 官方使用者管理說明](https://neo4j.com/docs/operations-manual/current/authentication-authorization/manage-users/)

| 項目 | 收尾結果 | 證據及限制 |
|---|---|---|
| 帳號／密碼來源／管理方式 | 文件來源已確認 | H1／H2 原件章節；不公布環境識別與 Secret 位置 |
| 適當管理授權／唯讀機制 | BLOCKED | 沒有把 OS／Docker 能力或文件說明當成獲准使用高權限身分 |
| 正式與 TEST 邊界／持久化 | 已有有效 metadata | 原有容器、網路及 volume 映射保留；關鍵 identity／image／啟動時間／ports 未變 |
| Database、Label、Relationship Type／筆數 | BLOCKED | 未登入、未執行圖資料查詢，不猜測數字或結構 |
| Index／Constraint | BLOCKED | 未取得獲准的 metadata 查詢結果 |
| CSIT 文件與 Graph 關聯 | Source 結構可追溯；Runtime 語義 UNKNOWN | 沿用 writer／lineage／reference 的靜態證據；不推導跨庫一致 |

補齊的最小 Owner 事項二擇一：明確核准由指定既有管理身分，僅執行預先列明的 metadata／聚合清單；或由既有獲授權管理者執行並提供含時間與環境識別的去敏結果。清單限 DB 名稱、label／type、主要節點及關係 count、SHOW INDEXES／CONSTRAINTS、必要 lineage 欄位結構；設短逾時與結果上限，不回傳文件／客戶屬性。只讀 transaction／client mode 是額外防護，不能取代授權。不得新建帳號、改權限、重設密碼或將 Secret 置於命令列／log。

此 BLOCKED 阻止 Graph 明細宣稱完成，不阻止不連資料庫的 Phase 3 本地來源保全與候選部署文件準備。後續跨庫語義／CSIT 一致性仍歸 Phase 7。

## 2026-11-30 APP-04 授權補證：兩個 Neo4j 實例唯讀盤點完成

證據 ID：`APP04-NEO4J-READONLY-INVENTORY`。依 Owner APP-04 明確核准，以既有合法身分於 `Access-Mode: READ` 模式執行預列之唯讀 metadata 與聚合查詢（未建立帳號、未修改權限、未重設密碼、未輸出或保存任何密碼、未寫入資料），成功補齊 Phase 2 Neo4j 缺漏項目：

| 槽位（2026.03.1 Community） | Databases | Node 總數 | Relationship 總數 | Labels（已註冊／非空） | Rel Types | Indexes（ONLINE） | Constraints | 主要內容特性 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 正式 Graph（DA40） | `neo4j`（default, online）、`system`（online） | **6,335** | **22,502** | 15／13 | 23 | **15** | **13**（均 UNIQUENESS） | 正式知識圖譜（WiFi 專區概念／文件、TestCase、TestResult、Product、Firmware、CSIT／KM 實體關聯） |
| Test Graph | `neo4j`（default, online）、`system`（online） | **1,170,050** | **1,170,000** | 28／3 | 3 | **36** | **27** | 實測全數為壓力測試合成節點／關係（`LoadTestEntity` 600,000、`LoadTestRelation` 570,000、`LoadTestHot` 50） |

- 正式 Graph 依賴容器已確認為 6 個正式相關服務（Web、Search／Ingest Workers、CSIT Integration API／Worker、上傳輔助服務），皆配置 `apoc` plugin。
- 本次補證解除 Phase 2「Neo4j DB 明細 BLOCKED」缺口；跨庫語義一致性實測仍待 APP-03／05 正式備份還原對帳與 Phase 7 雙方 E2E。
