#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

DOWNLOAD_MODELS=0
for arg in "$@"; do
  case "$arg" in
    --download-models) DOWNLOAD_MODELS=1 ;;
    -h|--help)
      echo "Uso: ./setup.sh [--download-models]"
      echo "  --download-models  Baixa antecipadamente os modelos Docling (layout e tableformer)."
      exit 0
      ;;
  esac
done

echo "=== Configurando ambiente: Energia Solar Enel CE (Linux / macOS) ==="

if command -v uv >/dev/null 2>&1; then
  echo "[1/3] Instalando dependências com uv..."
  uv sync --extra dev
else
  echo "[1/3] uv não encontrado; usando Python + venv + pip..."
  PYTHON_BIN=""
  for candidate in python3.12 python3.11 python3.13 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 14) else 1)' 2>/dev/null; then
        PYTHON_BIN="$candidate"
        break
      fi
    fi
  done

  if [ -z "$PYTHON_BIN" ]; then
    echo "ERRO: Python 3.11, 3.12 ou 3.13 não encontrado."
    echo "Instale Python 3.12 (https://www.python.org/downloads/) ou uv (https://docs.astral.sh/uv/) e execute ./setup.sh novamente."
    exit 1
  fi

  echo "      Usando $PYTHON_BIN ($("$PYTHON_BIN" --version))"
  if [ ! -d ".venv" ]; then
    "$PYTHON_BIN" -m venv .venv
  fi
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -e ".[dev]"
fi

echo "[2/3] Criando pastas de dados e validando bibliotecas..."
DOCTOR_ARGS=()
if [ "$DOWNLOAD_MODELS" -eq 1 ]; then
  DOCTOR_ARGS+=(--download-models)
fi
.venv/bin/python -m enel_ce_solar.doctor "${DOCTOR_ARGS[@]}"

echo "[3/3] Concluído! Para iniciar o painel web, execute:"
echo "      ./iniciar.sh"
