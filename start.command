#!/bin/bash
export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH
cd ~/crm-harmonize
pgrep -x ollama >/dev/null || { nohup ollama serve >/tmp/ollama-serve.log 2>&1 & sleep 3; }
echo 'Lade Modell (einmalig)...'
curl -s localhost:11434/api/generate -d '{"model":"llama3.1:8b","prompt":"","keep_alive":"30m"}' >/dev/null
python3 harmonize.py
exec $SHELL
