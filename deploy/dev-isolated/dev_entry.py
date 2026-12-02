"""隔離 DEV 導讀與路由；沿用既有 Control Auth 及 Runtime 資料面授權。"""
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

if os.environ.get("KM_ENV") != "dev_isolated" or os.environ.get("KM_INSTANCE_ID") != "dev":
    raise RuntimeError("DEV 專用入口拒絕未識別環境")

# 在載入所有消費者前限定此獨立程序只認得 DEV，不與正式實例共用身分。
from src import instance_isolation
instance_isolation.VALID_INSTANCE_IDS = frozenset({"dev"})
instance_isolation.require_instance_config()
from app.control_main import app as control_app
# 舊 Runtime 重複了 router prefix；直接重用同一個受保護 handler，避免依賴 FastAPI 內部路由表結構。
from src.control_auth_routes import oidc_binding_status
control_app.add_api_route("/api/auth/oidc/binding", oidc_binding_status, methods=["GET"])
from src.control_auth_routes import list_oidc_bindings, approve_oidc_binding, oidc_binding_verify
control_app.add_api_route("/api/auth/admin/oidc-bindings", list_oidc_bindings, methods=["GET"])
control_app.add_api_route("/api/auth/admin/oidc-bindings/{identity_id}/approve", approve_oidc_binding, methods=["POST"])
control_app.add_api_route("/api/auth/oidc/binding/verify", oidc_binding_verify, methods=["POST"])

from app.main import app as data_app
from src.web_api.instance_auth_routes import InstanceAuthMiddleware
if not any(m.cls is InstanceAuthMiddleware for m in data_app.user_middleware):
    raise RuntimeError("來源缺少實例授權中介層，拒絕啟動")

data_app.mount("/", StaticFiles(directory="/app/frontend", html=True), name="dev-frontend")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/_control", control_app)

@app.get("/control-login.html")
def login_page():
    return FileResponse("/app/frontend/control-login.html")

@app.get("/oidc/binding.html")
def oidc_binding_page():
    # 畫面可公開載入，身分綁定操作仍由既有受保護 Control API 驗證。
    return FileResponse("/app/frontend/oidc-binding.html")

@app.get("/")
def index():
    return RedirectResponse("/control-login.html")

if os.getenv("KM_DEV_CSIT_INBOUND_ENABLED") == "true":
    # 沿用正式契約實作，但只使用本隔離 DEV 的設定及專用 metadata DB。
    from km_dev_integration.runtime import application
    app.mount("/integration", application())

from src.web_api.knowledge_boundary import KnowledgeBoundary
app.mount("/", KnowledgeBoundary(data_app))
