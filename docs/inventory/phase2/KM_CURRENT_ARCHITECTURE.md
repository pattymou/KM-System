# KM 現況架構與資料流（去敏角色圖）

盤點時間窗（UTC）：2026-11-30T04:12:38.170022+00:00 至 2026-11-30T04:33:26.258544+00:00。各表各列採用此時間窗；精確採樣時間、原始名稱、路徑、網路與 metadata 在私有證據。判定不代表修復或功能驗收。

證據：P2-RUNTIME、P2-CODE、P2-DB、P2-NET、P2-HANDOFF。圖中使用角色，不含真實主機／IP／Port／DB 名稱／部署路徑。實線表示本次程式、設定與 metadata 已確認的關係，**不表示本次追蹤過新業務事件**；虛線表示外部依賴未實測、尚待查證或未建立的目標。Runtime 現況不是推薦架構。

## 1. 現況系統架構

```mermaid
flowchart TD
  U[使用者] --> I[容器入口與靜態頁面]
  I --> C[KM Control 身分與授權]
  I --> W[正式 KM Web]
  I --> T[既有 TEST Web]
  W --> Q[搜尋與攝入 Worker]
  T --> QT[既有 TEST Worker]
  Q --> D[正式技術資料服務]
  QT --> DT[既有 TEST 技術資料服務]
  C --> M[控制與工作 metadata]
  C -. 身分交換未實測 .-> S[Shared Identity]
  Q -. 模型呼叫未實測 .-> L[外部模型服務邊界]
```

## 2. CSIT × KM 文件處理流程

```mermaid
flowchart LR
  S[CSIT 業務權威] -. 本次未送事件 .-> A[Integration API 身分與契約驗證]
  A --> J[持久工作與冪等識別]
  J --> W[Worker 與 lease]
  W -. 本次未下載 .-> F[CSIT 正式文件]
  F -. Source 定義流程 .-> H[大小與 SHA256 驗證]
  H --> P[解析與切段]
  P --> V[Embedding 與向量]
  P --> G[圖譜與 lineage]
  P --> N[數值與 reference]
  W --> O[Callback Outbox 與 Retry]
  O -. 本次未派送 .-> S
```

## 3. Docker 服務依賴

```mermaid
flowchart TD
  H[主機 nginx] -. 完整入口關係待確認 .-> I[KM 容器 ingress]
  I --> A[Control Auth]
  I --> W[正式與 TEST Web]
  I --> API[Integration API]
  A --> DB[控制 DB]
  API --> DB
  WK[Integration Worker] --> DB
  WK --> ST[Blob 與模型 cache mount]
  WK --> TS[Numeric Store]
  WK --> NG[Graph Store]
  WK --> V[Vector Store]
  W --> CW[Search 與 Ingest Worker]
  CW --> R[Queue 與資料服務]
  PG[DB 管理介面] -. 登入與連線驗收未做 .-> TS
```

## 4. 資料庫與持久化

```mermaid
flowchart LR
  M[控制與工作 metadata] --> PV[PostgreSQL Volume]
  N[Timescale 數值資料] --> TV[Timescale Volume]
  G[Neo4j 圖譜] --> GV[Graph Volume]
  Q[Qdrant 索引] --> QV[Vector Volume]
  B[Blob 與應用資料] --> BV[Volume 或 Bind Mount]
  Q --> S[既有 Snapshot metadata]
  PV -. 跨庫一致性備份未證明 .-> DR[災難備份與隔離還原]
  TV -. 待驗證 .-> DR
  GV -. 待驗證 .-> DR
  QV -. 待驗證 .-> DR
  BV -. 待驗證 .-> DR
```

## 5. 環境邊界

```mermaid
flowchart TD
  WS[Patty 獨立 Workspace 已存在] -. Phase 5 未建立 .-> DEV[未來獨立 KM DEV]
  PROD[現有正式 Runtime 受保護] --> SH[部分共用入口與控制基礎設施]
  TEST[既有 TEST 與實驗服務受保護] --> SH
  CSDEV[CSIT DEV 外部 Owner] -. 需雙方授權 .-> PROD
  CSPROD[CSIT Production 外部 Owner]
  OTHER[同主機非 KM 系統]
  PROD -. 僅記相依邊界 .-> OTHER
```

## 6. 身分驗證與授權

```mermaid
flowchart LR
  U[使用者] --> C[Control Login 入口]
  C -. OIDC 真實登入未驗 .-> ID[Shared Identity]
  ID -. Token 與 Claims .-> V[簽章及 Claims 驗證]
  V --> B[iss 與 sub 本地 binding]
  B --> A[manual approval 與 local grants]
  A --> W[KM Web 與資源授權]
  S[CSIT 服務身分] -. 本次未取得 Token .-> M[API service Token 驗證]
  M --> API[Integration API]
  API --> J[工作與 audit metadata]
```

資料處理箭頭依 Source／Runtime code 與儲存 metadata 建立；Neo4j 資料語義、CSIT 雙方實際 trace、模型 Gateway 流量及角色權限未驗證的部分已明示。未把 Phase 5 或 Phase 7 的目標畫成已完成現況。
