"""python -m tools.km_recovery：所有有副作用操作均需 --execute 與簽章核准。"""
import argparse
import json
from pathlib import Path
import signal
from .core import Engine, GateError, preflight, verify_backup, retention_plan, reconcile_documents, compare_inventory, ACCEPTANCE_FIELDS, redact
from .adapters import Backend, AgeCipher


def main(argv=None):
    parser = argparse.ArgumentParser(description="KM 備份與隔離還原；預設 Dry Run")
    parser.add_argument("operation", choices=["preflight", "backup", "restore", "verify", "retention-plan", "reconcile", "validate-inventory"])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--days", type=int)
    args = parser.parse_args(argv)
    try:
        c = json.loads(args.config.read_text()) if args.config else None
        engine = Engine(Backend(), AgeCipher())
        if args.operation == "preflight":
            result = preflight(c)
        elif args.operation == "backup":
            result = engine.backup(c, execute=args.execute, approval=args.approval)
        elif args.operation == "restore":
            result = engine.restore(c, args.backup, execute=args.execute, approval=args.approval)
        elif args.operation == "verify":
            m = verify_backup(args.backup)
            result = {"status": "CIPHERTEXT_INTEGRITY_PASS", "artifact_count": len(m["artifacts"]), "restore_validation": "UNVERIFIED"}
        elif args.operation == "retention-plan":
            if args.execute:
                raise GateError("RETENTION_DELETE_DISABLED")
            result = retention_plan(c["backup_root"], args.days)
        elif args.operation == "validate-inventory":
            data = json.loads(args.inventory.read_text())
            result = compare_inventory(data.get("expected", {}), data.get("actual", {}), ACCEPTANCE_FIELDS[data["kind"]])
        else:
            result = reconcile_documents(json.loads(args.inventory.read_text()))
        # 不輸出 config／命令／主機路徑或傳輸例外，完整 manifest 僅保留受控位置。
        print(json.dumps(redact({"結果": result["status"], "計畫": result.get("plan", []), "說明": "請查受控紀錄；此結果不代表整體災難復原已驗證。"}), ensure_ascii=False))
        return 3 if result["status"] in {"MISMATCH", "UNVERIFIED"} else 0
    except GateError as exc:
        print(json.dumps({"結果": "BLOCKED", "錯誤碼": exc.code}, ensure_ascii=False))
        return 2
    except (KeyboardInterrupt, InterruptedError):
        print(json.dumps({"結果": "INTERRUPTED"}, ensure_ascii=False))
        return 130
    except Exception:
        print(json.dumps({"結果": "FAILED", "錯誤碼": "INVALID_INPUT_OR_OPERATION_FAILED"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    def stop(signum, frame):
        raise InterruptedError()
    signal.signal(signal.SIGTERM, stop)
    raise SystemExit(main())
