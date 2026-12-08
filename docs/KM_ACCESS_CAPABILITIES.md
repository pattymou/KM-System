# KM 使用資格與專區隔離

KM 使用現有 Shared Identity 綁定、Control 啟用帳號及指定資料區 Grant，並向 CSIT 驗證身分狀態與版本。CSIT 登入不會建立 KM Grant；CSIT Admin 不會產生 KM 管理角色。分類只接受權威 `CsitStaff`／`RdApplicant`，不分析帳號或 Email。

| 身分 | 主導覽 | 一般功能 | 管理功能 |
|---|---|---|---|
| CSIT 內部 | 首頁、全部文件及九專區 | 原來源 ACL 下的查詢與分析 | 另需現有 KM 管理授權 |
| 外部 RD | 首頁、WiFi、行動通訊、固網寬頻、產品驗證、認證、設備 | 核准共享技術文件；本部門驗證案件與測試報告 | 不開放 |

HTTP、WebSocket、靜態頁面入口與 API 都需要檢查。舊未適配來源授權的代理、全域歷史、原始圖譜與側車匯出入口拒絕存取；正式專區的來源授權下載、比較、Benchmark 與 RCA 保留。維護入口沿既有 KM 角色與 Control 管理權限，不由 CSIT 角色推導。

外部 RD 的來源讀取仍需 CSIT 當前有效權威政策、核准共享或部門規則，以及允許的專區。分類索引只能縮限範圍，不能授予來源權限。測試報告與驗證申請附件強制比對權威所屬部門，Grant、Team Leader 或 Admin 不能繞過。設備附件及廠商檔案不進外部 RD 的搜尋、RAG、圖譜或分析。非 CSIT 匯入技術套件在缺少可驗證共享政策時拒絕外部讀取。

快取及多輪對話使用現有 owner、資料區、身分版本、來源引用與政策版本重驗；新增 capability 版本。舊快取缺少或不符版本時失效，不能將內部結果沿用於 RD。附件沿現有 owner／資料區、暫存與到期規則，不建立新的共享途徑。

## 中央 KM 使用資格接線

鎖定 CSIT 契約 `4a18680118f12f9222b3bbcb6401342308b69175`。以原 M2M client 逐次查詢 `identities/{subject}/km-access-status`，同時核對真實綁定、帳號、部門、身分類別、security 與兩系統授權版本。OIDC 保留原六個權威 claims，新增 `km_role`、`km_authorization_version`；不以 `csit_roles` 推導 CSIT 使用資格。KM-only 的舊 `authorization_version` 比對 KM 版本，雙資格比對 CSIT 版本，另必須核對 KM 版本。

中央 `Active` 與 Control active／instance Grant 缺一不可；角色取兩者較小權限。`Disabled`、`Pending`、缺值、過期、權威故障或版本不符拒絕。背景作業、WebSocket 輸出、快取與歷史結果沿相同重驗；權威 claim 變更會使既有 Control／entry session epoch 失效，不替舊 Cookie 換權限。

`KM_CENTRAL_ACCESS_LEGACY_FALLBACK` 預設 `false`。DEV 遷移可顯式啟用：僅中央 `NotConfigured`、原 CSIT 即時帳號狀態有效、既有合法綁定與 Grant 同時成立才允許。此狀態不代表中央 KM 已授權。正式上線前依私有核對清單逐筆取得核准並遷移，再關閉此開關；不得批量授予 CSIT 帳號或自行變更使用者角色。

## 設備與外部技術資訊

精簡設備頁沿原 M2M 精確查詢 `equipment/{equipmentId}/live-status`；subject 只取當前已驗證 Session。上游回應必須恰為六欄：`equipmentId`、`equipmentName`、`model`、`isInUse`、`custodian`、`checkedAtUtc`。過期、未知欄位或無法確認一律不回設備資料，畫面明示「目前無法確認」。不借用完整設備 DTO；設備文件及 RAG 繼續拒絕 RD。名稱／型號搜尋尚缺權威識別 API，畫面使用設備 ID。

CSIT 文件庫既有核准共享來源繼續沿權威 ACL。KM 自有外部技術資料沿既有來源 metadata，新增受控 `KM_EXTERNAL_SHARING_POLICY_FILE` 作逐筆共享核准投影，無設定或無核准證據預設拒絕 RD。每筆須有既有來源 ID、精確 revision／URL／內容摘要指紋、WiFi／mobile／broadband 專區、`Approved` 狀態、核准者與證據、政策版本、到期與撤銷狀態。檔案不可供一般使用者寫入；不快取授權決定，結果保存並重驗政策指紋，撤銷或版本變更使快取失效。不以外部標籤、分類或整包匯入當共享核准；沒有證據的來源列 Owner 待核准，不重新擷取或入庫。

受控政策格式：`schema_version: 1`、`sources` 陣列；每列欄位為 `source_id`、`fingerprint`、`zone`、`status`、`revoked`、`policy_version`、`approved_by`、`approval_evidence`、`expires_at`。`fingerprint` 依 `src/external_sharing.py` 的既有 metadata receipt 產生，不能手填通用 domain／package 授權。這是來源 ACL，沒有新增帳號管理介面。

## 正式上線前仍未解除的條件

- 完成核准的既有綁定／Grant 遷移，停用 DEV fallback。
- 用合法真實 Session 完成內部、RD-A、RD-B、KM-only、無資格／撤權的登入、部門隔離、停用、故障、設備及 RAG／引用／快取檢查。合成測試不代表正式安全通過。
- 提供需要共享的 KM 外部來源核准證據；缺 lineage／核准維持拒絕。
- 設備名稱／型號搜尋仍缺權威識別來源。
- CSIT 尚無認證案件／報告來源模型，入口保留、資料拒絕；歷史版本尚無核准版本級政策，繼續拒絕。不得使用驗證附件冒充認證。
- 憑證暴露事件由憑證管理方確認，程式修正不代表事件結案。
