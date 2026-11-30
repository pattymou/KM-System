# KM 服務依賴與部署證據矩陣

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

證據：P3-MATRIX、P3-DEPLOY、P3-SOURCE。**39／39 running 與 19／19 stopped 均有逐列記錄**；欄位完整不等於所有值已知或每個服務可重建。下表是公開索引，服務真名及完整依賴／volume／Secret 參照只在私有矩陣。

私有每列包含：service ID／實際服務、角色、source／hash 證據、Git SHA 或 UNKNOWN、image tag／ID／registry digest、候選 build 來源、Compose 路徑與存在性、服務／DB 依賴角色、mount／volume、network、env 鍵與 Secret mount 參照、health metadata、可追溯性、重建證據與阻塞。未將所有同網成員誤當實際依賴；未有 target 證據的依賴保留角色層級及 UNKNOWN。

| ID | 用途分類 | 功能 | 既有 code 觀測數 | 追溯／重建 |
|---|---|---|---:|---|
| S001 | 正式／正式輔助（沿用交接角色） | pgadmin 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S002 | 正式／正式輔助（沿用交接角色） | 工作／搜尋／攝入 | 123 | PARTIAL／UNVERIFIED |
| S003 | 正式／正式輔助（沿用交接角色） | API | 40 | PARTIAL／UNVERIFIED |
| S004 | 正式／正式輔助（沿用交接角色） | 工作／搜尋／攝入 | 109 | PARTIAL／UNVERIFIED |
| S005 | 正式／正式輔助（沿用交接角色） | Web | 135 | PARTIAL／UNVERIFIED |
| S006 | 既有隔離實驗，非新 DEV | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S007 | 既有隔離實驗，非新 DEV | 工作／搜尋／攝入 | 0 | PARTIAL／UNVERIFIED |
| S008 | 既有隔離實驗，非新 DEV | API | 42 | PARTIAL／UNVERIFIED |
| S009 | 既有隔離實驗，非新 DEV | Web | 0 | PARTIAL／UNVERIFIED |
| S010 | 既有隔離實驗，非新 DEV | 輔助服務（角色待確認） | 0 | PARTIAL／UNVERIFIED |
| S011 | 既有隔離實驗，非新 DEV | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S012 | 正式／正式輔助（沿用交接角色） | 工作／搜尋／攝入 | 91 | PARTIAL／UNVERIFIED |
| S013 | 既有 TEST／輔助，非新 DEV | neo4j 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S014 | 既有 TEST／輔助，非新 DEV | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S015 | 正式／正式輔助（沿用交接角色） | 匯出 | 106 | PARTIAL／UNVERIFIED |
| S018 | 既有 TEST／輔助，非新 DEV | 工作／搜尋／攝入 | 200 | PARTIAL／UNVERIFIED |
| S019 | 既有 TEST／輔助，非新 DEV | 工作／搜尋／攝入 | 200 | PARTIAL／UNVERIFIED |
| S020 | 既有 TEST／輔助，非新 DEV | Web | 200 | PARTIAL／UNVERIFIED |
| S021 | 既有 TEST／輔助，非新 DEV | 輔助服務（角色待確認） | 0 | PARTIAL／UNVERIFIED |
| S022 | 既有 TEST／輔助，非新 DEV | 工作／搜尋／攝入 | 0 | PARTIAL／UNVERIFIED |
| S023 | 既有 TEST／輔助，非新 DEV | API | 192 | PARTIAL／UNVERIFIED |
| S024 | 既有 TEST／輔助，非新 DEV | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S025 | 既有 TEST／輔助，非新 DEV | 匯出 | 103 | PARTIAL／UNVERIFIED |
| S028 | 共用入口／身分控制基礎設施 | 身分與授權 | 69 | PARTIAL／UNVERIFIED |
| S029 | 既有 TEST／輔助，非新 DEV | qdrant 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S030 | 既有 TEST／輔助，非新 DEV | redis 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S031 | 既有 TEST／輔助，非新 DEV | 工作／搜尋／攝入 | 5 | PARTIAL／UNVERIFIED |
| S032 | 既有 TEST／輔助，非新 DEV | API | 5 | PARTIAL／UNVERIFIED |
| S033 | 既有 TEST／輔助，非新 DEV | 輔助服務（角色待確認） | 72 | PARTIAL／UNVERIFIED |
| S037 | 既有 TEST／輔助，非新 DEV | 上傳輔助 | 90 | PARTIAL／UNVERIFIED |
| S038 | 正式／正式輔助（沿用交接角色） | 上傳輔助 | 90 | PARTIAL／UNVERIFIED |
| S045 | 共用入口／身分控制基礎設施 | 入口與靜態資源 | 0 | PARTIAL／UNVERIFIED |
| S046 | 正式／正式輔助（沿用交接角色） | qdrant 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S047 | 正式／正式輔助（沿用交接角色） | timescale 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S048 | 正式／正式輔助（沿用交接角色） | neo4j 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S049 | 正式／正式輔助（沿用交接角色） | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S050 | 正式／正式輔助（沿用交接角色） | redis 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S051 | 共用入口／身分控制基礎設施 | postgres 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |
| S057 | 既有 TEST／輔助，非新 DEV | timescale 資料／管理服務 | 0 | PARTIAL／UNVERIFIED |

18 個程式服務取得來源觀測與 package Name／Version；其餘主要為資料／管理／輔助服務，依 image／Compose／mount metadata 追溯，不捏造業務 source SHA。image revision label 只是證據之一，不等於 approved source。矩陣亦保留 registry digest 不可取得、本地 image 與 build recipe 未收斂等問題。

19 個停止容器沿用既有角色、狀態、image／mount／Compose metadata，列為歷史／rollback／測試用途待審。沒有啟動或刪除；不能因 exited 就判定事故，也不能因名稱含 before 就宣稱足以 rollback。

持久化採原 27 個 named volume metadata 及全部 bind 參照對應（含歷史引用），不讀其資料內容或 Secret。Phase 4 可用此矩陣與風險安排備份範圍／責任人；正式／TEST／歷史對象仍需 Owner 核定，禁止跨環境還原或直接複製運行中的 DB 檔當成一致性備份。
