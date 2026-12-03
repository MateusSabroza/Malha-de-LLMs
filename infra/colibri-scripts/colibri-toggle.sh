#!/bin/bash
# Toggle do servidor colibri (liga/desliga o modelo configurado via `coli setup`)
#
# Importante: o colibri, se a porta já estiver ocupada por uma instância anterior
# que não foi encerrada direito, sobe OUTRA instância inteira numa porta seguinte
# em vez de recusar — isso já causou um vazamento de ~5 engines (~14-16GB cada)
# rodando ao mesmo tempo e um OOM real no sistema (28/nov/2026). Por isso, antes
# de ligar OU desligar, sempre matamos qualquer processo órfão do engine primeiro.

cd "$HOME/ai-stack/colibri" || exit 1

kill_orphans() {
    local pids
    pids=$(pgrep -f "ai-stack/colibri/c/qwen36" 2>/dev/null)
    if [ -n "$pids" ]; then
        echo "$pids" | xargs -r kill 2>/dev/null
    fi
    pids=$(pgrep -f "ai-stack/colibri/c/coli (web|serve)" 2>/dev/null)
    if [ -n "$pids" ]; then
        echo "$pids" | xargs -r kill 2>/dev/null
    fi
}

status=$(python3 c/coli status 2>/dev/null | awk '/^server/{print $2}')
model=$(python3 c/coli status 2>/dev/null | awk '/^model/{$1=""; print $0}' | sed 's/^ *//')

if [ "$status" = "stopped" ] || [ -z "$status" ]; then
    # mata qualquer órfão antes de subir (coli pode ter deixado algo preso numa porta)
    kill_orphans
    sleep 1

    if [ -f "$HOME/malha-llms/colibri/.generated_secrets" ]; then
        source "$HOME/malha-llms/colibri/.generated_secrets"
    fi
    COLI_VULKAN=1 COLI_VK_SHADERS="$HOME/ai-stack/colibri/c/shaders" COLI_API_KEY="$COLI_API_KEY" python3 c/coli start --background --no-browser >/dev/null 2>&1
    notify-send "Colibri" "Subindo: $model\n(carregando o modelo, alguns segundos)" -a "Hyprland"
else
    python3 c/coli stop >/dev/null 2>&1
    sleep 1
    # rede de segurança: garante que nada ficou pra trás
    kill_orphans
    notify-send "Colibri" "Desativado: $model" -a "Hyprland"
fi
