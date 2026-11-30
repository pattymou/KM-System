# KM 網路、TLS 與安全盤點（去敏）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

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
