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

@app.get("/")
def index():
    return RedirectResponse("/control-login.html")

app.mount("/", data_app)
