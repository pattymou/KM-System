# KM 治理決策、規則整合與風險

日期：2026-11-30。上位來源：[權威規範](KM_DEVELOPMENT_GOVERNANCE.md)。本檔保留政策理由及待驗證事項，不宣稱目前 Runtime 盤點完成。

## ADR-001：單一權威與薄入口

狀態：採用。共通規則集中 KM_DEVELOPMENT_GOVERNANCE.md，環境／Gate／路線圖分冊維護；AGENTS.md、GEMINI.md 只導讀同一規範。原 AGENTS 的開發、事故、Webwright、跨環境、回歸、語言及 OIDC 專項要求已整合，原始內容仍可由 Before SHA 取得，不另外保存一份可被誤當有效的舊規則。

Antigravity 沿用根目錄 AGENTS.md／GEMINI.md；2026-11-30 核對 [官方 Rules 文件](https://antigravity.google/docs/rules/)，目前支援根目錄入口，不需新建 .agent 或 .agents 規則。Gemini CLI 的 [官方 GEMINI.md 說明](https://geminicli.com/docs/cli/gemini-md/) 與 [import 說明](https://geminicli.com/docs/reference/memport/) 支援 GEMINI.md 與相對檔案匯入。GEMINI.md 使用該 import，並要求未展開時手動讀取；Antigravity 仍須遵守入口的明確閱讀指令，不假設 Gemini import 在各工具行為相同。

本機未偵測到 gemini／agy／antigravity 命令，故只驗證入口檔、引用一致與官方支援方式，未宣稱這兩個工具的實機載入／執行 PASS。後續在各工具啟動時核對已載入規範及版本；新版若改 discovery 行為，僅調整薄入口，不複製治理全文。其他 AI 工具亦須依已確認的支援方式接入，未驗證前不得聲稱自動遵守。

## ADR-002：歷史文件與現況分離

狀態：採用。保留 README、交接指南與 PROJECT_MEMORY 的歷史內容，新增優先導讀與時效聲明。舊文內 KM DEV、disabled worker、部署完成及固定 branch 都屬歷史描述，不代表目前環境；實況未重驗標 STALE，有直接矛盾證據才標 MISMATCH。本次治理是接手 Phase 1，不重用舊 runtime manifest 的 Phase 編號。

舊 AGENTS 的固定線上入口要求移為受控登錄及按授權選擇入口，避免將正式端點散播至新增公開規範；仍保留「已核准測試現行服務時優先使用核定主入口」原意。事故處置的恢復優先原則加上 Owner 授權前提，避免被誤解為可自行重啟。README 舊 sandbox 指令保留為歷史範例，不能據此在共用主機啟動或刪除資源。

## ADR-003：公開 Repo 與操作證據分離

狀態：採用。GitHub 唯讀查詢確認 PUBLIC。治理文件只納入政策、公開 repository 名稱、source SHA 及去敏結果；不新增主機位址、實際部署目錄、DSN、客戶文件或網路設定。Workspace／主機在當次受控對話回報；敏感環境登錄與原始證據置於 repo 外核定位置。本次不建立含真實資料的登錄表，不改 Repo visibility，不清洗歷史。

## 風險與技術債

| ID | 證據／狀態 | 風險與後續驗證 |
|---|---|---|
| R1 | 歷史交接記載遺失 Compose、未版控正式程式；本次未重驗，STALE | 禁止 main 覆蓋 runtime；Phase 2 對帳、Phase 3 隔離重建 |
| R2 | 歷史「KM DEV」不等於新 Phase 5；環境隔離 UNKNOWN | 所有既有 dev／test 服務先受保護，Phase 2 登錄依賴、Phase 5 證明隔離 |
| R3 | 本次檢閱四個 workflow，分支／路徑與權限各有限定 | 未實作完整 Gate；Phase 6 整合，不宣稱 CI／DEV Ready |
| R4 | 先前同次交接 Smoke 對主要入口預設 TLS 驗證失敗；本次未重新查詢，STALE | 略過憑證的 200 不算 TLS PASS；後續 Owner 核准診斷，不能在本階段改 TLS |
| R5 | PUBLIC Repo 已有歷史環境／部署資訊，屬既有內容 | 本次僅掃描新增／修改內容，不宣稱全歷史安全；Owner 後續安排受控稽核及必要處置 |
| R6 | Gemini CLI／Antigravity 未安裝，未實機驗證 discovery | 官方入口方式已核對，實際工具採用／權限 enforcement 留待安裝環境驗證，不影響文件建立 |
| R8 | 歷史 source manifest 本次核對任務前已有 44 項 hash 不一致，本次文件變更後為 47 項，MISMATCH | 只增加 AGENTS.md、README.md、交接指南三項；PROJECT_MEMORY 原已不符。保留原 manifest，不宣稱交接 verifier PASS；Phase 2／3 另做來源對帳 |
| R7 | 本階段政策為文件，非技術強制機制 | 最小權限、sandbox、保護分支、安全 scanner 與 Gate enforcement 需後續實作核准 |

風險不以文件勾選消除。Runtime／契約現況有變時更新 observed_at 與 evidence ID；不明確成功就保留限制，不能將 UNKNOWN 改為 PASS。

## 2026-12-02：舊鑑權值暴露安全待辦

`GIT-CREDENTIAL-EXPOSURE`：舊 Git／PUBLIC 歷史內含硬編碼 Neo4j 鑑權值，本輪亦曾誤顯示於工具輸出。去敏來源已移除並改環境參照；原始歷史僅留受控本機，原 PUBLIC 倉依 Owner 指令不修改。是否仍有效為 UNKNOWN，未登入正式資料庫驗證，不宣稱已輪替或已消除舊公開暴露。由 Owner 另行安排確認及必要輪替／公開暴露處理，本任務不得自行修改正式服務或資料庫；本文與對照檔不保存值。
