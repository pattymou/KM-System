# KM 網路、TLS 與安全盤點（去敏）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。原始盤點表各列採用此時間窗；後加收尾小節以該節標示時間為準；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-NET、P2-RUNTIME、P2-DB、P2-HANDOFF。具體 IP、Port、綁定、路由／server name、Secret mount 參照與主機設定路徑均只在私有證據。本檔不公開可用於定位部署的暴露細節。

| 項目 | 交接／Source | 本次 Runtime／主機觀測 | 判定 | 風險／階段 |
|---|---|---|---|---|
| 兩層 nginx | H1 ¶178–179 | 主機 nginx 1.24.0 active，另有容器 ingress；listener／server name／路由 metadata 各自保留 | MATCH（存在性）；UNKNOWN（完整外部路由） | P1／Phase 3 |
| 正式入口 | H1 ¶568：依既有實例分流 | health／靜態入口 200；cookie 分流設定仍可見，沒有操作登入、搜尋或寫入流程 | MATCH（有限範圍） | Phase 6／7 |
| TLS 網域 | H1 ¶138、742 | 以本機連線及正確 SNI 做預設 trust／hostname 驗證成功；有效期至 2026-12-30 01:29:56 UTC | MATCH | Phase 6 監控 |
| TLS IP 方式 | 前次 Smoke 的驗證失敗 | 原因確認為 IP identity 不在 leaf SAN；非本次證明過期或憑證鏈失效 | MISMATCH（使用方式） | P2；Owner 核定入口 |
| TLS 續期 | H1：每日 timer／最近成功 | timer active；本次最近一次 service 結果 success，有 trigger／exit 時間；本次沒有續期 | MATCH（排程與最近執行）；UNKNOWN（未來續期與告警） | Phase 6 |
| 資料服務存取控制 | H2 要求受限存取 | 存在需緊急核定的存取控制及網路邊界組合；細節 P2-NET／P2-DB 私有證據 | MISMATCH | **P0 候選**；Owner 緊急審查 |
| 交接提及的服務介面 | H1 曾有外部回應 | 該四項本次仍監聽；沒有外部掃描或連到其他系統 API；防火牆有效規則未有讀權 | UNKNOWN（目前外部實際可達） | P1；網路 Owner 補證 |
| 非 KM LLM 依賴 | H1 ¶280、744；Source 有 Gateway／備援邏輯 | KM 的環境鍵名、mount 及來源可證明依賴設定存在；未操作 Gateway／Ollama／SAM／sub2api，也未呼叫模型 | UNKNOWN（實際流量／故障切換） | Phase 5／7 |
| SSH／Tailscale／個人管理權限 | H1 附錄：個人權限驗收待完成 | 自身 Tailscale 節點狀態可讀；SSH 設定片段可讀；未驗完整有效策略、ACL、個人登入／撤權或權限簽核 | UNKNOWN | P2；Owner／權限管理者補證 |
| PUBLIC 與 runner | H1：PUBLIC、main 無保護、runner 風險核准未閉環 | PUBLIC、保護缺口確認；KM 唯讀 status broker／runner metadata 可見，未觸發 runner、未讀 Secret | MISMATCH（治理目標）；UNKNOWN（完整 runner 權限稽核） | P1／Phase 3／6 |

**主機監聽、Docker 公開綁定、區網可達及網際網路可達是不同事實。** 本次只核對前兩者與核定 KM health；交接的歷史外部觀測不能變成目前外部 MATCH。沒有關閉 Port、改 nginx／TLS／Firewall／Tailscale 或調整任何權限。

P0 是按潛在重大資料風險保守排定的候選優先級；已確認的事實與尚未確認的外部路徑在私有證據分開記錄。沒有證明入侵、資料外洩或未授權寫入，也沒有進行此類測試。

## 最終收尾：P0 候選與存取範圍

收尾補證時間（UTC）：2026-11-30T05:54:14.594671+00:00。沿用並校驗原 26 份私有證據，不重做完整盤點；新證據 ID：P2-CLOSEOUT。

