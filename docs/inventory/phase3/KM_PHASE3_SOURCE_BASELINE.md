# KM Phase 3 候選來源基準

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

**Phase 3 本地準備：PASS（限本文件定義的保全、分類、候選及離線檢查）；實際可重建性：UNVERIFIED；Phase 4 Ready；KM DEV Not Ready。** PASS 不表示保全缺口已解除或候選可直接部署，以下 UNKNOWN／BLOCKED 均保留。

本次 Before SHA：`8e0c7736a78dd6c03fb6edefea012ea694a8de8e`；branch：patty/first-task。Host／Workspace／Git remote 與任務指定相符，起始工作樹乾淨。GitHub main 來源錨點沿用 Phase 2 的 `d5712f807786d76d01911d0782e91e26b774a1d7`，沒有把本次文件 commit 當成已部署 code revision。

## 保全結果及範圍

| 範圍 | 結果 | 限制 |
|---|---|---|
| 既有同主機程式快照 | 1442 筆 SHA256SUMS 全數相符，含索引共 1446 檔可讀 | 這是當日快照完整性，不代表現有所有來源已備份或 DR 完成 |
| 既有 1872 程式觀測 | 1858 項已保全或由經校驗舊快照解析；14 項、3 個唯一內容疑似敏感而阻擋 | 阻擋只記 hash／類型，不保存疑似內容；不得當成確認洩漏 |
| 257 個既有靜態資源觀測 | 257 全數保全；原來源 hash 無新漂移 | 只涵蓋既有 HTML／JS／CSS 清單，非全部前端素材／build chain |
| Dockerfile／相依及部署來源 | 69 個來源觀測，54 保全、15 因疑似敏感內容／補充審查而排除 | scanner 不是全形式 Secret 證明；正式 env、私鑰及客戶資料不讀取／不複製 |
| nginx | main、fdb224b、Runtime 三版本保全及 hash 對應 | 私有保存；沒有覆蓋線上或合併 main |
| 套件版本 | 18 個程式服務取得 Name／Version metadata | 不載入應用、直接 URL 或 worker；不等於可重現 lockfile／image layers |
| Entrypoint／設定契約 | 39 running 的安全白名單引數、env 名稱、health metadata 及既有 mount 參照列入矩陣 | 未取得的精確引數／health 指令、env 值標 UNKNOWN；不猜測 |

受控物件庫以 SHA256 定址，檔案 0600、目錄 0700，逐檔附來源、時間、原始 mode、預期 Phase 2 hash、保全／阻擋狀態。只有掃描通過的來源進入新私有物件庫；補充 YAML 敏感欄位審查排除的物件從新保全區移除，原始來源及 Phase 2 證據不改動。全部新內容仍是 PRIVATE_REVIEW_REQUIRED，不能直接複製到 PUBLIC Git。

## 候選決策與授權

候選 ID：KM-P3-CANDIDATE-20261130。私有 ledger 對 1872 程式觀測及前端內容記錄來源 hash、對應 Git tree／commit、保全物件、功能影響與候選狀態。既有 Git 內容可參照原 commit；差異只代表「需保留證據」，**不表示 Runtime 行為正確或應自動納入主線**。僅換行差異不改正式檔案；有業務語義差異待 review；環境設定私有參數化；疑似敏感檔 BLOCKED；無法解釋的來源 UNKNOWN。

本次公開 Git 只加入六份去敏文件、候選模板／契約及既有 Roadmap／Risk／記憶更新，沒有提交 Runtime 原始碼或環境專屬候選。完整程式來源後續若需版本控制，建議 Owner 核准私有 repository／私有版本庫，先做 Secret、權利及差異審查，再匯入來源與 provenance／hash。不得自行建立遠端、改 visibility、Push 或修改分支保護。PUBLIC 端維持不含正式內部設定的文件與必要非秘密程式範圍；最小權限／分支保護由 Owner 後續核准。

## 交付索引

- [來源對帳與九類差異](KM_SOURCE_RECONCILIATION.md)
- [四組部署候選與阻塞](KM_DEPLOYMENT_RECONSTRUCTION.md)
- [服務依賴矩陣](KM_SERVICE_DEPENDENCY_MATRIX.md)
- [重建及 Rollback 計畫](KM_REBUILD_ROLLBACK_PLAN.md)
- [Phase 3 驗收](KM_PHASE3_ACCEPTANCE.md)
- [公開 Compose 模板](../../../deploy/candidates/phase3/compose.template.yml)／[候選契約](../../../deploy/candidates/phase3/candidate-manifest.json)

私有證據 ID P3-SOURCE／P3-RECON／P3-DEPLOY／P3-MATRIX／P3-STATIC／P3-FINAL，由獨立索引連結原始 Phase 2 索引的 SHA256。原 26 份及 Phase 2 收尾證據保留，未改歷史 manifest。本次不是 Phase 4 備份，也沒有進入 Phase 4。
