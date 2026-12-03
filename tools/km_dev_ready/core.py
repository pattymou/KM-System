"""只允許核定隔離 DEV；外部效果集中在受限 Docker 轉接器。"""
from __future__ import annotations
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit
from tools.km_recovery.core import GateError, require, private_path, canonical, digest_file, metrics


MUTABLE = {'km-dev-iso-web', 'km-dev-iso-ingress'}
ROOTS = ('app/', 'src/', 'km_credentials/', 'frontend/', 'config/')


def atomic_json(path, data):
    path = Path(path)
    tmp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(canonical(data)); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


@contextlib.contextmanager
def deployment_lock():
    # 同帳號所有工作樹／設定檔共用同一 Project 鎖，不能以另設 config 繞過。
    root = Path.home() / '.local/state/km-dev-ready'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    private_path(root, directory=True)
    fd = os.open(root / 'km-dev-isolated.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        require(os.fstat(fd).st_uid == os.getuid(), 'LOCK_OWNER')
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise GateError('DEV_DEPLOYMENT_LOCKED') from None
        yield
    finally: os.close(fd)


def validate_config(c):
    require(c.get('schema_version') == 1, 'CONFIG_SCHEMA')
    require(c.get('environment') == 'dev_isolated', 'DEV_ONLY')
    require(c.get('web_project') == 'km-dev-isolated' and c.get('ingress_project') == 'km-dev-ingress', 'PROJECT_SCOPE')
    require(c.get('hostname') == socket.gethostname(), 'HOST_MISMATCH')
    require(c.get('uid') == os.getuid(), 'UID_MISMATCH')
    u = urlsplit(c.get('public_url', ''))
    require(u.scheme == 'https' and u.hostname and re.fullmatch(r'[A-Za-z0-9.-]+', u.hostname) and not u.username and not u.password and u.port == 28443 and u.path in ('', '/') and not u.query and not u.fragment, 'PUBLIC_URL_SCOPE')
    import ipaddress
    if c.get('network_mode', 'tailnet') == 'lan':
        bind = ipaddress.ip_address(c.get('bind_ip', ''))
        sources = [ipaddress.ip_network(v, strict=True) for v in c.get('approved_ingress_sources', [])]
        require(bind.version == 4 and not bind.is_unspecified and not bind.is_multicast and not bind.is_loopback, 'LAN_BIND_REQUIRED')
        require(0 < len(sources) <= 16 and all(v.version == 4 and v.prefixlen == 32 for v in sources), 'EXPLICIT_LAN_SOURCES_REQUIRED')
        require(str(bind)+'/32' in {str(v) for v in sources}, 'LOCAL_LAN_PROBE_REQUIRED')
    else:
        require(c.get('network_mode', 'tailnet') == 'tailnet', 'NETWORK_MODE')
        require(ipaddress.ip_address(c.get('tailscale_ip', '')) in ipaddress.ip_network('100.64.0.0/10'), 'TAILNET_ONLY')
    for key in ('state_root', 'approved_source'):
        private_path(c.get(key), directory=True)
    for key in ('compose_env', 'ingress_env', 'app_env', 'credentials_file', 'approved_manifest'):
        private_path(c.get(key))
    require(re.fullmatch('[0-9a-f]{40}', c.get('approved_git_base', '')), 'SOURCE_BASE_REQUIRED')
    require(c.get('max_cpus') == 6 and c.get('max_memory_gib') == 10 and c.get('gpu') == 0, 'RESOURCE_BUDGET')
    require(isinstance(c.get('health_timeout_s'), int) and 5 <= c['health_timeout_s'] <= 180, 'HEALTH_TIMEOUT')
    require(c.get('migration_mode') == 'none', 'NO_AUTOMATIC_MIGRATION')
    return c


def scan_added(diff):
    added = '\n'.join(l[1:] for l in diff.splitlines() if l.startswith('+') and not l.startswith('+++'))
    patterns = [r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',
                r'(?:gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{24,}',
                r'AGE-SECRET-KEY-1[A-Z0-9]+',
                r'eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}',
                r'(?:postgres(?:ql)?|https?|neo4j|redis)://[^\s/:]+:[^\s/@]+@']
    require(not any(re.search(p, added) for p in patterns), 'STAGED_SECRET_SUSPECT')


def overlay_source(base, changed, original, candidate, destination):
    """私有 Runtime 與 Git 有差異時拒絕盲目覆蓋；共同基準才可自動套新修改。"""
    dest = Path(destination)
    for name in changed:
        require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'SOURCE_PATH_TRAVERSAL')
        if not name.startswith(ROOTS): continue
        require(not any(x.is_symlink() for x in [dest / name, *(dest / name).parents]), 'SOURCE_SYMLINK')
        require(not any(name.startswith(p) for p in ('config/recovery/', 'config/dev-ready/')), 'NON_RUNTIME_CONFIG_CHANGE')
        p = dest / name
        before, after = original(name), candidate(name)
        actual = p.read_bytes() if p.is_file() else None
        same_text = False
        if actual is not None and before is not None and b'\0' not in actual + before:
            try:
                same_text = actual.decode('utf-8').replace('\r\n', '\n') == before.decode('utf-8').replace('\r\n', '\n')
            except UnicodeDecodeError:
                pass
        require(actual in (before, after) or same_text, 'PRIVATE_SOURCE_REVIEW_REQUIRED')
        if after is None:
            p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            p.write_bytes(after); p.chmod(0o600)


