# Shared by the scripts that run on your own computer. Uses your normal ssh login (key or password prompt); nothing is stored.
# The server address is not kept in the repository: set OLY_HOST (user@host) in the environment or in the untracked
# file hub/deploy/deploy.local.env (see deploy.local.env.example).
[ -f "${OLY_DEPLOY_ENV:-$(dirname "${BASH_SOURCE[0]}")/deploy.local.env}" ] && . "${OLY_DEPLOY_ENV:-$(dirname "${BASH_SOURCE[0]}")/deploy.local.env}"
HOST="${OLY_HOST:?set OLY_HOST (user@server) or create hub/deploy/deploy.local.env}"
BASE="${OLY_BASE:-/opt/oly}"
SSH_OPTS=(-o ServerAliveInterval=15)
# One password prompt per run where ssh supports connection sharing (not on Windows Git Bash).
case "${OSTYPE:-}" in msys*|cygwin*) ;; *) SSH_OPTS+=(-o ControlMaster=auto -o "ControlPath=$HOME/.ssh/oly-%C" -o ControlPersist=120);; esac
rssh() { ssh "${SSH_OPTS[@]}" "$HOST" "$@"; }
# The shared front Caddy (its own compose project in /opt/edge). Override only if the server layout changes.
EDGE_NETWORK="${OLY_EDGE_NETWORK:-edge}"
EDGE_CADDY="${OLY_EDGE_CADDY:-edge-caddy}"
EDGE_CADDYFILE="${OLY_EDGE_CADDYFILE:-/opt/edge/Caddyfile}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HUB="$(cd "$HERE/.." && pwd)"
