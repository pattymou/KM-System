"""純合成狀態測試；不呼叫 Docker、不接資料庫。"""
import copy
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from tools.km_recovery.core import GateError
from tools.km_dev_ready.core import Pipeline, atomic_json, deployment_lock, overlay_source, scan_added, validate_config


class FakeBackend:
    def __init__(self):
        self.current = {'commit': 'old'}
        self.applied = []
        self.verified = []
        self.restore_fail = False
        self.interrupt = False
        self.changed = False

    def preflight(self): pass
    def tests(self): pass
    def stage(self, files): return 'tree'
    def tree(self): return 'changed' if self.changed else 'tree'
    def head(self): return 'before'
    def commit(self, message): return 'new'
    def build(self, tree, commit, provisional=False): return {'commit': commit}
    def snapshot(self): return copy.deepcopy(self.current)
    def apply(self, release):
        self.current = release; self.applied.append(release)
        if self.interrupt: self.interrupt = False; raise InterruptedError()
    def verify(self, release):
        if release.get('fault') or self.restore_fail: raise GateError('ACTUAL_HEALTH_FAILED')
        self.verified.append(release)
    def restore(self, release):
        if self.restore_fail: raise GateError('RESTORE_COMMAND_FAILED')
        self.current = release
    def fault_release(self, good): return {**good, 'fault': True}


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backend = FakeBackend()
        self.pipeline = Pipeline(self.backend, self.root)

    def test_success_publishes_last_good_only_after_verification(self):
        self.pipeline.deploy({'commit': 'new'})
        self.assertEqual(json.loads((self.root/'last_good.json').read_text())['commit'], 'new')
        self.assertEqual(self.backend.verified[-1]['commit'], 'new')

    def test_failed_health_restores_exact_previous_release(self):
        with self.assertRaisesRegex(GateError, 'DEPLOY_FAILED_ROLLBACK_VERIFIED'):
            self.pipeline.deploy({'commit': 'bad', 'fault': True})
        self.assertEqual(self.backend.current, {'commit': 'old'})
        self.assertFalse((self.root/'last_good.json').exists())
        self.assertEqual(json.loads((self.root/'active.json').read_text())['status'], 'ROLLED_BACK')

    def test_rollback_failure_is_not_ready(self):
        self.backend.restore_fail = True
        with self.assertRaisesRegex(GateError, 'ROLLBACK_FAILED'):
            self.pipeline.deploy({'commit': 'bad'})
        self.assertEqual(json.loads((self.root/'active.json').read_text())['status'], 'ROLLBACK_FAILED')
        self.assertFalse((self.root/'last_good.json').exists())

    def test_interruption_also_rolls_back(self):
        self.backend.interrupt = True
        with self.assertRaisesRegex(GateError, 'DEPLOY_FAILED_ROLLBACK_VERIFIED'):
            self.pipeline.deploy({'commit': 'interrupted'})
        self.assertEqual(self.backend.current['commit'], 'old')

    def test_crash_journal_is_recovered_before_next_deploy(self):
        atomic_json(self.root/'active.json', {'status': 'MUTATING', 'previous': {'commit': 'old'}})
        self.backend.current = {'commit': 'half-applied'}
        self.pipeline.recover()
        self.assertEqual(self.backend.current['commit'], 'old')
        self.assertEqual(json.loads((self.root/'active.json').read_text())['status'], 'RECOVERED')

    def test_failed_rollback_can_be_recovered_but_not_ignored(self):
        atomic_json(self.root/'active.json', {'status': 'ROLLBACK_FAILED', 'previous': {'commit': 'old'}})
        self.pipeline.recover()
        self.assertEqual(self.backend.current['commit'], 'old')

    def test_complete_run_includes_realistic_fault_contract(self):
        result = self.pipeline.run([], '合成提交', rehearse=True)
        self.assertEqual(result['status'], 'DEV_READY')
        self.assertEqual(result['rollback_rehearsal'], 'PASS')
        self.assertEqual(self.backend.current['commit'], 'new')
        self.assertFalse(self.backend.current.get('fault', False))

    def test_changed_source_prevents_commit_and_deploy(self):
        self.backend.changed = True
        with self.assertRaisesRegex(GateError, 'SOURCE_CHANGED_DURING_BUILD'):
            self.pipeline.run([], '不應提交')
        self.assertEqual(self.backend.applied, [])

    def test_unexpected_success_of_fault_is_failure(self):
        self.backend.fault_release = lambda good: dict(good)
        with self.assertRaisesRegex(GateError, 'FAULT_RELEASE_UNEXPECTEDLY_READY'):
            self.pipeline.run([], '合成提交', rehearse=True)


class SourceSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'src').mkdir()
        (self.root/'src/a.py').write_bytes(b'approved')

    def test_common_source_is_updated(self):
        overlay_source(self.root, ['src/a.py'], lambda _: b'approved', lambda _: b'new', self.root)
        self.assertEqual((self.root/'src/a.py').read_bytes(), b'new')

    def test_private_runtime_conflict_is_not_overwritten(self):
        with self.assertRaisesRegex(GateError, 'PRIVATE_SOURCE_REVIEW_REQUIRED'):
            overlay_source(self.root, ['src/a.py'], lambda _: b'git-base', lambda _: b'new', self.root)
        self.assertEqual((self.root/'src/a.py').read_bytes(), b'approved')

    def test_common_deletion_is_applied(self):
        overlay_source(self.root, ['src/a.py'], lambda _: b'approved', lambda _: None, self.root)
        self.assertFalse((self.root/'src/a.py').exists())

    def test_new_runtime_module_is_supported(self):
        overlay_source(self.root, ['src/new.py'], lambda _: None, lambda _: b'new', self.root)
        self.assertEqual((self.root/'src/new.py').read_bytes(), b'new')

    def test_governance_does_not_replace_runtime_files(self):
        overlay_source(self.root, ['docs/policy.md'], lambda _: b'x', lambda _: b'y', self.root)
        self.assertFalse((self.root/'docs').exists())

    def test_sensitive_added_token_is_blocked(self):
        with self.assertRaisesRegex(GateError, 'STAGED_SECRET_SUSPECT'):
            scan_added('+' + 'ghp_' + 'a'*40)

    def test_removed_secret_does_not_prevent_safe_cleanup(self):
        scan_added('-'+'ghp_'+'a'*40+'\n+已改為受控參照')

    def test_traversal_cannot_modify_files(self):
        # 非核定 runtime root 不會被當成可套用來源。
        with self.assertRaisesRegex(GateError, 'SOURCE_PATH_TRAVERSAL'):
            overlay_source(self.root, ['src/../../outside'], lambda _: None, lambda _: b'bad', self.root)
        self.assertFalse((self.root.parent/'outside').exists())


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name);root.chmod(0o700)
        f = root/'reference';f.write_text('synthetic');f.chmod(0o600)
        self.c = {'schema_version':1,'environment':'dev_isolated','web_project':'km-dev-isolated','ingress_project':'km-dev-ingress','hostname':socket.gethostname(),'uid':os.getuid(),'public_url':'https://dev.example.invalid:28443','tailscale_ip':'100.100.100.100','state_root':str(root),'approved_source':str(root),'approved_git_base':'a'*40,'max_cpus':6,'max_memory_gib':10,'gpu':0,'health_timeout_s':30,'migration_mode':'none',**{k:str(f) for k in ['compose_env','ingress_env','app_env','credentials_file','approved_manifest']}}

    def test_explicit_dev_configuration(self): self.assertIs(validate_config(self.c), self.c)

    def test_wrong_environment_projects_host_uid_and_gpu_rejected(self):
        for key, value in [('environment','production'),('web_project','main'),('ingress_project','formal'),('hostname','other.invalid'),('uid',os.getuid()+1),('gpu',1),('migration_mode','automatic')]:
            c=copy.deepcopy(self.c);c[key]=value
            with self.assertRaises(GateError): validate_config(c)

    def test_http_wrong_port_and_public_ip_rejected(self):
        for value in ['http://dev.example.invalid:28443','https://dev.example.invalid:443','https://dev.example.invalid:28443/path']:
            c=copy.deepcopy(self.c);c['public_url']=value
            with self.assertRaises(GateError):validate_config(c)
        c=copy.deepcopy(self.c);c['tailscale_ip']='8.8.8.8'
        with self.assertRaises(GateError):validate_config(c)

    def test_authorized_lan_accepts_only_explicit_sources(self):
        self.c.update(network_mode='lan',bind_ip='198.51.100.10',approved_ingress_sources=['198.51.100.10/32','198.51.100.11/32'])
        self.assertIs(validate_config(self.c),self.c)

    def test_lan_wildcard_and_broad_sources_rejected(self):
        self.c.update(network_mode='lan',bind_ip='198.51.100.10',approved_ingress_sources=['198.51.100.0/24'])
        with self.assertRaises(GateError):validate_config(self.c)
        self.c['approved_ingress_sources']=['198.51.100.11/32']
        with self.assertRaises(GateError):validate_config(self.c)

    def test_unknown_network_mode_rejected(self):
        self.c['network_mode']='unrestricted'
        with self.assertRaises(GateError):validate_config(self.c)

    def test_missing_credentials_is_blocked(self):
        self.c['credentials_file']=str(Path(self.temp.name)/'missing')
        with self.assertRaises(GateError):validate_config(self.c)

    def test_global_lock_blocks_other_config_and_worktree(self):
        with patch.dict(os.environ, {'HOME':self.temp.name}):
            with deployment_lock():
                r=subprocess.run([sys.executable,'-B','-m','tools.km_dev_ready','probe-lock'],capture_output=True,text=True)
                self.assertEqual(r.returncode,2)
                self.assertIn('DEV_DEPLOYMENT_LOCKED',r.stdout)

