"""共用本地入口；不依賴特定 AI Agent、不 Push／Merge。"""
import argparse
import json
import os
from pathlib import Path
import signal
from .core import Pipeline, deployment_lock, validate_config, atomic_json
from .docker import DockerBackend
from tools.km_recovery.core import GateError, private_path


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description='KM 隔離 DEV Ready：測試、Build、Commit、部署與自動回復')
    parser.add_argument('action', choices=['run', 'recover', 'probe-lock'])
    parser.add_argument('--config', type=Path, default=Path.home() / '.local/state/km-dev-ready/config.json')
    parser.add_argument('--message', default='完成 KM DEV 開發與部署驗收')
    parser.add_argument('--files', nargs='*', default=[])
    parser.add_argument('--rehearse-rollback', action='store_true')
    args = parser.parse_args()
    try:
        with deployment_lock():
            if args.action == 'probe-lock':
                print('部署鎖可取得。'); return 0
            c = validate_config(json.loads(private_path(args.config).read_text()))
            backend = DockerBackend(c, args.config, Path.cwd())
            pipeline = Pipeline(backend, c['state_root'])
            if args.action == 'recover':
                backend.preflight(); pipeline.recover(); result = {'status': 'RECOVERED'}
            else: result = pipeline.run(args.files, args.message, args.rehearse_rollback)
            atomic_json(Path(c['state_root']) / 'result.json', result)
            print(json.dumps({'結果': result['status'], 'Commit': result.get('commit'), 'Rollback 演練': result.get('rollback_rehearsal')}, ensure_ascii=False))
            return 0
    except GateError as e:
        print(json.dumps({'結果': 'FAIL', '錯誤碼': e.code}, ensure_ascii=False)); return 2
    except BaseException:
        print(json.dumps({'結果': 'FAIL', '錯誤碼': 'INVALID_INPUT_OR_INTERRUPTED'}, ensure_ascii=False)); return 2


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(InterruptedError()))
    raise SystemExit(main())
