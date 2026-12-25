# Shared by scripts/dev, scripts/check and scripts/generate-api. Sourced, not run.
# They work on the app in the current folder, with the core installed in it. In the core's own repository
# the two are the same folder.

core=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd -P)
is_core() { [ "$core" = "$(pwd -P)" ]; }
# Run from a checkout of the core, such as ../group-and-event-app/scripts/dev, these use that checkout instead
# of the installed core. An installed core has only its front-end half here.
is_checkout() { ! is_core && [ -d "$core/core/server" ]; }
if is_checkout; then
  export PYTHONPATH="$core"
  echo "Using the core in $core"
fi
[ -f index.html ] && [ -f pyproject.toml ] || { echo "Run this in the app's own folder." >&2; exit 1; }


# Use the project's own .venv. A VSCode task inherits this from wherever VSCode was started, which may
# be another project's environment. Where .venv should live elsewhere, make it a link.
unset UV_PROJECT_ENVIRONMENT

need() {
  command -v "$1" >/dev/null || { echo "Missing: $1. Install it from $2 and try again." >&2; exit 1; }
}

prepare() {
  need uv https://docs.astral.sh/uv/
  need node https://nodejs.org/
  need pnpm https://pnpm.io/installation
  engine=$(command -v podman || command -v docker) || need podman https://podman.io/
  uv sync --quiet
  # Only when something changed, since it is slow on some disks.
  if [ ! -f node_modules/.modules.yaml ] || [ pnpm-lock.yaml -nt node_modules/.modules.yaml ]; then
    pnpm install --frozen-lockfile
    touch node_modules/.modules.yaml
  fi
}

# A throwaway PostgreSQL, in the container and on the port the app names, see core/testing/database.py.
# Remove it with podman rm -f -v and the container's name.
start_database() {
  local named port
  named=$(uv run python -m core.testing.database) || exit 1
  read -r database port <<<"$named"
  "$engine" start "$database" >/dev/null 2>&1 ||
    "$engine" run -d --name "$database" -p "127.0.0.1:$port:5432" \
      -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app docker.io/library/postgres:17-alpine >/dev/null
  # A container keeps the port it was made with, and the check below runs inside it, so it would not notice.
  if ! "$engine" port "$database" 5432/tcp | grep -q ":$port\$"; then
    echo "The container $database does not answer on port $port, which pyproject.toml names. It has:" >&2
    "$engine" port "$database" >&2
    echo "Name that port instead, or another container. Removing the container deletes what is in it." >&2
    exit 1
  fi
  for _ in $(seq 60); do
    # Over TCP, because the image answers on its socket before it is done setting up.
    "$engine" exec "$database" pg_isready -q -h 127.0.0.1 -U app && return
    sleep 0.5
  done
  echo "The database did not start. See: $engine logs $database" >&2
  exit 1
}

# Describe the back-end's API, and turn it into types for the front-end, in the same places under folder $1.
describe_api() {
  mkdir -p "$1/web"
  uv run python -m core.server.app >"$1/web/openapi.json" || return
  api_types "$1/web" || return
  is_core || return 0
  # The core's own pages, and an app without a description of its own, use the core's routes alone.
  mkdir -p "$1/core/web/backend" "$1/docs"
  uv run python -m core.server.app --core >"$1/core/web/backend/openapi.json" || return
  api_types "$1/core/web/backend" || return
  uv run python -c 'from core.server import forms; forms.print_definition_schema()' >"$1/docs/form-definition.schema.json"
}

api_types() { node_modules/.bin/openapi-typescript "$1/openapi.json" -o "$1/schema.d.ts" >/dev/null; }
