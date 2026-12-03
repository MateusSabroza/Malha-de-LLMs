#!/bin/bash
# Coleta informações de status do colibri + RAM/VRAM do sistema, em JSON.

cd "$HOME/ai-stack/colibri" || exit 1

status_raw=$(python3 c/coli status 2>/dev/null)
model=$(echo "$status_raw" | awk '/^model/{$1=""; print $0}' | sed 's/^ *//' | sed 's/"/\\"/g')
engine=$(echo "$status_raw" | awk '/^engine/{$1=""; print $0}' | sed 's/^ *//' | sed 's/"/\\"/g')
server_line=$(echo "$status_raw" | awk '/^server/{print}')
server_status=$(echo "$server_line" | awk '{print $2}')
pid=$(echo "$server_line" | grep -oP '(?<=pid )\d+')

vram_used=$(cat /sys/class/drm/card1/device/mem_info_vram_used 2>/dev/null || echo 0)
vram_total=$(cat /sys/class/drm/card1/device/mem_info_vram_total 2>/dev/null || echo 0)

ram_used=$(LC_ALL=C free -b | awk '/^Mem:/{print $3}')
ram_total=$(LC_ALL=C free -b | awk '/^Mem:/{print $2}')

proc_rss_kb=0
if [ -n "$pid" ] && [ -d "/proc/$pid" ]; then
    proc_rss_kb=$(awk '/VmRSS/{print $2}' "/proc/$pid/status" 2>/dev/null)
    proc_rss_kb=${proc_rss_kb:-0}
fi

available_models="["
first=1
for d in "$HOME/ai-stack/colibri-models"/*/; do
    name=$(basename "$d")
    complete=$(grep -o '"complete": *true' "$d/.colibri-download.json" 2>/dev/null)
    if [ -n "$complete" ]; then
        if [ "$first" -eq 0 ]; then available_models="$available_models,"; fi
        available_models="$available_models\"$name\""
        first=0
    fi
done
available_models="$available_models]"

printf '{"model":"%s","engine":"%s","server_status":"%s","pid":"%s","vram_used":%s,"vram_total":%s,"ram_used":%s,"ram_total":%s,"proc_rss_kb":%s,"available_models":%s}\n' \
    "$model" "$engine" "${server_status:-stopped}" "$pid" "$vram_used" "$vram_total" "$ram_used" "$ram_total" "$proc_rss_kb" "$available_models"
