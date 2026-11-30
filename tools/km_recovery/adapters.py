"""固定操作轉接器；不提供任意 shell、Docker 啟動或正式覆寫介面。"""
from __future__ import annotations
import contextlib
import configparser
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import signal
import ssl
import subprocess
import tarfile
import threading
import time
import urllib.parse
from .core import GateError, require, private_path, digest_file


def kill_group(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


class Runner:
    def run(self, argv, env, timeout):
        try:
            p = subprocess.Popen(["nice", "-n", "19", "ionice", "-c", "3", *argv], env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            try:
                out, _ = p.communicate(timeout=timeout)
            except BaseException:
                kill_group(p)
                p.wait()
                raise
            require(p.returncode == 0, "COMMAND_FAILED")
            return out
        except subprocess.TimeoutExpired:
            raise GateError("COMMAND_TIMEOUT") from None
        except OSError:
            raise GateError("COMMAND_UNAVAILABLE") from None
        finally:
            if "p" in locals() and p.stdout:
                p.stdout.close()

    @contextlib.contextmanager
    def stream(self, argv, env, timeout):
        try:
            p = subprocess.Popen(["nice", "-n", "19", "ionice", "-c", "3", *argv], env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        except OSError:
            raise GateError("COMMAND_UNAVAILABLE") from None
        timer = threading.Timer(timeout, kill_group, [p])
        timer.start()
        try:
            yield p.stdout
            require(p.wait(timeout=timeout) == 0, "EXPORT_FAILED_OR_TIMEOUT")
        finally:
            timer.cancel()
            kill_group(p)
            p.stdout.close()
            p.wait()


class AgeCipher:
    """備份明文只經 pipe；還原明文只在已核定的隔離 staging。"""
    def preflight(self, cfg):
        recipients = cfg.get("recipients", [])
        require(recipients and all(isinstance(r, str) and r.startswith("age1") and re.fullmatch(r"[a-z0-9]+", r) for r in recipients), "AGE_RECIPIENT_REQUIRED")
        try:
            result = subprocess.run(["age", *[x for r in recipients for x in ["-r", r]]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            require(result.returncode == 0, "AGE_RECIPIENT_INVALID")
        except (OSError, subprocess.TimeoutExpired):
            raise GateError("ENCRYPTION_UNAVAILABLE") from None

    def encrypt(self, source, destination, recipients, timeout, max_bytes, rate_limit=16 * 1024 * 1024):
        require(all(isinstance(r, str) and r.startswith("age1") and re.fullmatch(r"[a-z0-9]+", r) for r in recipients), "AGE_RECIPIENT_REQUIRED")
        args = ["nice", "-n", "19", "ionice", "-c", "3", "age", *[x for r in recipients for x in ["-r", r]]]
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        h = hashlib.sha256()
        count = 0
        p = None
        timer = None
        try:
            with os.fdopen(fd, "wb") as out:
                p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.DEVNULL, start_new_session=True)
                timer = threading.Timer(timeout, kill_group, [p])
                timer.start()
                started = time.monotonic()
                deadline = started + timeout
                while True:
                    require(time.monotonic() < deadline, "ENCRYPT_TIMEOUT")
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    count += len(chunk)
                    require(count <= max_bytes, "ARTIFACT_TOO_LARGE")
                    h.update(chunk)
                    p.stdin.write(chunk)
                    wait = count / rate_limit - (time.monotonic() - started)
                    if wait > 0:
                        require(time.monotonic() + wait < deadline, "ENCRYPT_TIMEOUT")
                        time.sleep(wait)
                p.stdin.close()
                require(p.wait(timeout=timeout) == 0, "ENCRYPT_FAILED")
                out.flush()
                os.fsync(out.fileno())
            expected = getattr(source, "expected_sha256", None)
            expected_size = getattr(source, "expected_size", None)
            require(not expected or h.hexdigest() == expected, "SOURCE_CHECKSUM_MISMATCH")
            require(expected_size is None or count == expected_size, "SOURCE_SIZE_MISMATCH")
            return {"plaintext_sha256": h.hexdigest(), "plaintext_bytes": count,
                    "source_checksum_verified": bool(expected)}
        except (OSError, subprocess.TimeoutExpired):
            raise GateError("ENCRYPT_FAILED_OR_TIMEOUT") from None
        finally:
            if timer:
                timer.cancel()
            if p:
                kill_group(p)
                if p.stdin and not p.stdin.closed:
                    try:
                        p.stdin.close()
                    except OSError:
                        pass
                p.wait()

    def decrypt(self, source, destination, identity, timeout, max_bytes):
        key = private_path(identity)
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        p = None
        try:
            p = subprocess.Popen(["nice", "-n", "19", "ionice", "-c", "3", "age", "-d", "-i", str(key), str(source)], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            timer = threading.Timer(timeout, kill_group, [p])
            timer.start()
            try:
                total = 0
                with os.fdopen(fd, "wb") as out:
                    for chunk in iter(lambda: p.stdout.read(1024 * 1024), b""):
                        total += len(chunk)
                        require(total <= max_bytes, "RESTORE_INPUT_TOO_LARGE")
                        out.write(chunk)
                    require(p.wait(timeout=timeout) == 0, "DECRYPT_FAILED")
            finally:
                timer.cancel()
        except (OSError, subprocess.TimeoutExpired):
            raise GateError("DECRYPT_FAILED_OR_TIMEOUT") from None
        finally:
            if p:
                kill_group(p)
                if p.stdout:
                    p.stdout.close()
                p.wait()
            else:
                os.close(fd)


class HTTP:
    def __init__(self, cfg, timeout):
        self.cfg, self.timeout = cfg, timeout
        u = urllib.parse.urlsplit(cfg.get("url", ""))
        require(u.scheme in {"https", "http"} and u.hostname and not u.username and not u.password and not u.query and not u.fragment and u.path in {"", "/"}, "HTTP_TARGET_INVALID")
        require(u.scheme == "https" or cfg.get("allow_plain_http") is True, "TLS_REQUIRED")
        self.url = u

    def connect(self):
        if self.url.scheme == "https":
            return http.client.HTTPSConnection(self.url.hostname, self.url.port, timeout=self.timeout, context=ssl.create_default_context())
        return http.client.HTTPConnection(self.url.hostname, self.url.port, timeout=self.timeout)

    def headers(self):
        if not self.cfg.get("api_key_file"):
            return {}
        return {"api-key": private_path(self.cfg["api_key_file"]).read_text().strip()}

    @contextlib.contextmanager
    def request(self, method, path, data=None):
        c = self.connect()
        try:
            c.request(method, path, body=data, headers=self.headers())
            r = c.getresponse()
            require(200 <= r.status < 300, "HTTP_REQUEST_REJECTED")
            yield r
        finally:
            c.close()

    def json(self, method, path):
        with self.request(method, path, b"" if method == "POST" else None) as r:
            raw = r.read(1024 * 1024 + 1)
            require(len(raw) <= 1024 * 1024, "HTTP_METADATA_TOO_LARGE")
            return json.loads(raw)

    def upload_new(self, collection, source):
        path = "/collections/" + urllib.parse.quote(collection, safe="")
        c = self.connect()
        try:
            c.request("GET", path, headers=self.headers())
            r = c.getresponse()
            require(r.status == 404, "QDRANT_TARGET_NOT_EMPTY")
            r.read(1024 * 1024)
        finally:
            c.close()
        boundary = "km-recovery-upload"
        pre = ('--' + boundary + '\r\nContent-Disposition: form-data; name="snapshot"; filename="restore.snapshot"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
        post = ('\r\n--' + boundary + '--\r\n').encode()
        c = self.connect()
        try:
            c.putrequest("POST", path + "/snapshots/upload?priority=snapshot&wait=true")
            for k, v in self.headers().items():
                c.putheader(k, v)
            c.putheader("Content-Type", "multipart/form-data; boundary=" + boundary)
            c.putheader("Content-Length", str(len(pre) + source.stat().st_size + len(post)))
            c.endheaders()
            c.send(pre)
            with source.open("rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    c.send(chunk)
            c.send(post)
            response = c.getresponse()
            require(200 <= response.status < 300, "QDRANT_RESTORE_FAILED")
        finally:
            c.close()


class Backend:
    def __init__(self, runner=None, http_factory=HTTP):
        self.runner = runner or Runner()
        self.http_factory = http_factory

    def plan(self, c, operation):
        steps = {
            "files": ["明確檔案 allowlist", "不含 Secret 的程式／設定", "加密／安全解包"],
            "postgresql": ["PG16 custom dump", "保留 schema／資料／ACL", "隔離空 DB 還原"],
            "postgresql_globals": ["globals-only", "no-role-passwords", "還原前由 Owner 核定角色映射"],
            "timescaledb": ["完整 DB dump", "相同 extension 版本", "pre_restore", "單執行緒 pg_restore", "保持背景工作停用", "post_restore"],
            "qdrant": ["須核准來源 snapshot", "逐 collection 下載／加密", "只還原至不存在的隔離 collection"],
            "neo4j_offline": ["Community 僅離線 dump", "不停止服務", "既有核准離線來源／隔離 load", "不含使用者／角色 metadata，另核定保全"]}
        return [{"resource_id": r["id"], "kind": r["kind"], "version": r["version"], "operation": operation, "steps": steps[r["kind"]]} for r in c["resources"]]

    def pg_env(self, cfg):
        p = private_path(cfg.get("service_file"))
        require(digest_file(p) == cfg.get("service_file_sha256"), "SERVICE_FILE_MISMATCH")
        require(re.fullmatch(r"[A-Za-z0-9_-]+", cfg.get("service", "")), "PG_SERVICE_INVALID")
        return {"PATH": os.defpath, "PGSERVICEFILE": str(p), "PGCONNECT_TIMEOUT": "5", "PGOPTIONS": "-c lock_timeout=5000"}

    def pg_identity(self, cfg):
        self.pg_env(cfg)
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(cfg["service_file"])
        section = ini[cfg["service"]]
        require(all(section.get(k) for k in ["host", "port", "dbname"]), "PG_IDENTITY_REQUIRED")
        return tuple(section[k] for k in ["host", "port", "dbname"])

    def sql(self, cfg, statement, timeout):
        return self.runner.run(["psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-d", "service=" + cfg["service"], "-c", statement], self.pg_env(cfg), timeout)

    def check_pg(self, resource, cfg):
        timeout = resource["timeout_s"]
        actual = self.sql(cfg, "SHOW server_version;", timeout).decode().strip().split()[0]
        require(actual == resource["version"], "PG_VERSION_DRIFT")
        if resource["kind"] == "timescaledb":
            ext = self.sql(cfg, "SELECT extversion FROM pg_extension WHERE extname='timescaledb';", timeout).decode().strip()
            require(ext == resource["extension_version"], "TIMESCALE_VERSION_DRIFT")

    @contextlib.contextmanager
    def export(self, r):
        kind, timeout = r["kind"], r["timeout_s"]
        if kind in {"postgresql", "postgresql_globals", "timescaledb"}:
            cfg = r["source"]
            self.check_pg(r, cfg)
            tool = "pg_dumpall" if kind == "postgresql_globals" else "pg_dump"
            client = self.runner.run([tool, "--version"], {"PATH": os.defpath}, timeout).decode()
            require(re.search(r"\b16\.", client), "PG_CLIENT_VERSION")
            args = [tool, "--no-password", "--dbname=service=" + cfg["service"]]
            args += ["--globals-only", "--no-role-passwords"] if kind == "postgresql_globals" else ["--format=custom", "--lock-wait-timeout=5s", "--serializable-deferrable"]
            with self.runner.stream(args, self.pg_env(cfg), timeout) as f:
                yield f
        elif kind == "qdrant":
            client = self.http_factory(r["source"], timeout)
            require(client.json("GET", "/").get("version") == r["version"], "QDRANT_VERSION_DRIFT")
            collection = urllib.parse.quote(r["collection"], safe="")
            item = client.json("POST", "/collections/" + collection + "/snapshots?wait=true")["result"]
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", item["name"]), "SNAPSHOT_NAME_INVALID")
            with client.request("GET", "/collections/" + collection + "/snapshots/" + urllib.parse.quote(item["name"], safe="")) as f:
                f.expected_sha256 = item.get("checksum")
                f.expected_size = item.get("size")
                yield f
        elif kind == "neo4j_offline":
            require(r.get("source_offline") is True, "NEO4J_LIVE_SOURCE_REJECTED")
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", r.get("database", "")), "NEO4J_DATABASE_INVALID")
            home = private_path(r["source"]["home"], directory=True)
            env = {"PATH": os.defpath, "NEO4J_HOME": str(home), "NEO4J_CONF": str(home / "conf")}
            require(r["version"] in self.runner.run(["neo4j-admin", "--version"], env, timeout).decode(), "NEO4J_VERSION_DRIFT")
            with self.runner.stream(["neo4j-admin", "database", "dump", "--to-stdout", r["database"]], env, timeout) as f:
                yield f
        else:
            root = private_path(r["source_root"], directory=True)
            paths = r.get("files")
            require(isinstance(paths, list) and paths, "FILE_ALLOWLIST_REQUIRED")
            for rel in paths:
                q = Path(rel)
                require(not q.is_absolute() and ".." not in q.parts and not q.name.startswith("-"), "FILE_PATH_REJECTED")
                require(not re.search(r"(?:^\.env|\.(pem|key|p12)$|secret|credential)", q.name, re.I), "SECRET_FILE_REJECTED")
                p = root / q
                require(p.is_file() and not any(x.is_symlink() for x in [p, *p.parents]), "SOURCE_FILE_REJECTED")
                require(p.stat().st_size <= r["estimated_bytes"], "SOURCE_SIZE_EXCEEDS_ESTIMATE")
                data = p.read_bytes()
                require(not re.search(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{24,}", data), "SUSPECT_SECRET_CONTENT")
            with self.runner.stream(["tar", "-C", str(root), "-cf", "-", "--", *paths], {"PATH": os.defpath}, timeout) as f:
                yield f

    def restore(self, r, target, artifact):
        timeout = r["timeout_s"]
        require(target.get("version") == r["version"], "TARGET_VERSION_REQUIRED")
        if r["kind"] == "postgresql_globals":
            require(target.get("roles_preprovisioned") is True and re.fullmatch(r"[0-9a-f]{64}", target.get("roles_evidence_sha256", "")), "ROLE_MAPPING_REQUIRES_OWNER")
            return "ROLE_PREPROVISIONING_ATTESTED_GLOBAL_SQL_NOT_EXECUTED"
        if r["kind"] in {"postgresql", "timescaledb"}:
            require(target.get("roles_preprovisioned") is True, "ROLE_PROVISIONING_REQUIRED")
            require(target.get("service_file_sha256") != r["source"].get("service_file_sha256"), "FORMAL_CREDENTIALS_REJECTED")
            source_identity = self.pg_identity(r["source"])
            target_identity = self.pg_identity(target)
            require(source_identity[0] != target_identity[0] and source_identity[2] != target_identity[2], "FORMAL_ENDPOINT_REJECTED")
            self.check_pg(r, target)
            client = self.runner.run(["pg_restore", "--version"], {"PATH": os.defpath}, timeout).decode()
            require(re.search(r"\b16\.", client), "PG_CLIENT_VERSION")
            count = self.sql(target, "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind IN ('r','p') AND n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE '\\_timescaledb%' AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid=c.oid AND d.deptype='e');", timeout)
            require(count.decode().strip() == "0", "PG_TARGET_NOT_EMPTY")
            if r["kind"] == "timescaledb":
                self.sql(target, "SELECT timescaledb_pre_restore();", timeout)
            self.runner.run(["pg_restore", "--no-password", "--exit-on-error", "--dbname=service=" + target["service"], str(artifact)], self.pg_env(target), timeout)
            if r["kind"] == "timescaledb":
                self.sql(target, "SELECT alter_job(job_id, scheduled => false) FROM timescaledb_information.jobs;", timeout)
                self.sql(target, "SELECT timescaledb_post_restore();", timeout)
            return "APPLIED_UNVERIFIED_BACKGROUND_WORKERS_MUST_REMAIN_DISABLED"
        if r["kind"] == "qdrant":
            require(target.get("url") != r["source"].get("url") and target.get("collection") != r.get("collection"), "FORMAL_ENDPOINT_REJECTED")
            if target.get("api_key_file") and r["source"].get("api_key_file"):
                require(digest_file(private_path(target["api_key_file"])) != digest_file(private_path(r["source"]["api_key_file"])), "FORMAL_CREDENTIALS_REJECTED")
            client = self.http_factory(target, timeout)
            require(client.json("GET", "/").get("version") == r["version"], "QDRANT_VERSION_DRIFT")
            client.upload_new(target["collection"], artifact)
            return "APPLIED_UNVERIFIED"
        if r["kind"] == "neo4j_offline":
            require(target.get("offline") is True, "NEO4J_TARGET_MUST_BE_OFFLINE")
            db = target.get("database", "")
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", db) and db != r.get("database"), "NEO4J_DATABASE_INVALID")
            # dump 名稱由正式工具識別；目標 DB 必須由隔離操作者預先確認不存在。
            home = private_path(target.get("home"), directory=True)
            source_home = private_path(r["source"]["home"], directory=True)
            require(home != source_home and not home.is_relative_to(source_home), "FORMAL_TARGET_REJECTED")
            env = {"PATH": os.defpath, "NEO4J_HOME": str(home), "NEO4J_CONF": str(home / "conf")}
            require(r["version"] in self.runner.run(["neo4j-admin", "--version"], env, timeout).decode(), "NEO4J_VERSION_DRIFT")
            root = private_path(target.get("dump_directory"), directory=True)
            destination = root / (db + ".dump")
            require(not destination.exists(), "TARGET_ALREADY_EXISTS")
            fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                with os.fdopen(fd, "wb") as out, artifact.open("rb") as src:
                    import shutil
                    shutil.copyfileobj(src, out)
                self.runner.run(["neo4j-admin", "database", "load", "--from-path=" + str(root), db], env, timeout)
            finally:
                destination.unlink(missing_ok=True)
            return "APPLIED_UNVERIFIED_SYSTEM_DB_AND_SCHEMA_ACCEPTANCE_REQUIRED"
        root = private_path(target.get("directory"), directory=True)
        if r.get("source_root"):
            source_root = private_path(r["source_root"], directory=True)
            require(root != source_root and not root.is_relative_to(source_root) and not source_root.is_relative_to(root), "FORMAL_TARGET_REJECTED")
        require(not any(root.iterdir()), "FILE_TARGET_NOT_EMPTY")
        with tarfile.open(artifact) as t:
            members = t.getmembers()
            require(len(members) <= r.get("archive_max_members", 1024), "ARCHIVE_MEMBER_LIMIT")
            require(sum(m.size for m in members) <= (r.get("archive_max_unpacked_bytes") or r["estimated_bytes"] * 2), "ARCHIVE_SIZE_LIMIT")
            for m in members:
                q = Path(m.name)
                require(m.isfile() and not q.is_absolute() and ".." not in q.parts, "UNSAFE_ARCHIVE")
            for m in members:
                p = root / m.name
                p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "wb") as f, t.extractfile(m) as src:
                    import shutil
                    shutil.copyfileobj(src, f)
        return "APPLIED_UNVERIFIED"
