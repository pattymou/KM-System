# KM Phase 5 獨立 DEV 本地前置準備（去敏）

紀錄日期：2026-11-30（Asia/Taipei）。證據 ID：`P4-CLOSEOUT-P5PREP`。上位規範：[權威治理規範](../../governance/KM_DEVELOPMENT_GOVERNANCE.md) 與 [固定接手階段](../../governance/KM_HANDOVER_ROADMAP.md)。

**分開判定：**
- **Phase 5 本地準備：PASS**（獨立 Compose 候選、隔離命名契約、DEV Secret 契約、Port 衝突檢查、資源預算、合成測試資料、離線 CSIT Stub、安全阻擋 Gate 及離線靜態驗證均完成）。
- **Phase 5 僅合成資料 Runtime：Ready（2026-12-01）**。已實際建置八服務，登入／Smoke／合成資料／Stub／正式 egress 阻擋與來源對帳通過；正式資料還原與正式部署不在本次核准內。下方 2026-11-30 的候選及未啟動敘述保留為歷史紀錄，實際配置與限制以文末最新驗收為準。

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

## 2026-11-30 APP-07 前置 Gate 核對與 SSH Tunnel 存取規劃

- **嚴守安全 Gate（不繞過前置）**：Owner 已核准在 **APP-03／APP-05／APP-06 必要前置條件滿足後**建立 `km-dev-isolated`，並明示前置未滿足時繼續完成安全準備、不得繞過 Gate。因目前：
  1. **APP-03**：正式核心首次備份尚待 Owner 離線提供 Ed25519 簽章公鑰／核准檔、KM 專用 age 收件人與最小權限 `PGSERVICEFILE`（`BLOCKED`）。
  2. **APP-05**：`km-restore-iso` 已以四大真實資料庫引擎通過合成資料隔離還原實測，但**正式資料實際還原**須待 APP-03 備份完成後執行（`UNVERIFIED`）。
  3. **APP-06**：來源技術安全審查與 Private Repository 遷移評估已完成，但業務差異取捨與 Private Repo 歸屬仍待 Owner 拍板。
  - 故本次**不提前建置或啟動 `km-dev-isolated` 容器**，維持 **Phase 5 本地準備 PASS**、**Phase 5 Runtime 實作 BLOCKED（前置 Gate 未齊）**、**KM DEV Not Ready**。
- **本次已完成之 APP-07 安全準備項目**：
  - 實際 Build Context 靜態驗證（根目錄 `Dockerfile` 5 筆輸入、CSIT API 12 筆輸入、CSIT Worker 4 筆輸入與 `.dockerignore` 互動全數 PASS；4 個基礎 DB 映像本地皆已快取）。
  - 39 個正式容器 Before／After 指紋保全、Port 衝突即時確認（`28080`／`28765` 無佔用）、主機資源餘裕重驗（1.1 TB Disk 遠大於 20 GiB 預算、~80.5 GiB RAM 遠大於 10 GiB 預算、0 GPU）。
  - 離線 CSIT Stub 已通過真實本機 loopback HTTP 往返單元測試（14 項 DEV 前置測試全 PASS），無需啟動共享容器。
- **未來驗收通過後之核定存取方式（不開外部 Port、不動正式 Nginx）**：
  - 僅透過受控 SSH Local Port Forwarding 存取 DEV Web 與 CSIT Stub：
    ```bash
    ssh -N -L 28080:127.0.0.1:28080 -L 28765:127.0.0.1:28765 <授權帳號>@<受控主機位址>
    ```
  - 預定 DEV 網頁入口：`http://127.0.0.1:28080/health` 與 `http://127.0.0.1:28080/chat-v2.html`（僅於實際完成 Phase 5 Runtime 建置、啟動、隔離與 Smoke 驗收後啟用）。

## 2026-12-01 實際獨立 DEV 驗收（目前有效）

Owner 已明確核准 Phase 4／5 並行，僅合成資料的 DEV 不再受 APP-03 正式備份／正式資料還原阻擋。**Phase 5 合成資料 DEV：PASS／Ready；使用正式資料的還原環境：Not Ready；正式 KM 部署：未核准。** 先前 Not Ready／未啟動為歷史紀錄，以本節實測為準。沒有將 Phase 4 改成 PASS。

