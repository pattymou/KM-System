# KM Git／Runtime 來源對帳

紀錄時間：2026-11-30T06:16:28.732364+00:00（UTC）。沿用並驗證 Phase 2 與收尾證據，未重做完整盤點。公開版只含抽象角色與去敏摘要；來源內容／實際名稱、路徑、image、network、volume 與 Secret 參照僅在受控私有索引。

證據：P3-RECON、P3-SOURCE。原 18 服務、1872 個 container×file 觀測不重跑；必要讀取只用於補保全。原始維度仍為 1254 同 hash、613 raw 不同（其中 174 僅換行）、5 個相對來源路徑不存在。

## 九類規則與統計

| 類別 | 計數／範圍 | 處理方式 |
|---|---|---|
| 1 完全一致 | 1254 程式觀測 | 參照已存在 Git 內容；不據此宣稱整個 image／部署一致 |
| 2 僅格式或換行 | 174 程式觀測，已確認為 LF／CRLF | 保留原 bytes 與 hash，不修改 Runtime；其他格式差異不推測為無害 |
| 3 可由 Git Commit 解釋 | 415 程式觀測 | Git blob → tree／commit 逐項確認；歷史提交有時是刪除點，需核對父 tree 中物件，不能只看 log 標題 |
| 4 Runtime 存在、Git 缺少該內容 | 27 程式觀測、14 個唯一內容 | 在目前可達歷史及 LF／CRLF 比對範圍未見；私有保全或敏感阻擋，未自動納入 PUBLIC |
| 5 Git 存在、Runtime 清單未見 | 1512 個反向「服務×檔名」觀測 | 只限選定 src／app／package 範圍；不等於每個 image 都應部署這些檔，期望內容仍需 build contract 對帳 |
| 6 Build／部署產物 | 沿用 8 筆 pyc metadata，另有雜湊命名靜態資源候選 | pyc 非可維護來源，沒有拿它代替原始碼；雜湊檔名不能單獨證明 build provenance，未證明的生成來源仍 UNKNOWN |
| 7 正式環境專屬設定 | nginx 三版本、四組私有候選與名稱／掛載／network 契約 | 設定值只留受控私有區；正式 env／Secret 值不保全，以受控參照及 UNKNOWN 保留缺口 |
| 8 敏感或不宜公開 | 14 程式觀測、3 唯一內容疑似敏感；15 個部署來源觀測被排除；所有 raw Runtime 來源均尚未獲准公開 | 疑似檔停止複製，只記 hash／類型；其餘私有來源仍需人工公開審查，不表示已通過全面安全 Gate |
| 9 原因仍未知 | 2 程式觀測，其他部署語義／build 缺件另列 | 不為消除 UNKNOWN 而讀疑似 Secret 或虛構對應 commit |

互斥的「程式來源關係」只使用類 1／2／3／4／9，合計 **1872**。類 5 是反向存在性，類 6／7 是其他資源，類 8 是可重疊安全標記，**不能把九列相加當檔案總數**。原始 5 個相對路徑缺檔也可能在 Git 其他路徑有同內容，因此不可直接全部當作「未納入 Git」。

## 重要差異與候選決策

| 功能範圍 | 可追溯資料 | 影響及建議 |
|---|---|---|
| Web 入口／身分與授權 | 來源路徑、雙側 hash、Git 版本、服務 ID 與保全位置 | 先審查登入 middleware／路由／權限變化，不用 main 整包覆蓋 |
| Integration／Worker | 契約、pipeline、repository 與設備分析版本的逐檔資料 | API／worker 版本不一致不以 health 判正確；保留兩側，候選對齊待業務 review |
| 數值／搜尋／前端 | 原始碼與靜態清單、引用與 Git blob 證據 | source／bundle／部署版本分開，未知 build chain 不直接重建 |
| nginx fdb224b | main、歷史 commit、實際檔案 hash；正規化換行後 Runtime 與歷史版本一致 | 這是環境設定與路由差異，不是缺少 Git 本地來源；仍未推送／合併，不直接公開正式設定 |

257 個靜態資源的原始比對仍為 43 同路徑相同、19 同路徑不同、195 相對路徑未見；132 個內容未見可達 Git 歷史。全部已私有保全，不把雜湊檔名或現行網站內容當成可公開／正確版本。

## 歷史 manifest

47 項 MISMATCH 原證據及分類完全保留：44 歷史既有＋3 Phase 1 文件；Runtime 關係 10 不同／6 在範圍內相符／31 UNKNOWN。後續文件 commit 不回寫這份歷史快照或將它假稱為目前全 Repo verifier。新的候選 ledger／索引是獨立檔，不覆蓋歷史 manifest；執行舊 verifier 不能預期 PASS。

每項私有對帳列都有 path、runtime／source SHA256、blob OID、證明版本或 UNKNOWN、影響功能、安全狀態、建議及候選是否待審。Git 對應證明來源可解釋，不代表該變更已經 Owner／產品驗收。
