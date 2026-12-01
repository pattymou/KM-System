"""安全 Gate、加密備份生命週期與離線驗證。"""
from __future__ import annotations
import base64
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import time
import uuid
from datetime import datetime, timezone


class GateError(Exception):
    """只傳遞固定錯誤碼，禁止包含原始例外／Secret。"""
    def __init__(self, code):
        self.code = code
        super().__init__("操作遭拒：" + code)


def require(condition, code):
    if not condition:
        raise GateError(code)


def utc():
    return datetime.now(timezone.utc).isoformat()


def redact(value):
    if isinstance(value, dict):
        return {k: "[REDACTED]" if re.search(r"password|private_key|api_key|access_token|client_secret", k, re.I) else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r"(?:gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{20,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[REDACTED]", value)
        return re.sub(r"(?i)(?:postgres(?:ql)?|https?|neo4j|redis)://[^\s/:]+:[^\s/@]+@", "[REDACTED]@", value)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def private_path(value, directory=False):
    require(isinstance(value, (str, Path)), "PATH_REQUIRED")
    p = Path(value)
    require(p.is_absolute(), "ABSOLUTE_PATH_REQUIRED")
    require(not any(x.is_symlink() for x in [p, *p.parents]), "SYMLINK_REJECTED")
    require(p.exists() and (p.is_dir() if directory else p.is_file()), "PATH_MISSING")
    s = p.stat()
    require(s.st_uid == os.getuid() and not stat.S_IMODE(s.st_mode) & 0o077, "PRIVATE_MODE_REQUIRED")
    return p