| 項目 | 實測結果／限制 |
|---|---|
| Build Context／來源 | 本地 Build 成功；從既有本地 image 只取 Python 依賴，乾淨 base 不帶 /app 或資料；受控來源包採 Phase 3 已保全 Runtime 來源，其 Web SHA 符合既有證據，不以缺實例中介層的 main 舊基線替代 |
| 登入及實例隔離 | 沿用 Control Auth／entry session／grant 驗證；獨立 DEV 簽章與帳號，程序僅接受 dev 實例；匿名資料頁及 me 為 401，瀏覽器登入／選擇 DEV／me 200／登出後 401 通過 |
| 執行身分及控制資料 | DEV 專用認證；Control Auth 使用自身 app volume 內獨立 SQLite，另有獨立 PG 控制測試庫；不是接入正式 km_control，也不是證明已完成正式 PostgreSQL 控制資料遷移 |
| Runtime／Health | 八個 DEV 容器已啟動；兩個 opt-in Worker 未啟動；資料服務不發布 Port。Web HTTPS 28080、Stub HTTP 28765 僅綁 127.0.0.1 |
| 網路 | DB／Redis 僅 internal＋isolated gateway 網路；Web／Stub 另接入口網路以發布 Port，但固定 namespace guard 僅放行核定 DEV 服務 IP 與既有連線回應，其他 IPv4／IPv6 egress DROP；應用 PID 1 的 NET_ADMIN 已移除，無 Docker socket／正式掛載／GPU |
| 正式連線阻擋 | Web／Stub 對四個正式 DB 目標及正式主入口的五項 TCP 實測均阻擋；沒有 DB／HTTP 登入或寫入。未以外部掃描取代隔離驗收；CSIT 僅指向 Stub，其他目標受相同預設 DROP |
| 合成資料 | 獨立 PG 控制／報告、Timescale extension／hypertable／數值、Qdrant 無 Key 401／向量查詢、Neo4j 節點／關係、Redis namespace 均通過；沒有複製正式 DB 或原件 |
| CSIT Stub | 修正既有 fixture 掛載與預設路徑不一致；下載未授權 401、已授權合成文件 200／synthetic 標記、callback 202 通過，不連正式 CSIT |
| 網頁 | 現有 Node Playwright／Firefox 執行 Webwright 工作契約，真實表單登入／重新導向／畫面／登出測試與三張截圖；0 page error、0 failed request。頁面既有展示資料不是正式查詢結果 |
| 資源 | 全配置含未啟動 Worker 合計 6 CPU／10 GiB；目前八服務上限 5.25 CPU／8.5 GiB，GPU 0；20 GiB 初期磁碟預算與餘裕檢查通過，未建立檔案系統硬配額 |
| Runtime SHA | image revision 與當次本地部署 Commit、container image ID、來源包 SHA manifest 逐一對帳；Runtime 來源保全基準另留 SHA，不把私有來源包偽稱全來自公開 main |
| 正式保護 | 原有 58 個 KM 容器識別／image／state／啟動時間／重啟數前後核對；本次只建立／重建 DEV 專用資源，不改正式、既有 Test 或其他系統 |

Ready 僅限合成資料、已驗證登入／資料服務／Stub 的隔離開發範圍；LLM／GPU／正式 Gateway 刻意不接入，Worker 不啟動，真實文件攝入、完整業務回歸、CSIT E2E 與正式部署不是此次 PASS 範圍。來源包與必要證據保持受控本地，不上傳 PUBLIC Repository。單元測試最終為 recovery 67＋dev_prep 18，合計 85 PASS；實機流程另留私有證據，不混加為單元測試數。

使用既有 SSH 授權連到核定主機：

```bash
ssh -N -L 28080:127.0.0.1:28080 -L 28765:127.0.0.1:28765 <授權帳號>@<受控主機位址>
```

DEV 登入頁 `https://127.0.0.1:28080/control-login.html`，登入後進 `https://127.0.0.1:28080/chat-v2.html`；Stub health 為 `http://127.0.0.1:28765/health`。Web 使用 DEV 專用 self-signed 憑證，瀏覽器可能顯示憑證提示；沒有降低 Secure Cookie 或正式 TLS 要求。DEV 登入資料僅存 Git 外 0600 檔，實際位置在受控交付回報，不公開密碼。

