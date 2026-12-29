#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo 'DataProof · http://127.0.0.1:18768/ · Остановка Ctrl+C'
exec .venv/bin/python app.py
