"""獨立 unittest；不載入專案 conftest、不連正式服務。"""
import base64
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from tools.km_recovery.core import (Engine, GateError, canonical, digest_file, preflight, restore_gate,
    authorize, execution_lock, verify_backup, retention_plan, compare_inventory, reconcile_documents, ISOLATION, redact)
from tools.km_recovery.adapters import Backend, AgeCipher, HTTP, Runner
from tools.km_recovery.__main__ import main


GOOD = {"free_bytes": 10**12, "load_per_cpu": 0.01, "available_memory_bytes": 10**12}


class FakeCipher:
    def encrypt(self, source, dest, recipients, timeout, maximum, rate_limit=None):
        b = source.read()
        if len(b) > maximum:
            raise GateError("ARTIFACT_TOO_LARGE")
        dest.write_bytes(b"synthetic-sealed:" + b)
        dest.chmod(0o600)
        return {"plaintext_sha256": hashlib.sha256(b).hexdigest(), "plaintext_bytes": len(b)}

    def decrypt(self, src, dst, identity, timeout, maximum):
        dst.write_bytes(src.read_bytes().split(b":", 1)[1])
        dst.chmod(0o600)


class FakeBackend:
    def __init__(self, failure=None):
        self.calls = []
        self.failure = failure

    def plan(self, c, op):
        return [op]

    @contextlib.contextmanager
    def export(self, r):
        self.calls.append(("export", r["id"]))
        if self.failure:
            raise self.failure
        yield io.BytesIO(b"synthetic data")

    def restore(self, r, target, artifact):
        self.calls.append(("restore", r["id"]))
        return "SYNTHETIC_APPLIED"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="km-recovery-test-")
        self.root = Path(self.tmp.name)
        self.backups = self.root / "backups"
        self.staging = self.root / "staging"
        self.source = self.root / "source"
        for p in [self.backups, self.staging, self.source]:
            p.mkdir(mode=0o700)
        self.key = Ed25519PrivateKey.generate()
        self.pub = self.root / "owner-public.pem"
        self.pub.write_bytes(self.key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
        self.pub.chmod(0o600)
        self.c = {"schema_version": 1, "environment": "synthetic", "environment_id": "fixture-source",
                  "source_resource_ids": ["fixture-original"], "backup_root": str(self.backups),
                  "resources": [{"id": "sample", "kind": "files", "version": "fixture-v1", "estimated_bytes": 4096,
                                 "timeout_s": 10, "source_root": str(self.source), "files": ["sample.txt"]}],
                  "limits": {"reserve_factor": 3, "min_free_bytes": 1024, "max_load_per_cpu": 1,
                             "min_memory_bytes": 1024, "max_artifact_bytes": 1000000, "max_read_bytes_per_s": 10**9},
                  "encryption": {"recipients": ["fixture-public-key"]},
                  "approval_trust": {"public_key_file": str(self.pub), "public_key_sha256": digest_file(self.pub)},
                  "restore_target": {"environment": "isolated_restore", "environment_id": "fixture-drill",
                                     "staging_root": str(self.staging), "target_resource_ids": ["fixture-independent"],
                                     "isolation_evidence_sha256": "1" * 64, "resources": {"sample": {"version": "fixture-v1"}},
                                     **{k: True for k in ISOLATION}}}
        (self.source / "sample.txt").write_text("synthetic source")
        self.backend = FakeBackend()
        self.engine = Engine(self.backend, FakeCipher(), lambda _: GOOD)

    def tearDown(self):
        self.tmp.cleanup()

    def approval(self, op="backup", actions=None, manifest=None, expires=None):
        claims = {"operation": op, "config_sha256": hashlib.sha256(canonical(self.c)).hexdigest(),
                  "approved_by": "synthetic-owner", "expires_at_epoch": expires or time.time() + 600,
                  "actions": actions if actions is not None else ["restore_isolated"]}
        if manifest:
            claims["manifest_sha256"] = digest_file(manifest)
        value = {"claims": claims, "signature": base64.b64encode(self.key.sign(canonical(claims))).decode()}
        p = self.root / ("approval-" + str(time.time_ns()) + ".json")
        p.write_bytes(canonical(value))
        p.chmod(0o600)
        return p

    def backup(self):
        return Path(self.engine.backup(self.c, execute=True, approval=self.approval())["path"])


class SafetyTests(Fixture):
    def test_dry_run_never_exports_or_creates_backup(self):
        self.assertEqual(self.engine.backup(self.c)["status"], "DRY_RUN")
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_environment_required(self):
        self.c.pop("environment")
        with self.assertRaisesRegex(GateError, "ENVIRONMENT_REQUIRED"):
            self.engine.backup(self.c)

    def test_unknown_size_refused(self):
        self.c["resources"][0]["estimated_bytes"] = None
        with self.assertRaisesRegex(GateError, "SIZE_UNKNOWN"):
            self.engine.backup(self.c)

    def test_capacity_refused_before_export(self):
        self.engine.probe = lambda _: {**GOOD, "free_bytes": 0}
        with self.assertRaisesRegex(GateError, "CAPACITY_INSUFFICIENT"):
            self.engine.backup(self.c, execute=True, approval=self.approval())
        self.assertEqual(self.backend.calls, [])

    def test_high_load_refused(self):
        with self.assertRaisesRegex(GateError, "LOAD_TOO_HIGH"):
            preflight(self.c, probe=lambda _: {**GOOD, "load_per_cpu": 9})

    def test_low_memory_refused(self):
        with self.assertRaisesRegex(GateError, "MEMORY_INSUFFICIENT"):
            preflight(self.c, probe=lambda _: {**GOOD, "available_memory_bytes": 0})

    def test_missing_approval(self):
        with self.assertRaisesRegex(GateError, "OWNER_APPROVAL_REQUIRED"):
            self.engine.backup(self.c, execute=True)
        self.assertEqual(self.backend.calls, [])

    def test_tampered_approval(self):
        p = self.approval()
        d = json.loads(p.read_text())
        d["claims"]["operation"] = "restore"
        p.write_bytes(canonical(d))
        with self.assertRaisesRegex(GateError, "APPROVAL_SIGNATURE_INVALID"):
            self.engine.backup(self.c, execute=True, approval=p)

    def test_scope_binding(self):
        p = self.approval()
        self.c["environment_id"] = "changed"
        with self.assertRaisesRegex(GateError, "APPROVAL_SCOPE_MISMATCH"):
            self.engine.backup(self.c, execute=True, approval=p)

    def test_expired_approval(self):
        with self.assertRaisesRegex(GateError, "APPROVAL_EXPIRED"):
            self.engine.backup(self.c, execute=True, approval=self.approval(expires=time.time() - 10))

    def test_execution_lock(self):
        with execution_lock(self.backups):
            with self.assertRaisesRegex(GateError, "EXECUTION_LOCKED"):
                self.engine.backup(self.c, execute=True, approval=self.approval())

    def test_snapshot_separate_approval(self):
        self.c["resources"][0].update(kind="qdrant", version="1.16.2")
        with self.assertRaisesRegex(GateError, "SNAPSHOT_APPROVAL_REQUIRED"):
            self.engine.backup(self.c, execute=True, approval=self.approval())

    def test_snapshot_source_capacity_required(self):
        self.c["resources"][0].update(kind="qdrant", version="1.16.2")
        with self.assertRaisesRegex(GateError, "SOURCE_CAPACITY_UNKNOWN"):
            self.engine.backup(self.c, execute=True, approval=self.approval(actions=["source_snapshot"]))

    def test_snapshot_capacity_evidence_required(self):
        self.c["resources"][0].update(kind="qdrant", version="1.16.2", source_snapshot_capacity_verified=True)
        with self.assertRaisesRegex(GateError, "SOURCE_CAPACITY_EVIDENCE_REQUIRED"):
            self.engine.backup(self.c, execute=True, approval=self.approval(actions=["source_snapshot"]))

    def test_invalid_encryption_stops_before_source_access(self):
        engine = Engine(self.backend, AgeCipher(), lambda _: GOOD)
        with self.assertRaisesRegex(GateError, "AGE_RECIPIENT_REQUIRED"):
            engine.backup(self.c, execute=True, approval=self.approval())
        self.assertEqual(self.backend.calls, [])

    def test_qdrant_unknown_topology_is_blocked(self):
        self.c["resources"][0].update(kind="qdrant", version="1.16.2", source_snapshot_capacity_verified=True, source_capacity_evidence_sha256="3" * 64)
        with self.assertRaisesRegex(GateError, "QDRANT_TOPOLOGY_UNVERIFIED"):
            self.engine.backup(self.c, execute=True, approval=self.approval(actions=["source_snapshot"]))

    def test_incomplete_inventory_cli_is_nonzero(self):
        p = self.root / "inventory.json"
        p.write_text(json.dumps({"kind": "timescaledb", "expected": {}, "actual": {}}))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["validate-inventory", "--inventory", str(p)]), 3)

    def test_neo4j_live_source_refused(self):
        self.c["resources"][0].update(kind="neo4j_offline", version="2026.03.1", edition="community")
        with self.assertRaisesRegex(GateError, "NEO4J_LIVE_SOURCE_REJECTED"):
            self.engine.backup(self.c, execute=True, approval=self.approval(actions=["offline_source"]))

    def test_symlink_destination_rejected(self):
        link = self.root / "link"
        link.symlink_to(self.backups, target_is_directory=True)
        self.c["backup_root"] = str(link)
        with self.assertRaisesRegex(GateError, "SYMLINK_REJECTED"):
            self.engine.backup(self.c)

    def test_decryption_key_must_not_be_in_backup_store(self):
        self.c["encryption"]["identity_file"] = str(self.backups / "identity")
        with self.assertRaisesRegex(GateError, "KEY_BACKUP_COLOCATION"):
            self.engine.backup(self.c)

    def test_public_backup_directory_rejected(self):
        self.backups.chmod(0o755)
        with self.assertRaisesRegex(GateError, "PRIVATE_MODE_REQUIRED"):
            self.engine.backup(self.c)

    def test_backup_roundtrip_and_integrity(self):
        p = self.backup()
        m = verify_backup(p)
        self.assertEqual(m["consistency"], "NON_ATOMIC_COMPONENT_WINDOWS")
        self.assertEqual(m["restore_validation"], "UNVERIFIED")
        a = self.approval("restore", manifest=p / "manifest.json")
        out = self.engine.restore(self.c, p, execute=True, approval=a)
        self.assertEqual(out["status"], "RESTORE_APPLIED_UNVERIFIED")
        self.assertEqual(list(self.staging.rglob("*.restore-input")), [])

    def test_tampered_ciphertext_rejected(self):
        p = self.backup()
        (p / "sample.age").write_bytes(b"changed")
        with self.assertRaisesRegex(GateError, "CHECKSUM_MISMATCH"):
            verify_backup(p)

    def test_artifact_path_traversal_rejected(self):
        p = self.backup()
        m = json.loads((p / "manifest.json").read_text())
        m["artifacts"][0]["file"] = "../sample.age"
        (p / "manifest.json").write_bytes(canonical(m))
        with self.assertRaisesRegex(GateError, "UNSAFE_ARTIFACT_PATH"):
            verify_backup(p)

    def test_failure_keeps_prior_backup(self):
        old = self.backup()
        self.engine.backend = FakeBackend(GateError("MOCK_EXPORT_FAILED"))
        with self.assertRaisesRegex(GateError, "MOCK_EXPORT_FAILED"):
            self.backup()
        verify_backup(old)
        self.assertTrue(list(self.backups.glob(".inprogress-*/failure.json")))

    def test_interruption_does_not_publish_complete(self):
        self.engine.backend = FakeBackend(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.backup()
        self.assertEqual(list(self.backups.glob("km-*")), [])
        self.assertTrue(list(self.backups.glob(".inprogress-*/failure.json")))

    def test_each_isolation_guard(self):
        for flag in ISOLATION:
            with self.subTest(flag=flag):
                self.c["restore_target"][flag] = False
                with self.assertRaisesRegex(GateError, "ISOLATION_ATTESTATION_REQUIRED"):
                    restore_gate(self.c)
                self.c["restore_target"][flag] = True

    def test_formal_restore_target_refused(self):
        self.c["restore_target"]["environment_id"] = self.c["environment_id"]
        with self.assertRaisesRegex(GateError, "FORMAL_TARGET_REJECTED"):
            restore_gate(self.c)

    def test_missing_source_resource_identity_refused(self):
        self.c["source_resource_ids"] = []
        with self.assertRaisesRegex(GateError, "SOURCE_RESOURCE_IDENTITIES_REQUIRED"):
            restore_gate(self.c)

    def test_shared_resource_refused(self):
        self.c["restore_target"]["target_resource_ids"] = ["fixture-original"]
        with self.assertRaisesRegex(GateError, "RESOURCE_OVERLAP"):
            restore_gate(self.c)

    def test_restore_approval_binds_manifest(self):
        p = self.backup()
        bad = self.approval("restore")
        with self.assertRaisesRegex(GateError, "BACKUP_APPROVAL_MISMATCH"):
            self.engine.restore(self.c, p, execute=True, approval=bad)

    def test_restore_version_drift(self):
        p = self.backup()
        self.c["resources"][0]["version"] = "changed"
        with self.assertRaisesRegex(GateError, "RESTORE_VERSION_MISMATCH"):
            self.engine.restore(self.c, p)

    def test_retention_is_dry_run(self):
        p = self.backup()
        m = json.loads((p / "manifest.json").read_text())
        m["created_at"] = "2000-01-01T00:00:00+00:00"
        (p / "manifest.json").write_bytes(canonical(m))
        r = retention_plan(self.backups, 7)
        self.assertEqual(r["deleted"], 0)
        self.assertEqual(r["eligible_count"], 1)
        self.assertTrue(p.exists())

    def test_cli_redacts_raw_errors(self):
        cfg = self.root / "config.json"
        cfg.write_bytes(canonical(self.c))
        stream = io.StringIO()
        with patch("tools.km_recovery.__main__.preflight", side_effect=ValueError("sensitive-value-must-not-print")), contextlib.redirect_stdout(stream):
            self.assertEqual(main(["preflight", "--config", str(cfg)]), 2)
        self.assertNotIn("sensitive-value", stream.getvalue())

    def test_cli_cannot_delete_retention(self):
        cfg = self.root / "config.json"
        cfg.write_bytes(canonical(self.c))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["retention-plan", "--config", str(cfg), "--days", "7", "--execute"]), 2)