class ComposeScopeTests(unittest.TestCase):
    def test_stopped_target_does_not_block_journal_recovery(self):
        from tools.km_dev_ready.docker import DockerBackend
        b=DockerBackend.__new__(DockerBackend)
        b.cmd=lambda *args, **kw: self.fail('停止容器不得執行 docker exec')
        b.assert_process_safety({'Name':'/km-dev-iso-web','State':{'Running':False}},allow_stopped=True)

    def test_stopped_target_is_rejected_without_recovery(self):
        from tools.km_dev_ready.docker import DockerBackend
        b=DockerBackend.__new__(DockerBackend)
        with self.assertRaisesRegex(GateError,'DEV_PROCESS_NOT_RUNNING'):
            b.assert_process_safety({'Name':'/km-dev-iso-web','State':{'Running':False}})

    def test_recovery_does_not_skip_live_capability_validation(self):
        from tools.km_dev_ready.docker import DockerBackend
        b=DockerBackend.__new__(DockerBackend)
        b.cmd=lambda *args, **kw: '1000'
        with self.assertRaisesRegex(GateError,'NET_ADMIN_NOT_DROPPED'):
            b.assert_process_safety({'Name':'/km-dev-iso-web','State':{'Running':True}},allow_stopped=True)

    def test_web_render_and_deploy_use_same_explicit_profile(self):
        from tools.km_dev_ready.docker import DockerBackend
        b=DockerBackend.__new__(DockerBackend)
        r={'web_env':'env','web_base':'base','web_override':'override'}
        command=b.compose(r,'web')
        self.assertEqual(command[-2:],['--profile','dev-synthetic'])
        self.assertIn('km-dev-isolated',command)
        self.assertNotIn('dev-workers-opt-in',command)

    def test_compose_host_pin_formats_and_duplicates(self):
        from tools.km_dev_ready.docker import extra_host_map
        expected={'identity.dev.invalid':'198.51.100.10'}
        for value in [expected,['identity.dev.invalid:198.51.100.10'],['identity.dev.invalid=198.51.100.10']]:
            self.assertEqual(extra_host_map(value),expected)
        with self.assertRaisesRegex(GateError,'DUPLICATE_HOST_PIN'):
            extra_host_map(['identity.dev.invalid=198.51.100.10','identity.dev.invalid=198.51.100.11'])

    def test_ingress_has_separate_project(self):
        from tools.km_dev_ready.docker import DockerBackend
        b=DockerBackend.__new__(DockerBackend)
        r={'ingress_env':'env','ingress_base':'base','ingress_override':'override'}
        command=b.compose(r,'ingress')
        self.assertIn('km-dev-ingress',command)
        self.assertNotIn('dev-synthetic',command)


