# KM Phase 2 風險登錄（去敏）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

優先級：P0 可能立即造成重大安全／資料損失；P1 服務穩定／可重建／災難復原；P2 開發／測試／維運；P3 文件與一般技術債。優先級不是已發生事故的斷言。

**統計：P0 候選 1、P1 6、P2 4、P3 2，共 13 項。** P0 候選已在盤點過程立即回報；尚未證明網際網路路徑或外洩，不擅自修復。每項 disposition 都是待 Owner 核定的後續工作，不構成本次變更授權。

| ID | 優先級 | 問題 | 證據強度／限制 | 證據 | 建議處理階段 |
|---|---|---|---|---|---|
| P0-01 | P0 候選 | 資料服務存取控制與網路邊界組合需緊急 Owner 核定 | 已確認部分條件；外部路徑 UNKNOWN，非已證明外洩 | P2-NET／P2-DB | Owner 緊急風險裁定；後續核准再納入 Phase 5／6 |
| P1-01 | P1 | 現行部署鏈有 Compose 缺件 | 4 檔／8 running 容器；未做重建 | P2-RUNTIME | Phase 3 |
| P1-02 | P1 | Runtime 與 main 漂移及未版控程式／靜態內容 | 已確認；不能以 main 直接覆蓋 | P2-CODE | Phase 3 |
| P1-03 | P1 | 災難備份、異地與隔離還原缺驗收證據 | root／主機外範圍 BLOCKED／UNKNOWN；同機快照不是 DR | P2-BACKUP | Phase 4 |
| P1-04 | P1 | 日常健康／品質監控停用及告警未閉環 | 停用排程 MATCH；告警收件 UNKNOWN | P2-BACKUP | Phase 6 |
| P1-05 | P1 | 歷史對外服務邊界與風險核准未閉環 | 本次仍監聽；外部可達及 Firewall UNKNOWN | P2-NET | Owner 補證；Phase 5／6 |
| P1-06 | P1 | PUBLIC main 未保護、本地獨有設定提交與舊 repo refs 風險 | main protected=false；nginx 提交未在遠端 branches | P2-GIT | Phase 3／6 |
| P2-01 | P2 | 尚無本次真正隔離 KM DEV | 只有 Workspace；既有環境不是新 DEV | P2-RUNTIME／P2-AGENT | Phase 5 |
| P2-02 | P2 | 測試 fixture 可對 TEST_DATABASE_URL 套用 Migration | 靜態確認，未執行；需核定隔離 guard | P2-AGENT | Phase 5／6 |
| P2-03 | P2 | Neo4j 明細、個人存取與跨庫一致性缺證據 | Neo4j BLOCKED；SSH／ACL／管理權限及孤兒資料 UNKNOWN | P2-DB／P2-NET | Phase 2 補證；Phase 5／7 |
| P2-04 | P2 | 其他 Agent 的實機載入與權限 enforcement 未驗證 | UNVERIFIED；不以入口檔存在當 PASS | P2-AGENT | Phase 6 |
| P3-01 | P3 | 歷史 manifest 與目前來源不同 | 47 項逐項兩維分類；不改 manifest | P2-MANIFEST | Phase 3 |
| P3-02 | P3 | 歷史交接狀態、責任與 RPO／RTO 尚未全部核准收斂 | 建議目標不是正式 SLA；不以舊日期當現況 | P2-HANDOFF／P2-BACKUP | Phase 3／4／6 |

所有風險目前均未在本任務修復。固定 Phase 0–7 不重編、不跳階；緊急風險若需例外處置，應由 Owner 另行明確授權，Agent 不能自行切入修復或 Phase 3。
