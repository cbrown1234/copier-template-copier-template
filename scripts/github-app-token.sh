#!/usr/bin/env bash
# Mint a GitHub App installation token and print it on stdout.
#
# Runs on the HOST. The private key must stay outside this repo: in clone
# mode the host repo (untracked files included) is bind-mounted into the
# sandbox at /run/sandbox/source.
#
# Needs: openssl, curl, jq.
#
#   GITHUB_APP_CLIENT_ID        app's client ID (app ID also works)
#   GITHUB_APP_KEY              path to the app's private key (.pem)
#   GITHUB_APP_INSTALLATION_ID  optional; looked up if the app has exactly one
#   GITHUB_APP_PERMISSIONS      optional JSON; narrows the token below what the
#                               app is granted. Resolving review threads needs
#                               contents:write as well, which the default
#                               leaves out to keep the reviewer read-only:
#                               https://github.com/github/gh-aw/issues/35726
set -euo pipefail

: "${GITHUB_APP_CLIENT_ID:?set to the client ID of the GitHub App}"
: "${GITHUB_APP_KEY:?set to the path of the GitHub App private key}"
api="${GITHUB_API_URL:-https://api.github.com}"
permissions="${GITHUB_APP_PERMISSIONS:-{\"pull_requests\":\"write\",\"contents\":\"write\",\"workflows\": \"write\"\}}"

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

# JWT per https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app
# iat backdated 60s for clock drift; exp must be <= 10 minutes out.
now=$(date +%s)
header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
payload=$(printf '{"iat":%d,"exp":%d,"iss":"%s"}' \
  $((now - 60)) $((now + 540)) "$GITHUB_APP_CLIENT_ID" | b64url)
signature=$(printf '%s.%s' "$header" "$payload" \
  | openssl dgst -sha256 -sign "$GITHUB_APP_KEY" -binary | b64url)
jwt="$header.$payload.$signature"

github() {
  curl -fsS \
    -H "Authorization: Bearer $jwt" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "$@"
}

installation="${GITHUB_APP_INSTALLATION_ID:-}"
if [ -z "$installation" ]; then
  ids=$(github "$api/app/installations" | jq -r '.[].id')
  if [ "$(printf '%s\n' "$ids" | grep -c .)" -ne 1 ]; then
    echo "App has $(printf '%s\n' "$ids" | grep -c .) installations;" \
      "set GITHUB_APP_INSTALLATION_ID to one of: $(printf "%s\n" "$ids" | paste -sd, -)" >&2
    exit 1
  fi
  installation=$ids
fi

# Token lasts 1 hour: https://docs.github.com/en/rest/apps/apps#create-an-installation-access-token-for-an-app
github -X POST "$api/app/installations/$installation/access_tokens" \
  -d "{\"permissions\":$permissions}" \
  | jq -er .token
