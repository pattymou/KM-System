# KM Production 最小部署方案

## 2026-12-21 Owner 更新：乾淨資料庫起步

正式 KM 從乾淨資料庫開始，與 DEV 隔離並保留既有 DEV；只經核准的正式來源及 CSIT Production 派送建立正式知識，不以 DEV 快照／完整資料副本作正式初始資料。這是 [六階段路線圖](../KM_ROADMAP.md) 的第六階段方向，本次沒有建置、清庫、派送、備份／還原或部署授權。實際進度只見 [KM_QA_STATUS.md](../KM_QA_STATUS.md)。

下方「既有知識的安全發布」保留的是先前快照移植提案，其「從 DEV 還原作正式起點」部分已被本決議取代，不得直接執行；版本／來源／ACL 對帳及受控備份／還原原則仍適用未來核准的正式流程。其他既有身分、隔離、維運及核准要求不因此放寬。

本方案保留現有 DEV，從同一 Repository 的已驗收 Commit 發布獨立 Production。正式網站由部署政策決定資料範圍；使用者只透過 Shared Identity 與中央 KM Active 登入，角色僅 User／Admin，不建立另一套帳號或逐人資料區授權。本次只完成規劃，建立正式服務與資料發布須經 Owner 核准。

## 網站與身分介接

正式網站使用獨立 DNS、HTTPS、入口服務與 Cookie。依 Owner 於 2026-12-10 提供的管理方完成通知，未來正式入口確定如下；本次僅更新規劃，未獨立驗證連線、TLS、登入或業務 API，也未建立 KM Production Runtime。網路設定完成不代表 KM 已正式上線。

| 系統 | 正式對外入口 |
|---|---|
| KM Production | `https://km-prod-da40.duckdns.org:3040` |
| CSIT Production | `https://csit-prod.duckdns.org` |
| Shared Identity Production | `https://csit-identity-prod.duckdns.org/` |

KM 初期正式入口採上述 HTTPS 3040，不再以未定候選入口安排正式介接。現有 DEV 入口與額外隔離測試入口不作正式網站。完整內部地址、轉送規則、網路拓樸及私人設定只保存在本地受控記憶，不納入公開 Repository；容量與部署前檢查結果仍依受控主機方案管理。

未來 OIDC 以表列 Shared Identity Production 入口作為設定協調基準；實際 issuer、discovery、JWKS 與 token endpoint 仍須由身分管理方確認，不直接把網站根網址當成已驗證 issuer。KM Production 使用獨立 confidential Client，預計精確註冊：

- 登入 callback：`https://km-prod-da40.duckdns.org:3040/oidc/callback`
- 登出 callback：`https://km-prod-da40.duckdns.org:3040/oidc/logout/callback`

正式 Client 名稱、ID Token audience、PKCE S256、client_secret_basic 與 secret 交付仍由管理方核定；DEV Client、secret、憑證與 audience 不直接複用。六個既有身分 claims 及 `km_role`、`km_authorization_version` 保持；KM-only 與雙資格版本語義沿既有契約。上述 callback 僅為未來註冊規劃，本次不建立 Client、不申請憑證、不啟用登入或正式介接。

未來 CSIT 業務權威 API 與下載介接以 `https://csit-prod.duckdns.org` 為正式對外基底；各 API 路徑、中央 KM Access、來源 ACL、設備投影及 callback 契約仍須由 CSIT 管理方確認，不能由網站可用推定 API 已啟用。正式 M2M Client、issuer／token endpoint、audience、scope、secret 交付與輪替另依正式契約核定，不沿用舊候選端點或 DEV 憑證。KM 對外 callback 規劃以表列 KM Production 入口為基底，精確路徑與服務授權待雙方確認。

正式環境只連正式權威，不依賴 DEV 身分或業務 API。每次仍驗證帳號有效、中央 Active、版本及權威時效；故障、停用、撤權及不一致維持拒絕。本次只記錄未來設定需求，不變更 Runtime 設定或啟用正式連線。

