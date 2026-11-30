# KM 備份、還原與監控盤點

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-BACKUP、P2-DB、P2-NET、P2-HANDOFF。只檢查現有 metadata／排程／執行結果，未執行備份、還原、通知或新增排程。

| 項目 | 交接／Source | 現況證據 | 判定 | 風險／階段 |
|---|---|---|---|---|
| 程式同主機快照 | H1 ¶48、389：1442 內容檔＋4 清單檔，非災難備份 | 核對目錄存在、1446 檔及 mtime metadata，未複製內容 | MATCH（存在性）；UNKNOWN（全量完整性） | P1／Phase 3／4 |
| 部署設定／前端備份 | H1 ¶746：多為換版前局部備份 | 找到多個備份／還原候選檔案／目錄；只列名稱、大小、mtime，不能證明可重建 | MATCH（存在）；UNKNOWN（可還原） | Phase 3／4 |
| 資料庫／Volume 備份 | 交接未證明定期 DB backup | 部分 Qdrant snapshot metadata 存在；沒有足夠完整排程／最近成功證據，root cron 不可讀 | UNKNOWN／BLOCKED（root） | P1／Phase 4 |
| 異地備份 | H1：同主機快照不算異地 | 未找到可驗證的異地備份與存取／checksum／保留紀錄；不能推導不存在 | UNKNOWN | P1／Phase 4 |
| 隔離還原 | H1 附錄待完成 | 候選 restore 腳本／舊頁面回復截圖不能證明跨資料庫隔離還原；本次未演練 | MISSING（驗收證據） | P1／Phase 4 |
| RPO／RTO | H1 ¶994：建議初始目標，待 Owner 核准 | 未有核定紀錄；不能把建議值當 SLA | UNKNOWN（正式核准） | P3／Phase 4 |
| CSIT Daily Health | H1 ¶734：停用 | 使用者 cron 對應項仍 commented；未讀 Telegram Secret 或送通知 | MATCH（仍停用） | P1／Phase 6 |
| WiFi Quality Watch | H1 ¶736：停用 | 對應 cron 仍 commented | MATCH（仍停用） | P1／Phase 6 |
| WiFi 摘要 | H1 ¶731–732：啟用 | 找到對應 active cron，另有停用歷史行；未核實最近內容／派送 | MATCH（排程）；UNKNOWN（送達） | Phase 6 |
| Worker／DB 監控與告警 | H1：手動檢查、監控待閉環 | 部分 Docker healthcheck、status broker／runner service metadata 可見；沒有端到端告警收件／escalation 驗收 | UNKNOWN（完整監控） | P1／Phase 6 |
| TLS 續期／告警 | H1：timer active、告警待驗證 | timer active，最近 service success；未有完整到期告警與人員收件證據 | MATCH（續期執行）；UNKNOWN（告警） | Phase 6 |

root、主機外或 Owner 管理的備份系統尚未取得證據，不能宣稱「正式系統沒有備份」。本次只能確認「可得範圍沒有足以完成災難還原驗收的證據」。Phase 4 應核定跨 metadata／vector／graph／numeric／blob／設定的一致性備份、異地保留與隔離還原；Phase 6 再整合告警與排程。
