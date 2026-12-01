# KM 測試、資料遷移與發布政策

本檔是 [權威規範](KM_DEVELOPMENT_GOVERNANCE.md) 的 Gate 分冊。以下是驗收標準與未來實作要求；既有 CI 只提供部分能力，不代表完整 Gate 已存在或通過。

## Gate 定義

| Gate | 必須證明的條件 | 證據與失敗處置 |
|---|---|---|
| Build / Dependency Check | 支援 runtime／CPU 矩陣、lockfile 一致、乾淨建置、必要 import／設定驗證 | 工具版本、命令、依賴及 image digest；只跑 ARM64 不宣稱 AMD64 PASS |
| Unit Test | 變更相關純邏輯、邊界、錯誤及授權行為；Bug 可重現且修正後通過 | 固定 fixtures、退出碼、結果；不得改低安全條件 |
| Integration Test | 隔離服務的 API／DB／queue／writer／交易與契約相容性 | 合成資料、唯一 namespace、證明未連正式服務；不以 unit 代替 |
| Regression Test | 前次已修正情境、共享模組與相依流程無退化 | 基準與差異、既有失敗分列；既有失敗未豁免前仍不能稱全綠 |
| Security Gate | Secret／敏感資料、依賴漏洞、身分與授權拒絕、注入／檔案／網路邊界檢查 | staged diff、scanner 版本／範圍、人工審查；高風險未解除不得發布 |
| Database Migration Gate | 乾淨安裝及升級、相容性、鎖／長交易、失敗回復、資料一致性 | 隔離 DB 實測、版本與 backup／restore evidence；無 DB 變更才可具理由 N/A |
| DEV Ready Gate | Phase 5 隔離已驗收，所有必要 Gate PASS，設定／Secret／依賴齊備，核准與 rollback 可用 | Gate 清單、候選 source SHA、核定環境；UNKNOWN／BLOCKED／FAIL 不得宣稱 DEV Ready |
| Smoke Test | 部署目標正確、health、主入口、代表使用者流程、無新錯誤 | 真實 UI 操作與去敏結果，health 200 只代表部分可達 |
| Runtime SHA 驗證 | approved source commit → build revision → image digest → 實際 container → runtime 檔案／版本可追溯 | 不用 mutable tag 當唯一證據；漂移標 MISMATCH 並停止擴大發布 |
| Rollback 驗證 | 上一版 image／設定可取、DB 相容且可恢復；隔離環境實際演練 | 回復後 runtime identity、health、資料完整性與時間；只有文字計畫不算 PASS |
| CSIT × KM E2E Gate | 雙方核定環境與契約、身分／scope、授權、接收／解析／索引／查詢、Callback、Retry、Idempotency、取代／刪除一致性 | 雙方 trace／event／document 對帳與拒絕案例；無雙方證據不得標 E2E PASS |

## 執行順序與證據格式

先確認環境與變更風險，再做靜態／build、unit、隔離 integration、regression、security 及必要 migration Gate；全部必要條件達成後才評估 DEV Ready。取得部署授權後執行限定服務部署，再核對 Runtime SHA、Smoke 與 rollback 證據。跨系統 E2E 必須另有雙方授權且安排在 Phase 7。

每項 Gate 記錄：任務 ID、Owner、環境與 observed_at、Before／candidate SHA、測試命令／版本、資料來源、預期／實際結果、退出碼、去敏 evidence ID、限制及核准。狀態使用 PASS、FAIL、BLOCKED、NOT_RUN、N/A、MISMATCH、STALE；N/A 必須列適用理由及審查者，不能用略過掩蓋必要測試。

未來獨立 KM DEV 建立後，開發任務應交付必要測試、安全 Gate、本地 Commit、核准的 DEV 部署、Runtime SHA 與 Smoke 結果。一般開發授權不自動包含 push、merge 或正式部署；本次 Phase 1 只做文件驗證與本地 commit。

## 網頁與跨環境驗證

網頁功能／設計變更優先使用 Webwright 真實操作；工具無法處理、需深入瀏覽器排查或既有明確依賴時才用 Playwright 備援並記錄原因。至少依改動涵蓋按鈕、表單、選單、上傳、頁面切換、錯誤與權限行為；除非任務只要求 API，不能用 API 取代 UI 驗證。

使用 Owner 提供的測試帳號，不猜正式帳密；正式入口須另有授權。檢查 console、network／failed request；異常保留去敏截圖、頁面、操作、預期／實際及可重現步驟。依風險覆蓋新舊 session、不同電腦、瀏覽器／runtime、部署 base path、TLS 與必要版面；局部測試明確列未覆蓋範圍與補驗計畫。禁止為通過測試關閉身分驗證或 TLS；略過憑證的連通性測試不能標成 TLS PASS。

## 現有 workflow 與缺口

| 檔案（唯讀檢閱，未執行） | 實際定義的範圍 | 不可推導的結論 |
|---|---|---|
| `.github/workflows/csit-handoff.yml` | 特定分支／路徑觸發 canonical schema 與 focused regression | 不保證目前工作分支或純文件修改會執行，不代表完整發布 Gate |
| `.github/workflows/wp1-job-reliability.yml` | 特定分支的 backend／frontend／hygiene | 不保證所有分支受保護或已通過 |
| `.github/workflows/csit-km-manifest.yml` | 舊 manifest adapter 的特定路徑測試 | 不代表 current 跨系統契約或 E2E 全面驗收 |
| `.github/workflows/phase1-runtime-status.yml` | 歷史 Phase 1 manifest、條件式正式唯讀 collector 與 snapshot push | 不屬本次接手 Phase 1；未查變數／執行紀錄，不宣稱正在啟用或同步 |

Phase 6 才整合自動測試／部署與核准機制；先盤點可重用腳本、權限、觸發條件與 artifacts，再實作缺少的 Gate。不得本次順手改 workflow、觸發 self-hosted runner 或自動發布狀態。

## Phase 6 共用本地自動流程（2026-12-01）

單一入口：`python3 -B -m tools.km_dev_ready run --message "完成本次開發並驗證 DEV Ready" --files 本次明確檔案清單`。Codex／Gemini 共用，設定使用 Git 外受控 config；[去敏範本](../../config/dev-ready/config.example.json) 未配置即拒絕。流程依序執行核心與相關測試→私有來源衝突／Secret／資源／Compose Gate→實際 Build→本地 Commit→以 Commit 重標建置版本→只更新 Web／入口→TLS／登入／API Commit／實際 source hash／資料／隔離與既有服務驗收。只有最後全部通過才發布 DEV_READY。

`--rehearse-rollback` 額外建置只在 DEV 使用的啟動失敗映像，實際啟動失敗後由同一回復機制恢復上版，核對 image ID／SHA、Health、真實登入、帳密及資料保持；不放寬驗收。共用鎖防止不同設定／工作樹同時部署，source tree 在測試／建置／Commit 間變更即拒絕。凍結來源／Compose／版本化 image 保留在私有 release 目錄，失敗不刪上一版、Volume 或有效備份；沒有自動 prune。

目前部署範圍是 DEV Web／入口；資料庫、Stub 與 Worker 保持。依賴、私有 Runtime 衝突或 migration 不能靠重標 SHA 略過，需相應 Gate／審查；既有業務 pytest fixture 不因方便而在主機執行。核心 unittest 明確限定三個安全套件；功能任務另登錄相關安全測試。所有 image／來源／設定 evidence 私有保存，不傳 PUBLIC Repository。主機斷電／SIGKILL 無法保證當下執行程式，持久化 journal 在下一次執行先回復；`recover` 亦可主動續接，未驗證不標成功。