## Runtime 與資料隔離

建議先評估同機獨立 Compose project，使用獨立 network、service DNS、環境檔、secret、服務帳號、資源限制及資料磁碟目錄。正式資料服務不公開管理 Port，也不加入 DEV 可寫網路。若正式可用性要求須承受 DEV 主機故障，應改用獨立主機；同機容器無法隔離斷電、磁碟及核心故障。

| 資源 | 最小隔離方式 |
|---|---|
| Web、Control、入口 | 獨立容器及固定 image digest；正式 deployment ID、issuer、signing keys 與 Cookie 邊界 |
| Worker、Integration API | 獨立容器、queue、callback、Client、資料目標與冪等 namespace；正式 Worker 不讀 DEV Queue |
| Neo4j | 獨立實例、volume 與帳號，避免 DEV Cypher／schema／刪除影響正式圖譜 |
| Qdrant | 獨立實例、volume、collection registry 與金鑰；不讓 DEV 寫入正式 collection／alias |
| TimescaleDB | 獨立 PostgreSQL 實例、volume、角色與排程；正式 retention／schema 不受 DEV 控制 |
| Metadata、Control DB | 獨立實例或已證明強隔離的資料庫及角色；初期採獨立實例以降低權限錯配風險 |
| Redis、聊天與快取 | 獨立實例、queue、session／owner／deployment key namespace；不共用授權結果與歷史 |
| 暫存、原件、NAS | 正式暫存獨立。已發布權威原件可在專用唯讀權限下共用；DEV 不持有正式寫入憑證 |
| 外部技術資訊 | 只發布已核准的版本、來源及共享政策；不可由分類、feed 或套件名稱推導共享 |
| 模型與權重 | 核准 Gateway 可依獨立服務身分／額度共用；權重如共用僅唯讀，GPU 與記憶體須另訂預算 |

每日知識擷取只指定一個正式發布責任來源。正式排程有獨立狀態、鎖、重試上限及稽核；DEV 可測試自己的來源與 namespace，不能更新正式摘要或索引。既有排程設定與實際執行身分須核對後才啟用，不能只複製 Web 設定而假設排程已運作。

## 既有知識的安全發布（歷史移植提案；正式起點以上方新決議為準）

保留現有知識、向量、圖譜、數值及業務歷史。先依來源 ID、版本、內容摘要、分類、模型／embedding 版本及核准狀態建立發布清單；沒有發布或共享證據的資料不進一般使用者可讀集合。認證案件、未核准歷史版本及外部共享維持拒絕。

在核准窗口取得跨庫一致的發布切點，使用各引擎支援的快照、dump 或受控離線副本，在新正式資料層還原。Neo4j Community 若需要停機 dump，另外核准來源維護窗口，不在 DEV 開發時順便停止。Qdrant snapshot 與 TimescaleDB／metadata dump 必須記錄同一發布 manifest，保留 source ACL、版本、撤銷與 lineage；恢復後驗證筆數、hash、向量維度與模型版本、圖譜／數值／metadata 參照及刪除 tombstone。

若未核准資料混於同一實體快照，先恢復至受控隔離目標並移出未核准內容，驗證讀路徑與衍生索引均不可取回後才提升為正式。不可直接把完整 DEV 快照掛上正式入口。可相容的既有向量及解析結果直接移植，不強制重新擷取、重新向量化或重入庫；只有已證明不相容的核准資料才安排有界轉換。

原 37 個本地帳號不轉成正式登入資格。正式 metadata 若保留文件 owner／稽核，保留其歷史參照與不可登入的歷史狀態；新登入依精確 issuer／subject 產生技術投影，不能以名稱合併舊帳號。

## 正式業務來源缺口

