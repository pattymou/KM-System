# KM 私有版本控制遷移評估與來源技術安全審查（APP-06，去敏）

紀錄日期：2026-11-30（Asia/Taipei）。證據 ID：`APP06-PRIVATE-REPO-REVIEW`。上位來源：[Phase 3 驗收](KM_PHASE3_ACCEPTANCE.md)、[來源對帳](KM_SOURCE_RECONCILIATION.md) 與 [權威治理規範](../../governance/KM_DEVELOPMENT_GOVERNANCE.md)。

**原則**：Owner 為最終業務與架構決策人。本報告僅完成技術與安全審查、差異集中呈現與 Private Repository 遷移評估；**未改變任何業務邏輯、未將原有 PUBLIC Repository 改為 Private、未上傳公司程式、未 Push／Merge**。

## 一、待 Owner 業務決策之來源差異集中審查

### 1. 27 項未見可達 Git 之程式觀測（14 個唯一內容）

| 分組 | 影響檔案與觀測數 | 技術差異摘要（對照目前 `main`） | 安全狀態 | 技術建議（交由 Owner 拍板） |
|---|---|---|---|---|
| **G1：輔助上傳容器內建早期 CSIT 模組** | `src/csit_integration_v1/{api,auth,config,models,repository,worker,writers}.py`（7 檔 × 2 容器 = 14 觀測） | 全部較 `main` 精簡且為較舊快照（如 `api.py` 34L vs 91L、`auth.py` 81L vs 198L），無新增高於 `main` 的契約功能 | 已私有保全；無敏感命中 | 建議以 `main` 為準，不回併舊版；若該輔助服務需維護則改以新基線重建 |
| **G2：輔助上傳前端靜態模組** | `src/km_dev_upload/{chat_bridge.js,page.html}`（2 檔 × 2 容器 = 4 觀測） | 目前 `main` 不存在此目錄；SHA256 與本機歷史 repo 同名檔 100% 一致 | 已私有保全；須業務確認是否含環境硬編碼 | 請 Owner 裁定 `km-dev-upload` 是否為長期正式模組；若是則經安全審查後納入 Private Repo |
| **G3：`src/web_api/__init__.py` 四個運行變體** | 4 個唯一 SHA 分布於 8 個容器（正式 Web 3776L、Control Auth 3725L、Export 3759L、Worker/Bridge 3755L，對照 `main` 3797L） | 正式 Web 變體較 `main` 含 +31／-52 行差異；Control Auth 變體含 +193／-265 行差異 | 已私有保全；須逐段確認無硬編碼設定 | **關鍵業務決策**：請業務與架構 Reviewer 比對正式 Web 與 Control Auth 的差異行，確認是否有未合入 `main` 之正式熱修，**禁止直接以 `main` 覆蓋** |
| **G4：實例授權中介層** | `src/web_api/instance_auth_routes.py`（1 觀測，Control Auth 81L vs `main` 103L） | 較 `main` 少 24 行、異動 2 行，涉及 `InstanceAuthMiddleware` 與身分路由 | 已私有保全；屬高敏感授權路徑 | **關鍵安全／業務決策**：需與 Control Auth 負責人核對是否與現行登入／權限流程一致 |

### 2. ACL 實驗差異（原 2 項 UNKNOWN）

- 檔案：`src/csit_integration_v1/doclib_pipeline.py`（+4／-2 行）與 `src/csit_integration_v1/v2_pipeline.py`（+10／-2 行），運行於 ACL 實驗 API 容器。
- 技術歸屬：**已證實與本機實驗分支 `feature/zone-acl-experiment-20261121`（commit `a4c5327d`）SHA256 100% 一致**（脫離 UNKNOWN）。
- 建議：維持不併入公開 `main`；由 Owner 決定是否在 Private Repo 建立正式 feature branch 接續開發或封存。

### 3. 疑似敏感程式內容（3 個唯一內容／14 觀測）與 15 項排除部署來源

