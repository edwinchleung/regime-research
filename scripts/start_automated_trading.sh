#!/bin/bash
# start_automated_trading.sh - Start automated trading service

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"
VENV_DIR="$PROJECT_ROOT/.venv"
LOG_DIR="$PROJECT_ROOT/logs"
PID_FILE="$LOG_DIR/trading.pid"

# Check if virtual environment exists
if [ ! -d "$VENV_DIR" ]; then
    echo "Error: Virtual environment not found at $VENV_DIR"
    echo "Please create it first: python3 -m venv $VENV_DIR"
    exit 1
fi

# Activate virtual environment
source "$VENV_DIR/bin/activate"

# Create logs directory
mkdir -p "$LOG_DIR"

# Check if already running
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null 2>&1; then
        echo "Automated trading is already running (PID: $PID)"
        exit 1
    else
        echo "Removing stale PID file"
        rm "$PID_FILE"
    fi
fi

# Start the service
echo "Starting automated trading service..."
echo "Using virtual environment: $VENV_DIR"
nohup "$VENV_DIR/bin/regime-trade" --mode paper --config multi \
    > "$LOG_DIR/trading.log" 2>&1 &

# Save PID
echo $! > "$PID_FILE"

echo "Automated trading started (PID: $!)"
echo "Logs: $LOG_DIR/trading.log"
echo ""
echo "To stop: ./stop_automated_trading.sh"
echo "To view logs: tail -f $LOG_DIR/trading.log"
