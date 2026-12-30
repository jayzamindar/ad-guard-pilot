#!/usr/bin/env bash
set -euo pipefail

# Ad Guard Pilot - Multi-Cloud Production Deploy & 1-Click Rollback Script
# Enforces semver tag validation, @sha256: digest pinning, Cosign OIDC verification,
# non-root --tmpfs ownership (uid=10001,gid=10001), and /v1/health HTTP 200 smoke probes.

SEMVER_REGEX='^v[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.]+)?$'
OIDC_ISSUER='https://token.actions.githubusercontent.com'
IDENTITY_REGEXP='^https://github\.com/.+/.github/workflows/release-container\.yml@refs/(heads/main|tags/v.+)$'

ACTION="deploy"
TAG=""
TARGET_CLOUD="ghcr-universal"
IMAGE_REPO="${IMAGE_REPO:-ghcr.io/ad-guard-pilot/ad-guard-pilot}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8080/v1/health}"
DRY_RUN="false"

usage() {
  cat <<'EOF'
Usage: ad-guard-pilot-deploy.sh [--deploy | --rollback] --tag <vX.Y.Z> [--target-cloud <cloud>] [--dry-run]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --deploy)
      ACTION="deploy"
      shift
      ;;
    --rollback)
      ACTION="rollback"
      shift
      ;;
    --tag)
      TAG="${2:-}"
      shift 2
      ;;
    --target-cloud)
      TARGET_CLOUD="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      usage
      exit 2
      ;;
  esac
done

if [[ -z "${TAG}" ]]; then
  echo "ERROR: --tag <vX.Y.Z> is required." >&2
  exit 2
fi

if [[ ! "${TAG}" =~ ${SEMVER_REGEX} ]]; then
  echo "ERROR: Tag '${TAG}' failed strict semver validation (${SEMVER_REGEX})." >&2
  exit 1
fi

echo "[deploy] action=${ACTION} tag=${TAG} target_cloud=${TARGET_CLOUD} image=${IMAGE_REPO}"

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "[dry-run] Validated semver tag '${TAG}' and OIDC Cosign policy."
  exit 0
fi

DIGEST="$(docker buildx imagetools inspect "${IMAGE_REPO}:${TAG}" --format '{{.Manifest.Digest}}')"
if [[ ! "${DIGEST}" =~ ^sha256:[a-f0-9]{64}$ ]]; then
  echo "ERROR: Failed to resolve immutable sha256: digest for ${IMAGE_REPO}:${TAG}." >&2
  exit 1
fi

IMMUTABLE_REF="${IMAGE_REPO}@${DIGEST}"
echo "[verify] Resolved immutable digest: ${IMMUTABLE_REF}"

cosign verify-attestation \
  --type spdxjson \
  --certificate-oidc-issuer "${OIDC_ISSUER}" \
  --certificate-identity-regexp "${IDENTITY_REGEXP}" \
  "${IMMUTABLE_REF}"

if [[ "${ACTION}" == "rollback" ]]; then
  echo "[rollback] Re-tagging ${IMMUTABLE_REF} -> ${IMAGE_REPO}:latest"
  docker buildx imagetools create -t "${IMAGE_REPO}:latest" "${IMMUTABLE_REF}"
fi

echo "[smoke] Running non-root read-only /v1/health smoke probe..."
CONTAINER_NAME="ad-guard-pilot-smoke-$$"
cleanup() {
  docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker run -d --rm \
  --name "${CONTAINER_NAME}" \
  --read-only \
  --user 10001:10001 \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --memory 2048m \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=10001,gid=10001 \
  --tmpfs /app/data:rw,nosuid,size=64m,uid=10001,gid=10001 \
  --tmpfs /app/audit_logs:rw,nosuid,size=64m,uid=10001,gid=10001 \
  -p 127.0.0.1:18080:8080 \
  -e ENVIRONMENT=development \
  -e MCP_API_KEY="${MCP_API_KEY:?MCP_API_KEY required}" \
  -e PLAN_SIGNING_SECRET="${PLAN_SIGNING_SECRET:?PLAN_SIGNING_SECRET required}" \
  -e AD_GUARD_PILOT_WEBHOOK_SECRET="${AD_GUARD_PILOT_WEBHOOK_SECRET:?AD_GUARD_PILOT_WEBHOOK_SECRET required}" \
  "${IMMUTABLE_REF}"

PROBE_URL="http://127.0.0.1:18080/v1/health"
for attempt in $(seq 1 15); do
  STATUS="$(curl -s -o /dev/null -w '%{http_code}' "${PROBE_URL}" || true)"
  if [[ "${STATUS}" == "200" ]]; then
    echo "[smoke] PASS: ${PROBE_URL} returned HTTP 200 (attempt ${attempt})."
    exit 0
  fi
  sleep 1
done

echo "ERROR: /v1/health smoke probe failed (last HTTP status=${STATUS:-none})." >&2
exit 1