REVIEWED_OVERRIDE_ALLOWLIST = frozenset({
    'src/control_auth_routes.py',
    'src/oidc_control.py',
    'src/graphrag/__init__.py',
    'src/report_numeric/graph.py',
    'src/zone_pages/agent.py',
    'src/zone_pages/stats.py',
    'src/report_numeric/metric_dictionary.json',
    'src/report_numeric/timescale.py',
})


def apply_reviewed_overrides(root, overrides, candidate):
    """只套用逐一審查並核對原始／候選 SHA 的白名單檔案，不修改核准來源包。"""
    require(not overrides or set(overrides) <= REVIEWED_OVERRIDE_ALLOWLIST, 'RUNTIME_OVERRIDE_SCOPE')
    for name, approved in overrides.items():
        target = Path(root) / name
        data = candidate(name)
        require(digest_file(target) == approved['original_sha256'], 'REVIEWED_RUNTIME_BASE_DRIFT')
        require(data is not None and hashlib.sha256(data).hexdigest() == approved['candidate_sha256'], 'REVIEWED_RUNTIME_CANDIDATE_DRIFT')
        target.write_bytes(data)


class Pipeline:
    def __init__(self, backend, state):
        self.b, self.state = backend, Path(state)

    def transition(self, path, data):
        atomic_json(path, data)

    def recover(self):
        journal = self.state / 'active.json'
        if journal.exists():
            data = json.loads(private_path(journal).read_text())
            if data['status'] in ('MUTATING', 'ROLLBACK_FAILED'):
                self.b.restore(data['previous'])
                self.b.verify(data['previous'])
                self.transition(journal, {**data, 'status': 'RECOVERED'})

    def deploy(self, release):
        previous = self.b.snapshot()
        # 第一次異動前將原 image／設定與 invariant 持久化；回復成功前不更新 last_good。
        journal = self.state / 'active.json'
        self.transition(journal, {'status': 'MUTATING', 'release': release, 'previous': previous})
        try:
            self.b.apply(release)
            self.b.verify(release)
        except BaseException:
            try:
                self.b.restore(previous)
                self.b.verify(previous)
                self.transition(journal, {'status': 'ROLLED_BACK', 'release': release, 'previous': previous})
            except BaseException:
                self.transition(journal, {'status': 'ROLLBACK_FAILED', 'release': release, 'previous': previous})
                raise GateError('ROLLBACK_FAILED') from None
            raise GateError('DEPLOY_FAILED_ROLLBACK_VERIFIED') from None
        self.transition(self.state / 'last_good.json', release)
        self.transition(journal, {'status': 'READY', 'release': release})
        return release

    def run(self, files, message, rehearse=False):
        self.b.preflight()
        self.recover()
        self.b.tests()
        tree = self.b.stage(files)
        self.b.build(tree, self.b.head(), provisional=True)
        require(self.b.tree() == tree, 'SOURCE_CHANGED_DURING_BUILD')
        commit = self.b.commit(message)
        require(self.b.tree() == tree, 'COMMIT_TREE_MISMATCH')
        release = self.b.build(tree, commit, provisional=False)
        self.deploy(release)
        if rehearse:
            bad = self.b.fault_release(release)
            try: self.deploy(bad)
            except GateError as e:
                require(e.code == 'DEPLOY_FAILED_ROLLBACK_VERIFIED', 'REHEARSAL_ROLLBACK_FAILED')
            else: raise GateError('FAULT_RELEASE_UNEXPECTEDLY_READY')
            self.b.verify(release)
            atomic_json(self.state / 'rollback-rehearsal.json', {'status': 'PASS', 'commit': commit, 'fault': bad, 'restored': release})
        return {'status': 'DEV_READY', 'commit': commit, 'rollback_rehearsal': 'PASS' if rehearse else 'NOT_RUN', 'release': release}