def write_json(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(canonical(value))
        f.flush()
        os.fsync(f.fileno())


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def metrics(path):
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, v = line.split(":", 1)
        if k == "MemAvailable":
            mem[k] = int(v.split()[0]) * 1024
    return {"free_bytes": shutil.disk_usage(path).free,
            "load_per_cpu": os.getloadavg()[0] / (os.cpu_count() or 1),
            "available_memory_bytes": mem.get("MemAvailable")}


KINDS = {"files", "postgresql", "postgresql_globals", "timescaledb", "qdrant", "neo4j_offline"}
ISOLATION = ("independent_runtime", "independent_network", "independent_volumes",
             "independent_database", "independent_credentials", "no_formal_ports",
             "egress_blocked", "workers_disabled", "no_formal_identity", "target_empty")


def validate_config(c):
    require(c.get("schema_version") == 1, "SCHEMA_VERSION")
    require(c.get("environment") in {"synthetic", "production", "test"}, "ENVIRONMENT_REQUIRED")
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", c.get("environment_id", "")), "ENVIRONMENT_ID")
    resources = c.get("resources")
    require(isinstance(resources, list) and resources, "SCOPE_REQUIRED")
    ids = []
    for r in resources:
        require(r.get("kind") in KINDS, "RESOURCE_KIND")
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", r.get("id", "")), "RESOURCE_ID")
        require(isinstance(r.get("version"), str) and bool(r["version"]), "VERSION_REQUIRED")
        require(redact(r["version"]) == r["version"] and redact(r["id"]) == r["id"], "SENSITIVE_METADATA_REJECTED")
        require(isinstance(r.get("estimated_bytes"), int) and r["estimated_bytes"] > 0, "SIZE_UNKNOWN")
        require(isinstance(r.get("timeout_s"), (int, float)) and 0 < r["timeout_s"] <= 86400, "TIMEOUT_REQUIRED")
        if r["kind"] in {"postgresql", "postgresql_globals", "timescaledb"}:
            require(r["version"].split(".")[0] == "16", "UNSUPPORTED_PG_MAJOR")
        if r["kind"] == "timescaledb":
            require(r.get("extension_version") == "2.17.2", "UNSUPPORTED_TIMESCALE_VERSION")
        if r["kind"] == "qdrant":
            require(r["version"] == "1.16.2", "UNSUPPORTED_QDRANT_VERSION")
        if r["kind"] == "neo4j_offline":
            require(r["version"] == "2026.03.1" and r.get("edition") == "community", "UNSUPPORTED_NEO4J_VERSION")
        ids.append(r["id"])
    require(len(ids) == len(set(ids)), "DUPLICATE_RESOURCE")
    limits = c.get("limits", {})
    for k in ["reserve_factor", "min_free_bytes", "max_load_per_cpu", "min_memory_bytes", "max_artifact_bytes", "max_read_bytes_per_s"]:
        require(isinstance(limits.get(k), (int, float)) and limits[k] > 0, "LIMIT_REQUIRED")
    require(limits["reserve_factor"] >= 2, "RESERVE_TOO_SMALL")
    require(isinstance(c.get("encryption", {}).get("recipients"), list) and c["encryption"]["recipients"], "ENCRYPTION_REQUIRED")
    identity = c.get("encryption", {}).get("identity_file")
    if identity:
        require(not Path(identity).absolute().is_relative_to(Path(c["backup_root"]).absolute()), "KEY_BACKUP_COLOCATION")
    return c


def preflight(c, operation="backup", probe=metrics):
    validate_config(c)
    root = private_path(c.get("backup_root"), directory=True)
    target = None
    if operation == "restore":
        target = restore_gate(c)
        root = private_path(target["staging_root"], directory=True)
    m = probe(root)
    limit = c["limits"]
    backup_work_bytes = int(sum(r["estimated_bytes"] for r in c["resources"]) * limit["reserve_factor"])
    snapshot_overhead_bytes = 0
    if operation == "backup":
        snap_factor = float(limit.get("source_snapshot_overhead_factor", 1.2))
        require(snap_factor > 0, "LIMIT_REQUIRED")
        for r in c["resources"]:
            if r["kind"] == "qdrant" and r.get("source_snapshot_same_filesystem", False):
                snapshot_overhead_bytes += int(r["estimated_bytes"] * snap_factor)
    min_free_bytes = int(limit["min_free_bytes"])
    need = backup_work_bytes + snapshot_overhead_bytes + min_free_bytes
    require(m.get("free_bytes", -1) >= need, "CAPACITY_INSUFFICIENT")
    require(m.get("load_per_cpu") is not None and m["load_per_cpu"] <= limit["max_load_per_cpu"], "LOAD_TOO_HIGH")
    require(m.get("available_memory_bytes") is not None and m["available_memory_bytes"] >= limit["min_memory_bytes"], "MEMORY_INSUFFICIENT")
    return {"status": "PREFLIGHT_PASS", "operation": operation, "environment_id": c["environment_id"],
            "resource_count": len(c["resources"]), "required_free_bytes": need,
            "capacity_breakdown": {
                "backup_work_bytes": backup_work_bytes,
                "source_snapshot_bytes": snapshot_overhead_bytes,
                "min_free_bytes": min_free_bytes,
            },
            "consistency": "NON_ATOMIC_COMPONENT_WINDOWS", "target": target}


def restore_gate(c):
    t = c.get("restore_target")
    require(isinstance(t, dict) and t.get("environment") == "isolated_restore", "RESTORE_TARGET_REQUIRED")
    require(t.get("environment_id") and t["environment_id"] != c["environment_id"], "FORMAL_TARGET_REJECTED")
    require(all(t.get(k) is True for k in ISOLATION), "ISOLATION_ATTESTATION_REQUIRED")
    require(re.fullmatch(r"[0-9a-f]{64}", t.get("isolation_evidence_sha256", "")), "ISOLATION_EVIDENCE_REQUIRED")
    require(isinstance(t.get("resources"), dict) and set(t["resources"]) == {r["id"] for r in c["resources"]}, "TARGET_SCOPE_MISMATCH")
    source_ids = set(c.get("source_resource_ids", []))
    require(bool(source_ids), "SOURCE_RESOURCE_IDENTITIES_REQUIRED")
    target_ids = t.get("target_resource_ids", [])
    require(target_ids and not source_ids.intersection(target_ids), "RESOURCE_OVERLAP")
    stage = private_path(t.get("staging_root"), directory=True)
    backup_root = private_path(c.get("backup_root"), directory=True)
    require(stage != backup_root and not stage.is_relative_to(backup_root) and not backup_root.is_relative_to(stage), "RESTORE_STAGING_OVERLAP")
    return t


CONTROLLED_TRUST_ANCHOR = Path("/etc/km-recovery/trust.json")


def _protected_authority_path(value):
    """信任來源由另一管理身分控制；執行者不能修改檔案或替換父目錄。"""
    p = Path(value)
    require(p.is_absolute() and p.is_file(), "PROTECTED_AUTHORITY_REQUIRED")
    require(os.getuid() != 0, "SEPARATE_EXECUTION_IDENTITY_REQUIRED")
    require(not any(x.is_symlink() for x in [p, *p.parents]), "SYMLINK_REJECTED")
    require(p.stat().st_uid == 0 and not p.stat().st_mode & 0o022, "AUTHORITY_OWNER_REQUIRED")
    require(not any(os.access(x, os.W_OK) for x in [p, *p.parents]), "EXECUTOR_CAN_MODIFY_AUTHORITY")
    return p


def _controlled_authority(c, trust):
    require(not os.access("/var/run/docker.sock", os.W_OK), "PRIVILEGED_EXECUTOR_REJECTED")
    anchor = json.loads(_protected_authority_path(CONTROLLED_TRUST_ANCHOR).read_text())
    require(anchor.get("allowed_uid") == os.getuid(), "APPROVAL_UID_MISMATCH")
    require(anchor.get("policy_file") == trust.get("policy_file") and anchor.get("policy_sha256") == trust.get("policy_sha256"), "TRUST_ANCHOR_MISMATCH")
    require(anchor.get("config_scope_sha256") == config_scope_sha256(c), "TRUST_ANCHOR_SCOPE_MISMATCH")
    require(anchor.get("audit_log_file") == trust.get("audit_log_file"), "AUDIT_ANCHOR_MISMATCH")
    _protected_authority_path(trust["policy_file"])
    # 稽核必須由另一管理身分持有且核心強制 append-only；不是同帳號 O_APPEND。
    p = Path(trust["audit_log_file"])
    require(p.is_absolute() and p.is_file() and not p.is_symlink(), "PROTECTED_AUDIT_REQUIRED")
    require(p.stat().st_uid == 0 and not p.stat().st_mode & 0o007, "AUDIT_OWNER_REQUIRED")
    require(not any(x.is_symlink() or os.access(x, os.W_OK) for x in p.parents), "AUDIT_PARENT_WRITABLE")
    import array
    fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    try:
        flags = array.array("I", [0])
        fcntl.ioctl(fd, 0x80086601, flags, True)
        require(flags[0] & 0x20, "AUDIT_APPEND_ONLY_REQUIRED")
    finally:
        os.close(fd)


def _append_audit(audit_log_path, record, *, protected=False):
    require(isinstance(audit_log_path, (str, Path)) and bool(str(audit_log_path)), "AUDIT_LOG_REQUIRED")
    p = Path(audit_log_path)
    require(p.is_absolute(), "AUDIT_LOG_REQUIRED")
    require(not any(x.is_symlink() for x in [p, *p.parents]), "SYMLINK_REJECTED")
    if not protected:
        private_path(p.parent, directory=True)
        if p.exists():
            private_path(p, directory=False)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "ab") as f:
        f.write(canonical(redact(record)) + b"\n")
        f.flush()
        os.fsync(f.fileno())


