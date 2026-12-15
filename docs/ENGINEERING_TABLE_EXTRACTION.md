# 工程表格證據與增量編譯

既有 Document Intelligence 及 Compile-time RAG 現在保留表格列、欄與實體儲存格位置。`km-tables-1` 是附加擷取版本；`km-compile-1`、`km-property-1` 與既有 Callback DTO 保持相容，沒有資料庫遷移。

## 擷取範圍

- Excel：只展開文件明確宣告的合併範圍，保留 anchor、工作表、儲存格及 number format。簡單 `0.000` 格式保留顯示精度；其他格式保留原值及格式，不猜顯示值。
- PDF：重用現有頁面解析，附加幾何線框表格與頁碼、bbox。只有唯一幾何跨列／欄儲存格可展開；不以空白或相鄰文字猜測合併。
- Word：保留 OOXML part、表格、列、儲存格與明確 gridSpan。無文字的垂直合併 continuation 保持未知，不自行補值。
- CSV 及既有 pipe 表格：保留列欄；不把一般空白分隔的文章當成表格。

欄位角色辨識是共用的 schema 詞彙（測項、值、單位、上下限、判定、條件、機種、版本），不是設備或工程測項清單。任意測項可使用同一份模型；中英文別名只採文件明列的雙語標籤，其他跨語言問題沿用既有 RAG／LLM。

表頭、型號、條件或單位不明時保留 `source_cell_not_measurement` 與 unresolved 原因，不升格為已確認測量值。不同條件及版本不合併；來源記錄的 PASS／FAIL 與依明確上下限計算的結果分開，計算不代表異常原因。單位不換算，沒有觀測時間的技術屬性不寫成 Timescale 時序點。

多頁表格只在明確重複表頭內辨識，頁面間沒有明確連續關係時不跨頁補值。多層表頭只重用宣告合併範圍的上層標籤。無框線 PDF、未標示的多層表頭、多行清單內的逐項對應及未明列翻譯仍需既有分析流程，不能只靠儲存格數量判定工程品質。

## 現有儲存與權限

結構化證據附於既有 normalized artifact、Qdrant chunk annotation 及 source-version graph 的 EngineeringProperty。沒有新增知識資料庫、向量模型或時序 schema。Chunk 只攜帶完整涵蓋的原文證據；跨 chunk 的完整表頭／列尚未涵蓋時不提供確定性快答。

這些資料是索引，不能授權使用者。原始來源及版本仍須走既有中央資格、來源 ACL、撤權及回傳重新驗權；沒有跨使用者正授權快取。模型與引用檢核標準維持原樣。

## 舊文件受控增量處理

`src.csit_integration_v1.incremental_compile.prepare_revision` 每次接受一個明確來源版本、原 normalized artifact、目的目錄及必要授權檢查。讀取前與提交前重新驗權，檢查來源 digest／版本、擷取版本及原 artifact digest。相同輸入產生穩定 revision ID；重試會驗證已存在的 payload digest，原子寫入避免中斷後留下已完成的半份結果。準備結果保留原 compiled 參照，不覆寫原檔、不追加同名生成實體。

可選擇提供同一 digest 的原始檔，對單一非 TestReport 來源重新解析表格；只處理既有文字不足的明確樣本，不重新 Embedding。TestReport 原始檔重新解析必須沿 ReportAdapter，這個通用工具會拒絕替它選擇另一解析路徑。重用已準備修訂前仍重新驗權及確認輸入未改變。

本工具只產生 `PREPARED` 修訂，`published=false`。不更新作用中的知識指標，不呼叫模型／Embedding、三庫 writer 或業務 Callback，沒有排程及全量掃描。既有的 ingestion checkpoint、去重及版本換版規則保持。

**尚未實作三庫舊文件修訂的原子發布與撤回協調**。不能把準備修訂或 Mock writer 的成功當成已安全發布至三庫；在完成此協調及授權驗證之前，既有 DEV 文件仍使用原有效索引。此限制保護原知識，不能以直接重送全部文件替代。

## 驗證分類

共用測試涵蓋任意測項、明列雙語屬性、不同單位與精度、合併／重複表頭、條件隔離、規格判定及引用位置；增量測試涵蓋版本／digest 不符、重試、撤權、中斷與原檔保全。測試資料均為隔離合成資料，不代表真實工程報告驗收。

真實文件、既有 DEV 模擬附件、Mock／合成案例與真人 Session 驗證應分開記錄於受控交付證據。公司原始文件、診斷輸出、部署設定及 Secret 不放入公開 Repository。
