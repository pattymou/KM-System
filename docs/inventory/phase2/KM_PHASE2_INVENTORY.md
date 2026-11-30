# KM Phase 2 盤點總覽（公開去敏版）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。原始盤點表各列採用此時間窗；後加收尾小節以該節標示時間為準；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

**收尾結論：Phase 2 PARTIAL；Phase 3 Ready（僅安全本地準備）；KM DEV Not Ready。** 原始盤點曾判 Not Ready，已依本次 Owner 明定的 Gate 範圍重新評估；詳見末節與驗收紀錄。 已完成可安全執行的來源、Runtime、SQL／向量 metadata、網路、監控及工作區盤點；關鍵 Neo4j Schema／筆數、root／異地備份、外部網路邊界與個人權限驗收仍缺證據。沒有進行修復、部署或功能操作。

## 基準、交接來源及方法

- Repository：kyocarlos/knowledge-base-agent-source；branch：patty/first-task；Before SHA：`82b5b41639ed3990d9cd29007f264b7cdf51ae9c`。實際主機／Workspace 與 Owner 指定相符，開始工作樹乾淨。
- GitHub 即時唯讀 metadata：PUBLIC、default branch main，main SHA `d5712f807786d76d01911d0782e91e26b774a1d7`。
- H1：KM系統交接文件_Patty_20261126-審訂版；H2：DA40_KM_Neo4j_Qdrant_TimescaleDB_交接手冊_Patty。已找到並讀取兩份原始 DOCX，文件雜湊與段落定位在 P2-HANDOFF。另有同名 new 版，未取代 Owner 指定的審訂版。
- DOCX 只於記憶體解析 XML，Secret／身分相鄰段落不複製至證據；不保存完整原文或密碼。初步搜尋曾未找到，擴大檔名搜尋後已補齊，不再判 HANDOFF_SOURCE_UNAVAILABLE。
- 使用 Docker 白名單 inspect 欄位、程式檔 tar 串流雜湊、Git／GitHub metadata、強制 READ ONLY 且具 statement／lock timeout 的 SQL、無 payload 的資料庫 metadata、核定 health／公開憑證查詢；沒有啟動應用程式、測試、migration 或 worker。
- 受控證據已確認位於 Repository 外、目前使用者擁有、目錄 0700／檔案 0600。公開文件只記角色、數量、判定與證據 ID；確切位置於私人交付回報，不納入 Git。

## 三方比對索引

| 項目 | 交接記載 | GitHub／Source | Runtime 觀測 | 判定 | 風險／後續 |
|---|---|---|---|---|---|
| Repository 治理 | H1 ¶9、641–671：PUBLIC、main 無保護、workflow 範圍有限 | PUBLIC；main protected=false；rulesets 空清單；4 個 main workflow | 不適用 | MATCH | P1；Phase 3／6 |
| 可重建部署 | H1 ¶11、54：4 份遺失 Compose 影響 8 容器 | 替代檔與指南存在，不等於完整現行鏈 | 同樣 4 份遺失、8 個執行中容器受影響 | MATCH（缺口仍在） | P1；Phase 3 |
| Runtime 與 main | H1 ¶12、375、476：程式／靜態檔漂移 | manifest、main 與歷史分支可比對 | 主要及補充程式觀測存在多項差異／未版控內容 | MISMATCH | P1；Phase 3 |
| nginx 提交 | H1 ¶13、660：fdb224b 僅本機 | 不在目前 129 個遠端 branch 的可達歷史 | 正規化換行後 runtime 與該提交一致，與 main 不同 | MISMATCH | P1；Phase 3 |
| 資料服務 | H1 資料快照；H2 管理／唯讀驗收要求 | 各 writer／schema／migration 可檢閱 | SQL 與 Qdrant metadata 可讀；Neo4j 需驗證 | BLOCKED（部分） | P2；Phase 2 補證／Phase 5／7 |
| TLS | H1 ¶138、742：網域憑證及續期 timer | 治理不允許略過驗證冒充通過 | 網域驗證成功；IP 名稱不符；續期最近結果 success | MATCH（網域）；MISMATCH（IP 使用方式） | P2；Owner 核定入口 |
| 網路邊界 | H1 ¶63、754：曾可外部連線 | 不以程式配置當實際可達證據 | 只驗主機監聽；未做外部／跨系統探測 | UNKNOWN（外部）；存取控制風險已記錄 | P0 候選／P1；Owner 緊急審查 |
| 備份／監控 | H1 ¶49–57、728–746：同主機快照、排程停用、還原未閉環 | 有腳本／計畫，不代表已執行 | 快照存在；daily／quality cron 停用；root／異地及還原未證明 | MATCH（已觀測缺口）；UNKNOWN（其餘） | P1；Phase 4／6 |
| 獨立 KM DEV | Phase 1：只有 Workspace | 統一規範／入口已建立 | 既有正式／TEST／實驗資源存在，不是本次新 DEV | MATCH | P2；Phase 5 |

