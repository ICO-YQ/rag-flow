#!/usr/bin/env bash
set -euo pipefail

APP_FILE="/opt/ragflow-0.24.0/tools/pg-crud-ui/app.py"
PID_FILE="/root/pg-crud-ui.pid"

stop_pid() {
  local pid="$1"
  if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
    return 1
  fi

  kill "$pid"
  for _ in {1..10}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done

  kill -9 "$pid" 2>/dev/null || true
}

stopped=0
if [[ -f "$PID_FILE" ]]; then
  pid="$(cat "$PID_FILE" || true)"
  if stop_pid "$pid"; then
    echo "PG CRUD UI stopped: pid=$pid"
    stopped=1
  fi
  rm -f "$PID_FILE"
fi

matching_pids="$(pgrep -f "pg-crud-ui/app.py" || true)"
if [[ -n "$matching_pids" ]]; then
  while read -r pid; do
    [[ -z "$pid" ]] && continue
    if stop_pid "$pid"; then
      echo "PG CRUD UI stopped: pid=$pid"
      stopped=1
    fi
  done <<< "$matching_pids"
fi

if [[ "$stopped" -eq 0 ]]; then
  echo "PG CRUD UI is not running."
fi
