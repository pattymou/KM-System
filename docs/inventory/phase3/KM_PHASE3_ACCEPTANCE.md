# KM Phase 3 本地準備驗收

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

**本地準備 PASS；實際可重建性 UNVERIFIED；Phase 4 Ready；KM DEV Not Ready。** 本地 PASS 只對「範圍／缺口明確、私有保全與分類、候選方案／阻塞、離線檢查與計畫交付」成立，未把敏感阻擋、未知啟動或缺 Dockerfile 改成已解決。

Before SHA：`8e0c7736a78dd6c03fb6edefea012ea694a8de8e`。本地提交以包含本檔的 commit 識別，完整 SHA 最終回報；不在檔案內自我引用尚未產生的 SHA。開始與提交後核對 Workspace／branch／HEAD／status，原 Phase 2 與收尾證據及歷史 manifest 保留。

| 驗收項目 | 結果／限制 |
|---|---|
| 1 原始碼保全範圍及缺口 | 已明確：快照 1442 hash 相符；程式 1858 保全／14 觀測疑似敏感阻擋；靜態 257 保全；部署來源 54 保全／15 排除 |
| 2 Git／Runtime 分類 | 1872 互斥關係列：1254 一致、174 換行、415 Git 解釋、27 內容未見、2 UNKNOWN；其他四類分軸列明 |
| 3 nginx 來源對帳 | 三版本保全、原 fdb224b／Runtime 關係釐清；未合併、未覆蓋 |
| 4／5 四份缺檔與八個容器 | 4 私有候選、8 槽映射；env／精確 health／部分引數與可攜 image／來源等阻塞明示 |
| 6 服務與依賴追溯 | 39 running＋19 stopped 逐列 metadata 矩陣；欄位完整，精確依賴／source SHA 未知仍 UNKNOWN，不冒稱全面可追溯 |
| 7 離線靜態驗證 | 5 YAML／Compose config、引用、42 合成變數及零 Port 增改檢查通過；16 Dockerfile 靜態摘要、19 context 中 7 缺 Dockerfile，64 筆 COPY／ADD 輸入觀測中 4 缺少，是已發現阻塞，不是通過建置 |
| 8 重建／Rollback 計畫 | 已建立條件、順序、授權、備份／隔離／Smoke／SHA／E2E／回復驗收；全部執行 NOT_RUN |
| 9 未知與風險 | Phase 2 原 13 風險保留，另對應本次保全／recipe 缺口；沒有關閉 P0 候選、Neo4j、Firewall、個人權限、備份或其他 Agent 待驗證 |
| 10 公開資料安全 | 僅六份去敏文件、公開候選模板／契約與既有進度文件；無 raw Runtime code／實際部署設定／Secret 納入 Git；新增內容掃描與人工審閱 |
| 11 正式環境保護 | 無 build／run／pull／up／down／recreate、DB／volume／network／nginx／TLS／Firewall／正式 Workspace 修改；只有授權唯讀補保全／metadata |
| 12 本地提交 | 本地 commit 後核對父 SHA、明確檔案清單與乾淨 status；無 Push／Merge／部署 |

## 實際驗證與未執行項目

- 已執行：原證據索引 hash、快照 manifest、掃描後物件 hash／mode／來源記錄、來源分類計數與 Git tree 證明、四組八槽映射、YAML／參照、必要變數、合成 env 的 compose config、原 publishing 比對、Dockerfile／Build Context 存在性、文件／候選 manifest／敏感檢查。
- 模板驗證明確使用不存在的 Docker socket、獨立 Docker config／HOME 及合成 env；成功不依賴共享 Engine。未使用正式 env 解譯 config，也未執行初始化或應用測試。
- 未執行：實際 image Build／Run／Pull、啟動順序／Smoke／Runtime 部署後 SHA、migration、資料備份／異地／隔離還原、CSIT E2E、rollback。因此實際可重建性只能 UNVERIFIED。
- 敏感掃描是範圍有限的規則及人工分流，不保證所有未知形式秘密均不存在；疑似來源沒有當成已確認洩漏或清除原始檔。補充 YAML 審查排除新物件後重新核對物件索引；不保留被排除內容、不公開值。

## 最小 Owner 事項及後續階段