def _check_operation_actions(c, operation, actions, manifest_sha, approved_manifest_sha):
    if operation == "restore":
        require(manifest_sha and approved_manifest_sha == manifest_sha, "BACKUP_APPROVAL_MISMATCH")
        require("restore_isolated" in actions, "RESTORE_APPROVAL_REQUIRED")
    if operation == "backup":
        for r in c["resources"]:
            if r["kind"] == "qdrant":
                require("source_snapshot" in actions, "SNAPSHOT_APPROVAL_REQUIRED")
                require(r.get("source_snapshot_capacity_verified") is True, "SOURCE_CAPACITY_UNKNOWN")
                require(re.fullmatch(r"[0-9a-f]{64}", r.get("source_capacity_evidence_sha256", "")), "SOURCE_CAPACITY_EVIDENCE_REQUIRED")
                require(r.get("deployment_mode") == "single_node_verified", "QDRANT_TOPOLOGY_UNVERIFIED")
            if r["kind"] == "neo4j_offline":
                require("offline_source" in actions and r.get("source_offline") is True, "NEO4J_LIVE_SOURCE_REJECTED")


def config_scope_sha256(c):
    """計算受控政策綁定用之 canonical config SHA256（排除 policy_sha256 避免循環依賴）。"""
    stripped = json.loads(json.dumps(c))
    if isinstance(stripped.get("approval_trust"), dict):
        stripped["approval_trust"].pop("policy_sha256", None)
    return hashlib.sha256(canonical(stripped)).hexdigest()