- **3 個唯一敏感程式內容**：全為不同時期映像之 `src/main.py`（14 觀測分布於正式 Web／Worker／Test Web／CSIT 測試容器），因觸發疑似 Secret 規則已於 Phase 3 停止複製（`BLOCKED_SUSPECT_SECRET`），原始值未輸出或納入 Git。
- **15 項排除部署來源**（含補充 YAML 審查 7 筆發現）：包含環境檔、認證參照或部署特定參數，全數排除於公開與一般來源物件之外。
- **處置建議**：由安全 Reviewer 於原受控主機逐項檢視，確認是否需輪替任何硬編碼憑證；去硬編碼改為環境變數／受控 Secret 掛載後，始納入 Private Repo。

### 4. 已修正 Dockerfile 與候選 Compose Build Context

- **根目錄 [Dockerfile](../../../Dockerfile)**：已於獨立 Workspace 移除受 `.dockerignore` 排除的 `COPY data/ ./data/` 並改為 `RUN mkdir -p data logs`，4 筆 COPY 缺件全數解除；`deploy/csit-integration-v1/Dockerfile`（12 筆輸入）與 `Dockerfile.worker`（4 筆輸入）全數通過離線靜態檢查。
- **候選 Compose Build Context**：原 7 筆缺 Dockerfile 均為外部副本脫離原 Context 目錄所致，repo 內對應 `Dockerfile` 與正式 rebaseline `Dockerfile` 均存在；4 份私有候選 Compose（`C01`–`C04`）已補證 7/8 無密鑰 healthcheck，待納入 Private Repo 後建立完整重建驗證。

## 二、KM 專用 Private Repository 遷移評估

| 評估項目 | 建議方案與安全要求 | 待 Owner 拍板事項 |
|---|---|---|
| **1. Repository 歸屬與帳號** | 建立公司組織（Organization）或 Owner 核准企業帳號下的專屬 **Private Repository**（例如 `<org>/km-platform-private`）；**嚴禁將原有個人 PUBLIC Repository 直接改為 Private 或覆寫** | 確認公司 GitHub Org／企業 Git Server 位址與 Repository Owner |
| **2. Git 歷史與授權處理** | 建議採「受控基線遷移」：先以 `git bundle --all` 離線加密保全完整歷史；決定是否 (A) 完整保留受控歷史（限 Private 內部，且對歷史敏感項完成輪替）或 (B) 以審查去敏後之最新基線建立乾淨歷史並保留舊歷史於只讀封存倉；確認既有授權條款與內部智慧財產權歸屬 | 核定策略 (A) 或 (B) 及歷史敏感憑證輪替計畫 |
| **3. 敏感資訊掃描（Pre-push & CI）** | 遷移前執行全歷史與工作樹 secret scanning（如 `gitleaks`／`trufflehog`）＋人工覆核；CI 強制阻擋任何私鑰、Token、真實 DSN、內網拓樸與客戶資料 | 核准引入標準 secret scanner 工具 |
| **4. Branch Protection** | `main` 與 `release/*` 啟用保護：禁止直接 push、禁止 force-push／delete、強制 PR 至少 1 位核准 Reviewer、強制通過 CI 必要檢查、要求線性／簽核提交 | 由 Org Admin 套用 Branch Protection Ruleset |
| **5. CI／CD 邊界** | 僅在 Private Repo 內建置與執行最小權限 CI；self-hosted runner 須隔離憑證與網路權限，不得自動對正式環境部署；正式發布須人工核准 Gate（歸 Phase 6） | 核定 CI Runner 位置與權限範圍 |
| **6. 最小存取權限（RBAC）** | 採團隊分級：Admin（Owner／平台負責人）、Write（授權開發者，限 feature branch 與 PR）、Read（稽核／審查者）；獨立 deploy key／PAT 最小 scope 並定期輪替 | 提供存取人員名單與角色分級 |
| **7. 正式版本保全** | 正式上線前將審查通過的 `C01`–`C04` Compose、nginx 設定模板（不含真實 Secret）與 image digest 鎖定檔納入 Private Repo 受控目錄，建立 `source SHA → image digest → runtime` 單一權威追溯鏈 | 核准首批納入 Private Repo 的正式基線版本 |
