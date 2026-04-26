#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/ragflow-0.24.0"
APP_FILE="$APP_DIR/tools/pg-crud-ui/app.py"
PYTHON_BIN="$APP_DIR/.venv/bin/python"
PID_FILE="/root/pg-crud-ui.pid"
LOG_FILE="/root/pg-crud-ui.log"

export PG_CRUD_UI_HOST="${PG_CRUD_UI_HOST:-0.0.0.0}"
export PG_CRUD_UI_PORT="${PG_CRUD_UI_PORT:-7860}"
export PG_CRUD_HOST="${PG_CRUD_HOST:-localhost}"
export PG_CRUD_PORT="${PG_CRUD_PORT:-5432}"
export PG_CRUD_DATABASE="${PG_CRUD_DATABASE:-default_db}"
export PG_CRUD_USER="${PG_CRUD_USER:-}"
export PG_CRUD_PASSWORD="${PG_CRUD_PASSWORD:-}"

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE" || true)"
  if [[ -n "${old_pid:-}" ]] && kill -0 "$old_pid" 2>/dev/null; then
    echo "PG CRUD UI is already running: pid=$old_pid"
    echo "URL: http://127.0.0.1:${PG_CRUD_UI_PORT}"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python not found: $PYTHON_BIN" >&2
  echo "Run project dependency setup first, or edit PYTHON_BIN in this script." >&2
  exit 1
fi

cd "$APP_DIR"
nohup setsid env \
  PG_CRUD_UI_HOST="$PG_CRUD_UI_HOST" \
  PG_CRUD_UI_PORT="$PG_CRUD_UI_PORT" \
  PG_CRUD_HOST="$PG_CRUD_HOST" \
  PG_CRUD_PORT="$PG_CRUD_PORT" \
  PG_CRUD_DATABASE="$PG_CRUD_DATABASE" \
  PG_CRUD_USER="$PG_CRUD_USER" \
  PG_CRUD_PASSWORD="$PG_CRUD_PASSWORD" \
  "$PYTHON_BIN" "$APP_FILE" >"$LOG_FILE" 2>&1 &

pid="$!"
echo "$pid" > "$PID_FILE"
sleep 1

if kill -0 "$pid" 2>/dev/null; then
  echo "PG CRUD UI started: pid=$pid"
  echo "URL: http://127.0.0.1:${PG_CRUD_UI_PORT}"
  echo "Log: $LOG_FILE"
else
  echo "PG CRUD UI failed to start. See log: $LOG_FILE" >&2
  rm -f "$PID_FILE"
  exit 1
fi
