# KM 使用資格與專區隔離

KM 僅接受 Shared Identity OIDC 與顯式中央 KM Access Active。中央是 User／Admin 角色來源，CSIT Admin 不產生 KM 管理角色。使用者不需建立 KM 帳號或人工綁定；必要 Registry／Grant 是技術投影，不能獨立授權。分類只接受權威 `CsitStaff`／`RdApplicant`，不分析帳號或 Email。

| 身分 | 主導覽 | 一般功能 | 管理功能 |
|---|---|---|---|
| CSIT 內部 | 首頁、全部文件及九專區 | 原來源 ACL 下的查詢與分析 | 中央 KM Admin，且符合來源及功能政策 |
| 外部 RD | 首頁、WiFi、行動通訊、固網寬頻、產品驗證、認證、設備 | 核准共享技術文件；本部門驗證案件與測試報告 | 不開放 |

HTTP、WebSocket、靜態頁面入口與 API 都需要檢查。舊未適配來源授權的代理、全域歷史、原始圖譜與側車匯出入口拒絕存取；正式專區的來源授權下載、比較、Benchmark 與 RCA 保留。維護入口取中央 KM 角色，不由舊本地或 CSIT 角色推導；來源 ACL 仍先於管理角色。舊本地帳號管理、註冊、密碼登入與人工綁定 API 已退役。

外部 RD 的來源讀取仍需 CSIT 當前有效權威政策、核准共享或部門規則，以及允許的專區。分類索引只能縮限範圍，不能授予來源權限。測試報告與驗證申請附件強制比對權威所屬部門，Grant、Team Leader 或 Admin 不能繞過。設備附件及廠商檔案不進外部 RD 的搜尋、RAG、圖譜或分析。非 CSIT 匯入技術套件在缺少可驗證共享政策時拒絕外部讀取。

快取及多輪對話使用現有 owner、資料區、身分版本、來源引用與政策版本重驗；新增 capability 版本。舊快取缺少或不符版本時失效，不能將內部結果沿用於 RD。附件沿現有 owner／資料區、暫存與到期規則，不建立新的共享途徑。

## 中央 KM 使用資格接線

鎖定 CSIT 契約 `4a18680118f12f9222b3bbcb6401342308b69175`。以原 M2M client 逐次查詢 `identities/{subject}/km-access-status`，同時核對真實綁定、帳號、部門、身分類別、security 與兩系統授權版本。OIDC 保留原六個權威 claims，新增 `km_role`、`km_authorization_version`；不以 `csit_roles` 推導 CSIT 使用資格。KM-only 的舊 `authorization_version` 比對 KM 版本，雙資格比對 CSIT 版本，另必須核對 KM 版本。

中央 `Active`、有效帳號／權威身分及版本皆需通過；`Disabled`、`Pending`、`NotConfigured`、缺值、過期或故障拒絕。`KM_CENTRAL_ACCESS_LEGACY_FALLBACK` 不再授權任何相容路徑，DEV 設為 `false`。舊本地使用者不遷移，原資料、稽核、owner 與關聯保留，但不能密碼登入、沿舊 Cookie 或 Grant 取資料。

OIDC callback 以精確 `(issuer, sub)` 產生獨立技術 user ID，不按帳名／Email 連結舊帳號。投影不可登入的密碼欄位、中央角色與核准資料區；不改舊 external binding。Control／entry Session 保存登入時的身分、兩套版本及政策收據；重新登入不能替舊 Cookie 或工作升權。一次性登入碼沿原表，60 秒、雜湊、單次消耗及 instance audience；版本快照經用途分離的驗證式加密，避免明文身分進 URL。每次後續受保護操作仍重驗中央狀態、scope 及來源 ACL。

### 部署固定範圍與開發人員准入

中央契約維持資格、角色及版本，不要求增加逐人資料區欄位。`KM_DEPLOYMENT_POLICY_FILE` 指定每一部署唯一的 `instance_id`，並核對 `KM_DEPLOYMENT_ID`、`KM_DEPLOYMENT_KIND`、精確 issuer 與資料端 `KM_INSTANCE_ID`；缺值、不符或過期拒絕。Production 不允許 `test`。範本見 [部署政策](../config/deployment-policy.example.json)。底層 Grant 自動投影，不能獨立授權，不需人工建立、綁定或逐人選區。

DEV 另須 `KM_DEVELOPER_ACCESS_POLICY_FILE` 的有效准入政策，依精確 issuer／subject 核對已核准開發人員。這是開發網站准入名單，沒有角色或資料區欄位；所有獲准開發人員使用同一部署固定範圍，管理者不重授 Control Grant。中央 KM Admin 或 CSIT 內部身分不能代替准入。範本見 [開發准入政策](../config/developer-access-policy.example.json)。缺少合法政策拒絕並回報 `KM_DEV_ACCESS_POLICY_REQUIRED`，非成員拒絕 `KM_DEV_ACCESS_DENIED`；不得將舊帳號或 binding 自動當作開發人員。