class InventoryTests(unittest.TestCase):
    def row(self, **kw):
        return {"document_id": "synthetic-document", "version": 1, "sha256": "a" * 64, **kw}

    def test_secret_redaction_masks_values_and_sensitive_keys(self):
        secret = "ghp_" + "a" * 30
        result = redact({"nested": [secret], "api_key": "synthetic-only"})
        self.assertNotIn(secret, json.dumps(result))
        self.assertEqual(result["api_key"], "[REDACTED]")

    def test_null_or_unknown_inventory_cannot_match(self):
        for value in [None, "UNKNOWN", "UNVERIFIED"]:
            self.assertEqual(compare_inventory({"schema": value}, {"schema": value}, ["schema"])["status"], "UNVERIFIED")

    def test_inventory_missing_is_unverified(self):
        self.assertEqual(compare_inventory({"schema": 1}, {}, ["schema"])["status"], "UNVERIFIED")

    def test_inventory_mismatch(self):
        self.assertEqual(compare_inventory({"schema": 1}, {"schema": 2}, ["schema"])["status"], "MISMATCH")

    def test_cross_store_matches_with_optional_empty_graph(self):
        d = {"metadata": [self.row(expected_stores=["qdrant", "jobs"])], "qdrant": [self.row()], "neo4j": [], "timescale": [], "jobs": [self.row()], "outbox": []}
        r = reconcile_documents(d)
        self.assertEqual(r["status"], "MATCH")
        self.assertFalse(r["atomic_consistency"])

    def test_orphan_and_missing_reference(self):
        d = {"metadata": [self.row(expected_stores=["qdrant"])], "qdrant": [self.row(version=2)]}
        self.assertEqual(reconcile_documents(d)["status"], "MISMATCH")

    def test_unobserved_store_is_not_pass(self):
        self.assertEqual(reconcile_documents({"metadata": [self.row()]})["status"], "UNVERIFIED")


