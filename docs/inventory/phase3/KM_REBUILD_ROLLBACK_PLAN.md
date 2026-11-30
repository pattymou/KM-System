# KM 未來重建與 Rollback 計畫

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

本檔是未執行的條件式計畫。所有 build／服務建立／資料變更都要在核定環境與授權內，不可把本文當成對共享 Engine 或正式 Runtime 的命令授權。本次 NOT_RUN。

| 步驟 | 前置及證據 | 驗收／停止條件 | 所屬階段 |
|---|---|---|---|
| 1 來源／設定版本核定 | P3 候選 ledger、原始 hash、差異決策、完整 recipe／override／image 取得來源 | 疑似敏感、業務未審、必要 Dockerfile／env／health 不明即停該目標，不用 main 直接覆蓋 | Phase 3 後續核定 |
| 2 完整備份及隔離還原前置 | 明確資料 Owner、DB／vector／graph／numeric／blob／設定範圍、RPO／RTO、加密／保留／異地與一致性方式 | 先評估各版本支援的安全備份方式；如需停機另核准窗口。不直接複製 live DB volume 冒充一致性備份 | Phase 4 |
| 3 獨立環境建立 | 獨立 Engine／資源、network、DB／volume／queue、Secret 與 DNS 契約，合成資料 | 證明沒有正式掛載／路由／credentials；入口與權限核定，否則不建服務 | Phase 5 |
| 4 Image Build | 核准 recipe／context、來源 revision、固定基底／lock、可取得依賴 | 在核定隔離環境 build，保留 SBOM／lock／digest／source identity；不得共享正式 Engine 試建 | Phase 5／6 |
| 5 DB 初始化或隔離還原 | 核定 migration 或 Phase 4 已驗證備份、獨立 DSN／namespace | 確認目標、相容性、checksum／統計與權限；遇資料或來源不一致標 MISMATCH 停止，不改正式 DB | Phase 4／5 |
| 6 啟動順序 | 資料服務可用 → Control／API → 核定 Worker／Web → 入口，依實際 dependency contract 調整 | 不能把此角色順序當成已證明的精確 Compose depends_on；每層 health／auth 驗證後才放行 | Phase 5／6 |
| 7 Health／Smoke | 核定 DEV 入口及測試帳號；Webwright 優先真實使用者流程 | health／登入／權限／代表查詢及錯誤、console／network；不以 200 代替功能驗收 | Phase 6 |
| 8 Runtime SHA | approved source → build revision → image digest → container → code／config hash | 任何漂移標 MISMATCH，不擴大發布；保存採樣與 rollback evidence | Phase 6 |
| 9 CSIT × KM 驗證 | 雙方核定契約、環境、服務身分及合成事件／文件 | 下載 checksum、解析／索引／檢索、Callback／Retry／Idempotency／刪除對帳；無雙方 trace 不稱 E2E PASS | Phase 7 |
| 10 Rollback | 原版 source／image／設定、DB 相容範圍與已驗還原方式、Owner／窗口 | 先在隔離環境演練，核對資料與 identity；正式回復仍另經核准，不自動重試重建 | Phase 4／6／7 |

## Rollback 決策程序（未執行）

觸發條件包括安全／授權退化、必要 health／Smoke 失敗、Runtime SHA 漂移、遷移不相容、資料一致性或雙方契約失敗。先保留去敏證據、停止擴大變更並通知 Owner；不得自動透過刪 volume、整個 Compose down 或反覆重試來掩蓋原因。

由獲授權操作者依目標核定的服務範圍與版本計畫，回復上一版 image／設定；若涉及 DB，先判斷舊版相容，必要時依已驗證的隔離還原／向前修復方案執行，不盲目 downgrade。回復後核對 image／source／config identity、health／使用者入口、資料統計／hash／跨庫參照及未完成工作狀態；保留歷史 Failed／callback，不重送 Completed 工作充當驗證。

若上一版 image、完整設定、備份／相容性或授權缺失，rollback 標 BLOCKED，不將本文的存在視為已可回復。必須在 Phase 4／5／6／7 的相應驗收後才能把重建或 rollback 標 VERIFIED。

**Phase 4 Ready**：來源／服務／volume／風險及待授權事項已足以開始備份還原規劃與範圍核定，不要求提前建立機制或演練；不表示取得備份／停機／還原實作授權。KM DEV Not Ready，真正 DEV 固定在 Phase 5。本次完成後停止，不進 Phase 4。