兩種政策均須有版本、核准者、核准依據與到期時間，使用受控唯讀掛載。程式只接受絕對路徑、root 或受控 `KM_POLICY_OWNER_UID` 所擁有且群組／其他人不可寫的普通檔案，拒絕 symlink；未設定 UID 時使用執行身分，容器須核對主機檔案 UID。每次重新讀取，政策或准入名單改變後舊 Session、一次性碼及背景 context 失效。`KM_CENTRAL_INSTANCE_POLICY_FILE` 的逐人資料區舊模式不再使用，沒有 fallback。登入頁只使用後端回傳的單一 `entry_instance`，不讀取舊 localStorage 選區；竄改 select-instance 仍須通過相同政策及資料端 audience 檢查。部署政策只縮限資料平面，不取代來源 ACL。

## 設備與外部技術資訊

設備搜尋鎖定 CSIT DEV 契約 `d2882d22c4266a1042a2240ecc0febfe5c4e9116`，沿原 M2M 呼叫 `equipment/search`。KM 的 `GET /api/equipment/search` 只接受 `q`、`page`、`pageSize`：去除前後空白後 2–100 字元、頁碼 1–100、每頁 1–50 筆，預設 1／20；拒絕未知／重複參數及前端 subject。subject 僅取當前已驗證 Session，查詢前後重驗中央、DEV 准入及版本。上游 envelope 僅接受 `items`、`page`、`pageSize`、`hasMore`，每筆恰為 `equipmentId`、`equipmentName`、`model`、`checkedAtUtc`；拒絕額外欄位、重複 ID、錯誤分頁或過期時間。

精簡設備頁支援名稱／型號搜尋與上一頁／下一頁。只有成功權威回應 `items=[]` 才顯示查無；503 或無法確認明示錯誤，清除舊即時狀態；非同步舊查詢不得覆蓋新結果。選定設備後沿 `equipment/{equipmentId}/live-status`，共同六欄為：`equipmentId`、`equipmentName`、`model`、`isInUse`、`custodian`、`checkedAtUtc`。依 CSIT DEV Ready `0baf2735abe6754431234c4ab44ef3ba0955c194`，內部 `CsitStaff` 恰多一欄 `borrowedUntilUtc`（UTC 或 null），外部 `RdApplicant` 仍恰為六欄。未知、缺少或額外欄位均拒絕，不回退完整 DTO；時間只取目前 `Borrowed` 紀錄既有結束時間，不從未來預約推估。內部使用中且時間未知顯示「無法確認」、未使用顯示「—」、已超過結束時間顯示「使用中（逾期未還）」。外部回應與畫面不含借用結束時間；所有可見時間轉 Asia/Taipei、精確到分鐘。多設備回答用共用表格，查核時間與 CSIT 來源集中於表下。不借用完整設備 DTO，不提供目前使用者、預約、歷史、維修或校正；設備文件及 RAG 繼續拒絕 RD。

CSIT 文件庫既有核准共享來源繼續沿權威 ACL。KM 自有外部技術資料沿既有來源 metadata，新增受控 `KM_EXTERNAL_SHARING_POLICY_FILE` 作逐筆共享核准投影，無設定或無核准證據預設拒絕 RD。每筆須有既有來源 ID、精確 revision／URL／內容摘要指紋、WiFi／mobile／broadband 專區、`Approved` 狀態、核准者與證據、政策版本、到期與撤銷狀態。檔案不可供一般使用者寫入；不快取授權決定，結果保存並重驗政策指紋，撤銷或版本變更使快取失效。不以外部標籤、分類或整包匯入當共享核准；沒有證據的來源列 Owner 待核准，不重新擷取或入庫。

受控政策格式：`schema_version: 1`、`sources` 陣列；每列欄位為 `source_id`、`fingerprint`、`zone`、`status`、`revoked`、`policy_version`、`approved_by`、`approval_evidence`、`expires_at`。`fingerprint` 依 `src/external_sharing.py` 的既有 metadata receipt 產生，不能手填通用 domain／package 授權。這是來源 ACL，沒有新增帳號管理介面。

## 正式上線前仍未解除的條件

- 完成 DEV 開發人員可信准入政策；獨立 Production 的部署政策與身分介接另經核准。驗證中央資格可用且不跨部署／TEST，不要求中央逐人資料區 Grant 或舊帳號遷移。
- 用合法真實 Session 完成內部、RD-A、RD-B、KM-only、無資格／撤權的登入、部門隔離、停用、故障、設備及 RAG／引用／快取檢查。合成測試不代表正式安全通過。
- 提供需要共享的 KM 外部來源核准證據；缺 lineage／核准維持拒絕。
- 設備名稱／型號搜尋及即時狀態的真實合法 Session 操作尚須依實際驗證補齊；離線與合成 UI 不代替真實使用驗收。
- CSIT 尚無認證案件／報告來源模型，入口保留、資料拒絕；歷史版本尚無核准版本級政策，繼續拒絕。不得使用驗證附件冒充認證。
- 憑證暴露事件由憑證管理方確認，程式修正不代表事件結案。


## 共用回答呈現

九區沿同一回答與恢復元件呈現正文、最多三個延伸追問及去重的參考文件標籤。來源以文件 ID／版本去重，優先使用索引已有原始檔名；正文引用與檔案標籤皆能查看引用位置、版本並沿既有來源驗權開啟原文及下載。未引用文件不顯示清單。查詢策略、Trace、依據及階段量測集中在預設收合的「詳細資訊」；實質證據或引用問題仍有簡短提醒，一般知識標示保留。純結構標題不計為事實，含斷言的標題及數值、單位仍檢核。沒有合法 Session 的真實資料及跨帳號驗收需標 NOT_RUN。