需要 Owner 指定來源／業務 reviewer，審查 Runtime 差異與疑似敏感檔、核准私有版本控制方案、確認缺 Dockerfile／原 context 與完整啟動／health／env 契約；本次不建立遠端或改 PUBLIC 設定。既有 Neo4j 高權限唯讀核准、外部有效 Firewall／存取邊界與個人權限證據繼續保留，不以來源準備權限代替。

Phase 4 可開始備份範圍／Owner／一致性方式／權限與隔離還原計畫核定；實際備份、異地與還原仍需該階段授權。Phase 5 建真正 DEV、Phase 6 自動化／監控／部署 Gate、Phase 7 雙方 E2E，均未提前執行。本次完成後停止，不進 Phase 4。

文件與保全檢查結果：11 個授權交付檔案、15 個本地連結、39 列 running 公開索引與 8 階段原序通過；817 個私有內容定址物件 hash／0600 權限／參照有效；8 類公開新增內容敏感模式無命中。缺少必要變數的負向 Compose 檢查如預期拒絕，沒有使用正式 env。這些是限定的檢查結果，不解除上表已列阻塞。

## 2026-11-30 Phase 4 收尾同步缺件處理紀錄

證據 ID：`P4-CLOSEOUT-P5PREP`。在獨立 Workspace 內同步盤點並處置 Phase 3 遺留五類缺件，**未接觸共享 Docker Engine、未憑空重建未知檔案、未將敏感或業務差異納公開 Git**：

| 遺留項目 | 2026-11-30 處置結果 | 證據與說明 |
|---|---|---|
| 4 筆 COPY／ADD 輸入缺件 | **已安全補齊（4/4 解除）** | 原全數源自根目錄 [Dockerfile](../../../Dockerfile) 的 `COPY data/ ./data/`，而 `.dockerignore` 與 `.gitignore` 均排除 runtime `data/`；已改為 `RUN mkdir -p data logs` 並保留 `.dockerignore` 防資料外洩規則，離線靜態與 `.dockerignore` 互動檢查 PASS |
| 7 個 Build Context 缺 Dockerfile | **根因閉環（7/7 已確認，不需憑空重建）** | 3 筆屬受控目錄複製的 `docker-compose.instance.yml`（與 repo 內 `deploy/tenant-isolation/docker-compose.instance.yml` SHA256 完全相同，repo 內對應根目錄 Dockerfile 存在）；4 筆屬歷史部署前備份的 `docker-compose.yml`（與正式 rebaseline Compose SHA256 完全相同，原處 Dockerfile 存在並已私有保全） |
| 2 項 UNKNOWN 差異 | **來源歸屬已確認（2/2 脫離 UNKNOWN，保留私有待審）** | `doclib_pipeline.py` 與 `v2_pipeline.py` 與本機實驗工作樹分支 `feature/zone-acl-experiment-20261121`（commit `a4c5327d156a...`）同名檔案 SHA256 100% 一致；屬未合併權限實驗碼，不擅自納入公開主線，留待 Owner 業務審查 |
| 27 項未見於可達 Git（14 唯一內容） | **保留私有保全（0 擅自入公開 Git）** | 其中 2 個唯一前端檔（4 觀測：`src/km_dev_upload/`）確認與本機歷史 repo 同名檔 SHA256 一致；其餘 12 個唯一檔（23 觀測，含 `instance_auth_routes.py`、4 個 `web_api/__init__.py` 變體、7 個早期 `csit_integration_v1` 檔）皆已私有保全，因涉及業務／授權邏輯差異，全數移交 Owner 審查清單（APP-06） |
| 4 份候選 Compose（C01–C04）完整性 | **已補證 7/8 無密鑰 Healthcheck；維持不可直接部署** | 全部 8 容器均具可攜官方 registry digest 與完整掛載／網路映射；唯讀核對 7/8 容器之無密鑰 `healthcheck` 定義（`pg_isready`／`redis-cli ping`／`kill -0 1`），第 8 項（Neo4j）因原始 healthcheck 含認證參照已遮罩並建議改用不含 Secret 的健康檢查；原 env 契約與正式啟動仍待 Owner 核定，**實際可重建性維持 UNVERIFIED** |
