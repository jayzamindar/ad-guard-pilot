"""Phase 8 deployment manifest, workflow, and Terraform GitOps validation tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SHA_40_RE = re.compile(r"^[a-f0-9]{40}$")
SHA256_PIN_RE = re.compile(r"@sha256:[a-f0-9]{64}")
SECRET_PATTERN = re.compile(
    r"(AIza[0-9A-Za-z_-]{35}|sk-[0-9A-Za-z]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _extract_uses(obj: object) -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "uses" and isinstance(v, str):
                found.append(v)
            else:
                found.extend(_extract_uses(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_extract_uses(item))
    return found


def _extract_if_exprs(obj: object) -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "if" and isinstance(v, str):
                found.append(v)
            else:
                found.extend(_extract_if_exprs(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_extract_if_exprs(item))
    return found


def test_dockerfile_sha256_and_cis_non_root() -> None:
    content = _read("Dockerfile")
    from_lines = [line.strip() for line in content.splitlines() if line.strip().startswith("FROM ")]
    assert len(from_lines) >= 2
    for line in from_lines:
        assert SHA256_PIN_RE.search(line), f"Dockerfile FROM must pin @sha256: digest: {line}"
    assert "USER 10001:10001" in content
    assert "ad-guard-pilot check-env" in content


def test_docker_compose_prod_security_and_tmpfs_ownership() -> None:
    data = yaml.safe_load(_read("docker-compose.prod.yml"))
    svc = data["services"]["ad-guard-pilot"]
    assert svc["user"] == "10001:10001"
    assert svc["read_only"] is True
    assert svc["mem_limit"] == "2048m"
    assert svc["stop_grace_period"] == "30s"
    assert "ALL" in svc["cap_drop"]
    assert "no-new-privileges:true" in svc["security_opt"]
    assert "/v1/health" in " ".join(svc["healthcheck"]["test"])
    for mount in svc["tmpfs"]:
        assert "uid=10001,gid=10001" in mount, f"tmpfs mount missing uid=10001,gid=10001: {mount}"


def test_k8s_deployment_recreate_and_cis_hardening() -> None:
    data = yaml.safe_load(_read("deploy/k8s-deployment.yaml"))
    assert data["spec"]["strategy"]["type"] == "Recreate"
    pod_spec = data["spec"]["template"]["spec"]
    assert pod_spec["terminationGracePeriodSeconds"] == 30
    assert pod_spec["securityContext"]["runAsUser"] == 10001
    assert pod_spec["securityContext"]["runAsGroup"] == 10001
    assert pod_spec["securityContext"]["runAsNonRoot"] is True

    container = pod_spec["containers"][0]
    assert SHA256_PIN_RE.search(container["image"])
    assert container["securityContext"]["allowPrivilegeEscalation"] is False
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert "ALL" in container["securityContext"]["capabilities"]["drop"]
    assert container["resources"]["limits"]["memory"] == "2048Mi"
    assert container["livenessProbe"]["httpGet"]["path"] == "/v1/health"
    assert container["readinessProbe"]["httpGet"]["path"] == "/v1/ready"
    mount_paths = {m["mountPath"] for m in container["volumeMounts"]}
    assert {"/tmp", "/app/data", "/app/audit_logs"}.issubset(mount_paths)


def test_cloud_manifests_memory_probes_and_non_root() -> None:
    ecs = json.loads(_read("deploy/aws-ecs-task-definition.json"))
    assert ecs["memory"] == "2048"
    ecs_c = ecs["containerDefinitions"][0]
    assert SHA256_PIN_RE.search(ecs_c["image"])
    assert ecs_c["user"] == "10001:10001"
    assert ecs_c["readonlyRootFilesystem"] is True
    assert "ALL" in ecs_c["linuxParameters"]["capabilities"]["drop"]
    assert ecs_c["stopTimeout"] == 30
    assert "/v1/health" in " ".join(ecs_c["healthCheck"]["command"])

    aca = yaml.safe_load(_read("deploy/azure-container-app.yaml"))
    assert aca["properties"]["template"]["terminationGracePeriodSeconds"] == 30
    aca_c = aca["properties"]["template"]["containers"][0]
    assert SHA256_PIN_RE.search(aca_c["image"])
    assert aca_c["resources"]["memory"] == "2Gi"
    probe_paths = {p["httpGet"]["path"] for p in aca_c["probes"]}
    assert {"/v1/health", "/v1/ready"}.issubset(probe_paths)

    cr = yaml.safe_load(_read("deploy/gcp-cloud-run.yaml"))
    cr_spec = cr["spec"]["template"]["spec"]
    assert cr_spec["serviceAccountName"].startswith("sa-runtime-")
    cr_c = cr_spec["containers"][0]
    assert SHA256_PIN_RE.search(cr_c["image"])
    assert cr_c["resources"]["limits"]["memory"] == "2048Mi"
    assert cr_c["livenessProbe"]["httpGet"]["path"] == "/v1/health"
    assert cr_c["startupProbe"]["httpGet"]["path"] == "/v1/ready"


def test_github_workflows_sha_pinned_permissions_and_no_secrets_in_if() -> None:
    workflows = sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml"))
    assert len(workflows) >= 5
    for wf_path in workflows:
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        assert "permissions" in data, f"{wf_path.name} missing top-level permissions"
        assert data["permissions"].get("contents") == "read"
        for uses in _extract_uses(data):
            assert "@" in uses, f"{wf_path.name} uses unpinned action: {uses}"
            ref = uses.split("@", 1)[1].split()[0]
            assert SHA_40_RE.match(ref), f"{wf_path.name} action not 40-char SHA-pinned: {uses}"
        for expr in _extract_if_exprs(data):
            assert "secrets." not in expr, f"{wf_path.name} references secrets in if: {expr}"


def test_ci_workflow_uses_extra_dev_for_pyproject_optional_deps() -> None:
    ci_text = _read(".github/workflows/ci.yml")
    assert "uv sync --frozen --extra dev" in ci_text
    assert "uv sync --frozen --dev" not in ci_text


def test_release_workflow_and_deploy_script_rollback_and_cosign() -> None:
    rel_text = _read(".github/workflows/release-container.yml")
    rel_data = yaml.safe_load(rel_text)
    inputs = rel_data[True]["workflow_dispatch"]["inputs"]
    assert set(inputs["action"]["options"]) == {"deploy", "rollback"}
    assert "rollback_tag" in inputs
    assert "target_cloud" in inputs

    for required in (
        "sbom.spdx.json",
        "cosign attest --yes --type spdxjson --predicate sbom.spdx.json",
        "cosign verify-attestation",
        "--certificate-oidc-issuer https://token.actions.githubusercontent.com",
        "--certificate-identity-regexp",
        "/v1/health",
        "uid=10001,gid=10001",
        "^v[0-9]+\\.[0-9]+\\.[0-9]+",
    ):
        assert required in rel_text, f"release-container.yml missing: {required}"

    script_text = _read("deploy/ad-guard-pilot-deploy.sh")
    for required in (
        "--rollback",
        "--tag",
        "^v[0-9]+\\.[0-9]+\\.[0-9]+",
        "cosign verify-attestation",
        "--certificate-oidc-issuer",
        "--certificate-identity-regexp",
        "/v1/health",
        "uid=10001,gid=10001",
    ):
        assert required in script_text, f"ad-guard-pilot-deploy.sh missing: {required}"


def test_terraform_gitops_sa_isolation_and_no_hardcoded_secrets() -> None:
    main_tf = _read("infra/main.tf")
    assert 'account_id   = "sa-deploy-${var.environment}"' in main_tf
    assert 'account_id   = "sa-runtime-${var.environment}"' in main_tf
    assert 'issuer_uri = "https://token.actions.githubusercontent.com"' in main_tf
    assert 'backend "gcs"' in main_tf

    vertex = yaml.safe_load(_read("deploy/vertex-agent-engine.yaml"))
    assert vertex["spec"]["serviceAccount"].startswith("sa-runtime-")
    assert vertex["spec"]["resources"]["memoryLimitMb"] == 2048

    targets = [
        "docker-compose.prod.yml",
        "deploy/ad-guard-pilot-deploy.sh",
        "deploy/aws-ecs-task-definition.json",
        "deploy/azure-container-app.yaml",
        "deploy/gcp-cloud-run.yaml",
        "deploy/k8s-deployment.yaml",
        "deploy/vertex-agent-engine.yaml",
        "infra/main.tf",
        "infra/variables.tf",
        "infra/outputs.tf",
        ".github/workflows/ci.yml",
        ".github/workflows/release-container.yml",
        ".github/workflows/terraform-plan.yml",
        ".github/workflows/terraform-apply.yml",
        ".github/workflows/terraform-drift.yml",
    ]
    for path in targets:
        assert not SECRET_PATTERN.search(_read(path)), f"Potential secret found in {path}"


def test_terraform_workflows_wire_required_tf_vars_and_dispatch() -> None:
    apply_text = _read(".github/workflows/terraform-apply.yml")
    apply_data = yaml.safe_load(apply_text)
    dispatch_inputs = apply_data[True]["workflow_dispatch"]["inputs"]
    assert "container_image" in dispatch_inputs
    assert dispatch_inputs["container_image"]["required"] is False

    for wf_rel in (
        ".github/workflows/terraform-plan.yml",
        ".github/workflows/terraform-apply.yml",
        ".github/workflows/terraform-drift.yml",
    ):
        text = _read(wf_rel)
        for required in (
            "TF_VAR_project_id: ${{ vars.GCP_PROJECT_ID }}",
            "TF_VAR_github_repository: ${{ github.repository }}",
            "TF_VAR_container_image:",
            "terraform -chdir=infra validate",
        ):
            assert required in text, f"{wf_rel} missing: {required}"

    assert "${{ github.event.inputs.container_image || vars.CONTAINER_IMAGE }}" in apply_text
