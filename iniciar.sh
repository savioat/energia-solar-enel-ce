#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [ ! -x ".venv/bin/python" ]; then
  echo "Ambiente virtual (.venv) ainda não configurado. Executando ./setup.sh..."
  ./setup.sh
fi

exec .venv/bin/python -m enel_ce_solar.web.server --open-browser "$@"
