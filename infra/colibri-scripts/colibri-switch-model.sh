#!/bin/bash
# Troca o modelo "ativo" do colibri (o que start/stop controla).
# Uso: colibri-switch-model.sh <model-id>

MODEL="$1"
if [ -z "$MODEL" ]; then
    echo "uso: $0 <model-id>" >&2
    exit 1
fi

cd "$HOME/ai-stack/colibri" || exit 1

status=$(python3 c/coli status 2>/dev/null | awk '/^server/{print $2}')
if [ -n "$status" ] && [ "$status" != "stopped" ]; then
    python3 c/coli stop >/dev/null 2>&1
fi
sleep 1
# rede de segurança: mata qualquer engine/wrapper órfão antes de reconfigurar
# (ver colibri-toggle.sh pro histórico do incidente de OOM que isso evita)
pids=$(pgrep -f "ai-stack/colibri/c/qwen36" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null
pids=$(pgrep -f "ai-stack/colibri/c/coli (web|serve)" 2>/dev/null)
[ -n "$pids" ] && echo "$pids" | xargs -r kill 2>/dev/null

# Modelos já importados localmente (ex: o uncensored, importado via `coli import`) só existem
# como diretório em colibri-models/ e precisam de --model-dir; modelos do catálogo (baixados via
# --model) usam --model. O dropdown do status popup manda o nome do diretório nos dois casos
# (vem de available_models em colibri-info.sh), então detectar qual flag usar pelo que existe em disco.
MODEL_DIR="$HOME/ai-stack/colibri-models/$MODEL"
if [ -d "$MODEL_DIR" ]; then
    python3 c/coli setup --backend vulkan --model-dir "$MODEL_DIR" --yes --host 100.64.0.1 --port 8000 --no-start --no-browser >/dev/null 2>&1
else
    python3 c/coli setup --backend vulkan --model "$MODEL" --yes --dir "$HOME/ai-stack/colibri-models" --host 100.64.0.1 --port 8000 --no-start --no-browser >/dev/null 2>&1
fi

notify-send "Colibri" "Modelo ativo agora: $MODEL" -a "Hyprland"
