#!/usr/bin/env bash
# Linux/macOS equivalent of RUN_TRADING_INTELLIGENCE.bat
cd "$(dirname "$0")" && python3 system/pipeline.py "$@"
