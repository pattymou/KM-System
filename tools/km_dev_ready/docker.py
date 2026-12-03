"""沿用現有 DEV Compose／Guard／核准私有來源；不提供任意環境部署介面。"""
from __future__ import annotations
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import unittest
import uuid
from datetime import datetime, timezone
import yaml
from app.core.release_metadata import validate_release_identity
from tools.km_recovery.adapters import Runner
from tools.km_recovery.core import GateError, require, private_path, digest_file, metrics
from tools.km_dev_prep.guard import parse_env_contract, validate_env_contract, validate_dev_compose
from .core import atomic_json, scan_added, overlay_source, apply_reviewed_overrides, MUTABLE

WEB = 'km-dev-iso-web'
INGRESS = 'km-dev-iso-ingress'
WORKER = 'km-dev-iso-integration-worker'
META = ('KM_GIT_COMMIT', 'KM_RELEASE_ID', 'KM_IMAGE_DIGEST', 'KM_BUILD_TIMESTAMP')


def extra_host_map(value):
    if isinstance(value, dict): return value
    result = {}
    for row in value or []:
        key, ip = row.split('=', 1) if '=' in row else row.rsplit(':', 1)
        require(key not in result, 'DUPLICATE_HOST_PIN')
        result[key] = ip
    return result