**最終判定：保留 P0 候選，尚未確認為 P0 事故或目前外網暴露。** 已知存取控制風險不被消除，但未知項不能當成已確認外部可達；P0 優先級是候選審查順序。本地不連正式服務的 Phase 3 準備不需要先改變這些網路條件，故不以候選未修復一律阻擋本地準備。

| 補證面向 | 已有／本次證據 | 嚴格判定 |
|---|---|---|
| Docker Port Publishing／Host Listening | 以少數資料服務白名單 inspect 比對原 identity／image／start／ports，並補受限監聽摘要 | 配置與監聽已確認；不等於外網可達 |
| Docker Network 隔離 | 補資料服務所在網路的 internal／成員 metadata；未對任何其他系統送請求 | 網路分組存在，但跨用途成員共網；非強制最小權限證明 |
| 非必要存取路徑 | 目標網路未見非 KM 系統直接成員；部分 TEST／實驗角色共網；主機發布介面另有潛在間接路徑 | 路徑存在性／必要性分開；未驗實際跨容器流量，必要性 UNKNOWN |
| Firewall | 以目前非提權身分查詢現有工具／可讀規則來源；有效 kernel 規則均未取得 | BLOCKED／UNKNOWN；未用 sudo、未改設定 |
| Qdrant API Key | 未見相關認證環境鍵；預期設定檔未取得；沿用未帶 key 的 metadata GET 200，沒有重查 collections | **受測 metadata 讀取路徑未強制 key**；完整啟動設定及寫入路徑未驗，不能泛稱所有 API 無驗證 |
| Neo4j 驗證 | 沿用兩實例匿名純讀 401；Community 身分權限另見 DB 補證 | 驗證已啟用於受測路徑；未繞過或取密碼 |
| PostgreSQL 驗證 | 只補主要實例 HBA 規則順序／位址類型與認證 metadata，強制 READ ONLY／短逾時 | socket／loopback trust 與非 loopback scram-sha-256 分開確認；不能把 trust 誤報為全網免密碼 |
| 現有外部測試 | 交接有歷史外部測試，但不是目前目標資料服務的同時點證據 | 歷史事實保留，現在外部可達 UNKNOWN；本次未外部掃描／跨系統探測 |

範圍分類：已確認的是主機／Docker 內部受測讀取可達、監聽及配置；有發布介面的路徑列「可能外部可達」；沒有發布的目標只確認目前已測內部路徑，不能反推主機路由／所有容器絕對不可達。目前沒有足以列為「已確認外部可達」的新資料服務證據。

影響範圍與精確設定僅保留於私有證據。建議 Owner 指派網路／資料服務管理者核對有效 Firewall／NAT、已授權存取者、既有外部測試及認證需求；確認後另核准最小調整與回復方案。未獲核准不得修改 Port／Network／API Key 或直接測試寫入。若後續證實 P0，立即回報影響範圍，仍不自行修復。

## 2026-11-30 Phase 4 收尾補證：P0 候選最新判定

證據 ID：`P4-CLOSEOUT-P5PREP`。在現有非提權權限下補充靜態防火牆服務與設定檔、完整主機監聽埠與資料服務驗證狀態（未執行外部掃描、未跨系統探測、未修改網路設定）：

- **主機層防火牆設定補證**：讀取 `/etc/ufw/ufw.conf` 確認 **`ENABLED=no`**，`nftables.service` 為 **`inactive / disabled`**（`/etc/nftables.conf` 僅為空 chain），`firewalld` 與 `netfilter-persistent` 未安裝。有效 kernel 規則（含 Docker NAT／FORWARD 及上游企業 Firewall／NAT）仍因非提權與外部邊界限制為 **UNKNOWN**。
- **Port Publishing 與認證交叉判定**：
  - Test Qdrant 持續發布兩個埠於全介面（`0.0.0.0` 與 `[::]`），且唯讀路徑（含本次補測之 `/cluster`）未強制 API Key；在主機層 UFW 關閉且 nftables 停用下，**主機區網／同網段（含可達虛擬網段）直接暴露已確認（CONFIRMED LAN/HOST-INTERFACE EXPOSURE）**。
  - 正式核心資料服務（正式 Qdrant、正式 TimescaleDB、正式 Neo4j、Control DB、Report Registry 與其他 5 個 SQL 實例）均**無主機 Port Publishing**；Test Neo4j 僅綁定 loopback 且啟用驗證（匿名 401）；PostgreSQL 主要實例維持非 loopback `scram-sha-256`（`ssl=off`）。
  - Docker Network 隔離：四個既有 KM 相關網路均為 `internal: false`，且控制網路同時存在正式與測試／實驗容器共網，未達最小權限網路切分。
