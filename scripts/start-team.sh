#!/usr/bin/env bash
# First installation of one local team. Existing installations use deployment/RECOVERY.md.
set -euo pipefail
set +x
umask 077
cd "$(dirname "$0")/.."
die() { printf '%s\n' "$1" >&2; exit 1; }
[[ $# == 0 || ( $# == 1 && $1 == --check ) ]] || die "Usage: bash scripts/start-team.sh [--check]"
docker compose version >/dev/null 2>&1 || die "Start Docker with Compose 2.23 or newer."
# A shell session for another project must not replace this team's provider or send its key elsewhere.
unset LLM_PROVIDER AGENT_DEFAULT_MODEL LLM_API_KEY LLM_ENDPOINT_URL AWS_REGION AWS_ACCESS_KEY_ID \
    AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN OCTRYX_PORT ADMIN_DEFAULT_PASSWORD COMPOSE_PROFILES OCTRYX_IMAGE
settings=.env
compose() { docker compose --env-file "$settings" -f docker-compose.yml -p team "$@"; }

field() {
    local value
    if [[ $2 == secret ]]; then
        IFS= read -rs -p "$3 " value || exit 1
        printf '\n' >&2
    else
        IFS= read -r -p "$3 " value || exit 1
    fi
    [[ $value != *"'"* && $value != *$'\r'* && $value != *\\* ]] || die "For quoted or escaped values, configure .env manually."
    if [[ $1 == LLM_ENDPOINT_URL && -z $value ]]; then die "Enter the API base URL."; fi
    printf "%s='%s'\n" "$1" "$value" >>"$settings"
}

if [[ ! -e .env && ! -L .env ]]; then
    [[ -z ${1:-} && -t 0 ]] || die "Create .env from .env.example or run bash scripts/start-team.sh in a terminal."
    settings=$(mktemp ./.env.first-run.XXXXXXXX)
    trap 'unlink "$settings"' EXIT
    printf '1  Anthropic\n2  OpenAI\n3  OpenAI-compatible server\n4  OpenRouter\n5  AWS Bedrock\n'
    read -r -p 'Model provider [1–5] ' choice
    case "$choice" in
        1) provider=anthropic ;;
        2|3) provider=openai ;;
        4) provider=openrouter ;;
        5) provider=bedrock ;;
        *) die "Choose a provider from 1 to 5." ;;
    esac
    printf 'LLM_PROVIDER=%s\n' "$provider" >>"$settings"
    field AGENT_DEFAULT_MODEL text 'Model ID from your provider'
    case "$choice" in
        3) field LLM_ENDPOINT_URL text 'API base URL reachable from Docker, including /v1'
           field LLM_API_KEY secret 'API key (Enter for a server without authentication)' ;;
        5) field AWS_REGION text 'AWS region'
           field AWS_ACCESS_KEY_ID secret 'Access key ID'
           field AWS_SECRET_ACCESS_KEY secret 'Secret access key'
           field AWS_SESSION_TOKEN secret 'Session token (Enter for long-lived credentials)' ;;
        *) field LLM_API_KEY secret 'API key' ;;
    esac
    field OCTRYX_PORT text 'Local port (Enter for 8000)'
fi
[[ -f "$settings" && ! -L "$settings" ]] || die "Use a regular .env file in this checkout."
compose config -q >/dev/null 2>&1 || die "Check .env syntax, LLM_PROVIDER, AGENT_DEFAULT_MODEL and OCTRYX_PORT. See .env.example."
# Read Compose's interpolation values without executing .env or displaying its contents.
port=$(compose config --environment 2>/dev/null | awk '
    BEGIN { FS="=" }
    /^(LLM_PROVIDER|AGENT_DEFAULT_MODEL|LLM_ENDPOINT_URL|LLM_API_KEY|AWS_REGION|AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|OCTRYX_PORT|ADMIN_DEFAULT_PASSWORD|COMPOSE_PROFILES)=/ {
        v[$1]=substr($0,length($1)+2)
    }
    function reject(msg) { print msg > "/dev/stderr"; exit 1 }
    END {
        p=v["LLM_PROVIDER"]; u=v["LLM_ENDPOINT_URL"]; k=v["LLM_API_KEY"]
        if (p !~ /^(anthropic|openai|openrouter|bedrock)$/) reject("Choose a supported LLM_PROVIDER in .env.")
        if (v["AGENT_DEFAULT_MODEL"] !~ /[^[:space:]]/) reject("Enter AGENT_DEFAULT_MODEL in .env.")
        if (p=="bedrock") {
            if (!v["AWS_REGION"] || !v["AWS_ACCESS_KEY_ID"] || !v["AWS_SECRET_ACCESS_KEY"])
                reject("Set AWS_REGION, AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in .env.")
        } else if (p=="openai" && u!="") {
            if (u !~ /^https?:\/\/[^\/[:space:]]+/ || u ~ /[?#@[:space:]]/)
                reject("Use a plain LLM_ENDPOINT_URL without credentials, query or fragment.")
            if (tolower(u) ~ /^https?:\/\/(localhost|127\.|0\.0\.0\.0|\[::1\])([:\/]|$)/ || u ~ /^https?:\/\/127\./)
                reject("LLM_ENDPOINT_URL must be reachable from Docker. Use the server hostname instead of localhost.")
            if (tolower(u) ~ /^https?:\/\/api\.openai\.com([:\/]|$)/ && !k) reject("Set LLM_API_KEY in .env.")
        } else if (k !~ /[^[:space:]]/) reject("Set LLM_API_KEY in .env.")
        if (v["ADMIN_DEFAULT_PASSWORD"] || v["COMPOSE_PROFILES"]) reject("Use the manual installation guide for unattended setup or additional profiles.")
        port=v["OCTRYX_PORT"]
        if (port=="") port="8000"
        if (port !~ /^[1-9][0-9]*$/ || port+0>65535) reject("Use a local TCP port between 1 and 65535.")
        print port
    }') || exit 1
if [[ $settings != .env ]]; then
    ln "$settings" .env || die "Could not create .env. Check the directory permissions."
fi
printf 'Settings checked. Verify model access with a first chat.\n'
[[ ${1:-} == --check ]] && exit 0
docker info >/dev/null 2>&1 || die "Start Docker and try again."
existing=$(compose ps -aq)
volumes=$(docker volume ls -q --filter label=com.docker.compose.project=team)
[[ -z $existing && -z $volumes ]] || die "The team project already exists. Use docker compose -p team ps -a and deployment/RECOVERY.md."
# The API and both one-shot jobs share one image. Build once, then start that image.
compose build api runner || die "Build failed. Check free disk and access to the package registries, then retry."
compose up -d --no-build --wait runner || die "Check docker compose -p team ps -a and deployment/RECOVERY.md before retrying."
# Compose considers the runner started before its device channel has connected.
# Observe only this new installation. The setup guide rechecks live workspace admission.
printf 'Waiting for the server runner to connect...\n'
for ((attempt=0; attempt<45; attempt++)); do
    if compose logs --no-color --tail 100 runner 2>/dev/null | grep -F 'device channel connected' >/dev/null; then
        break
    fi
    sleep 2
done
if ((attempt == 45)); then
    printf 'Runner connection unconfirmed. Check docker compose -p team ps -a, then choose Check again in Setup.\n' >&2
fi
printf 'Open http://localhost:%s/chat/setup and create the admin account. Keep the setup code private.\n' "$port"
printf 'Show the code locally with: docker compose -p team logs api | grep "enter the setup code"\n'
printf 'After sign-in open http://localhost:%s/chat?area=help&tab=setup\n' "$port"
