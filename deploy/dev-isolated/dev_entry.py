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
# 舊 Runtime 的 binding decorator 重複了 router prefix；只補 canonical alias，沿用原受保護 handler。
if not any(getattr(r, "path", "") == "/api/auth/oidc/binding" for r in control_app.routes):
    binding_handlers = [r.endpoint for r in control_app.routes if getattr(r, "name", "") == "oidc_binding_status"]
    if len(binding_handlers) != 1:
        raise RuntimeError("無法唯一識別受保護 binding handler")
    control_app.add_api_route("/api/auth/oidc/binding", binding_handlers[0], methods=["GET"])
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

app.mount("/", data_app)