- **最新判定**：**維持 P0 候選（升級警示：主機防火牆預設關閉，Test Qdrant 全介面無讀 Key 暴露於區網／同網段介面已確認；網際網路外網暴露仍 UNKNOWN）**。已列入 [Phase 4 驗收](../phase4/KM_PHASE4_ACCEPTANCE.md) 集中式 Owner 核准清單 **APP-01** 優先處置，本次未修改任何網路或容器設定。

## 2026-11-30 APP-01 深度依賴分析與最小影響處置方案（尚未重建容器）

證據 ID：`APP01-QDRANT-DEPS`。依 Owner APP-01 授權完成 Test Qdrant 實例之呼叫端、網路依賴、API Key 衝擊與 Rollback 完整評估（未擅自重建容器、未修改正式網路或非 KM 系統）：

1. **實際呼叫端與連線方式盤點（共 8 個測試／輔助容器；0 個正式 DA40 或非 KM 容器依賴）**：
   - **經 Docker 內網直連（5 個）**：3 個 ACL 測試容器與 2 個 CSIT 測試容器經 Docker 內網直接連至容器名稱 `:6333`。
   - **經主機橋接埠連線（3 個關鍵依賴）**：Test Web、Cross-Bridge Test 與 Test Upload 透過 `host.docker.internal` 連至主機發布埠（6335）。**風險關鍵**：若直接將埠改綁 `127.0.0.1`，容器內 `host.docker.internal`（解析至 Docker bridge gateway）將無法連線，導致該 3 個容器服務中斷。
   - **API Key 現況**：8 個合法呼叫端目前均**未配置 Qdrant API Key 環境變數**；單獨於 Qdrant 端開啟 API Key 將立刻造成全數 401/403 中斷。
   - **正式 DA40 與非 KM 影響**：正式 DA40 全數連至獨立正式 Qdrant 內網服務，與本實例零依賴；SAM／Zeus／AnythingLLM／sub2api 亦無任何依賴。
2. **建議最小影響兩階段處置方案（待 Owner 核准重建既有測試容器）**：
   - **第一階段（消除 `0.0.0.0`／`[::]` 暴露，零呼叫端改碼）**：
     - **方案 1（推薦、治本）**：將 Test Qdrant 同時接入既有 Test 內部網路並將該 3 個容器之 `QDRANT_URL` 改為內網服務名 `:6333`，隨後移除主機 `0.0.0.0` 埠發布（僅留 `127.0.0.1` 供本機管理工具使用或完全關閉主機埠）。
     - **方案 2（最快最小變動）**：保留現有 Test 容器不動，僅將 Test Qdrant 的 Compose `ports` 從通配改為綁定 `127.0.0.1` 與 Docker default bridge gateway，立刻切斷區網／Tailscale 網卡監聽，同時維持 `host.docker.internal` 連線正常。
   - **第二階段（啟用 Qdrant API Key）**：同步於受控環境檔配置專用測試 API Key，先讓 8 個呼叫端支援並掛載 `QDRANT_API_KEY`，再與 Test Qdrant 同步重建套用。
3. **設定保全與 Rollback 方案**：
   - 變更前於受控 0700 目錄備份原 Compose 檔與 `docker inspect` 快照（SHA256 留證）；**不動既有持久化 Volume**。
   - 若變更後任一 Test 服務 health 或向量讀取失敗，立即以備份之原 Compose 執行 `up -d` 還原並核對原容器埠與 health 恢復。
4. **外網暴露狀態**：因上游企業 Firewall／NAT 與提權 kernel 規則仍未取得，**不得宣稱外網暴露已排除**；P0-01 維持 **P0 候選（待執行重建與上游防火牆證據閉環）**。
