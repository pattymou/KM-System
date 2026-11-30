# KM Runtime 基準（去敏）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-RUNTIME、P2-NET、P2-CODE。H1 ¶3、11、88、253–280 與 Source 的部署定義為比對依據。此處以角色表示，完整 container name、image tag／ID／digest、狀態、啟動時間、restart policy、network、mount／volume、Compose project／files／存在性、工作目錄與啟動執行檔均在私有表。

| 盤點項目 | 實測結果 | 交接／Source 對帳 | 判定 | 風險／階段 |
|---|---|---|---|---|
| KM 容器全集 | 58 個：39 running、19 exited（含歷史／回復／實驗容器） | 不是所有 exited 都是事故；未重啟任何一個 | MATCH（已取得 metadata） | P2／Phase 3 |
| 執行中健康摘要 | 15 healthy、24 未設定 healthcheck，未觀測 unhealthy | 無 healthcheck 不等於健康驗收已通過 | UNKNOWN（完整功能健康） | P1／Phase 6 |
| 正式入口與靜態入口 | health 及靜態入口均 HTTP 200 | 沒有登入、搜尋、上傳或分析測試 | MATCH（有限可達性） | Phase 6／7 |
| Integration API／Control Auth | health 200；Integration enabled；Control OIDC enabled | H1 integration real；舊 README disabled 說法已過期。Client 註冊核准／身分流程未重驗 | MISMATCH（舊文件）；UNKNOWN（身分功能） | P2／Phase 7 |
| Image 身分 | 所有容器有 image ID；13 個 running 有 image revision label | label 不是完整 approved source → runtime 證明；部分本地映像無 registry digest | UNKNOWN（完整 provenance） | P1／Phase 3 |
| 現行 Compose 引用 | 4 個唯一檔案不存在，8 個 running 容器受影響 | 與 H1 ¶11 相符；有替代檔不代表完整 override／env 鏈已核准 | MISSING | P1／Phase 3 |
| 持久化及網路 | 27 個 KM 參照 named volumes、9 個 network metadata 已記錄，另含 bind mount | 有持久化不代表備份／隔離；未讀 Secret mount 內容 | MATCH（metadata）；UNKNOWN（全面隔離） | P1／Phase 4／5 |
| 啟動方式／依賴 | 依 Compose labels、啟動 executable、工作目錄、network／mount 及程式靜態依賴對帳 | 不是完整動態流量追蹤；API 的工作目錄與基底 legacy source 目錄不同，已分開處理 | UNKNOWN（完整依賴閉環） | Phase 3／5 |

## 可重建性結論

**目前不能證明可由 GitHub main 完整重建。** 阻礙包括 Compose 缺件、正式／TEST 及實驗來源混存、image 疊層、未推送的設定提交、未版控程式／靜態檔與外部設定鏈。沒有重建測試或 rollback 演練；不能用容器目前 running 取代可重建證據。

未將 image tag 或局部 hash 相同當成整個服務已與 main 一致。歷史容器的未運行狀態單獨保留，沒有臆測退出原因或作修復。
