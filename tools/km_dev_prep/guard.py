"""KM DEV 隔離環境安全 Guard 與離線靜態驗證核心。

本模組僅提供離線靜態檢查、設定安全 Gate 與資源預算檢查，
不連線任何真實資料庫、不呼叫共享 Docker Engine、不啟動任何容器。
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import yaml

FORBIDDEN_FORMAL_DB_NAMES = frozenset(
    {
        "km_control",
        "kb_reports",
        "kb_reports_da40",
        "kb_timeseries",
        "kb_timeseries_da40",
        "km_csit_test",
        "km_acl_test",
    }
)

FORBIDDEN_FORMAL_PREFIXES = (
    "kb-",
    "km-da40",
    "km-control-3030",
    "km-csit-integration",
    "km-csit-v1-dev",
    "km-export-",
    "km-dev-upload-",
    "knowledge-base_",
    "km-test_",
    "km-control-private",
    "planes_default",
)

ALLOWED_STUB_HOSTS = frozenset({"csit_stub", "dev_csit_stub", "127.0.0.1", "localhost"})

# 2026-11-30 主機實測既有監聽 TCP 埠（去敏摘要，用於 DEV 衝突阻擋）
KNOWN_HOST_OCCUPIED_PORTS = frozenset(
    {
        22,
        53,
        80,
        443,
        444,
        631,
        3000,
        3030,
        3389,
        3390,
        5050,
        5432,
        6333,
        6334,
        6335,
        6336,
        6379,
        7070,
        7446,
        8000,
        8001,
        8002,
        8081,
        8766,
        8798,
        8800,
        11000,
        11434,
        17474,
        17687,
        18080,
        18181,
        18789,
        18791,
    }
)

DEV_REQUIRED_PROJECT_NAME = "km-dev-isolated"
DEV_REQUIRED_NETWORK_PREFIX = "km_dev_iso_"
DEV_REQUIRED_VOLUME_PREFIX = "km_dev_iso_"
DEV_REQUIRED_DB_PREFIX = "km_dev_iso_"
DEV_ALLOWED_PORT_MIN = 28000
DEV_ALLOWED_PORT_MAX = 28999

# 預設單機安全資源預算（對齊 20 CPU / 128 GiB Unified Memory / GPU 94% 佔用現況）
DEFAULT_MAX_DEV_CPUS = 6.0
DEFAULT_MAX_DEV_MEM_GIB = 12.0


@dataclass
class GuardResult:
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def _parse_mem_bytes(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    s = str(value).strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmgt]?i?b?)?", s)
    if not m:
        raise ValueError(f"無法解析記憶體限制: {value}")
    num = float(m.group(1))
    unit = (m.group(2) or "b").lower()
    factors = {
        "b": 1,
        "k": 1024,
        "kb": 1000,
        "kib": 1024,
        "m": 1024**2,
        "mb": 1000**2,
        "mib": 1024**2,
        "g": 1024**3,
        "gb": 1000**3,
        "gib": 1024**3,
        "t": 1024**4,
        "tb": 1000**4,
        "tib": 1024**4,
    }
    if unit not in factors:
        raise ValueError(f"不支援的記憶體單位: {value}")
    return int(num * factors[unit])


def _contains_forbidden_formal_ref(text: str) -> bool:
    low = text.lower()
    for pref in FORBIDDEN_FORMAL_PREFIXES:
        if pref in low:
            return True
    return False


def parse_env_contract(env_path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def validate_env_contract(
    env: dict[str, str],
    *,
    require_real_secrets: bool = False,
) -> GuardResult:
    """驗證 DEV 環境變數契約：阻擋正式資料庫、正式 CSIT、正式 Worker 與明文洩漏。"""
    errors: list[str] = []
    warnings: list[str] = []

    if env.get("KM_ENV") != "dev_isolated":
        errors.append("KM_ENV 必須為 dev_isolated")

    if env.get("KM_BLOCK_PRODUCTION_TARGETS", "").lower() != "true":
        errors.append("KM_BLOCK_PRODUCTION_TARGETS 必須為 true")

    if env.get("KM_CSIT_ENABLED", "").lower() != "false":
        errors.append("KM_CSIT_ENABLED 在 DEV 預設必須為 false")

    if env.get("KM_CSIT_CALLBACK_ENABLED", "").lower() != "false":
        errors.append("KM_CSIT_CALLBACK_ENABLED 在 DEV 預設必須為 false")

    if env.get("KM_CSIT_REAL_MODE", "false").lower() != "false":
        errors.append("KM_CSIT_REAL_MODE 在 DEV 禁止啟用（必須為 false）")

    if env.get("KM_WORKER_CONSUME_FORMAL_QUEUE", "false").lower() != "false":
        errors.append("KM_WORKER_CONSUME_FORMAL_QUEUE 必須為 false")

    # 檢查所有 DB 名稱
    for key in (
        "KM_DEV_CONTROL_DB",
        "KM_DEV_REPORTS_DB",
        "KM_DEV_TIMESCALE_DB",
    ):
        val = env.get(key, "")
        if not val:
            errors.append(f"缺少必要資料庫變數: {key}")
            continue
        if val.lower() in FORBIDDEN_FORMAL_DB_NAMES:
            errors.append(f"{key} 禁止使用正式資料庫名稱: {val}")
        if not val.startswith(DEV_REQUIRED_DB_PREFIX):
            errors.append(f"{key} 必須以前綴 {DEV_REQUIRED_DB_PREFIX} 命名，目前為: {val}")

    # 檢查所有 URL / DSN 不得指向正式主機或外部 CSIT
    url_keys = (
        "KM_CSIT_BASE_URL",
        "KM_DEV_DATABASE_URL",
        "KM_DEV_TIMESCALE_URL",
        "KM_DEV_QDRANT_URL",
        "KM_DEV_NEO4J_URI",
        "KM_DEV_REDIS_URL",
    )
    for key in url_keys:
        val = env.get(key, "")
        if not val:
            errors.append(f"缺少必要端點變數: {key}")
            continue
        if _contains_forbidden_formal_ref(val):
            errors.append(f"{key} 包含禁止的正式資源參照")
        parsed = urlparse(val)
        host = (parsed.hostname or "").lower()
        if key == "KM_CSIT_BASE_URL":
            if host not in ALLOWED_STUB_HOSTS:
                errors.append(
                    f"KM_CSIT_BASE_URL 僅允許指向離線 Stub ({sorted(ALLOWED_STUB_HOSTS)})，拒絕: {host or val}"
                )
        else:
            if not host or (
                not host.startswith("dev_")
                and not host.startswith("km_dev_iso_")
                and host not in ("127.0.0.1", "localhost")
            ):
                errors.append(f"{key} 必須指向隔離 DEV 服務主機名，拒絕: {host or val}")
            # 檢查 DSN 路徑是否誤指正式 DB
            db_path = (parsed.path or "").lstrip("/").split("/")[0].lower()
            if db_path in FORBIDDEN_FORMAL_DB_NAMES:
                errors.append(f"{key} 禁止連線正式資料庫: {db_path}")

    # Secret 契約檢查
    secret_keys = (
        "KM_DEV_POSTGRES_PASSWORD",
        "KM_DEV_NEO4J_PASSWORD",
        "KM_DEV_QDRANT_API_KEY",
        "KM_DEV_SESSION_SECRET",
        "KM_DEV_CSIT_STUB_TOKEN",
    )
    for key in secret_keys:
        val = env.get(key, "")
        if not val:
            errors.append(f"缺少 DEV Secret 契約欄位: {key}")
            continue
        is_placeholder = val.startswith("REPLACE_WITH_DEV_ONLY_")
        if require_real_secrets and is_placeholder:
            errors.append(f"執行期禁止未替換占位符: {key}")
        if not require_real_secrets and not is_placeholder:
            errors.append(f"公開範例檔 {key} 必須使用 REPLACE_WITH_DEV_ONLY_* 占位符")

    return GuardResult(
        passed=not errors,
        errors=errors,
        warnings=warnings,
        summary={"checked_env_keys": len(env), "require_real_secrets": require_real_secrets},
    )


def validate_dev_compose(
    compose_path: Path,
    *,
    occupied_ports: Iterable[int] = KNOWN_HOST_OCCUPIED_PORTS,
    max_cpus: float = DEFAULT_MAX_DEV_CPUS,
    max_mem_gib: float = DEFAULT_MAX_DEV_MEM_GIB,
    runtime_authorized: bool = False,
) -> GuardResult:
    """離線靜態驗證 KM DEV 候選 Compose：隔離、Port 衝突、Worker Gate 與資源預算。"""
    errors: list[str] = []
    warnings: list[str] = []
    occupied = set(occupied_ports)

    doc = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return GuardResult(passed=False, errors=["Compose 檔案不是有效 YAML mapping"])

    proj_name = doc.get("name")
    if proj_name != DEV_REQUIRED_PROJECT_NAME:
        errors.append(f"Compose project name 必須為 {DEV_REQUIRED_PROJECT_NAME}，目前為: {proj_name}")

    guard_meta = doc.get("x-km-dev-guard")
    if not isinstance(guard_meta, dict) or guard_meta.get("runtime_launch_authorized") is not runtime_authorized:
        errors.append("x-km-dev-guard.runtime_launch_authorized 必須與本次 Owner runtime_authorized 核准一致")

    # 檢查 networks
    networks = doc.get("networks") or {}
    if not networks:
        errors.append("必須宣告獨立 networks")
    has_internal_net = False
    for net_name, net_cfg in networks.items():
        if not str(net_name).startswith(DEV_REQUIRED_NETWORK_PREFIX):
            errors.append(f"Network {net_name} 必須以前綴 {DEV_REQUIRED_NETWORK_PREFIX} 命名")
        if _contains_forbidden_formal_ref(str(net_name)):
            errors.append(f"Network {net_name} 禁止參照正式網路")
        if isinstance(net_cfg, dict):
            if net_cfg.get("external") is True:
                errors.append(f"Network {net_name} 禁止使用 external: true（必須獨立建立）")
            if net_cfg.get("internal") is True:
                has_internal_net = True
    if runtime_authorized:
        for name, cfg in networks.items():
            if name == "km_dev_iso_edge":
                continue
            if not isinstance(cfg, dict) or cfg.get("internal") is not True or (cfg.get("driver_opts") or {}).get("com.docker.network.bridge.gateway_mode_ipv4") != "isolated":
                errors.append("Runtime 資料網路必須 internal 且 gateway_mode_ipv4=isolated")
        for name, svc in (doc.get("services") or {}).items():
            if "km_dev_iso_edge" not in svc.get("networks", []):
                continue
            guarded = name in {"dev_web", "dev_csit_stub"} and svc.get("read_only") is True and "ALL" in svc.get("cap_drop", []) and {"NET_ADMIN", "SETPCAP"}.issubset(set(svc.get("cap_add", [])))
            if not guarded:
                errors.append(f"Service {name} 的入口網路必須使用只讀 namespace guard 並在啟動時移除 NET_ADMIN")
    if not has_internal_net:
        errors.append("必須至少包含一個 internal: true 的資料層隔離網路（阻擋對外 egress）")

    # 檢查 volumes
    volumes = doc.get("volumes") or {}
    if not volumes:
        errors.append("必須宣告獨立 volumes")
    for vol_name, vol_cfg in volumes.items():
        if not str(vol_name).startswith(DEV_REQUIRED_VOLUME_PREFIX):
            errors.append(f"Volume {vol_name} 必須以前綴 {DEV_REQUIRED_VOLUME_PREFIX} 命名")
        if _contains_forbidden_formal_ref(str(vol_name)):
            errors.append(f"Volume {vol_name} 禁止參照正式 Volume")
        if isinstance(vol_cfg, dict) and vol_cfg.get("external") is True:
            errors.append(f"Volume {vol_name} 禁止使用 external: true（必須獨立建立）")

    # 檢查 services
    services = doc.get("services") or {}
    if not services:
        errors.append("Compose 缺少 services 定義")

    total_cpus = 0.0
    total_mem_bytes = 0
    published_ports: list[int] = []
    worker_services: list[str] = []

    for svc_name, svc in services.items():
        if not isinstance(svc, dict):
            continue
        if _contains_forbidden_formal_ref(str(svc_name)):
            errors.append(f"Service 名稱禁止參照正式命名: {svc_name}")

        approved_dev_alias = svc_name == "dev_web" and svc.get("extra_hosts") in (
            ["${KM_DEV_IDP_HOST_MAPPING:-dev_idp_unused:127.0.0.1}"],
            ["${KM_DEV_IDP_HOST_MAPPING:-dev_idp_unused:127.0.0.1}","${KM_DEV_LLM_HOST_MAPPING:-dev_llm_unused:127.0.0.1}"],
            ["${KM_DEV_IDP_HOST_MAPPING:-dev_idp_unused:127.0.0.1}","${KM_DEV_CSIT_HOST_MAPPING:-dev_csit_unused:127.0.0.1}","${KM_DEV_LLM_HOST_MAPPING:-dev_llm_unused:127.0.0.1}"],
        )
        if svc.get("privileged") or svc.get("network_mode") or svc.get("devices") or (svc.get("extra_hosts") and not approved_dev_alias):
            errors.append(f"Service {svc_name} 禁止特權、host network、裝置與主機路由別名")
        cname = str(svc.get("container_name") or "")
        if cname:
            if not cname.startswith("km-dev-iso-"):
                errors.append(f"Service {svc_name} 的 container_name 必須以 km-dev-iso- 開頭: {cname}")
            if _contains_forbidden_formal_ref(cname):
                errors.append(f"Service {svc_name} 的 container_name 禁止與正式重疊: {cname}")

        # 檢查所有服務在 Phase 5 Runtime 未核准前皆受 profiles 保護
        profiles = svc.get("profiles") or []
        if not profiles:
            errors.append(f"Service {svc_name} 必須宣告 profiles 防止未核准預設啟動")

        # Worker 安全 Gate
        is_worker = any(tok in svc_name.lower() for tok in ("worker", "celery", "beat"))
        if is_worker:
            worker_services.append(svc_name)
            if "dev-workers-opt-in" not in profiles:
                errors.append(f"Worker 服務 {svc_name} 必須限定於 dev-workers-opt-in profile，防止預設消費佇列")

        # GPU 禁止分配（保護主機 GB10 94% GPU 負載）
        deploy = svc.get("deploy") or {}
        reservations = (deploy.get("resources") or {}).get("reservations") or {}
        if reservations.get("devices"):
            errors.append(f"Service {svc_name} 禁止在 DEV 預算中申請 GPU 裝置")

        # 資源預算統計
        limits = (deploy.get("resources") or {}).get("limits") or {}
        cpus_raw = svc.get("cpus", limits.get("cpus"))
        mem_raw = svc.get("mem_limit", limits.get("memory"))
        if cpus_raw is None or mem_raw is None:
            errors.append(f"Service {svc_name} 必須明確設定 CPU 與記憶體上限（mem_limit/cpus）")
        else:
            total_cpus += float(cpus_raw)
            total_mem_bytes += _parse_mem_bytes(mem_raw)

        # Port 發布與衝突檢查
        for port_entry in svc.get("ports") or []:
            ps = str(port_entry)
            # 僅允許 127.0.0.1:HOST:CONTAINER 格式
            parts = ps.split(":")
            if len(parts) != 3 or parts[0] != "127.0.0.1":
                errors.append(f"Service {svc_name} 的 Port 必須綁定 127.0.0.1，拒絕: {ps}")
                continue
            try:
                host_port = int(parts[1])
            except ValueError:
                errors.append(f"Service {svc_name} 的主機 Port 無效: {ps}")
                continue
            if host_port in occupied:
                errors.append(f"Service {svc_name} 的 Port {host_port} 與主機既有監聽埠衝突")
            if host_port in published_ports:
                errors.append(f"Service {svc_name} 的 Port {host_port} 在 DEV Compose 內重複")
            if not (DEV_ALLOWED_PORT_MIN <= host_port <= DEV_ALLOWED_PORT_MAX):
                errors.append(
                    f"Service {svc_name} 的 Port {host_port} 超出 DEV 專用區段 {DEV_ALLOWED_PORT_MIN}-{DEV_ALLOWED_PORT_MAX}"
                )
            published_ports.append(host_port)

        # 環境變數不得出現正式 DB/CSIT
        svc_env = svc.get("environment") or {}
        env_items = (
            svc_env.items()
            if isinstance(svc_env, dict)
            else (item.split("=", 1) for item in svc_env if isinstance(item, str) and "=" in item)
        )
        for ek, ev in env_items:
            ev_s = str(ev)
            if _contains_forbidden_formal_ref(ev_s):
                errors.append(f"Service {svc_name} 環境變數 {ek} 含有正式資源參照")
            if ek == "KM_CSIT_ENABLED" and ev_s.lower() != "false":
                errors.append(f"Service {svc_name} 的 KM_CSIT_ENABLED 必須為 false")
            if ek == "KM_CSIT_CALLBACK_ENABLED" and ev_s.lower() != "false":
                errors.append(f"Service {svc_name} 的 KM_CSIT_CALLBACK_ENABLED 必須為 false")

        # 檢查 volume mount 不得綁定正式主機資料目錄
        for vol_entry in svc.get("volumes") or []:
            vs = str(vol_entry)
            if _contains_forbidden_formal_ref(vs) or "/srv/" in vs or ".km-control" in vs:
                errors.append(f"Service {svc_name} 禁止掛載正式資料或受控目錄: {vs}")

    total_mem_gib = total_mem_bytes / (1024**3)
    if total_cpus > max_cpus:
        errors.append(f"DEV 總 CPU 預算 {total_cpus:.2f} 超過安全上限 {max_cpus:.2f}")
    if total_mem_gib > max_mem_gib:
        errors.append(f"DEV 總記憶體預算 {total_mem_gib:.2f} GiB 超過安全上限 {max_mem_gib:.2f} GiB")

    return GuardResult(
        passed=not errors,
        errors=errors,
        warnings=warnings,
        summary={
            "project_name": proj_name,
            "services_count": len(services),
            "worker_services": sorted(worker_services),
            "published_ports": sorted(published_ports),
            "total_cpus": round(total_cpus, 2),
            "total_mem_gib": round(total_mem_gib, 2),
            "gpu_allocated": 0,
            "networks": sorted(networks.keys()),
            "volumes": sorted(volumes.keys()),
        },
    )


def _load_dockerignore_patterns(context_dir: Path) -> list[str]:
    ignore_file = context_dir / ".dockerignore"
    if not ignore_file.is_file():
        return []
    patterns: list[str] = []
    for raw in ignore_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(line.rstrip("/"))
    return patterns


def _is_ignored(rel_path: str, patterns: list[str]) -> bool:
    norm = rel_path.strip("./").rstrip("/")
    ignored = False
    for pat in patterns:
        neg = pat.startswith("!")
        p = pat[1:] if neg else pat
        p = p.rstrip("/")
        if fnmatch.fnmatch(norm, p) or norm.startswith(p + "/") or norm == p:
            ignored = not neg
    return ignored


def validate_dockerfile_copy_inputs(dockerfile_path: Path, context_dir: Path) -> GuardResult:
    """離線檢查單一 Dockerfile 所有 COPY/ADD 本地輸入是否存在且未被 .dockerignore 排除。"""
    errors: list[str] = []
    warnings: list[str] = []
    patterns = _load_dockerignore_patterns(context_dir)
    checked = 0

    for lineno, raw in enumerate(dockerfile_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(COPY|ADD)\s+(.+)$", line, flags=re.IGNORECASE)
        if not m:
            continue
        rest = m.group(2).strip()
        # 跳過 multi-stage COPY --from=...
        if "--from=" in rest:
            continue
        # 去除其他 flags（例如 --chown=...）
        tokens = [t for t in rest.split() if not t.startswith("--")]
        if len(tokens) < 2:
            continue
        sources = tokens[:-1]
        for src in sources:
            if src.startswith(("http://", "https://")):
                warnings.append(f"{dockerfile_path.name}:{lineno} 包含遠端 ADD，未下載驗證: {src}")
                continue
            checked += 1
            src_clean = src.rstrip("/")
            target = context_dir / src_clean
            if "*" in src_clean or "?" in src_clean:
                matches = list(context_dir.glob(src_clean))
                if not matches:
                    errors.append(f"{dockerfile_path.name}:{lineno} COPY/ADD 找不到來源: {src}")
                continue
            if not target.exists():
                errors.append(f"{dockerfile_path.name}:{lineno} COPY/ADD 來源不存在於 context: {src}")
            elif _is_ignored(src_clean, patterns):
                errors.append(f"{dockerfile_path.name}:{lineno} COPY/ADD 來源被 .dockerignore 排除: {src}")

    return GuardResult(
        passed=not errors,
        errors=errors,
        warnings=warnings,
        summary={"dockerfile": str(dockerfile_path), "checked_inputs": checked},
    )


def validate_synthetic_fixtures(fixtures_dir: Path) -> GuardResult:
    """檢查 DEV 合成測試資料結構完整且無敏感或正式環境標記。"""
    errors: list[str] = []
    required_files = (
        "synthetic_documents.json",
        "synthetic_metrics.json",
        "synthetic_csit_events.json",
    )
    counts: dict[str, int] = {}
    for fname in required_files:
        fp = fixtures_dir / fname
        if not fp.is_file():
            errors.append(f"缺少合成測試資料檔: {fname}")
            continue
        raw = fp.read_text(encoding="utf-8")
        if _contains_forbidden_formal_ref(raw):
            errors.append(f"合成資料 {fname} 不得包含正式系統參照")
        data = json.loads(raw)
        if data.get("synthetic_only") is not True:
            errors.append(f"合成資料 {fname} 必須標記 synthetic_only: true")
        items = data.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"合成資料 {fname} 必須含非空 items 陣列")
        else:
            counts[fname] = len(items)

    return GuardResult(
        passed=not errors,
        errors=errors,
        summary={"fixtures": counts},
    )
