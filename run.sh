#!/bin/bash
# Inicia o sistema SaúdeGRP — Suspeição de Doenças
# Uso: ./run.sh [porta]

PORTA=${1:-5050}
DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$DIR"

if [ ! -f venv/bin/python ]; then
    echo "Ambiente virtual não encontrado. Execute: python3 setup.py"
    exit 1
fi

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Arquivo .env criado. Configure as variáveis LDAP antes de continuar."
fi

WORKERS=${WORKERS:-4}
TIMEOUT=${TIMEOUT:-120}

echo "Iniciando SaúdeGRP na porta $PORTA com $WORKERS workers (Gunicorn)..."
exec venv/bin/gunicorn \
    --workers "$WORKERS" \
    --bind "0.0.0.0:$PORTA" \
    --timeout "$TIMEOUT" \
    --access-logfile - \
    --error-logfile - \
    --preload \
    app:app