class ReviewedOverrideTests(unittest.TestCase):
    def test_pinned_helper_only_and_drift_rejected(self):
        import hashlib
        from tools.km_dev_ready.core import apply_reviewed_overrides
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'src').mkdir();p=root/'src/oidc_control.py';p.write_bytes(b'old')
            pin={'src/oidc_control.py':{'original_sha256':hashlib.sha256(b'old').hexdigest(),'candidate_sha256':hashlib.sha256(b'new').hexdigest()}}
            with self.assertRaisesRegex(GateError,'REVIEWED_RUNTIME_CANDIDATE_DRIFT'):
                apply_reviewed_overrides(root,pin,lambda _:b'unreviewed')
            self.assertEqual(p.read_bytes(),b'old')
            apply_reviewed_overrides(root,pin,lambda _:b'new')
            self.assertEqual(p.read_bytes(),b'new')
            with self.assertRaisesRegex(GateError,'REVIEWED_RUNTIME_BASE_DRIFT'):
                apply_reviewed_overrides(root,pin,lambda _:b'new')
            with self.assertRaisesRegex(GateError,'RUNTIME_OVERRIDE_SCOPE'):
                apply_reviewed_overrides(root,{'src/other.py':{}},lambda _:b'new')

    def test_worker_compose_scope_and_failure_triggers_rollback(self):
        from tools.km_dev_ready.docker import DockerBackend
        b = DockerBackend.__new__(DockerBackend)
        r = {'worker_launch': 'w.env', 'worker_base': 'w.yml', 'worker_override': 'w.ov.yml'}
        cmd = b.compose(r, 'worker')
        self.assertEqual(cmd[-2:], ['--profile', 'dev-integration-approved'])
        self.assertIn('km-dev-isolated', cmd)

        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            events = []
            prev = {'commit': 'prev', 'web_image': 'w0', 'ingress_image': 'i0', 'worker_image': 'wk0'}
            cand = {'commit': 'cand', 'web_image': 'w1', 'ingress_image': 'i1', 'worker_image': 'wk1'}
            class FakeWorkerFailBackend:
                def snapshot(self): return prev
                def apply(self, rel):
                    events.append(('apply', rel['commit']))
                    if rel['commit'] == 'cand':
                        raise GateError('WORKER_EXITED')
                def restore(self, rel): events.append(('restore', rel['commit']))
                def verify(self, rel): events.append(('verify', rel['commit']))
            pipe = Pipeline(FakeWorkerFailBackend(), state)
            with self.assertRaisesRegex(GateError, 'DEPLOY_FAILED_ROLLBACK_VERIFIED'):
                pipe.deploy(cand)
            self.assertEqual(events, [('apply', 'cand'), ('restore', 'prev'), ('verify', 'prev')])
            self.assertEqual(json.loads((state / 'active.json').read_text())['status'], 'ROLLED_BACK')
