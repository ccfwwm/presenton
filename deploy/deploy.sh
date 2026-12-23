#!/bin/bash
set -Eeuo pipefail
umask 077
cd /opt/aicodeme/presenton
exec 9>release/deploy.lock
flock -n 9
sha=${SSH_ORIGINAL_COMMAND:-${1:-}}
[[ $sha =~ ^[0-9a-f]{40}$ ]]
image=ghcr.io/ccfwwm/presenton:$sha
if [[ -n ${SSH_ORIGINAL_COMMAND:-} ]]; then
    export DOCKER_CONFIG
    DOCKER_CONFIG=$(mktemp -d)
    trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG" 2>/dev/null || true' EXIT
    docker login ghcr.io -u ccfwwm --password-stdin >/dev/null
fi
compose() { docker compose --env-file .env -f compose.production.yml "$@"; }
previous=$(sed -n 's/^PRESENTON_IMAGE=//p' .env)
export PRESENTON_IMAGE="$image"
if [[ -n ${SSH_ORIGINAL_COMMAND:-} ]] || ! docker image inspect "$image" >/dev/null 2>&1; then
    compose pull --quiet
fi
test "$(docker image inspect "$image" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')" = "$sha"
backup=$(mktemp -d "release/$(date +%Y%m%d-%H%M%S).XXXXXX")
cp .env compose.production.yml "$backup/"
cp /etc/nginx/conf.d/91-aicodeme-presenton.conf "$backup/nginx.conf"
if [[ -n $previous ]]; then
    docker image tag "$previous" "presenton-rollback:${previous##*:}"
fi
restore() {
    trap - ERR
    echo "Deployment failed, restoring previous service" >&2
    cp "$backup/.env" .env
    if [[ -n $previous ]]; then
        export PRESENTON_IMAGE="$previous"
        compose up -d --wait
        curl -fsS http://127.0.0.1:3120/api/v1/auth/status | jq -e '.external_auth == true' >/dev/null
        echo "Previous service restored" >&2
    else
        compose stop presenton
    fi
    exit 1
}
trap restore ERR
if [[ -n $previous ]]; then compose stop presenton; fi
tar --zstd -cf "$backup/app_data.tar.zst" app_data
compose up -d --wait
curl -fsS http://127.0.0.1:3120/api/v1/auth/status | jq -e '.configured and .external_auth and (.authenticated | not)' >/dev/null
curl -fsS https://ppt.aicodeme.xyz/api/v1/auth/status | jq -e '.external_auth == true' >/dev/null
sed -i '/^PRESENTON_IMAGE=/d' .env
printf 'PRESENTON_IMAGE=%s\n' "$image" >> .env
printf 'PRESENTON_IMAGE=%s\n' "$image" > release/current-image.env
trap - ERR
echo "Verified $sha"
