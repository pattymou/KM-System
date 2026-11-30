# KM Phase 5 獨立 DEV 本地前置準備（去敏）

紀錄日期：2026-11-30（Asia/Taipei）。證據 ID：`P4-CLOSEOUT-P5PREP`。上位規範：[權威治理規範](../../governance/KM_DEVELOPMENT_GOVERNANCE.md) 與 [固定接手階段](../../governance/KM_HANDOVER_ROADMAP.md)。

**分開判定：**
- **Phase 5 本地準備：PASS**（獨立 Compose 候選、隔離命名契約、DEV Secret 契約、Port 衝突檢查、資源預算、合成測試資料、離線 CSIT Stub、安全阻擋 Gate 及離線靜態驗證均完成）。
- **Phase 5 Runtime Readiness：Not Ready（KM DEV Not Ready）**。本次未啟動任何 DEV 容器、未在共享 Docker Engine 執行 build/pull/run、未建立正式 Phase 5 Runtime，仍待 Phase 4 正式備份還原與 Owner 核准建置／啟動授權。

## 獨立隔離架構契約

候選設定位於 [docker-compose.dev.yml](../../../deploy/dev-isolated/docker-compose.dev.yml)，環境契約位於 [dev.env.example](../../../deploy/dev-isolated/dev.env.example)。

| 隔離維度 | DEV 專用規範 | 強制阻擋機制 |
|---|---|---|
| Compose Project Name | `km-dev-isolated` | 不得沿用正式、Test 或歷史 dev project |
| Container 前綴 | `km-dev-iso-*` | Guard 拒絕任何正式或既有前綴 |
| Network 隔離 | `km_dev_iso_internal`（`internal: true`）＋`km_dev_iso_edge` | 禁止 `external: true`；資料層與 Worker 僅掛 `internal` 網路，阻擋對外 egress |
| Volume 隔離 | 7 個 `km_dev_iso_*` 獨立具名 Volume | 禁止 `external: true`、禁止掛載正式或受控主機目錄 |
| 資料庫名稱 | `km_dev_iso_control`、`km_dev_iso_reports`、`km_dev_iso_timeseries`、`dev_iso_*` collections | Guard 拒絕所有正式／既有 DB 名稱與 DSN |
| Secret 契約 | 全部採 `REPLACE_WITH_DEV_ONLY_*` 占位符 | 公開檔禁止真實值；執行模式拒絕未替換占位符，禁止重用正式帳密或 OIDC Client |
| Port 發布 | 僅 `127.0.0.1:28080`（Web）與 `127.0.0.1:28765`（CSIT Stub）；資料服務不發布主機 Port | 禁止 `0.0.0.0`／`::`；須落於 `28000–28999` 並與 2026-11-30 實測主機監聽埠零衝突 |
| Worker 安全 Gate | `dev_celery_search_worker`、`dev_csit_worker` 限定 `dev-workers-opt-in` profile | 預設不啟動 Worker；強制 `KM_CSIT_ENABLED=false`、`KM_CSIT_CALLBACK_ENABLED=false`、`KM_WORKER_CONSUME_FORMAL_QUEUE=false` |
| Runtime 啟動鎖 | 所有服務置於 `dev-phase5-pending-approval` profile；`x-km-dev-guard.runtime_launch_authorized: false` | 避免未核准前預設 `compose up` 誤啟容器 |

## 單機資源預算與主機安全餘裕

依據 2026-11-30 低負載唯讀採樣（主機 20 CPU、128 GiB Unified Memory、可用約 80.5 GiB、單一 NVMe 可用約 1.1 TB、GPU 實測使用率約 94%）：

| 資源項目 | 主機現況 | DEV 候選上限總計 | 安全設計原則 |
|---|---|---|---|
| CPU | 20 cores（load avg 5.72 / 3.94 / 3.86） | **6.0 cores**（10 服務含 opt-in workers） | 上限控制在總核心 30% 內 |
| RAM | 128 GiB（MemAvailable ~80.5 GiB） | **10.0 GiB**（安全硬上限 12.0 GiB） | 每服務強制設 `mem_limit` |
| GPU | Unified Memory GPU 使用率 94% | **0 GPU**（禁止申請 GPU） | Guard 拒絕 `reservations.devices`，避免干擾既有 GPU 負載 |
| Disk | `/` 可用約 1.1 TB | **預留 20 GiB**（合成資料與 DEV 映像層） | 不得與 Phase 4 備份空間競爭 |

## 合成測試資料與離線 CSIT Stub

- 合成資料位於 `deploy/dev-isolated/synthetic_fixtures/`：包含 `synthetic_documents.json`（2 筆）、`synthetic_metrics.json`（2 筆）、`synthetic_csit_events.json`（1 筆），皆標記 `synthetic_only: true`，使用固定合成 UUID 與去識別化內容，不含任何正式客戶或業務資料。
- 離線 CSIT Stub 位於 [csit_stub.py](../../../deploy/dev-isolated/csit_stub.py)：僅依賴 Python 標準函式庫，提供 `/health`、`/oauth/token`、`/api/v1/documents/{id}/download` 與記憶體內 `/api/v1/callbacks`，`external_egress: false`，不連線任何外部系統或正式 CSIT。

## 離線前置驗證與建置檢查

驗證工具：[tools/km_dev_prep/guard.py](../../../tools/km_dev_prep/guard.py)、[tools/km_dev_prep/validate.py](../../../tools/km_dev_prep/validate.py)、[tests/dev_prep/test_dev_prep.py](../../../tests/dev_prep/test_dev_prep.py)。

- `python3 -B -m tools.km_dev_prep.validate`：`LOCAL_PREP_PASS`（涵蓋 DEV Compose、Secret 契約、合成資料、根目錄 Dockerfile 與 CSIT API／Worker Dockerfile 所有 `COPY/ADD` 輸入及 `.dockerignore` 互動檢查）。
- `python3 -B -W error::ResourceWarning -m unittest discover -s tests/dev_prep -v`：**13 PASS**（含正式 DB／正式 CSIT URL／正式 DSN／Worker 佇列／Port 衝突／通配綁定／external network／GPU 申請／`.dockerignore` 排除等負向阻擋測試與 CSIT Stub handler 測試）。
- 離線 `docker compose config --quiet`：以不存在的 `DOCKER_HOST` socket、獨立 `DOCKER_CONFIG`／`HOME` 與合成 env 驗證退出碼 `0`，未接觸共享 Docker Engine。
- 進入實際 Phase 5 Runtime 前仍需完成：Owner 核准共享 Docker Engine 建置／啟動窗口、Phase 4 正式備份與隔離還原驗收、受控目錄建立 DEV 專用真實 `.env`（0600），以及完成建置後 Smoke／隔離實測。