def authorize(c, operation, approval_path, manifest_sha=None):
    require(approval_path is not None, "OWNER_APPROVAL_REQUIRED")
    trust = c.get("approval_trust", {})
    mode = trust.get("mode", "ed25519_signed")
    cfg_sha = hashlib.sha256(canonical(c)).hexdigest()

    if mode == "controlled_policy":
        _controlled_authority(c, trust)
        scope_sha = config_scope_sha256(c)
        audit_path = trust.get("audit_log_file")
        base_audit = {
            "timestamp_utc": utc(),
            "mode": "controlled_policy",
            "operation": operation,
            "environment": c.get("environment"),
            "environment_id": c.get("environment_id"),
            "hostname": socket.gethostname(),
            "uid": os.getuid(),
            "config_sha256": scope_sha,
            "resource_ids": [r["id"] for r in c.get("resources", [])],
        }
        try:
            pol_path = Path(trust["policy_file"])
            pol_sha = digest_file(pol_path)
            require(pol_sha == trust.get("policy_sha256"), "APPROVAL_POLICY_MISMATCH")
            policy = json.loads(pol_path.read_text())
            ap_path = Path(approval_path)
            if ap_path != pol_path:
                ap_path = private_path(ap_path)
            ap = json.loads(ap_path.read_text())
            if ap_path != pol_path:
                require(ap.get("policy_sha256") == pol_sha, "APPROVAL_POLICY_MISMATCH")
            require(policy.get("mode") == "controlled_policy" and policy.get("approved_by"), "APPROVAL_OPERATION")
            require(policy.get("environment") == c["environment"] and policy.get("environment_id") == c["environment_id"], "APPROVAL_ENVIRONMENT_MISMATCH")
            require(policy.get("allowed_hostname") == socket.gethostname(), "APPROVAL_HOST_MISMATCH")
            require(policy.get("allowed_uid") == os.getuid(), "APPROVAL_UID_MISMATCH")
            require(operation in policy.get("allowed_operations", []), "APPROVAL_OPERATION")
            allowed_ids = set(policy.get("allowed_resource_ids", []))
            require(allowed_ids and {r["id"] for r in c["resources"]}.issubset(allowed_ids), "APPROVAL_SCOPE_MISMATCH")
            require(policy.get("config_sha256") == scope_sha, "APPROVAL_SCOPE_MISMATCH")
            review_exp = policy.get("review_expires_at_epoch")
            require(isinstance(review_exp, (int, float)) and time.time() < review_exp <= time.time() + 365 * 86400, "APPROVAL_EXPIRED")
            actions = policy.get("allowed_actions", [])
            approved_manifest = ap.get("manifest_sha256") if ap_path != pol_path else policy.get("manifest_sha256")
            _check_operation_actions(c, operation, actions, manifest_sha, approved_manifest)
            _append_audit(audit_path, {**base_audit, "approved_by": policy["approved_by"], "policy_sha256": pol_sha, "outcome": "APPROVED"}, protected=True)
            return policy
        except GateError as exc:
            if audit_path:
                try:
                    _append_audit(audit_path, {**base_audit, "outcome": "DENIED", "error_code": exc.code}, protected=True)
                except GateError:
                    pass
            raise

    require(mode == "ed25519_signed", "APPROVAL_MODE_INVALID")
    pub = private_path(trust.get("public_key_file"))
    require(digest_file(pub) == trust.get("public_key_sha256"), "APPROVAL_KEY_MISMATCH")
    a = json.loads(private_path(approval_path).read_text())
    claims = a.get("claims", {})
    try:
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        key = load_pem_public_key(pub.read_bytes())
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        require(isinstance(key, Ed25519PublicKey), "APPROVAL_KEY_TYPE")
        key.verify(base64.b64decode(a["signature"], validate=True), canonical(claims))
    except Exception:
        raise GateError("APPROVAL_SIGNATURE_INVALID") from None
    require(claims.get("config_sha256") == cfg_sha, "APPROVAL_SCOPE_MISMATCH")
    require(claims.get("operation") == operation and claims.get("approved_by"), "APPROVAL_OPERATION")
    expiry = claims.get("expires_at_epoch")
    require(isinstance(expiry, (int, float)) and time.time() < expiry <= time.time() + 86400, "APPROVAL_EXPIRED")
    _check_operation_actions(c, operation, claims.get("actions", []), manifest_sha, claims.get("manifest_sha256"))
    return claims


