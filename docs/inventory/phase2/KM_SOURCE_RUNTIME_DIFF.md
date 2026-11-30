# KM Source／Runtime 差異盤點

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-GIT、P2-MANIFEST、P2-CODE。判定一律限已列出的檔案／refs／時間窗，不擴張為全系統一致性。

## GitHub、分支與來源

| 項目 | 交接 | 即時／Source 觀測 | 判定 | 風險／階段 |
|---|---|---|---|---|
| PUBLIC／default branch | H1 ¶9、618–671 | PUBLIC；main；129 個遠端 branches 已分頁取得 | MATCH | P1／Phase 3／6 |
| main SHA | 舊文件包含不同年代基線 | `d5712f807786d76d01911d0782e91e26b774a1d7`，與本地 main 相同 | MATCH | Phase 3 |
| main protection | H1：未保護 | branch metadata protected=false；rulesets=[]。Protection detail API 404，細部權限要求仍 UNKNOWN | MATCH（未受保護） | P1／Phase 3／6 |
| Workflow | H1：11 個 active、main 只有 4 檔 | API 11 active、main 4 檔，沒有觸發或修改；只取得近期執行 metadata，未審查全部 logs | MATCH（數量）；UNKNOWN（完整 Gate） | Phase 6 |
| 本地未 Push | H1 ¶660：nginx fdb224b | 當次 GitHub refs 可達性比對：Phase 1 commit 與 fdb224b 兩個 commit 不可由遠端 branches 到達；129 個 tips 均可本地核對 | MATCH | P1／Phase 3 |
| 舊本地主工作樹 | H1：未提交／stash／未推送內容 | 另有舊 repository 與 runtime 來源目錄，工作樹不乾淨；舊 repo cached refs 顯示 61 個本地 commit、5 stash，未刷新其 refs，不等於 61 個即時未 Push | UNKNOWN（舊 refs 時效） | P1／Phase 3 |
| Patty Workspace | Phase 1：乾淨且獨立 Worktree | 開始工作樹乾淨；其他已登錄六個 worktree 開始均乾淨；共用 Git object/ref store，不是 Runtime 隔離 | MATCH | Phase 5 |
| nginx 設定 | H1 ¶660：本機提交較新 | fdb224b 不在 main／129 個遠端 branch 歷史；runtime 與該提交僅換行不同，與 main 不同 | MISMATCH | P1／Phase 3 |

## 程式內容比對方法與結果

先依實際工作目錄識別服務，再對 9 個主要服務的選定程式目錄與 9 個補充服務作 SHA256／Git blob 內容比對。Integration API 的真正工作目錄與基底映像遺留目錄不同；基底目錄另記歷史觀測，沒有冒充現行應用來源。只讀 tar 串流並保存 hash，不儲存程式原文或 Secret。

| 範圍 | 檔案觀測數 | 相同 | raw hash 不同 | 相對 Source 路徑不存在 | 其中僅換行不同 |
|---|---:|---:|---:|---:|---:|
| 9 個主要服務 | 1167 | 918 | 249 | 0 | 10 |
| 9 個補充服務 | 705 | 336 | 364 | 5 | 164 |
| 合計 | 1872 | 1254 | 613 | 5 | 174 |

以上是「container × file」觀測，包含重複檔案，不是唯一檔案數。raw MISMATCH 613 項中 174 項僅換行差異，其餘 439 項內容不同；5 項相對路徑缺檔亦不能當作內容一定未入 Git。

遍歷目前本地 refs 與即時遠端 refs 的可達 Git 物件清單：有 14 個歷史 blob 內容未下載，但其 OID 可由 tree 確認；非 blob metadata 缺件為 0，沒有為此對正式 repository fetch。比對包含 LF／CRLF 兩種內容形式後，選定程式範圍有 **14 個唯一內容**未見於目前可達本地 Git 歷史。這個結論不涵蓋不可達 loose objects、未知 repository 或尚未盤點的程式目錄。

靜態目錄限 HTML／JS／CSS、排除指定備份檔名、單檔大小上限的 257 個資源：43 與 main 同路徑同內容、19 同路徑內容不同、195 在 main 同路徑不存在。其中 **132 個內容**未見於可達本地 Git 歷史。H1 ¶476 的檔案類型／範圍略異，不能把總數差當作檔案被刪除；未版控內容仍存在的風險已重新確認。

## 47 項 manifest 差異

未修改歷史 manifest。來源成因與 Runtime 關係是不同維度，不能為湊成互斥數字而混為一談：

- **來源成因：44 項歷史既有差異＋3 項 Phase 1 合法文件變更＝47。** 47 項都可取得最近 main 變更 commit 作追溯。PROJECT_MEMORY 在 Phase 1 前已不一致，Phase 1 亦有修改，因此主分類仍是歷史既有，並保留 phase1_touched 標記。
- **Runtime 關係：10 項至少有一個已觀測 Runtime 與 Source 不同；6 項在已觀測範圍相符；31 項未涵蓋／無適用 Runtime 證據，標 UNKNOWN。** 這三者合計 47。
- 「正式 Runtime 與 Git 差異」10 項是重疊標記，不另加到 44＋3；「原因尚未確認」保留為 Runtime 31 項 UNKNOWN、以及逐服務漂移原因尚未逐條鑑定，不將它們錯稱已完全解釋。
- Runtime MATCH 僅限實際抽取的目錄及對應檔案，不推導其他服務相同。