網路選型依 [Docker Bridge 官方規範](https://docs.docker.com/engine/network/drivers/bridge/) 並以本機實測裁定；isolated 資料網路不能直接承擔入口發布，因此另加只受理入口的 DEV namespace guard，不修改主機 Firewall 或既有容器。後續容器 IP 變更須透過 Compose 受控重建 Web／Stub 重新解析白名單並重驗，不永久設定 Container IP。

## 2026-12-01 獨立 Tailscale 私有 HTTPS 入口（目前有效）

**伺服器側私有 HTTPS 已啟動；ATP／Owner 端依本次決議自行驗收，尚未標 PASS。** Owner 明確暫不啟用 Tailscale Serve，不新增 Windows 遠端權限；Serve 等待行程已取消，設定仍為空，沒有啟用 Funnel／修改 Tailnet ACL、DNS 或既有 Firewall。

獨立 `deploy/dev-isolated/ingress/` 使用既有有效 KM 憑證，只將 HTTPS 28443 綁既有 Tailscale IPv4；HTTP 28081 僅 loopback 健康檢查。網域／憑證路徑及 IP 皆為私有參數，不提交公開 Git。既有 nginx 不動、資料層／Stub 不加 Port；0.15 CPU／96 MiB 仍在目前 DEV 餘裕內。只為固定登入 callback 更新 DEV Web 的公開 origin 並重載該容器，映像／資料服務未重建。

前端與代理上游皆驗 TLS；上游釘選 DEV 公開憑證及 localhost identity，不使用 insecure bypass。既有 KM 憑證目錄唯讀掛載，代理內只針對自身 nginx 監看憑證輪替並驗設定後 reload，不操作正式 nginx。namespace guard 僅放行 DEV Web，正式五目標與 Stub 連線阻擋，主程序無 NET_ADMIN。保留 Control Auth、DEV 身分、Secure／HttpOnly Cookie，新增 no-store 防止 Chromium 登出後從快取顯示舊頁；API 仍維持未授權 401。

既有憑證網域的公共 DNS 指向公開 IP，不能把 IP 網址當作有效憑證名稱。最小權限使用方式為：以已安裝 Edge／Chrome 的**獨立使用者設定與桌面捷徑**，只將該憑證名稱映射至既有 Tailscale IP；不改系統 hosts／DNS、不匯入 CA、不關閉憑證驗證、不安裝工具、不需管理者或每次 SSH Tunnel。通用輔助檔 [new-browser-shortcut.ps1](../../../deploy/dev-isolated/ingress/new-browser-shortcut.ps1) 會先測既有 Tailscale TCP 路徑，沒有路徑就明確停止，不建立路由／Firewall。Windows 腳本尚未於 ATP 實跑，勿冒稱已驗證；可由 Owner 在內建 PowerShell 互動建立等效捷徑，不要求變更腳本執行政策。

伺服器驗證：嚴格 curl 憑證鏈／hostname、實際連至 Tailscale IP 的 Chromium（ignoreHTTPSErrors=false）、固定網域登入→callback→DEV me→登出後 401、page error 0、非預期 failed request 0（導頁取消另列）；以相同 host-resolver-rules 測試 Owner 捷徑的解析方式，不是 ATP 跨機結果。另有 26 項 DEV／入口測試、nginx -t、Port 綁定／來源 SHA／容器指紋紀錄。原 DEV Web 程式 SHA 沿用合成資料 Runtime 基準；入口 image revision 對應本次提交，兩者不混稱。

實際網址與一次性捷徑參數在受控交付回報。若 ATP 已具既有 Tailnet 路徑，之後直接點桌面捷徑開固定 HTTPS；若沒有，服務端不能在不擴權的條件下替 ATP 建立路徑，需 Owner 確認／登入既有 Tailscale，不能猜測已可達。沒有要求新遠端權限或安裝工具，亦未修改公司公共 DNS／正式服務。登入帳號及密碼沿用既有 DEV，密碼只留原 0600 私有檔。

## 2026-12-01 Phase 6 DEV Ready 流程（實際驗收 PASS）

Owner 回報 Windows 專用捷徑已完成；沿用既有固定私有 HTTPS、帳密、SQLite／資料庫、網路與 Volume。共用 `tools.km_dev_ready` 已實際完成 120 項測試（67 recovery＋26 dev_prep＋27 dev_ready）、Build／安全 Gate／本地 Commit／DEV 部署／Health／真實表單登入與登出／Commit–image–Runtime manifest–API SHA 對帳。首輪 Commit `c08645732ec0b478037adbcb7722a8b601fd2f1c`；包含本段之最終 Commit 也必須同流程部署後才回報 Ready，精確對帳留受控 result.json。

專用故障映像實際啟動並以 exit 78 結束，流程驗得健康失敗後自動回復可用映像／凍結設定，重驗 Health、嚴格 HTTPS／登入／登出、來源 SHA、資料與隔離，Rollback PASS。單一部署鎖／錯誤環境／來源漂移／私有來源衝突／回復失敗等拒絕路徑另有單元測試。journal 供中斷後 recover，不宣稱斷電即時復原；映像回復不涉及 DB 降版或資料還原，migration_mode=none。

只更新 Web／入口，不重建資料層與 Stub；65 個受保護容器指紋、既有帳密／環境設定雜湊、合成資料狀態一致。保留 6 CPU／10 GiB 整體配置預算、GPU 0／Worker 0、內部 DB 不發布 Port；5 正式目標 TCP 阻擋實測通過，不登入或寫入正式 DB。瀏覽器經原 Tailnet 專用解析方式，嚴格驗憑證、TLS 1.3、匿名 401、登入 200、Secure／HttpOnly Cookie、登出後 401；0 page error／0 非預期 failed request，導頁取消另列，已目視確認三個狀態截圖。本次不是新執行 ATP 遠端測試，也不冒稱完整業務或 CSIT E2E 已通過。

Phase 6 PASS／KM DEV Ready 限合成資料隔離 DEV；Phase 4 正式備份仍 PARTIAL／DR UNVERIFIED，不阻擋本流程。私有來源基準及 source manifest 保留 Git 外，依賴或私有業務來源衝突須先審查；Secret 未提交，無 Push／Merge／正式環境修改。所有 Agent 依共用治理與測試發布政策接續，不進 Phase 7。
