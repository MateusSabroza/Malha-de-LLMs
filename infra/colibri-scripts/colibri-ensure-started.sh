#!/bin/bash
# Garante que o colibri está rodando (chamado pelo mascote ao decolar/aparecer).
# Idempotente: se já estiver rodando, não faz nada.

cd "$HOME/ai-stack/colibri" || exit 1

status=$(python3 c/coli status 2>/dev/null | awk '/^server/{print $2}')
if [ "$status" = "ready" ] || [ "$status" = "loading" ]; then
    exit 0
fi

# mata qualquer órfão antes de subir (ver colibri-toggle.sh pro histórico do
# incidente de OOM causado por instâncias presas em portas incrementadas)
pids=$(pgrep -f "ai-stack/colibri/c/qwen36" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null
pids=$(pgrep -f "ai-stack/colibri/c/coli (web|serve)" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null
sleep 1

if [ -f "$HOME/malha-llms/colibri/.generated_secrets" ]; then
    source "$HOME/malha-llms/colibri/.generated_secrets"
fi
COLI_VULKAN=1 COLI_VK_SHADERS="$HOME/ai-stack/colibri/c/shaders" COLI_API_KEY="$COLI_API_KEY" python3 c/coli start --background --no-browser >/dev/null 2>&1
notify-send "Colibri" "Ligando o modelo (mascote decolou)..." -a "Hyprland"