## 證據索引與交付

| ID | 私有證據內容 | 對應公開文件 |
|---|---|---|
| P2-HANDOFF | 兩份文件 SHA256、段落及去除 Secret 鄰近段落的擷取 | 本總覽及各分冊 |
| P2-GIT | 即時 refs、workflows／runs、protection／rulesets、本地 refs／工作樹 | [Source 差異](KM_SOURCE_RUNTIME_DIFF.md) |
| P2-MANIFEST | 47 項來源／runtime 兩維分類與 hash | Source 差異 |
| P2-RUNTIME | 58 容器白名單欄位、image／mount／network／Compose | [Runtime 基準](KM_RUNTIME_BASELINE.md) |
| P2-CODE | 18 個服務的選定程式目錄及靜態資源 hash | Source 差異 |
| P2-DB | SQL metadata／狀態彙總、Qdrant metadata、Neo4j 驗證拒絕 | [資料庫盤點](KM_DATABASE_INVENTORY.md) |
| P2-NET | 綁定、兩層 nginx、公開憑證、TLS、timer、權限限制 | [網路安全](KM_NETWORK_SECURITY_INVENTORY.md) |
| P2-BACKUP | 備份候選 metadata、snapshot、排程／監控狀態 | [備份監控](KM_BACKUP_MONITORING_INVENTORY.md) |
| P2-AGENT | Workspace 環境變數存在性／symlink／測試副作用檢閱 | [Agent 與 Workspace](KM_AGENT_WORKSPACE_INVENTORY.md) |
| P2-FINAL | 結束時容器 identity／啟動時間與原始工作樹比對、證據檔 SHA256 索引 | [驗收紀錄](KM_PHASE2_ACCEPTANCE.md) |

其餘交付：[整合現況](KM_CSIT_INTEGRATION_INVENTORY.md)、[六張架構圖](KM_CURRENT_ARCHITECTURE.md)、[風險登錄](KM_RISK_REGISTER.md)。證據清單只是可追溯索引，沒有把原始敏感資料或 Secret 放進公開 Git。

## 最終收尾與 Phase 3 Readiness

收尾補證時間（UTC）：2026-11-30T05:54:14.594671+00:00。沿用並校驗原 26 份私有證據，不重做完整盤點；新證據 ID：P2-CLOSEOUT。

基準 SHA：`88ab7e97cd64aaa1dc8572407afc73251e5551c0`。原 26 份私有證據 SHA256 全數吻合，原索引未覆寫；只在同一受控位置的獨立收尾區新增 metadata／授權判讀／Gate 證據，不複製原始 Secret。原完整盤點、程式 hash、collection／資料筆數與歷史 manifest 分類未重跑。

補證重點：Neo4j 不是缺帳號／設定，而是既有 Community 高權限身分尚無本次使用核准；P0 候選保留，外網可達未證實；目前 GitHub／Docker 技術權限可證明，個人 SSH／KM 管理授權仍未驗收；root／異地備份未得證據並歸 Phase 4。Codex 本次已讀權威規範，其他 Agent 仍 UNVERIFIED。

缺檔與差異本身是 Phase 3 的工作輸入，不必先修好才能開始本地準備。七項 Gate 及可執行範圍見 [Phase 2 驗收](KM_PHASE2_ACCEPTANCE.md)。本次完成收尾文件及本地 commit 後停止，不開始來源保全、重建實作或其他 Phase 3 工作。
