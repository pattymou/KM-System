# KM 候選部署來源重建

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

證據：P3-DEPLOY、P3-STATIC。4 份原檔不存在的事實與 8 個容器對應沿用原證據，不重編／隱藏缺檔。新候選保存在永久受控私有位置，沒有採用臨時路徑作未來部署來源。

| 候選 ID | 原缺檔的角色 | 受影響槽 | 候選及保留問題 |
|---|---|---:|---|
| C01 | 既有 TEST registry 基底 | 1 | 私有 Compose 已建立，映像／network／volume／restart 映射；env／完整 override／health 精確命令待核定 |
| C02 | 正式資料服務實例基底 | 5 | 五服務映射及持久化／DNS aliases 保留；不是把 TEST 當正式或建立新 DEV |
| C03 | 控制資料庫基底 | 1 | 私有候選與控制持久化來源映射；Secret 值不複製 |
| C04 | 既有 TEST numeric overlay | 1 | 已有證據欄位候選及原設定鏈參照；原 overlay 精確語義／env／startup 關係未全證明 |

八個槽位逐一記錄原容器 ID、image ID／可用 registry digest、service、Compose project／缺檔、現有 mount／network／aliases、restart、白名單啟動摘要及 env 名稱。公開模板只用 C／T 抽象 ID；正式名稱與完整設定不進 Git。

## 已還原與 UNKNOWN

- image 優先使用實測 registry digest；沒有可攜 digest 就以實測本地 image ID 留存，明記 registry／archive 來源 UNKNOWN，不能聲稱換機仍能取得。
- 只還原已有 publishing，不新增 Port；這八個目標均沒有發布主機 Port，公開及私有候選也沒有新增 publishing。
- external network／volume 名稱依私有證據引用，保留 mount target／read_only 與原 restart；用 service／Docker DNS，不寫固定容器 IP。
- 啟動引數只使用安全白名單已確認內容；UNKNOWN 引數不猜測、不輸出。healthcheck 只取得部分 metadata，精確 test 與完整繼承／override 待核對，未補一個臆造 healthcheck 冒充原設定。
- env_file 是必要的外部受控契約，沒有複製正式 env；env 值、Secret 供給、原始完整 override、依賴啟動順序與 Dockerfile lineage 均可阻擋實際重建。
- 所有檔含 deployment_allowed=false 的 review 標記、candidate-only profile 與必要變數。這些是提示／fail-closed 輸入條件，**不是 OS 級執行禁止機制**；不可執行候選啟動命令。

## 離線靜態檢查

| 項目 | 結果與實際範圍 |
|---|---|
| YAML／Compose 語法 | 4 私有候選＋1 公開模板均解析並通過 compose config --quiet |
| Service／Network／Volume 引用 | 已宣告引用有效；未知依賴沒有虛構成 depends_on；未驗外部資源實際重建 |
| 環境契約 | 42 個必要變數，使用私有區合成值／空白合成 env；未讀正式 env；必要變數缺漏的負向測試如預期拒絕 |
| Engine 隔離 | DOCKER_HOST 指向不存在 socket，Docker config／HOME 使用獨立合成目錄；沒有 build／run／pull／up／down |
| Build Context／Dockerfile | 19 個候選 context 的目錄均存在；12 個所指 Dockerfile 存在、7 個不存在，明記阻塞；16 份可讀 Dockerfile 做 FROM／COPY／啟動宣告靜態摘要 |
| COPY／相依版本 | 可讀 recipe 的 COPY／ADD 輸入有 64 筆存在性觀測：60 存在、4 缺少；沒有下載 remote ADD。dockerignore／動態／stage 語義及 approved context／layers 未全驗，不稱可重現建置 |
| Image／啟動順序 | image 身分可記錄；來源 revision／核定 recipe 尚不完整。順序只有計畫層級，實際 startup NOT_RUN |
| Port／環境隔離 | 與八個原目標 publishing 比對零變更／零新增；私有候選保留原外部資源及 8 個現有 container name；若在共享 Engine 平行啟動會有名稱衝突／正式資源重用風險，因此禁止啟動。新 DEV 未建立，不以語法通過證明隔離 |
| 敏感及 manifest | 公開內容不含內部部署識別／Secret；候選契約與四組八槽映射檢查；私有疑似來源留阻塞 |

完整重建前必須解除缺 Dockerfile、來源／業務版本核定、env／Secret／health／啟動契約與可取得映像等相依阻塞。這些不是可以靠改 manifest／把 UNKNOWN 填成猜測值解決的問題。**實際可重建性 UNVERIFIED**。
