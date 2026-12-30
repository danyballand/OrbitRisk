#!/bin/zsh
# Finder launcher for the pilot installation on this Mac.
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
url=http://127.0.0.1:8000/map/
ready() {
    curl -fsS --max-time 2 "$url" 2>/dev/null | grep -q '<title>OrbitRisk'
}
if ready; then
    open "$url"
    exit 0
fi
if [[ ! -f web/dist/index.html ]]; then
    (cd web && npm ci && npm run build)
fi
./scripts/cadastre-local serve &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for n in {1..60}; do
    kill -0 "$server" 2>/dev/null || exit 1
    if ready; then
        open "$url"
        echo 'OrbitRisk est prêt. Laissez cette fenêtre ouverte pendant votre session.'
        wait "$server"
        exit 0
    fi
    sleep 0.5
done
echo 'Impossible de démarrer OrbitRisk sur le port 8000.' >&2
exit 1