| 相對來源路徑 | 主要來源分類 | Phase 1 亦修改 | Runtime 關係 |
|---|---|---|---|
| `.gitignore` | 歷史既有 | 否 | UNKNOWN |
| `AGENTS.md` | Phase 1 文件 | 是 | UNKNOWN |
| `PROJECT_MEMORY.md` | 歷史既有 | 是 | UNKNOWN |
| `README.md` | Phase 1 文件 | 是 | UNKNOWN |
| `config/csit-integration-v1.env.example` | 歷史既有 | 否 | UNKNOWN |
| `config/csit_api_contract.json` | 歷史既有 | 否 | UNKNOWN |
| `config/km_capabilities.json` | 歷史既有 | 否 | UNKNOWN |
| `config/report-ingest.env.example` | 歷史既有 | 否 | UNKNOWN |
| `config/wp01-deployment.env.example` | 歷史既有 | 否 | UNKNOWN |
| `deploy/csit-integration-v1/Dockerfile` | 歷史既有 | 否 | UNKNOWN |
| `deploy/csit-integration-v1/requirements-worker.lock.txt` | 歷史既有 | 否 | UNKNOWN |
| `deploy/csit-integration-v1/requirements-worker.txt` | 歷史既有 | 否 | UNKNOWN |
| `deploy/csit-integration-v1/requirements.lock.txt` | 歷史既有 | 否 | UNKNOWN |
| `deploy/csit-integration-v1/requirements.txt` | 歷史既有 | 否 | UNKNOWN |
| `docs/csit-integration-api-v1-km-dev.md` | 歷史既有 | 否 | UNKNOWN |
| `docs/handoff/PATTY_DEVELOPMENT_HANDOFF.md` | Phase 1 文件 | 是 | UNKNOWN |
| `frontend/chat-v2.html` | 歷史既有 | 否 | UNKNOWN |
| `frontend/login.html` | 歷史既有 | 否 | UNKNOWN |
| `frontend/wifi8/index.html` | 歷史既有 | 否 | UNKNOWN |
| `frontend/wifi8/wifi8.76b8dc6b27e2.css` | 歷史既有 | 否 | UNKNOWN |
| `frontend/wifi8/wifi8.83a3a25928b9.js` | 歷史既有 | 否 | UNKNOWN |
| `pytest.ini` | 歷史既有 | 否 | UNKNOWN |
| `scripts/eval_wifi8_agent.py` | 歷史既有 | 否 | UNKNOWN |
| `scripts/generate_csit_contract.py` | 歷史既有 | 否 | UNKNOWN |
| `src/csit/__init__.py` | 歷史既有 | 否 | MISMATCH |
| `src/csit_integration_v1/api.py` | 歷史既有 | 否 | MATCH |
| `src/csit_integration_v1/auth.py` | 歷史既有 | 否 | MATCH |
| `src/csit_integration_v1/config.py` | 歷史既有 | 否 | MISMATCH |
| `src/csit_integration_v1/pipeline.py` | 歷史既有 | 否 | MATCH |
| `src/csit_integration_v1/repository.py` | 歷史既有 | 否 | MATCH |
| `src/csit_integration_v1/runtime.py` | 歷史既有 | 否 | MISMATCH |
| `src/csit_integration_v1/worker.py` | 歷史既有 | 否 | MATCH |
| `src/csit_integration_v1/writers.py` | 歷史既有 | 否 | MATCH |
| `src/graphrag/__init__.py` | 歷史既有 | 否 | MISMATCH |
| `src/web_api/__init__.py` | 歷史既有 | 否 | MISMATCH |
| `src/web_api/ollama_client.py` | 歷史既有 | 否 | MISMATCH |
| `src/web_api/openai_compatible_client.py` | 歷史既有 | 否 | MISMATCH |
| `src/web_api/tasks.py` | 歷史既有 | 否 | MISMATCH |
| `src/web_api/wifi8_routes.py` | 歷史既有 | 否 | MISMATCH |
| `src/wifi8/agent.py` | 歷史既有 | 否 | MISMATCH |
| `tests/csit_v1/conftest.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/csit_v1/test_inbound_principal_contract.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/csit_v1/test_outbound_provider.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/test_control_auth_api.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/test_openai_compatible_llm.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/test_web_ui_upload_tracking.py` | 歷史既有 | 否 | UNKNOWN |
| `tests/test_wifi8_evaluation.py` | 歷史既有 | 否 | UNKNOWN |

本表全部為 manifest MISMATCH；不以更新 hash 消除問題。對應 hash／最新 main change commit／逐 container 證據保留於 P2-MANIFEST。後續 Phase 3 須以 approved source 與實際 image／runtime／設定鏈做逐項收斂，禁止以 main 整包覆蓋。
