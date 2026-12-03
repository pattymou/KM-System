"""停止的 DEV Worker 必須精確對帳；完整初始化才可宣稱就緒。"""
import copy
import unittest
from unittest.mock import Mock
from tools.km_dev_ready.docker import DockerBackend
from tools.km_recovery.core import GateError


class WorkerRecoveryTests(unittest.TestCase):
    def test_rollback_snapshots_current_data_without_rewriting_release_evidence(self):
        import tempfile,json
        from pathlib import Path
        from tools.km_dev_ready.core import atomic_json
        with tempfile.TemporaryDirectory() as directory:
            b=object.__new__(DockerBackend);b.state=Path(directory);b.worker_managed=False
            previous={'web_image':'web','ingress_image':'ingress','data':{'accounts':'historical'}}
            atomic_json(b.state/'last_good.json',previous)
            b.inspect=Mock(side_effect=lambda name:{'Image':'web' if name.endswith('web') else 'ingress'})
            b.data_state=Mock(return_value={'accounts':'current-authorized-state'})
            snapshot=b.snapshot()
            self.assertEqual(snapshot['data'],{'accounts':'current-authorized-state'})
            self.assertEqual(json.loads((b.state/'last_good.json').read_text()),previous)

    def test_numeric_override_paths_still_require_both_exact_hashes(self):
        import tempfile,hashlib
        from pathlib import Path
        from tools.km_dev_ready.core import apply_reviewed_overrides
        for name in ['src/report_numeric/metric_dictionary.json','src/report_numeric/timescale.py','src/control_auth_routes.py']:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);p=root/name;p.parent.mkdir(parents=True);p.write_bytes(b'approved')
                pins={name:{'original_sha256':hashlib.sha256(b'approved').hexdigest(),'candidate_sha256':hashlib.sha256(b'candidate').hexdigest()}}
                with self.assertRaises(GateError):apply_reviewed_overrides(root,pins,lambda _:b'other')
                self.assertEqual(p.read_bytes(),b'approved')
                apply_reviewed_overrides(root,pins,lambda _:b'candidate')
                with self.assertRaises(GateError):apply_reviewed_overrides(root,pins,lambda _:b'candidate')

    def backend(self):
        b=object.__new__(DockerBackend)
        b.c={'stopped_worker_recovery':{'id':'synthetic-id','image':'synthetic-image','revision':'a'*40}}
        b.worker_managed=True
        b.inspect=Mock(return_value={'Id':'synthetic-id','Image':'synthetic-image',
            'Config':{'Labels':{'org.opencontainers.image.revision':'a'*40}},'State':{'Status':'exited'}})
        b.assert_process_safety=Mock()
        return b

    def test_exact_stopped_worker_checks_running_peers(self):
        b=self.backend();self.assertTrue(b.stopped_worker_recovery())
        self.assertEqual(b.assert_process_safety.call_count,2)

    def test_no_approval_keeps_normal_gate(self):
        b=self.backend();b.c={};self.assertFalse(b.stopped_worker_recovery());b.inspect.assert_not_called()

    def test_different_container_image_revision_or_state_is_rejected(self):
        for key in ('id','image','revision'):
            b=self.backend();b.c['stopped_worker_recovery'][key]='different'
            with self.assertRaises(GateError):b.stopped_worker_recovery()
        b=self.backend();b.inspect.return_value['State']['Status']='running'
        with self.assertRaises(GateError):b.stopped_worker_recovery()
        b=self.backend();b.worker_managed=False
        with self.assertRaises(GateError):b.stopped_worker_recovery()

    def test_stopped_peer_is_not_covered_by_worker_recovery(self):
        b=self.backend();b.assert_process_safety.side_effect=GateError('DEV_PROCESS_NOT_RUNNING')
        with self.assertRaises(GateError):b.stopped_worker_recovery()

    def test_model_marker_without_runtime_marker_never_satisfies_wait(self):
        b=self.backend();b.c={'worker_health_timeout_s':1}
        b.inspect.return_value={'Image':'image','Config':{'Labels':{'org.opencontainers.image.revision':'a'*40}},'State':{'Status':'exited'}}
        b.cmd=Mock(return_value='384')
        with self.assertRaisesRegex(GateError,'WORKER_EXITED'):b.wait_worker({'worker_image':'image','commit':'a'*40})
        b.cmd.assert_not_called()
