#!/bin/bash
# stop_automated_trading.sh - Stop automated trading service

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"
LOG_DIR="$PROJECT_ROOT/logs"
PID_FILE="$LOG_DIR/trading.pid"

if [ ! -f "$PID_FILE" ]; then
    echo "No PID file found. Service may not be running."
    exit 1
fi

PID=$(cat "$PID_FILE")

if ps -p $PID > /dev/null 2>&1; then
    echo "Stopping automated trading (PID: $PID)..."
    kill -TERM $PID

    # Wait for graceful shutdown (max 30 seconds)
    for i in {1..30}; do
        if ! ps -p $PID > /dev/null 2>&1; then
            echo "Service stopped successfully"
            rm "$PID_FILE"
            exit 0
        fi
        sleep 1
    done

    # Force kill if still running
    echo "Service did not stop gracefully. Force killing..."
    kill -9 $PID
    rm "$PID_FILE"
    echo "Service force stopped"
else
    echo "Process $PID is not running. Removing stale PID file."
    rm "$PID_FILE"
fi