class DockerBackend:
    def __init__(self, config, config_file, repo):
        self.c, self.config_file, self.repo = config, str(config_file), Path(repo)
        self.state = Path(config['state_root'])
        self.env = {'PATH': os.environ.get('PATH', os.defpath), 'HOME': str(Path.home()),
                    'DOCKER_HOST': 'unix:///var/run/docker.sock', 'PYTHONDONTWRITEBYTECODE': '1'}
        self.protected = None
        self.inputs = None
        self.test_counts = {}
        self.worker_managed = config.get('deploy_worker') is True and config.get('integration_worker_authorized') is True
        self.runner = Runner()

    def cmd(self, argv, *, input=None, timeout=180, log=None):
        # 沿用已測試的行程群組／timeout 清理，避免中斷後舊部署命令繼續執行。
        if input is not None:
            # 固定 DEV stdin 程式僅傳遞非 Secret 路徑／探測目標；不經 shell。
            import signal
            p = subprocess.Popen(['nice', '-n', '19', 'ionice', '-c', '3', *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=self.env, start_new_session=True)
            try:
                out, _ = p.communicate(input, timeout=timeout)
                require(p.returncode == 0, 'COMMAND_FAILED')
            except BaseException:
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                raise
            finally:
                for stream in (p.stdin, p.stdout):
                    if stream and not stream.closed: stream.close()
        else:
            out = self.runner.run(argv, self.env, timeout).decode()
        if log:
            fd = os.open(log, os.O_CREAT | os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'w') as f: f.write(out)
        return out

    def git(self, *args):
        return self.cmd(['git', '-C', str(self.repo), *args])

    def head(self): return self.git('rev-parse', 'HEAD').strip()
    def tree(self): return self.git('write-tree').strip()

    def blob(self, revision, name):
        r = subprocess.run(['git', '-C', str(self.repo), 'show', revision + ':' + name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.env)
        return r.stdout if r.returncode == 0 else None

    def inspect(self, name):
        return json.loads(self.cmd(['docker', 'inspect', name]))[0]

    def fingerprints(self):
        ids = self.cmd(['docker', 'ps', '-aq', '--filter', 'name=km-', '--filter', 'name=kb-']).split()
        out = {}
        for id in ids:
            d = self.inspect(id)
            if d['Name'].lstrip('/') in MUTABLE or (self.worker_managed and d['Name'].lstrip('/')==WORKER): continue
            out[d['Name']] = {'id': d['Id'], 'image': d['Image'], 'state': d['State']['Status'],
                              'started': d['State']['StartedAt'], 'restarts': d['RestartCount']}
        return out

    def input_hashes(self):
        return {key: digest_file(private_path(self.c[key])) for key in ('app_env', 'credentials_file', 'compose_env', 'ingress_env')+ (('worker_env','worker_launch','worker_base') if self.worker_managed else ())}

    def pending(self):
        names = set(self.git('diff', '--name-only', 'HEAD').splitlines())
        names.update(self.git('ls-files', '--others', '--exclude-standard').splitlines())
        return names

    def working_stamp(self):
        return {name: digest_file(self.repo / name) if (self.repo / name).is_file() else None for name in sorted(self.pending())}

    def stopped_worker_recovery(self):
        expected=self.c.get('stopped_worker_recovery')
        if not expected:return False
        require(self.worker_managed, 'WORKER_RECOVERY_UNAPPROVED')
        d=self.inspect(WORKER)
        require(set(expected)=={'id','image','revision'} and
                d['Id']==expected['id'] and d['Image']==expected['image'] and
                d['Config']['Labels'].get('org.opencontainers.image.revision')==expected['revision'] and
                d['State']['Status']=='exited', 'WORKER_RECOVERY_BASELINE_MISMATCH')
        for name in (WEB, INGRESS): self.assert_process_safety(self.inspect(name))
        return True

    def preflight(self):
        require(Path(self.git('rev-parse', '--show-toplevel').strip()) == self.repo == Path(self.c['workspace']), 'WORKSPACE_MISMATCH')
        require(self.git('branch', '--show-current').strip() == self.c['branch'] != 'main', 'BRANCH_MISMATCH')
        require(self.git('config', '--get', 'remote.origin.url').strip() == self.c['remote'], 'REMOTE_MISMATCH')
        require(self.cmd(['docker', 'info', '--format', '{{.ID}}']).strip() == self.c['engine_id'], 'DOCKER_ENGINE_MISMATCH')
        if self.c.get('network_mode') == 'lan':
            addresses = json.loads(self.cmd(['ip', '-j', '-4', 'addr', 'show']))
            require(self.c['bind_ip'] in {v['local'] for a in addresses for v in a.get('addr_info', [])}, 'LAN_ADDRESS_MISMATCH')
        else:
            require(self.cmd(['tailscale', 'ip', '-4']).strip() == self.c.get('bind_ip', self.c.get('tailscale_ip')), 'TAILSCALE_MISMATCH')
        env = parse_env_contract(Path(self.c['app_env']))
        require(validate_env_contract(env, require_real_secrets=True).passed, 'DEV_ENV_GATE')
        require(env.get('KM_INSTANCE_ID') == 'dev' and env.get('KM_DEV_PUBLIC_ORIGIN') == self.c['public_url'], 'AUTH_ORIGIN_MISMATCH')
        if env.get('KM_OIDC_ENABLED') == 'true':
            approval = self.c.get('oidc_registration', {})
            require(approval.get('approved') is True and approval.get('client_id') == env.get('KM_OIDC_CLIENT_ID') == 'km-dev-iso', 'OIDC_UNAPPROVED')
            require(env.get('KM_OIDC_ISSUER') == approval.get('issuer') and env.get('KM_OIDC_CLIENT_AUTH_METHOD') == 'client_secret_basic', 'OIDC_ISSUER_OR_AUTH_METHOD')
            require(env.get('KM_OIDC_REDIRECT_URI') == approval.get('redirect_uri') == self.c['public_url']+'/oidc/callback', 'OIDC_REDIRECT_MISMATCH')
            require(env.get('KM_OIDC_POST_LOGOUT_REDIRECT_URI') == self.c['public_url']+'/signed-out' and env.get('KM_OIDC_CLIENT_SECRET_FILE') == '/run/dev-tls/oidc-client.secret', 'OIDC_SECRET_OR_LOGOUT_SCOPE')
        else:
            require(env.get('KM_OIDC_ENABLED') == 'false', 'OIDC_UNAPPROVED')
        require(validate_dev_compose(self.repo / 'deploy/dev-isolated/docker-compose.dev.yml', runtime_authorized=True, max_mem_gib=10).passed, 'COMPOSE_GATE')
        m = metrics(self.state)
        require(m['free_bytes'] >= 40 * 1024**3 and m['available_memory_bytes'] >= 20 * 1024**3 and m['load_per_cpu'] <= .7, 'RESOURCE_HEADROOM')
        for name, project, service in [(WEB, 'km-dev-isolated', 'dev_web'), (INGRESS, 'km-dev-ingress', 'ingress')]:
            d = self.inspect(name); labels = d['Config']['Labels']
            require(labels.get('com.docker.compose.project') == project and labels.get('com.docker.compose.service') == service, 'RUNTIME_TARGET_MISMATCH')
        self.start_head = self.head()
        self.protected, self.inputs = self.fingerprints(), self.input_hashes()
        journal = self.state / 'active.json'
        recovering = journal.exists() and json.loads(private_path(journal).read_text()).get('status') in ('MUTATING', 'ROLLBACK_FAILED')
        # Only a pinned failed DEV worker may use static checks before repair;
        # every deployed candidate still passes the complete process gate.
        stopped_worker = self.stopped_worker_recovery()
        previous = self.state / 'last_good.json'
        mounts = json.loads(private_path(previous).read_text()).get('mounts',self.c['mounts']) if previous.exists() else self.c['mounts']
        self.assert_runtime_safety(allow_stopped=recovering or bool(stopped_worker),expected_mounts=mounts)
        atomic_json(self.state / 'preflight.json', {'status': 'PASS', 'head': self.head(), 'protected_container_count': len(self.protected), 'inputs_sha256': self.inputs})

    def tests(self):
        stamp = self.working_stamp()
        core_suites = ['tests/recovery', 'tests/dev_prep', 'tests/dev_ready']
        suites = self.c.get('test_suites', core_suites)
        require(set(core_suites).issubset(suites), 'CORE_TEST_SUITES_REQUIRED')
        changed_runtime = [n for n in self.pending() if n.startswith(('app/', 'src/', 'km_credentials/', 'frontend/'))]
        require(not changed_runtime or bool(set(suites) - set(core_suites)), 'RELATED_TEST_SUITE_REQUIRED')
        for directory in suites:
            require(directory.startswith('tests/') and '..' not in Path(directory).parts and (self.repo / directory).is_dir(), 'TEST_SCOPE_REQUIRED')
            if directory in self.c.get('pytest_suites', []):
                dependency = self.c.get('test_dependency_path', '')
                require(not dependency or (Path(dependency).is_absolute() and Path(dependency).is_dir()), 'TEST_DEPENDENCY_PATH')
                # 沿用既有 pytest 測試；禁止載入上層正式 DB fixture／外部 plugin。
                script = """import os,sys
if sys.argv[2]:sys.path.append(sys.argv[2])
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
import pytest
class Count:
 def pytest_sessionfinish(self,session,exitstatus):print('KM_TEST_COUNT='+str(session.testscollected))
code=pytest.main(['--confcutdir='+sys.argv[1],'-q','-p','no:cacheprovider',sys.argv[1]],plugins=[Count()])
print('KM_TEST_SUCCESS='+str(int(code==0)))
"""
                output = self.cmd(['python3', '-B', '-c', script, directory, dependency], log=self.state / ('pytest-' + uuid.uuid4().hex + '.log'))
                require('KM_TEST_SUCCESS=1' in output.splitlines(), 'RELATED_REGRESSION_FAILED')
                count = int(output.split('KM_TEST_COUNT=')[-1].splitlines()[0])
                require(count > 0, 'EMPTY_TEST_SUITE')
                self.test_counts[directory] = count
                continue
            # unittest discovery 明確限定，不載入專案 root conftest／正式 DB fixture。
            dependency = self.c.get('test_dependency_path', '')
            require(not dependency or (Path(dependency).is_absolute() and Path(dependency).is_dir()), 'TEST_DEPENDENCY_PATH')
            script = "import unittest,sys;sys.path.extend([sys.argv[2]] if sys.argv[2] else []);r=unittest.TextTestRunner(verbosity=1).run(unittest.TestLoader().discover(sys.argv[1]));print('KM_TEST_COUNT='+str(r.testsRun));sys.exit(not r.wasSuccessful())"
            output = self.cmd(['python3', '-B', '-W', 'error::ResourceWarning', '-c', script, directory, dependency])
            count = int(output.split('KM_TEST_COUNT=')[-1].strip())
            require(count > 0, 'EMPTY_TEST_SUITE')
            self.test_counts[directory] = count
        require(stamp == self.working_stamp(), 'SOURCE_CHANGED_DURING_TESTS')
        self.test_stamp = stamp
        atomic_json(self.state / 'tests.json', {'status': 'PASS', 'counts': self.test_counts})

    def stage(self, files):
        names = set(files)
        require(names == self.pending(), 'EXPLICIT_FILES_REQUIRED')
        for name in names:
            p = Path(name)
            require(not p.is_absolute() and '..' not in p.parts and not any(x.is_symlink() for x in [self.repo / p, *(self.repo / p).parents]), 'UNSAFE_STAGE_PATH')
        require(self.working_stamp() == self.test_stamp, 'SOURCE_CHANGED_AFTER_TESTS')
        if names: self.git('add', '--', *sorted(names))
        scan_added(self.git('diff', '--cached', '--unified=0'))
        self.git('diff', '--cached', '--check')
        require(not self.git('diff', '--name-only').strip(), 'UNSTAGED_CHANGES')
        return self.tree()

    def commit(self, message):
        if self.git('diff', '--cached', '--name-only').strip():
            require(bool(message.strip()), 'COMMIT_MESSAGE_REQUIRED')
            self.git('commit', '-m', message)
        require(not self.git('status', '--porcelain').strip(), 'DIRTY_AFTER_COMMIT')
        return self.head()

    def source(self, tree, directory):
        src = private_path(self.c['approved_source'], directory=True)
        baseline = json.loads(private_path(self.c['approved_manifest']).read_text())
        actual_files = {str(p.relative_to(src)) for p in src.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
        require(actual_files == set(baseline), 'UNREVIEWED_SOURCE_FILE')
        require(not any(p.is_symlink() for p in src.rglob('*')), 'SOURCE_SYMLINK')
        for name, expected in baseline.items():
            require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'SOURCE_PATH_TRAVERSAL')
            require(digest_file(src / name) == expected, 'APPROVED_SOURCE_DRIFT')
        shutil.copytree(src, directory, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        changed = self.git('diff', '--name-only', self.c['approved_git_base'], tree).splitlines()
        require(not any(n.startswith(('requirements', 'pyproject.toml', 'poetry.lock', 'uv.lock')) for n in changed), 'DEPENDENCY_REBASE_REVIEW_REQUIRED')
        runtime_changes = [n for n in changed if n.startswith(('app/', 'src/', 'km_credentials/', 'frontend/')) or (n.startswith('config/') and not n.startswith(('config/recovery/', 'config/dev-ready/')))]
        if self.c.get('integration_inbound_only'):
            runtime_changes = [n for n in runtime_changes if not n.startswith('src/csit_integration_v1/')]
        # 逐檔核准的私有差異由下方原始／候選雙 SHA Gate 套用，不能先以一般 overlay 覆寫。
        runtime_changes = [n for n in runtime_changes if n not in self.c.get('reviewed_runtime_overrides', {})]
        overlay_source(src, runtime_changes, lambda n: self.blob(self.c['approved_git_base'], n), lambda n: self.blob(tree, n), directory)
        apply_reviewed_overrides(directory, self.c.get('reviewed_runtime_overrides', {}), lambda name: self.blob(tree, name))
        # 沿用 Worker 已核准的 CPU 模型；離線複製到唯讀映像，不下載、不新增服務或掛載。
        model_dest = directory / 'dev-offline-model'
        model = self.c.get('offline_embedding')
        if model:
            model_src = private_path(model['directory'], directory=True)
            files = {str(p.relative_to(model_src)): p for p in model_src.rglob('*') if p.is_file()}
            require(not any(p.is_symlink() for p in model_src.rglob('*')), 'OFFLINE_MODEL_SYMLINK')
            require(set(files) == set(model['manifest']) and all(digest_file(p) == model['manifest'][n] for n, p in files.items()), 'OFFLINE_MODEL_DRIFT')
            shutil.copytree(model_src, model_dest)
        else:
            model_dest.mkdir(mode=0o700)
        integration_root = directory / 'km_dev_integration'
        integration_root.mkdir(mode=0o700, exist_ok=True)
        (directory/'contracts').mkdir(mode=0o700,exist_ok=True)
        if self.c.get('integration_inbound_only'):
            # 核准 Runtime 同名 package 含資料區授權差異；整包以獨立 namespace 載入，不覆蓋或混用。
            prefix = 'src/csit_integration_v1/'
            for name in self.git('ls-tree', '-r', '--name-only', tree, '--', prefix).splitlines():
                data = self.blob(tree, name)
                target = integration_root / name.removeprefix(prefix)
                require(data is not None and not target.exists(), 'INTEGRATION_PRIVATE_SOURCE_CONFLICT')
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                target.write_bytes(data); target.chmod(0o600)
            # The relocated package still validates the canonical callback wire
            # contract. Ship the reviewed schemas alongside both namespaces.
            prefix='contracts/csit-km-integration-v1/'
            for name in self.git('ls-tree','-r','--name-only',tree,'--',prefix).splitlines():
                data=self.blob(tree,name);target=directory/name
                require(data is not None and (not target.exists() or target.read_bytes()==data),'CONTRACT_PRIVATE_SOURCE_CONFLICT')
                target.parent.mkdir(parents=True,exist_ok=True,mode=0o700);target.write_bytes(data);target.chmod(0o600)
        for name in ('Dockerfile.dev', 'dev_entry.py', 'network_guard.py', 'integration_worker.py'):
            data = self.blob(tree, 'deploy/dev-isolated/' + name)
            require(data is not None, 'BUILD_INPUT_MISSING')
            (directory / name).write_bytes(data)
        (directory / 'dev-numeric-rules.json').write_bytes(self.blob(tree, 'config/csit-integration-v1.numeric-rules.json'))
        manifest = {str(p.relative_to(directory)): digest_file(p) for p in sorted(directory.rglob('*')) if p.is_file()}
        atomic_json(directory.parent / 'source-manifest.json', manifest)
        return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()

    def env_copy(self, source, dest, updates):
        values = parse_env_contract(Path(source)); values.update({k: str(v) for k, v in updates.items()})
        require(all('\n' not in k and '\n' not in v for k, v in values.items()), 'ENV_FORMAT')
        dest.write_text('\n'.join(k + '=' + v for k, v in values.items()) + '\n'); dest.chmod(0o600)
        return str(dest)

    def freeze(self, tree, directory):
        directory.mkdir(mode=0o700)
        for name in ['docker-compose.dev.yml', 'network_guard.py', 'ingress/docker-compose.ingress.yml', 'ingress/Dockerfile', 'ingress/nginx.conf', 'ingress/tls_entrypoint.py']:
            p = directory / name; p.parent.mkdir(mode=0o700, exist_ok=True)
            data = self.blob(tree, 'deploy/dev-isolated/' + name); require(data is not None, 'DEPLOY_INPUT_MISSING'); p.write_bytes(data); p.chmod(0o600)

    def compose(self, release, target):
        if target=='worker':
            return ['docker','compose','--project-name','km-dev-isolated','--env-file',release['worker_launch'],'-f',release['worker_base'],'-f',release['worker_override'],'--profile','dev-integration-approved']
        key = 'web' if target == 'web' else 'ingress'
        project = 'km-dev-isolated' if key == 'web' else 'km-dev-ingress'
        return ['docker', 'compose', '--project-name', project, '--env-file', release[key + '_env'], '-f', release[key + '_base'], '-f', release[key + '_override']] + (['--profile', 'dev-synthetic'] if key == 'web' else [])

    def write_overrides(self, release):
        root = Path(release['directory'])
        for key, service in [('web', 'dev_web'), ('ingress', 'ingress')]:
            body = {'image': release[key + '_tag'], 'pull_policy': 'never'}
            if key == 'web': body['environment'] = release['metadata']
            file = root / (key + '-override.yml'); file.write_text(yaml.safe_dump({'services': {service: body}}, sort_keys=False)); file.chmod(0o600)
            release[key + '_override'] = str(file)
        if release.get('worker_image'):
            file=root/'worker-override.yml'
            file.write_text(yaml.safe_dump({'services':{'dev_csit_integration_worker':{'image':release['worker_image'],'environment':release['metadata']}}}))
            file.chmod(0o600);release['worker_override']=str(file)
        return release

    def freeze_worker(self, release, *, snapshot=False):
        root=Path(release['directory'])
        launch=parse_env_contract(Path(self.c['worker_launch']))
        app_env=Path(launch['KM_DEV_INTEGRATION_ENV']) if snapshot else Path(self.c['worker_env'])
        app=root/'worker-app.env';self.env_copy(app_env,app,{})
        compose=root/'worker-compose.yml'
        compose.write_bytes(Path(self.c['worker_base']).read_bytes() if snapshot else self.blob(release['tree'],'deploy/dev-isolated/docker-compose.integration.yml'));compose.chmod(0o600)
        image=self.inspect(WORKER)['Image'] if snapshot else release['web_image']
        launch.update(KM_DEV_INTEGRATION_IMAGE=image,KM_DEV_INTEGRATION_ENV=str(app))
        file=root/'worker-launch.env';file.write_text(''.join(k+'='+v+'\n' for k,v in launch.items()));file.chmod(0o600)
        release.update(worker_image=image,worker_revision=self.inspect(WORKER)['Config']['Labels']['org.opencontainers.image.revision'] if snapshot else release['commit'],worker_base=str(compose),worker_launch=str(file))
        return release

    def build(self, tree, commit, provisional=False):
        name = ('precommit-' if provisional else 'release-') + uuid.uuid4().hex
        root = self.state / name; root.mkdir(mode=0o700)
        context = root / 'context'; manifest_sha = self.source(tree, context)
        frozen = root / 'deploy'; self.freeze(tree, frozen)
        web_tag, ingress_tag = 'km-dev-iso-web:' + name, 'km-dev-iso-ingress:' + name
        env = parse_env_contract(Path(self.c['compose_env'])); dependency = env['KM_DEV_DEPENDENCY_IMAGE']
        require(self.cmd(['docker', 'image', 'inspect', dependency, '--format', '{{.Id}}']).strip() == self.c['dependency_image_id'], 'DEPENDENCY_IMAGE_DRIFT')
        self.cmd(['docker', 'build', '--network=default', '--file', str(context / 'Dockerfile.dev'), '--tag', web_tag,
                  '--build-arg', 'KM_DEV_DEPENDENCY_IMAGE=' + dependency, '--build-arg', 'KM_DEV_SOURCE_SHA=' + commit,
                  '--build-arg', 'KM_DEV_SOURCE_MANIFEST_SHA=' + manifest_sha, str(context)], timeout=900, log=root / 'web-build.log')
        self.cmd(['docker', 'build', '--file', str(frozen / 'ingress/Dockerfile'), '--tag', ingress_tag,
                  '--build-arg', 'KM_DEV_INGRESS_SHA=' + commit, str(frozen)], timeout=900, log=root / 'ingress-build.log')
        web_id = self.cmd(['docker', 'image', 'inspect', web_tag, '--format', '{{.Id}}']).strip()
        if self.c.get('integration_inbound_only'):
            self.cmd(['docker','run','--rm','--network=none','--entrypoint','python',web_id,'-c',
                "from km_dev_integration.callbacks import _validator;[_validator(s).check_schema(_validator(s).schema) for s in ('Processing','Completed','Failed')]"])
        ingress_id = self.cmd(['docker', 'image', 'inspect', ingress_tag, '--format', '{{.Id}}']).strip()
        meta = validate_release_identity(source_commit=commit, release_id=name, image_digest=web_id, build_timestamp=datetime.now(timezone.utc).isoformat())
        self.env_copy(self.c['app_env'], root / 'app.env', {})
        policy = {k: self.c[k] for k in ('network_mode', 'bind_ip', 'tailscale_ip', 'approved_ingress_sources', 'approved_csit_egress','approved_shared_llm_egress') if k in self.c}
        release = {'oidc_enabled': parse_env_contract(Path(self.c['app_env'])).get('KM_OIDC_ENABLED') == 'true', 'oidc_entry_routes': True, 'integration_inbound_only': bool(self.c.get('integration_inbound_only')), 'network_policy': policy, 'directory': str(root), 'commit': commit, 'tree': tree, 'web_tag': web_tag, 'web_image': web_id, 'ingress_tag': ingress_tag,
                   'ingress_image': ingress_id, 'web_revision': commit, 'ingress_revision': commit, 'metadata': meta,
                   'manifest_file': str(root / 'source-manifest.json'), 'manifest_sha': manifest_sha, 'approved_git_base': self.c['approved_git_base'], 'approved_manifest_sha': digest_file(self.c['approved_manifest']), 'dependency_image_id': self.c['dependency_image_id'], 'data': self.data_state(),
                   'web_base': str(frozen / 'docker-compose.dev.yml'), 'ingress_base': str(frozen / 'ingress/docker-compose.ingress.yml'),
                   'web_env': self.env_copy(self.c['compose_env'], root / 'compose.env', {'KM_DEV_BUILD_CONTEXT': context, 'KM_DEV_SOURCE_SHA': commit, 'KM_DEV_SOURCE_MANIFEST_SHA': manifest_sha, 'KM_DEV_APP_ENV_FILE': root / 'app.env'}),
                   'ingress_env': self.env_copy(self.c['ingress_env'], root / 'ingress.env', {'KM_DEV_INGRESS_SHA': commit})}
        release['testreport_pilot_enabled']=bool(self.c.get('testreport_pilot_enabled'))
        release['ui_shell_required']=True
        release['mounts']=copy.deepcopy(self.c.get('candidate_mounts',self.c['mounts']))
        if self.worker_managed:self.freeze_worker(release)
        self.write_overrides(release)
        self.render_gate(release)
        atomic_json(root / 'release.json', release)
        return release

    def render_gate(self, release):
        policy = release.get('network_policy', self.c)
        bind_ip = policy.get('bind_ip', policy.get('tailscale_ip'))
        for target, service, expected in [('web', 'dev_web', release['web_tag']), ('ingress', 'ingress', release['ingress_tag'])]:
            d = json.loads(self.cmd(self.compose(release, target) + ['config', '--format', 'json']))
            require(service in d.get('services', {}), 'RENDERED_SERVICE_MISSING')
            s = d['services'][service]
            require(s['image'] == expected and s.get('read_only') is True, 'RENDERED_SCOPE')
            require(not s.get('privileged') and not s.get('devices') and not s.get('network_mode'), 'RENDERED_PRIVILEGE')
            require(float(s['cpus']) <= (0.75 if target == 'web' else .15), 'RENDERED_CPU')
            require(int(s['mem_limit']) <= (1536 * 1024**2 if target == 'web' else 96 * 1024**2), 'RENDERED_MEMORY')
            e = s.get('environment', {})
            require(e.get('KM_ENV') == 'dev_isolated', 'RENDERED_ENV')
            allowed_caps = {'DAC_OVERRIDE', 'NET_ADMIN', 'SETPCAP'} | ({'CHOWN', 'SETUID', 'SETGID'} if target == 'ingress' else set())
            require(set(s.get('cap_add', [])) <= allowed_caps and 'ALL' in s.get('cap_drop', []), 'RENDERED_CAPABILITIES')
            require('no-new-privileges:true' in s.get('security_opt', []), 'RENDERED_SECURITY_OPTIONS')
            require(not ((s.get('deploy') or {}).get('resources') or {}).get('reservations', {}).get('devices'), 'RENDERED_GPU')
            expected_mounts = {m['Destination']: m for m in release.get('mounts',self.c['mounts'])[WEB if target == 'web' else INGRESS]}
            require(len(s.get('volumes', [])) == len(expected_mounts), 'RENDERED_MOUNT_COUNT')
            for mount in s.get('volumes', []):
                old = expected_mounts.get(mount['target']); require(old is not None, 'RENDERED_MOUNT_TARGET')
                source = mount.get('source')
                if mount['type'] == 'volume':
                    source = d['volumes'][source]['name']
                    require(source == old['Name'], 'RENDERED_FORMAL_VOLUME')
                else: require(source == old['Source'], 'RENDERED_FORMAL_BIND')
                require(bool(mount.get('read_only', False)) == (not old['RW']), 'RENDERED_MOUNT_MODE')
            if target == 'ingress' and policy.get('network_mode') == 'lan':
                require(e.get('KM_DEV_INGRESS_MODE') == 'lan' and set(e.get('KM_DEV_INGRESS_SOURCES', '').split(',')) == set(policy['approved_ingress_sources']), 'LAN_SOURCE_ACL_REQUIRED')
            if target == 'web':
                require(json.loads(e.get('KM_DEV_CSIT_EGRESS_JSON', '[]')) == policy.get('approved_csit_egress', []), 'CSIT_EGRESS_APPROVAL_MISMATCH')
                expected_hosts = {row['host']: row['ip'] for row in policy.get('approved_csit_egress', [])}
                expected_hosts.update({row['host']:row['ip'] for row in policy.get('approved_shared_llm_egress',[])})
                actual_hosts = extra_host_map(s.get('extra_hosts', {}))
                if not policy.get('approved_shared_llm_egress') and 'dev_llm_unused' in actual_hosts:expected_hosts['dev_llm_unused']='127.0.0.1'
                if not policy.get('approved_csit_egress') and 'dev_idp_unused' in actual_hosts:expected_hosts['dev_idp_unused']='127.0.0.1'
                if 'dev_csit_unused' in actual_hosts and 'csit-dev-da40.duckdns.org' not in expected_hosts:expected_hosts['dev_csit_unused']='127.0.0.1'
                require(actual_hosts == expected_hosts, 'CSIT_HOST_PIN_MISMATCH')
                require(json.loads(e.get('KM_DEV_SHARED_LLM_EGRESS_JSON','[]')) == policy.get('approved_shared_llm_egress',[]),'LLM_EGRESS_APPROVAL_MISMATCH')
                require(e.get('KM_INSTANCE_ID') == 'dev' and e.get('KM_CSIT_ENABLED') == 'false' and e.get('KM_CSIT_CALLBACK_ENABLED') == 'false' and e.get('KM_WORKER_CONSUME_FORMAL_QUEUE') == 'false', 'RENDERED_FORMAL_FLAGS')
                require((e.get('KM_CSIT_TESTREPORT_INGESTION_ENABLED')=='true')==bool(release.get('testreport_pilot_enabled')), 'RENDERED_TESTREPORT_PILOT')
                require(e.get('KM_GIT_COMMIT') == release['commit'] or release.get('baseline'), 'RENDERED_REVISION')
            for port in s.get('ports', []):
                require(port['host_ip'] in ('127.0.0.1', bind_ip), 'RENDERED_PUBLISHING')

        if release.get('worker_image'):
            self.render_worker_gate(release)

    def render_worker_gate(self, release):
        d=json.loads(self.cmd(self.compose(release,'worker')+['config','--format','json']))
        require(set(d['services'])=={'dev_csit_integration_worker'},'WORKER_RENDER_SCOPE')
        s=d['services']['dev_csit_integration_worker'];e=s.get('environment',{})
        require(s['image']==release['worker_image'] and s.get('read_only') is True,'WORKER_IMAGE_SCOPE')
        require(not any(s.get(k) for k in ('ports','privileged','devices','network_mode')),'WORKER_PRIVILEGE')
        require(float(s['cpus'])<=.5 and int(s['mem_limit'])<=1024**3,'WORKER_RESOURCE_LIMIT')
        require(e.get('KM_ENV')=='dev_isolated' and e.get('KM_WORKER_CONSUME_FORMAL_QUEUE')=='false','WORKER_ENVIRONMENT')
        require(set(s.get('cap_add',[]))<={'DAC_OVERRIDE','NET_ADMIN','SETPCAP'} and 'ALL' in s.get('cap_drop',[]),'WORKER_CAPABILITIES')
        require('no-new-privileges:true' in s.get('security_opt',[]),'WORKER_SECURITY_OPTIONS')
        require(set(s.get('networks',{}))=={'km_dev_iso_internal','km_dev_iso_edge'},'WORKER_NETWORKS')
        from urllib.parse import urlsplit
        require(urlsplit(e.get('KM_CSIT_DB_URL','')).hostname=='dev_control_db' and urlsplit(e.get('QDRANT_URL','')).hostname=='dev_qdrant','WORKER_STORE_SCOPE')
        require(e.get('KM_CSIT_EMBEDDING_MODEL')=='/run/dev-model' and e.get('KM_CSIT_LLM_API_KEY_FILE')=='/run/dev-llm/api-key','WORKER_MODEL_SCOPE')
        require(json.loads(e.get('KM_DEV_CSIT_EGRESS_JSON','[]'))==self.c.get('worker_approved_csit_egress',self.c.get('approved_csit_egress',[])),'WORKER_CSIT_EGRESS')
        require(json.loads(e.get('KM_DEV_SHARED_LLM_EGRESS_JSON','[]'))==self.c.get('approved_shared_llm_egress',[]),'WORKER_LLM_EGRESS')
        expected={m['Destination']:m for m in self.c['worker_mounts']}
        require(len(s.get('volumes',[]))==len(expected),'WORKER_MOUNT_COUNT')
        for m in s.get('volumes',[]):
            old=expected.get(m['target']);require(old is not None,'WORKER_MOUNT_TARGET')
            source=d['volumes'][m['source']]['name'] if m['type']=='volume' else m['source']
            require(source==(old['Name'] if m['type']=='volume' else old['Source']) and bool(m.get('read_only',False))==(not old['RW']),'WORKER_MOUNT_DRIFT')

    def wait_worker(self,release):
        end=time.monotonic()+self.c.get('worker_health_timeout_s',180)
        while time.monotonic()<end:
            d=self.inspect(WORKER)
            require(d['Image']==release['worker_image'],'WORKER_IMAGE_MISMATCH')
            require(d['Config']['Labels'].get('org.opencontainers.image.revision')==release.get('worker_revision',release['commit']),'WORKER_SHA_MISMATCH')
            if d['State']['Status'] in ('exited','dead'):raise GateError('WORKER_EXITED')
            try:
                if self.cmd(['docker','exec',WORKER,'python','-c',"from pathlib import Path;print(Path('/tmp/km-worker-model-ready').read_text() if Path('/tmp/km-worker-runtime-ready').read_text()=='ready' else '')"]).strip()=='384':return
            except GateError:pass
            time.sleep(.5)
        raise GateError('WORKER_HEALTH_TIMEOUT')

    def snapshot(self):
        file = self.state / 'last_good.json'
        if file.exists():
            result = json.loads(private_path(file).read_text())
            require(self.inspect(WEB)['Image'] == result['web_image'] and self.inspect(INGRESS)['Image'] == result['ingress_image'], 'LAST_GOOD_RUNTIME_MISMATCH')
            if self.worker_managed:
                if result.get('worker_image'):
                    require(self.inspect(WORKER)['Image']==result['worker_image'],'LAST_GOOD_WORKER_MISMATCH')
                else:
                    root=self.state/('snapshot-'+uuid.uuid4().hex);root.mkdir(mode=0o700)
                    result=copy.deepcopy(result);result['directory']=str(root)
                    result['mounts']=copy.deepcopy(self.c['mounts'])
                    self.freeze_worker(result,snapshot=True);self.write_overrides(result)
                    atomic_json(root/'release.json',result)
            # Rollback preserves data present immediately before this deployment,
            # including legitimate user/binding/grant changes since last release.
            result=copy.deepcopy(result)
            result['data']=self.data_state()
            return result
        root = self.state / ('baseline-' + uuid.uuid4().hex); root.mkdir(mode=0o700)
        self.freeze(self.start_head, root / 'deploy')
        w, i = self.inspect(WEB), self.inspect(INGRESS)
        values = dict(v.split('=', 1) for v in w['Config']['Env'])
        result = {'directory': str(root), 'baseline': True, 'commit': w['Config']['Labels']['org.opencontainers.image.revision'],
                  'web_tag': 'km-dev-iso-web:baseline-' + uuid.uuid4().hex, 'web_image': w['Image'],
                  'ingress_tag': 'km-dev-iso-ingress:baseline-' + uuid.uuid4().hex, 'ingress_image': i['Image'],
                  'web_revision': w['Config']['Labels']['org.opencontainers.image.revision'], 'ingress_revision': i['Config']['Labels']['org.opencontainers.image.revision'],
                  'metadata': {k: values.get(k) for k in META}, 'data': self.data_state(),
                  'web_base': str(root / 'deploy/docker-compose.dev.yml'), 'ingress_base': str(root / 'deploy/ingress/docker-compose.ingress.yml'),
                  'web_env': self.env_copy(self.c['compose_env'], root / 'compose.env', {}), 'ingress_env': self.env_copy(self.c['ingress_env'], root / 'ingress.env', {})}
        self.write_overrides(result); atomic_json(root / 'release.json', result)
        return result

    def apply(self, release):
        for key in ('web', 'ingress'):
            self.cmd(['docker', 'tag', release[key + '_image'], release[key + '_tag']])
        self.render_gate(release)
        # 僅明確兩個服務；禁止整個 Project up/down 或資料層變更。
        self.cmd(self.compose(release, 'web') + ['up', '-d', '--no-deps', '--no-build', '--pull', 'never', 'dev_web'])
        self.wait_web(release)
        self.cmd(self.compose(release, 'ingress') + ['up', '-d', '--no-deps', '--force-recreate', '--no-build', '--pull', 'never', 'ingress'])
        if release.get('worker_image'):
            self.cmd(self.compose(release,'worker')+['up','-d','--no-deps','--no-build','--pull','never','dev_csit_integration_worker'])
            self.wait_worker(release)

    def restore(self, release): self.apply(release)

    def wait_web(self, release):
        end = time.monotonic() + self.c['health_timeout_s']
        while time.monotonic() < end:
            d = self.inspect(WEB)
            if d['State']['Status'] == 'exited':
                atomic_json(Path(release['directory']) / 'failed-container.json', {'image': d['Image'], 'exit_code': d['State']['ExitCode'], 'status': 'exited'})
                raise GateError('CANDIDATE_EXITED')
            if d['Image'] == release['web_image'] and d['State'].get('Health', {}).get('Status') == 'healthy': return
            time.sleep(.5)
        raise GateError('WEB_HEALTH_TIMEOUT')

    def verify(self, release):
        self.wait_web(release)
        end = time.monotonic() + self.c['health_timeout_s']
        while self.inspect(INGRESS)['State'].get('Health', {}).get('Status') != 'healthy':
            require(time.monotonic() < end, 'INGRESS_HEALTH_TIMEOUT'); time.sleep(.5)
        for name, key in [(WEB, 'web'), (INGRESS, 'ingress')]:
            d = self.inspect(name)
            require(d['Image'] == release[key + '_image'] and d['Config']['Labels'].get('org.opencontainers.image.revision') == release[key + '_revision'], 'RUNTIME_SHA_MISMATCH')
            if key == 'ingress':
                policy = release.get('network_policy', self.c)
                require(d['HostConfig']['PortBindings']['8443/tcp'] == [{'HostIp': policy.get('bind_ip', policy.get('tailscale_ip')), 'HostPort': '28443'}], 'RUNTIME_INGRESS_BIND_MISMATCH')
        if release.get('manifest_file'):
            manifest = json.loads(private_path(release['manifest_file']).read_text())
            script = "import json,sys,hashlib;from pathlib import Path;print(json.dumps({p:hashlib.sha256((Path('/run/dev-model')/p.removeprefix('dev-offline-model/') if p.startswith('dev-offline-model/') and (Path('/run/dev-model')/p.removeprefix('dev-offline-model/')).is_file() else Path('/app')/p).read_bytes()).hexdigest() for p in json.load(sys.stdin)}))"
            paths = [p for p in manifest if p != 'Dockerfile.dev']
            actual = json.loads(self.cmd(['docker', 'exec', '-i', WEB, 'python', '-c', script], input=json.dumps(paths)))
            require(all(actual[k] == manifest[k] for k in paths), 'RUNTIME_FILES_MISMATCH')
            if release.get('worker_image'):
                actual=json.loads(self.cmd(['docker','exec','-i',WORKER,'python','-c',script],input=json.dumps(paths)))
                require(all(actual[k]==manifest[k] for k in paths),'WORKER_RUNTIME_FILES_MISMATCH')
        if release.get('worker_image'):self.wait_worker(release)
        self.assert_runtime_safety(expected_mounts=release.get('mounts',self.c['mounts']))
        require(self.fingerprints() == self.protected, 'PROTECTED_RUNTIME_MISMATCH')
        require(self.input_hashes() == self.inputs, 'CREDENTIAL_OR_CONFIG_CHANGED')
        require(self.data_state() == release['data'], 'DEV_DATA_MISMATCH')
        self.isolation_probe()
        if release.get('integration_inbound_only'):
            # 使用既有公司內網 DNS pin，標準 CA／hostname 驗證；只查公開 Discovery／JWKS。
            script = '''import os,json,requests
s=requests.Session();s.trust_env=False
issuer=os.environ['KM_CSIT_AUTHORITY']
r=s.get(issuer+'.well-known/openid-configuration',timeout=5,verify=True,allow_redirects=False);r.raise_for_status();d=r.json();assert d['issuer']==issuer and 'S256' in d['code_challenge_methods_supported']
r=s.get(os.environ['KM_CSIT_JWKS_URI'],timeout=5,verify=True,allow_redirects=False);r.raise_for_status();assert r.json()['keys']
print(json.dumps({'discovery':'PASS','jwks':'PASS','strict_tls':True}))'''
            proof=json.loads(self.cmd(['docker','exec',WEB,'python','-c',script],timeout=20))
            atomic_json(Path(release['directory'])/'identity-dev-probe.json',proof)
        self.browser(release)
        atomic_json(Path(release['directory']) / 'verification.json', {'status': 'PASS', 'commit': release['commit'], 'web_image': release['web_image'], 'ingress_image': release['ingress_image'], 'data_preserved': True, 'protected_unchanged': True, 'credentials_preserved': True})

    def browser(self, release):
        run = Path(release['directory']) / ('browser-' + uuid.uuid4().hex); run.mkdir(mode=0o700)
        policy = release.get('network_policy', self.c)
        effective = {**self.c, **policy, 'integration_inbound_only': bool(release.get('integration_inbound_only')), 'oidc_entry_routes': bool(release.get('oidc_entry_routes')), 'oidc_enabled': bool(release.get('oidc_enabled')), 'testreport_pilot_enabled':bool(release.get('testreport_pilot_enabled')), 'ui_shell_required':bool(release.get('ui_shell_required'))}
        atomic_json(run / 'browser-config.json', effective)
        env = {**self.env, 'KM_DEV_READY_CONFIG': str(run / 'browser-config.json'), 'KM_DEV_EXPECTED_COMMIT': json.dumps(release['metadata'].get('KM_GIT_COMMIT')), 'KM_DEV_SMOKE_OUTPUT': str(run)}
        try:
            out = self.runner.run(['node', str(self.repo / 'tools/km_dev_ready/browser_smoke.js')], env, 90)
            (run / 'browser.log').write_bytes(out)
        except GateError:
            raise GateError('BROWSER_SMOKE_FAILED') from None
        data = json.loads((run / 'result.json').read_text()); require(data.get('passed') is True, 'BROWSER_SMOKE_FAILED')

    def fault_release(self, good):
        root = self.state / ('fault-' + uuid.uuid4().hex); root.mkdir(mode=0o700)
        (root / 'Dockerfile').write_text('FROM ' + good['web_tag'] + '\nLABEL km.dev.fault="startup-exit78"\nCMD ["python", "-c", "raise SystemExit(78)"]\n')
        tag = 'km-dev-iso-web:fault-' + uuid.uuid4().hex
        self.cmd(['docker', 'build', '-t', tag, str(root)], log=root / 'build.log')
        bad = copy.deepcopy(good); bad.update(directory=str(root), web_tag=tag, web_image=self.cmd(['docker', 'image', 'inspect', tag, '--format', '{{.Id}}']).strip())
        self.write_overrides(bad); atomic_json(root / 'release.json', bad)
        return bad

    def assert_process_safety(self, d, allow_stopped=False):
        # 只有持久化未完成 journal 才可先查靜態邊界再恢復停止的 DEV。
        # 正常部署與恢復後驗收仍必須檢查實際 PID 1 capability。
        if not d['State']['Running']:
            require(allow_stopped, 'DEV_PROCESS_NOT_RUNNING')
            return
        name = d['Name'].lstrip('/')
        flags = int(self.cmd(['docker', 'exec', name, 'python3', '-c', "from pathlib import Path;print(next(l for l in Path('/proc/1/status').read_text().splitlines() if l.startswith('CapBnd:')).split()[1])"]).strip(), 16)
        require(not flags & (1 << 12), 'NET_ADMIN_NOT_DROPPED')

    def assert_runtime_safety(self, allow_stopped=False,expected_mounts=None):
        expected_mounts=expected_mounts or self.c['mounts']
        total_cpu, total_mem = 0, 0
        for project in ('km-dev-isolated', 'km-dev-ingress'):
            ids = self.cmd(['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=' + project]).split()
            for id in ids:
                d = self.inspect(id); name = d['Name'].lstrip('/'); h = d['HostConfig']
                approved_worker = name == 'km-dev-iso-integration-worker' and self.c.get('integration_worker_authorized') is True and d['Config']['Labels'].get('com.docker.compose.service') == 'dev_csit_integration_worker'
                require(approved_worker or not any(w in name for w in ('worker', 'celery', 'beat')), 'WORKER_RUNNING')
                if approved_worker:
                    require(not d['HostConfig'].get('PortBindings') and all(m['RW'] is False or m.get('Name','').endswith('km_dev_iso_integration_data') for m in d['Mounts']), 'WORKER_MOUNT_SCOPE')
                    self.assert_process_safety(d, allow_stopped=allow_stopped)
                require(not h.get('DeviceRequests') and not h.get('Devices') and not h.get('Privileged'), 'GPU_OR_PRIVILEGED')
                total_cpu += h['NanoCpus'] / 1e9; total_mem += h['Memory']
                require(h['NanoCpus'] > 0 and h['Memory'] > 0, 'MISSING_RESOURCE_LIMIT')
                for binds in (d['NetworkSettings']['Ports'] or {}).values():
                    for port in binds or []:
                        require(port['HostIp'] in ('127.0.0.1', self.c.get('bind_ip'), self.c.get('tailscale_ip')), 'PUBLIC_BIND_REJECTED')
                        require(int(port['HostPort']) in (28080, 28081, 28443, 28765), 'UNKNOWN_PORT')
                require(all(n.startswith('km-dev-isolated_') for n in d['NetworkSettings']['Networks']), 'FORMAL_NETWORK')
                if name in MUTABLE or (approved_worker and self.worker_managed):
                    require(h['ReadonlyRootfs'] and 'ALL' in h['CapDrop'], 'ROOTFS_OR_CAPABILITIES')
                    actual = [{k: m.get(k) for k in ('Type', 'Name', 'Source', 'Destination', 'RW')} for m in d['Mounts']]
                    require(sorted(actual, key=lambda x: x['Destination']) == sorted(self.c['worker_mounts'] if approved_worker else expected_mounts[name], key=lambda x: x['Destination']), 'FORMAL_OR_CHANGED_MOUNT')
                    self.assert_process_safety(d, allow_stopped=allow_stopped)
        require(total_cpu <= 6 and total_mem <= 10 * 1024**3, 'RESOURCE_BUDGET_EXCEEDED')

    def data_state(self):
        script = '''import os,json,sqlite3,hashlib,psycopg,requests,redis
from neo4j import GraphDatabase
out={}
url=os.environ['KM_CONTROL_DB_URL'];assert url.startswith('sqlite:////app/data/')
with sqlite3.connect('file:'+url.removeprefix('sqlite:///')+'?mode=ro',uri=True) as c:
 rows=c.execute('SELECT user_id,username,status,is_admin,session_epoch FROM km_users ORDER BY user_id').fetchall()
 grants=c.execute('SELECT user_id,instance_id,role,active FROM km_instance_grants ORDER BY user_id,instance_id').fetchall()
 out['accounts_grants_sha256']=hashlib.sha256(json.dumps([rows,grants]).encode()).hexdigest()
for name,key in [('pg_control','KM_DEV_DATABASE_URL'),('pg_reports','KB_REPORT_REGISTRY_URL'),('timescale','TIMESCALEDB_URL')]:
 with psycopg.connect(os.environ[key],options='-c default_transaction_read_only=on -c statement_timeout=3000') as c:
  out[name]=c.execute('SELECT count(*) FROM km_dev_synthetic').fetchone()[0]
  if name=='timescale':out['metrics']=c.execute('SELECT count(*) FROM km_dev_metrics').fetchone()[0]
r=requests.get(os.environ['QDRANT_URL']+'/collections/dev_iso_smoke',headers={'api-key':os.environ['QDRANT_API_KEY']},timeout=3);r.raise_for_status();out['points']=r.json()['result']['points_count']
with GraphDatabase.driver(os.environ['NEO4J_URI'],auth=('neo4j',os.environ['NEO4J_PASSWORD'])) as d:
 with d.session(default_access_mode='READ') as s:
  out['graph']=s.run('MATCH (d:KMDevSynthetic)-[:DEV_MENTIONS]->(e:KMDevEntity) RETURN count(*) AS n').single()['n']
out['redis']=hashlib.sha256(redis.from_url(os.environ['REDIS_URL']).get('km:dev:smoke') or b'').hexdigest()
print(json.dumps(out))'''
        return json.loads(self.cmd(['docker', 'exec', WEB, 'python', '-c', script], timeout=30))

    def isolation_probe(self):
        targets = []
        for t in self.c['blocked_targets']:
            if 'container' in t:
                d = self.inspect(t['container'])
                require(d['Name'].lstrip('/').startswith(('km-', 'kb-')) and d['Name'].lstrip('/') not in MUTABLE, 'PROBE_TARGET_SCOPE')
                targets += [{'host': n['IPAddress'], 'port': t['port']} for n in d['NetworkSettings']['Networks'].values() if n.get('IPAddress')]
            else: targets.append({'host': t['host'], 'port': t['port']})
        script = '''import socket,json,sys
rows=[]
for t in json.load(sys.stdin):
 try:s=socket.create_connection((t['host'],t['port']),timeout=.35);s.close();rows.append(False)
 except OSError:rows.append(True)
print(json.dumps(rows))'''
        for name in (WEB, INGRESS):
            result = json.loads(self.cmd(['docker', 'exec', '-i', name, 'python3', '-c', script], input=json.dumps(targets), timeout=20))
            require(result and all(result), 'FORMAL_EGRESS_REACHABLE')
