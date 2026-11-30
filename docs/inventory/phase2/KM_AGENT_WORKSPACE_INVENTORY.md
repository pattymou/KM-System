# AI Agent 與 Workspace 現況

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-AGENT、P2-GIT、P2-HANDOFF；共同規範見 [開發治理](../../governance/KM_DEVELOPMENT_GOVERNANCE.md)。

| 項目 | 預期／Source | 本次證據 | 判定 | 階段 |
|---|---|---|---|---|
| AGENTS.md／GEMINI.md | Phase 1 同一權威來源 | 檔案可讀、引用一致；Codex 本次明確讀取全部治理文件及目前記憶 | MATCH（本次讀取）；不代表自動 enforcement | Phase 6 |
| Gemini／Antigravity 載入 | Phase 1 已查官方入口 | 無本機可用命令及載入證據；未啟動或安裝工具 | UNKNOWN／UNVERIFIED | Phase 6 |
| Antigravity 支援方式 | [官方 Rules](https://antigravity.google/docs/rules/) 支援根目錄入口 | 沿用 Phase 1 當日核對的支援方式；沒有把入口存在當實際載入 PASS | MATCH（文件方式）；UNVERIFIED（實機） | Phase 6 |
| Worktree 隔離 | 每一寫入者獨立 Worktree | Patty 工作目錄獨立，但與其他 KM worktree 共用 Git refs／objects | MATCH（Workspace）；非 Runtime 隔離 | Phase 5 |
| 本地 Secret 參照 | PUBLIC 不提交正式 Secret | 根目錄未有 .env；檢查範圍 config／tests／deploy 無 symlink；當前 process 未見指定正式 DB／Secret 高風險變數；正式 runtime 有外部 Secret mount，本次只讀 metadata | MATCH（有限檢查）；UNKNOWN（所有工具／全檔） | Phase 5／6 |
| 測試誤連風險 | tests/csit_v1/conftest.py 依 TEST_DATABASE_URL 執行 migrations | 靜態確認 fixture 有資料庫寫入；沒有確認硬性防正式連線的完整 guard，也沒有執行測試 | MISMATCH（安全目標）；風險已定位 | P2／Phase 5／6 |
| 真正 KM DEV | Phase 5 才建立 | 本次沒有建 Runtime／DB／網路／volume | MATCH（尚未建立） | Phase 5 |

本次工具讀取紀錄只證明這次 Codex 已讀規範，不證明所有未來 session、Gemini 或 Antigravity 自動遵守。無法驗證的載入一律保留 UNVERIFIED；檔案存在不是權限技術強制證據。
