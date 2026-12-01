"""KM Phase 5 DEV 本地前置離線檢查 CLI。

執行方式：
    python3 -B -m tools.km_dev_prep.validate
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tools.km_dev_prep.guard import (
    parse_env_contract,
    validate_dev_compose,
    validate_dockerfile_copy_inputs,
    validate_env_contract,
    validate_synthetic_fixtures,
)


def run_all_checks(repo_root: Path) -> dict:
    dev_dir = repo_root / "deploy" / "dev-isolated"
    compose_res = validate_dev_compose(dev_dir / "docker-compose.dev.yml", runtime_authorized=True, max_mem_gib=10)
    env_data = parse_env_contract(dev_dir / "dev.env.example")
    env_res = validate_env_contract(env_data, require_real_secrets=False)
    fixtures_res = validate_synthetic_fixtures(dev_dir / "synthetic_fixtures")

    # 檢查根目錄 Dockerfile（解決 Phase 3 的 4 筆 COPY data/ 缺件）
    root_df_res = validate_dockerfile_copy_inputs(repo_root / "Dockerfile", repo_root)

    # 檢查 repo 內 CSIT Integration Dockerfiles（使用 deploy/csit-integration-v1 對應 context）
    csit_dir = repo_root / "deploy" / "csit-integration-v1"
    csit_api_df = validate_dockerfile_copy_inputs(csit_dir / "Dockerfile", repo_root)
    csit_worker_df = validate_dockerfile_copy_inputs(csit_dir / "Dockerfile.worker", repo_root)

    checks = {
        "dev_compose": {
            "passed": compose_res.passed,
            "errors": compose_res.errors,
            "summary": compose_res.summary,
        },
        "dev_env_contract": {
            "passed": env_res.passed,
            "errors": env_res.errors,
            "summary": env_res.summary,
        },
        "synthetic_fixtures": {
            "passed": fixtures_res.passed,
            "errors": fixtures_res.errors,
            "summary": fixtures_res.summary,
        },
        "root_dockerfile_copy_inputs": {
            "passed": root_df_res.passed,
            "errors": root_df_res.errors,
            "summary": root_df_res.summary,
        },
        "csit_api_dockerfile_copy_inputs": {
            "passed": csit_api_df.passed,
            "errors": csit_api_df.errors,
            "summary": csit_api_df.summary,
        },
        "csit_worker_dockerfile_copy_inputs": {
            "passed": csit_worker_df.passed,
            "errors": csit_worker_df.errors,
            "summary": csit_worker_df.summary,
        },
    }
    all_passed = all(c["passed"] for c in checks.values())
    return {
        "overall_status": "LOCAL_PREP_PASS" if all_passed else "LOCAL_PREP_FAIL",
        "runtime_ready": False,
        "runtime_launch_executed": False,
        "checks": checks,
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    report = run_all_checks(repo_root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["overall_status"] == "LOCAL_PREP_PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