class MockRunner:
    def __init__(self):
        self.calls = []
        self.version = "16.6"
        self.tables = b"0"

    def run(self, args, env, timeout):
        self.calls.append(args)
        if "--version" in args:
            return b"pg_dump (PostgreSQL) 16.6"
        sql = args[-1]
        if sql == "SHOW server_version;":
            return self.version.encode()
        if "SELECT extversion" in sql:
            return b"2.17.2"
        if "count(*) FROM pg_class" in sql:
            return self.tables
        return b""

    @contextlib.contextmanager
    def stream(self, args, env, timeout):
        self.calls.append(args)
        yield io.BytesIO(b"synthetic native export")


class AdapterTests(Fixture):
    def services(self):
        result = []
        for name, host in [("source", "source.invalid"), ("target", "restore.invalid")]:
            p = self.root / (name + ".service")
            p.write_text("[drill]\nhost=" + host + "\nport=5432\ndbname=" + name + "_db\n")
            p.chmod(0o600)
            result.append({"service_file": str(p), "service_file_sha256": digest_file(p), "service": "drill"})
        return result

    def test_pg_dump_custom_and_globals_no_passwords(self):
        src, _ = self.services()
        runner = MockRunner()
        b = Backend(runner)
        for kind in ["postgresql", "postgresql_globals"]:
            with b.export({"kind": kind, "version": "16.6", "source": src, "timeout_s": 5}) as f:
                self.assertTrue(f.read())
        self.assertTrue(any("--format=custom" in a for a in runner.calls))
        self.assertTrue(any("--dbname=service=drill" in a for a in runner.calls))
        self.assertFalse(any(any(x.startswith("--database=service=") for x in a) for a in runner.calls))
        self.assertTrue(any("--no-role-passwords" in a for a in runner.calls))
        self.assertFalse(any("password=" in " ".join(a) for a in runner.calls))

    def test_timescale_restore_order_and_no_parallel(self):
        src, dst = self.services()
        runner = MockRunner()
        b = Backend(runner)
        artifact = self.root / "sample.dump"
        artifact.write_bytes(b"synthetic")
        b.restore({"kind": "timescaledb", "version": "16.6", "extension_version": "2.17.2", "source": src, "timeout_s": 5}, {**dst, "version": "16.6", "roles_preprovisioned": True}, artifact)
        calls = [" ".join(a) for a in runner.calls]
        pre = next(i for i, a in enumerate(calls) if "timescaledb_pre_restore" in a)
        restore = next(i for i, a in enumerate(calls) if a.startswith("pg_restore ") and "--version" not in a)
        hold = next(i for i, a in enumerate(calls) if "scheduled => false" in a)
        post = next(i for i, a in enumerate(calls) if "timescaledb_post_restore" in a)
        self.assertLess(pre, restore)
        self.assertLess(restore, hold)
        self.assertLess(hold, post)
        self.assertFalse(any(" -j" in a for a in calls))

    def test_nonempty_pg_target_refused(self):
        src, dst = self.services()
        runner = MockRunner()
        runner.tables = b"1"
        with self.assertRaisesRegex(GateError, "PG_TARGET_NOT_EMPTY"):
            Backend(runner).restore({"kind": "postgresql", "source": src, "version": "16.6", "timeout_s": 5}, {**dst, "version": "16.6", "roles_preprovisioned": True}, self.root / "unused")
        self.assertFalse(any(a[0] == "pg_restore" and "--version" not in a for a in runner.calls))

    def test_globals_require_role_mapping_and_never_apply_raw_role_sql(self):
        runner = MockRunner()
        b = Backend(runner)
        r = {"kind": "postgresql_globals", "version": "16.6", "timeout_s": 5}
        with self.assertRaisesRegex(GateError, "ROLE_MAPPING_REQUIRES_OWNER"):
            b.restore(r, {"version": "16.6"}, self.root / "unused")
        result = b.restore(r, {"version": "16.6", "roles_preprovisioned": True, "roles_evidence_sha256": "2" * 64}, self.root / "unused")
        self.assertIn("NOT_EXECUTED", result)
        self.assertEqual(runner.calls, [])

    def test_pg_version_drift(self):
        src, _ = self.services()
        runner = MockRunner()
        runner.version = "17.1"
        with self.assertRaisesRegex(GateError, "PG_VERSION_DRIFT"):
            with Backend(runner).export({"kind": "postgresql", "source": src, "version": "16.6", "timeout_s": 5}):
                pass

    def test_http_credentials_and_plain_http_rejected(self):
        for url in ["https://user:synthetic@example.invalid", "http://example.invalid", "https://example.invalid/path"]:
            with self.subTest(url=url), self.assertRaises(GateError):
                HTTP({"url": url}, 1)

    def test_unsafe_tar_rejected_before_writes(self):
        p = self.root / "unsafe.tar"
        with tarfile.open(p, "w") as t:
            info = tarfile.TarInfo("../escape")
            info.size = 1
            t.addfile(info, io.BytesIO(b"x"))
        target = self.root / "restore-files"
        target.mkdir(mode=0o700)
        with self.assertRaisesRegex(GateError, "UNSAFE_ARCHIVE"):
            Backend().restore({"kind": "files", "version": "fixture-v1", "timeout_s": 5, "estimated_bytes": 4096}, {"version": "fixture-v1", "directory": str(target)}, p)
        self.assertEqual(list(target.iterdir()), [])

    def test_source_secret_filename_refused(self):
        with self.assertRaisesRegex(GateError, "SECRET_FILE_REJECTED"):
            with Backend().export({"kind": "files", "source_root": str(self.source), "files": [".env"], "timeout_s": 5}):
                pass

    def test_runner_timeout(self):
        with self.assertRaisesRegex(GateError, "COMMAND_TIMEOUT"):
            Runner().run(["python3", "-c", "import time;time.sleep(2)"], {"PATH": os.defpath}, 0.02)

    def test_qdrant_snapshot_sequence_uses_mock_only(self):
        calls = []
        class MockHTTP:
            def __init__(self, cfg, timeout):
                pass
            def json(self, method, path):
                calls.append((method, path))
                return {"version": "1.16.2"} if path == "/" else {"result": {"name": "synthetic.snapshot", "size": 3, "checksum": hashlib.sha256(b"abc").hexdigest()}}
            @contextlib.contextmanager
            def request(self, method, path):
                calls.append((method, path))
                yield io.BytesIO(b"abc")
        with Backend(http_factory=MockHTTP).export({"kind": "qdrant", "version": "1.16.2", "timeout_s": 5, "source": {}, "collection": "fixture"}) as f:
            self.assertEqual(f.read(), b"abc")
        self.assertEqual([m for m, _ in calls], ["GET", "POST", "GET"])
        self.assertFalse(any(m == "DELETE" for m, _ in calls))

    def test_qdrant_existing_target_refused_before_upload(self):
        class Response:
            status = 200
        class Connection:
            def request(self, *args, **kwargs):
                pass
            def getresponse(self):
                return Response()
            def close(self):
                pass
        h = HTTP({"url": "https://restore.invalid"}, 1)
        with patch.object(h, "connect", return_value=Connection()), self.assertRaisesRegex(GateError, "QDRANT_TARGET_NOT_EMPTY"):
            h.upload_new("fixture", self.root / "unused")

    def test_redirect_is_not_followed(self):
        class Connection:
            calls = 0
            def request(self, *args, **kwargs):
                self.calls += 1
            def getresponse(self):
                return type("Response", (), {"status": 302})()
            def close(self):
                pass
        h = HTTP({"url": "https://restore.invalid"}, 1)
        conn = Connection()
        with patch.object(h, "connect", return_value=conn), self.assertRaisesRegex(GateError, "HTTP_REQUEST_REJECTED"):
            with h.request("GET", "/"):
                pass
        self.assertEqual(conn.calls, 1)

    def test_neo4j_dump_is_offline_and_never_stops_service(self):
        home = self.root / "offline-graph"
        home.mkdir(mode=0o700)
        class NeoRunner(MockRunner):
            def run(self, args, env, timeout):
                self.calls.append(args)
                return b"2026.03.1"
        runner = NeoRunner()
        with Backend(runner).export({"kind": "neo4j_offline", "version": "2026.03.1", "database": "fixture", "source_offline": True, "source": {"home": str(home)}, "timeout_s": 5}) as f:
            self.assertTrue(f.read())
        self.assertTrue(any("--to-stdout" in a for a in runner.calls))
        self.assertFalse(any(any(x in a for x in ["stop", "restart", "docker"]) for a in runner.calls))

    def test_source_symlink_refused(self):
        (self.source / "link.txt").symlink_to(self.source / "sample.txt")
        with self.assertRaisesRegex(GateError, "SOURCE_FILE_REJECTED"):
            with Backend().export({"kind": "files", "source_root": str(self.source), "files": ["link.txt"], "timeout_s": 5, "estimated_bytes": 4096}):
                pass

    def test_restore_staging_must_not_be_backup_directory(self):
        self.c["restore_target"]["staging_root"] = str(self.backups)
        with self.assertRaisesRegex(GateError, "RESTORE_STAGING_OVERLAP"):
            restore_gate(self.c)

    @unittest.skipUnless(shutil.which("age") and shutil.which("age-keygen"), "需本機 age，未安裝時不宣稱加密測試通過")
    def test_real_age_and_native_tar_synthetic_roundtrip(self):
        key = self.root / "age-key"
        subprocess.run(["age-keygen", "-o", str(key)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        key.chmod(0o600)
        recipient = subprocess.check_output(["age-keygen", "-y", str(key)], text=True).strip()
        self.c["encryption"] = {"recipients": [recipient], "identity_file": str(key)}
        target = self.root / "recovered"
        target.mkdir(mode=0o700)
        self.c["restore_target"]["resources"]["sample"] = {"version": "fixture-v1", "directory": str(target)}
        engine = Engine(Backend(), AgeCipher(), lambda _: GOOD)
        p = Path(engine.backup(self.c, execute=True, approval=self.approval())["path"])
        self.assertNotIn(b"synthetic source", (p / "sample.age").read_bytes())
        engine.restore(self.c, p, execute=True, approval=self.approval("restore", manifest=p / "manifest.json"))
        self.assertEqual((target / "sample.txt").read_text(), "synthetic source")

    def test_capacity_gate_accounts_for_same_fs_qdrant_snapshot_without_double_counting(self):
        cfg = copy.deepcopy(self.c)
        cfg["resources"] = [
            {
                "id": "prod_qdrant",
                "kind": "qdrant",
                "version": "1.16.2",
                "collection": "synth_col",
                "deployment_mode": "single_node_verified",
                "source_snapshot_capacity_verified": True,
                "source_capacity_evidence_sha256": "a" * 64,
                "source_snapshot_same_filesystem": True,
                "estimated_bytes": 10 * 1024**3,
                "timeout_s": 60,
                "source": {"url": "https://restore.invalid"},
            }
        ]
        cfg["limits"]["reserve_factor"] = 3
        cfg["limits"]["min_free_bytes"] = 20 * 1024**3
        cfg["limits"]["source_snapshot_overhead_factor"] = 1.2
        # 預期：3*10 GiB (backup_work) + 1.2*10 GiB (snapshot) + 20 GiB (min_free) = 62 GiB，不重複計入 min_free
        expected = int(30 * 1024**3 + 12 * 1024**3 + 20 * 1024**3)
        res = preflight(cfg, probe=lambda _: {**GOOD, "free_bytes": expected})
        self.assertEqual(res["required_free_bytes"], expected)
        self.assertEqual(res["capacity_breakdown"]["backup_work_bytes"], 30 * 1024**3)
        self.assertEqual(res["capacity_breakdown"]["source_snapshot_bytes"], 12 * 1024**3)
        self.assertEqual(res["capacity_breakdown"]["min_free_bytes"], 20 * 1024**3)
        with self.assertRaisesRegex(GateError, "CAPACITY_INSUFFICIENT"):
            preflight(cfg, probe=lambda _: {**GOOD, "free_bytes": expected - 1})


class ControlledPolicyAuthorizationTests(Fixture):
    def setUp(self):
        super().setUp()
        # 此類只測授權語意；OS 信任分離在獨立測試驗證，不宣稱正式政策可執行。
        authority = patch("tools.km_recovery.core._controlled_authority")
        authority.start()
        self.addCleanup(authority.stop)


    def _setup_policy(self, *, actions=None, ops=None, host=None, uid=None, env_id=None, expires_offset=86400 * 90, allowed_ids=None):
        import socket
        from tools.km_recovery.core import config_scope_sha256

        cfg = copy.deepcopy(self.c)
        pol_path = self.root / "controlled-policy.json"
        audit_path = self.root / "recovery-audit.jsonl"
        cfg["approval_trust"] = {
            "mode": "controlled_policy",
            "policy_file": str(pol_path),
            "audit_log_file": str(audit_path),
        }
        scope_sha = config_scope_sha256(cfg)
        policy = {
            "schema_version": 1,
            "mode": "controlled_policy",
            "approved_by": "km-owner",
            "approved_at_utc": "2026-11-30T00:00:00Z",
            "environment": cfg["environment"],
            "environment_id": env_id or cfg["environment_id"],
            "allowed_hostname": host or socket.gethostname(),
            "allowed_uid": os.getuid() if uid is None else uid,
            "allowed_operations": ops or ["backup", "restore"],
            "allowed_resource_ids": allowed_ids if allowed_ids is not None else [r["id"] for r in cfg["resources"]],
            "allowed_actions": actions if actions is not None else ["backup_core", "restore_isolated"],
            "config_sha256": scope_sha,
            "review_expires_at_epoch": int(time.time()) + expires_offset,
        }
        pol_path.write_text(json.dumps(policy, ensure_ascii=False), encoding="utf-8")
        pol_path.chmod(0o600)
        cfg["approval_trust"]["policy_sha256"] = digest_file(pol_path)
        return cfg, pol_path, audit_path

    def test_controlled_policy_backup_and_restore_roundtrip_with_audit_log(self):
        cfg, pol_path, audit_path = self._setup_policy()
        target = self.root / "recovered-policy"
        target.mkdir(mode=0o700)
        cfg["restore_target"]["resources"]["sample"] = {"version": "fixture-v1", "directory": str(target)}
        # 更新 config 後重綁 scope_sha 與 policy_sha
        from tools.km_recovery.core import config_scope_sha256
        pol = json.loads(pol_path.read_text())
        pol["config_sha256"] = config_scope_sha256(cfg)
        pol_path.write_text(json.dumps(pol, ensure_ascii=False), encoding="utf-8")
        cfg["approval_trust"]["policy_sha256"] = digest_file(pol_path)

        engine = Engine(Backend(), FakeCipher(), lambda _: GOOD)
        res = engine.backup(cfg, execute=True, approval=pol_path)
        backup_dir = Path(res["path"])
        manifest_sha = digest_file(backup_dir / "manifest.json")

        # 還原需獨立指定 manifest_sha256
        restore_ap = self.root / "restore-run.json"
        restore_ap.write_text(json.dumps({"policy_sha256": cfg["approval_trust"]["policy_sha256"], "manifest_sha256": manifest_sha}), encoding="utf-8")
        restore_ap.chmod(0o600)
        engine.restore(cfg, backup_dir, execute=True, approval=restore_ap)
        self.assertEqual((target / "sample.txt").read_text(), "synthetic source")

        lines = [json.loads(l) for l in audit_path.read_text().splitlines() if l.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual([x["outcome"] for x in lines], ["APPROVED", "APPROVED"])
        self.assertEqual([x["operation"] for x in lines], ["backup", "restore"])

    def test_controlled_policy_rejects_tampered_policy_and_logs_denial(self):
        cfg, pol_path, audit_path = self._setup_policy()
        pol_path.write_text(pol_path.read_text() + " ", encoding="utf-8")
        with self.assertRaisesRegex(GateError, "APPROVAL_POLICY_MISMATCH"):
            authorize(cfg, "backup", pol_path)
        entries = [json.loads(l) for l in audit_path.read_text().splitlines() if l.strip()]
        self.assertEqual(entries[-1]["outcome"], "DENIED")
        self.assertEqual(entries[-1]["error_code"], "APPROVAL_POLICY_MISMATCH")

    def test_controlled_policy_rejects_host_uid_and_env_mismatch(self):
        cfg_h, pol_h, _ = self._setup_policy(host="other-host.invalid")
        with self.assertRaisesRegex(GateError, "APPROVAL_HOST_MISMATCH"):
            authorize(cfg_h, "backup", pol_h)

        cfg_u, pol_u, _ = self._setup_policy(uid=os.getuid() + 99999)
        with self.assertRaisesRegex(GateError, "APPROVAL_UID_MISMATCH"):
            authorize(cfg_u, "backup", pol_u)

        cfg_e, pol_e, _ = self._setup_policy(env_id="wrong-env")
        with self.assertRaisesRegex(GateError, "APPROVAL_ENVIRONMENT_MISMATCH"):
            authorize(cfg_e, "backup", pol_e)

    def test_controlled_policy_rejects_unlisted_resource_and_expired_review(self):
        cfg_s, pol_s, _ = self._setup_policy(allowed_ids=["other_only"])
        with self.assertRaisesRegex(GateError, "APPROVAL_SCOPE_MISMATCH"):
            authorize(cfg_s, "backup", pol_s)

        cfg_x, pol_x, _ = self._setup_policy(expires_offset=-10)
        with self.assertRaisesRegex(GateError, "APPROVAL_EXPIRED"):
            authorize(cfg_x, "backup", pol_x)

        cfg_too_long, pol_tl, _ = self._setup_policy(expires_offset=400 * 86400)
        with self.assertRaisesRegex(GateError, "APPROVAL_EXPIRED"):
            authorize(cfg_too_long, "backup", pol_tl)

    def test_controlled_policy_keeps_qdrant_snapshot_and_restore_manifest_gates(self):
        cfg, pol_path, _ = self._setup_policy(actions=["backup_core"])
        cfg["resources"][0] = {
            "id": "sample",
            "kind": "qdrant",
            "version": "1.16.2",
            "collection": "col1",
            "deployment_mode": "single_node_verified",
            "source_snapshot_capacity_verified": True,
            "source_capacity_evidence_sha256": "a" * 64,
            "estimated_bytes": 1024,
            "timeout_s": 10,
            "source": {"url": "https://restore.invalid"},
        }
        from tools.km_recovery.core import config_scope_sha256
        pol = json.loads(pol_path.read_text())
        pol["config_sha256"] = config_scope_sha256(cfg)
        pol_path.write_text(json.dumps(pol, ensure_ascii=False), encoding="utf-8")
        cfg["approval_trust"]["policy_sha256"] = digest_file(pol_path)
        with self.assertRaisesRegex(GateError, "SNAPSHOT_APPROVAL_REQUIRED"):
            authorize(cfg, "backup", pol_path)

        # restore without manifest_sha256 still rejected
        cfg_r, pol_r, _ = self._setup_policy()
        with self.assertRaisesRegex(GateError, "BACKUP_APPROVAL_MISMATCH"):
            authorize(cfg_r, "restore", pol_r, manifest_sha="b" * 64)


if __name__ == "__main__":
    unittest.main()

class ProtectedAuthorityTests(Fixture):
    def test_executor_owned_authority_is_rejected(self):
        from tools.km_recovery.core import _protected_authority_path
        with self.assertRaises(GateError):
            _protected_authority_path(self.pub)

    def test_missing_independent_trust_anchor_is_rejected(self):
        from tools.km_recovery.core import _controlled_authority
        with patch("tools.km_recovery.core.CONTROLLED_TRUST_ANCHOR", self.root / "missing"):
            with self.assertRaises(GateError):
                _controlled_authority(self.c, {})

    def test_docker_privileged_backup_executor_is_rejected(self):
        from tools.km_recovery.core import _controlled_authority
        with patch("tools.km_recovery.core.os.access", return_value=True):
            with self.assertRaisesRegex(GateError, "PRIVILEGED_EXECUTOR_REJECTED"):
                _controlled_authority(self.c, {})
