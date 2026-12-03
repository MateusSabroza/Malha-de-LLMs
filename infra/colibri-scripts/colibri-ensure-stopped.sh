#!/bin/bash
# Garante que o colibri está parado (chamado pelo mascote ao pousar/sumir).
# Idempotente: se já estiver parado, não faz nada.

cd "$HOME/ai-stack/colibri" || exit 1

status=$(python3 c/coli status 2>/dev/null | awk '/^server/{print $2}')
if [ "$status" = "stopped" ] || [ -z "$status" ]; then
    exit 0
fi

python3 c/coli stop >/dev/null 2>&1
sleep 1
# rede de segurança: garante que nada ficou pra trás
pids=$(pgrep -f "ai-stack/colibri/c/qwen36" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null
pids=$(pgrep -f "ai-stack/colibri/c/coli (web|serve)" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null
notify-send "Colibri" "Desligando o modelo (mascote pousou)" -a "Hyprland"