@contextlib.contextmanager
def execution_lock(root):
    fd = os.open(Path(root) / ".recovery.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        require(os.fstat(fd).st_uid == os.getuid() and not stat.S_IMODE(os.fstat(fd).st_mode) & 0o077, "LOCK_PERMISSION")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise GateError("EXECUTION_LOCKED") from None
        yield
    finally:
        os.close(fd)


def verify_backup(path):
    root = private_path(path, directory=True)
    manifest_path = private_path(root / "manifest.json")
    m = json.loads(manifest_path.read_text())
    require(m.get("schema_version") == 1 and m.get("status") == "COMPLETE", "INCOMPLETE_BACKUP")
    require(isinstance(m.get("artifacts"), list) and bool(m["artifacts"]), "EMPTY_BACKUP")
    seen = set()
    for a in m["artifacts"]:
        name = a.get("file", "")
        require(re.fullmatch(r"[A-Za-z0-9_-]+\.age", name) and name not in seen, "UNSAFE_ARTIFACT_PATH")
        seen.add(name)
        f = private_path(root / name)
        require(f.stat().st_size == a.get("ciphertext_bytes") and digest_file(f) == a.get("sha256"), "CHECKSUM_MISMATCH")
    return m


class Engine:
    def __init__(self, backend, cipher, probe=metrics):
        self.backend, self.cipher, self.probe = backend, cipher, probe

    def backup(self, c, *, execute=False, approval=None):
        pf = preflight(c, probe=self.probe)
        if not execute:
            return {"status": "DRY_RUN", "preflight": pf, "plan": self.backend.plan(c, "backup")}
        authorize(c, "backup", approval)
        if hasattr(self.cipher, "preflight"):
            self.cipher.preflight(c["encryption"])
        root = private_path(c["backup_root"], directory=True)
        backup_id = "km-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
        with execution_lock(root):
            stage = root / (".inprogress-" + backup_id)
            stage.mkdir(mode=0o700)
            artifacts = []
            try:
                for r in c["resources"]:
                    preflight(c, probe=self.probe)
                    started = utc()
                    dst = stage / (r["id"] + ".age")
                    with self.backend.export(r) as source:
                        details = self.cipher.encrypt(source, dst, c["encryption"]["recipients"], r["timeout_s"], min(c["limits"]["max_artifact_bytes"], int(r["estimated_bytes"] * c["limits"]["reserve_factor"])), rate_limit=c["limits"]["max_read_bytes_per_s"])
                    artifacts.append({"resource_id": r["id"], "kind": r["kind"], "version": r["version"],
                                      "extension_version": r.get("extension_version"), "file": dst.name,
                                      "sha256": digest_file(dst), "ciphertext_bytes": dst.stat().st_size,
                                      "started_at": started, "ended_at": utc(), **details})
                m = {"schema_version": 1, "backup_id": backup_id, "status": "COMPLETE", "created_at": utc(),
                     "environment_id": c["environment_id"], "artifacts": artifacts,
                     "consistency": "NON_ATOMIC_COMPONENT_WINDOWS", "restore_validation": "UNVERIFIED",
                     "source_config_sha256": hashlib.sha256(canonical(c)).hexdigest()}
                write_json(stage / "manifest.json", m)
                verify_backup(stage)
                final = root / backup_id
                sync_directory(stage)
                stage.rename(final)
                sync_directory(root)
                return {"status": "BACKUP_INTEGRITY_PASS", "backup_id": backup_id, "path": str(final), "restore_validation": "UNVERIFIED"}
            except BaseException as exc:
                code = exc.code if isinstance(exc, GateError) else "INTERRUPTED" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "BACKUP_FAILED"
                try:
                    write_json(stage / "failure.json", {"status": "FAILED", "code": code, "ended_at": utc()})
                except OSError:
                    pass
                if isinstance(exc, (KeyboardInterrupt, InterruptedError)):
                    raise
                raise GateError(code) from None

    def restore(self, c, backup, *, execute=False, approval=None):
        pf = preflight(c, "restore", self.probe)
        m = verify_backup(backup)
        require(m["environment_id"] == c["environment_id"], "BACKUP_ENVIRONMENT_MISMATCH")
        require({a["resource_id"] for a in m["artifacts"]} == {r["id"] for r in c["resources"]}, "BACKUP_SCOPE_MISMATCH")
        for r in c["resources"]:
            a = next(a for a in m["artifacts"] if a["resource_id"] == r["id"])
            require(a["kind"] == r["kind"] and a["version"] == r["version"] and a.get("extension_version") == r.get("extension_version"), "RESTORE_VERSION_MISMATCH")
        if not execute:
            return {"status": "DRY_RUN", "preflight": pf, "plan": self.backend.plan(c, "restore")}
        authorize(c, "restore", approval, digest_file(Path(backup) / "manifest.json"))
        root = private_path(c["restore_target"]["staging_root"], directory=True)
        with execution_lock(root):
            work = root / ("restore-" + uuid.uuid4().hex)
            work.mkdir(mode=0o700)
            results = []
            try:
                for r in c["resources"]:
                    a = next(a for a in m["artifacts"] if a["resource_id"] == r["id"])
                    plain = work / (r["id"] + ".restore-input")
                    self.cipher.decrypt(Path(backup) / a["file"], plain, c["encryption"].get("identity_file"), r["timeout_s"], min(c["limits"]["max_artifact_bytes"], int(r["estimated_bytes"] * c["limits"]["reserve_factor"])))
                    try:
                        require(digest_file(plain) == a["plaintext_sha256"] and plain.stat().st_size == a["plaintext_bytes"], "PLAINTEXT_CHECKSUM_MISMATCH")
                        t = c["restore_target"]["resources"][r["id"]]
                        result = self.backend.restore(r, t, plain)
                        results.append({"resource_id": r["id"], "result": result})
                    finally:
                        plain.unlink(missing_ok=True)
                report = {"status": "RESTORE_APPLIED_UNVERIFIED", "completed_at": utc(), "results": results, "disaster_recovery": "UNVERIFIED"}
                write_json(work / "result.json", report)
                return report
            except BaseException as exc:
                for f in work.glob("*.restore-input"):
                    f.unlink(missing_ok=True)
                code = exc.code if isinstance(exc, GateError) else "RESTORE_FAILED"
                try:
                    write_json(work / "failure.json", {"status": "FAILED", "code": code, "ended_at": utc()})
                except OSError:
                    pass
                if isinstance(exc, (KeyboardInterrupt, InterruptedError)):
                    raise
                raise GateError(code) from None


def retention_plan(root, days):
    root = private_path(root, directory=True)
    require(isinstance(days, int) and days > 0, "RETENTION_REQUIRED")
    candidates = []
    for p in root.iterdir():
        if p.is_symlink() or not p.is_dir() or not p.name.startswith("km-"):
            continue
        try:
            m = verify_backup(p)
            created = datetime.fromisoformat(m["created_at"]).timestamp()
            if created < time.time() - days * 86400:
                candidates.append(m["backup_id"])
        except (GateError, ValueError, OSError, KeyError):
            continue
    return {"status": "DRY_RUN_ONLY", "eligible_count": len(candidates), "backup_ids": candidates, "deleted": 0}


def compare_inventory(expected, actual, required):
    missing = [k for k in required if k not in expected or k not in actual or expected[k] is None or actual[k] is None or expected[k] in ("UNKNOWN", "UNVERIFIED") or actual[k] in ("UNKNOWN", "UNVERIFIED")]
    mismatched = [k for k in required if k not in missing and expected[k] != actual[k]]
    return {"status": "MATCH" if not missing and not mismatched else "UNVERIFIED" if missing else "MISMATCH", "missing_fields": missing, "mismatched_fields": mismatched}


def reconcile_documents(inventory):
    """只回報數量；不輸出文件 ID／內容，Graph/Numeric 可合法為空。"""
    master = inventory.get("metadata")
    require(isinstance(master, list), "LINEAGE_SOURCE_REQUIRED")
    key = lambda r: (r["document_id"], r["version"], r["sha256"])
    canonical_ids = {key(r): set(r.get("expected_stores", [])) for r in master}
    require(len(canonical_ids) == len(master), "DUPLICATE_LINEAGE_SOURCE")
    unknown = 0
    missing = 0
    for store in ["qdrant", "neo4j", "timescale", "jobs", "outbox"]:
        if store not in inventory:
            unknown += 1
            continue
        seen = {key(r) for r in inventory[store]}
        missing += sum(store in stores and identity not in seen for identity, stores in canonical_ids.items())
        missing += len(seen - canonical_ids.keys())
    return {"status": "MISMATCH" if missing else "UNVERIFIED" if unknown else "MATCH", "inconsistencies": missing, "unobserved_stores": unknown, "atomic_consistency": False}


ACCEPTANCE_FIELDS = {
    "neo4j_offline": ["database", "node_counts", "relationship_counts", "indexes", "constraints", "document_entity_links", "representative_query"],
    "qdrant": ["collections", "points", "vectors", "payload_schema", "payload_indexes", "representative_query"],
    "timescaledb": ["schema", "extension_version", "hypertables", "continuous_aggregates", "background_jobs", "data_counts", "time_range", "representative_query"],
    "postgresql": ["schema", "migrations", "table_counts", "job_states", "outbox_states", "roles", "foreign_keys"],
    "postgresql_globals": ["roles", "tablespaces", "role_mapping"],
    "files": ["file_sha256", "source_provenance", "permissions"],
}