正式 CSIT 必須確認現有五類來源的穩定 ID、版本、下載、來源 ACL、部門、發布、撤銷、換版、刪除／callback 與冪等語義，以及中央 KM 狀態、KM-only claims 與設備六欄即時投影。DEV 契約只作相容性基準，不代表正式端點已啟用。

產品驗證及報告維持案件權威部門隔離；CSIT 內部十一入口、外部 RD 七入口與來源 ACL 同時生效。設備只提供識別資訊、是否使用中與保管人；不提供使用者、預約、維修、校正或歷史。名稱／型號搜尋、認證來源與合法歷史版本政策仍由權威方補足；缺件不走完整設備 DTO 或猜測 API。

## 版本發布與維運

沿同一原始碼及 Repository，DEV 只部署任務分支候選；通過變更相關測試、來源與 Secret Gate 後，以明確 Commit／Release 及 immutable image digest 提升正式。Production 使用核准版本，不自動追蹤分支最新提交；保留前版 images、設定、政策與資料發布 manifest。

正式發布前確認健康、TLS、合法登入、User／Admin、內外部入口、RD-A／RD-B 部門隔離、撤權舊 Session、RAG／引用／快取及跨環境拒絕。每次發布只跑受影響檢查，初次正式上線另補仍未完成的真實身分安全驗收。健康 200、合成測試或 image label 不代表完整使用驗收。

Rollback 先切回前版 image／設定／政策並重新驗證來源、健康及合法登入；資料庫只採相容升級，不自動降版或恢復舊資料覆蓋新業務。切換資料發布版本時同步切換跨庫 manifest，不混用新 metadata 與舊向量。首次正式上線需在隔離目標驗證還原與必要回復。

備份涵蓋不可由權威來源重建的技術成果、四庫及 metadata 一致切點、政策、版本、撤銷／稽核、程式與設定參照；CSIT 已保有的正式原件可依重建能力排除重複備份。使用 KM 專用 NAS、獨立金鑰保管與權限，設定保留及 RPO／RTO，實際隔離還原後才稱可恢復。監控健康、5xx／授權故障、撤權確認延遲、queue lag、Worker／排程心跳、磁碟／WAL／快照成長、RAM／swap／GPU、備份及 TLS／Secret 到期。

## 初期資源預算

| 元件 | CPU 上限規劃 | RAM 上限規劃 |
|---|---:|---:|
| Web | 2 | 4 GiB |
| Control 與 Integration API | 1 | 1 GiB |
| Worker | 2 | 6 GiB |
| Neo4j | 2 | 8 GiB |
| Qdrant | 1 | 6 GiB |
| TimescaleDB | 1 | 4 GiB |
| Metadata／Control DB | 0.5 | 1 GiB |
| Redis 與入口 | 0.5 | 0.75 GiB |
| 合計 | 10 | 30.75 GiB |

此預算不含新的常駐本機 LLM；以既有核准 Gateway 起步。預留至少 200 GiB 專用磁碟配額供正式資料、前版、staging 及受控備份成長，最終依核准知識發布量與還原峰值重算。實測 CPU／RAM／GPU、檔案系統、image／volume 與資料庫容量，以及同機部署判斷見受控主機方案。現有服務多未設資源上限，單次低負載採樣不能保證尖峰或 SLA；若無法約束 DEV 峰值，正式環境宜移至獨立主機。

## 建立正式環境前的核准條件

Owner 核准目標主機、網址／Port、窗口、容量預算與回復方案後，身分管理方提供正式 Client／audience／M2M，CSIT 確認正式來源及權威契約，資料 Owner 核准知識發布清單，再建立正式環境。DEV 開發人員准入另依受控 Subject Allowlist，不要求 Shared Identity 新增資料區欄位或 KM 新管理頁。

合法真實 Session 的必要登入、撤權、角色、部門、來源、快取與跨環境檢查，以及備份還原、監控與安全事件處理完成前，不宣稱正式上線安全條件已滿足。既有憑證暴露事件維持未結案，由管理方確認處置。
