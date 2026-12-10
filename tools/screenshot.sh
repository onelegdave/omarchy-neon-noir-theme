#!/bin/bash
# Stage a four-window desktop on an empty workspace, capture it, clean up.
set -u
out=$1; ws=15; back=$(hyprctl activeworkspace -j | jq -r .id); pids=()
d() { hyprctl dispatch "$1" >/dev/null; }
addrs() { hyprctl clients -j | jq -r --argjson w $ws '.[]|select(.workspace.id==$w)|.address' | sort; }
launch() { # start a program and wait for its window; sets $new to its address
  local before after; before=$(addrs); setsid "$@" >/dev/null 2>&1 & pids+=($!)
  new=""; for _ in $(seq 40); do sleep 0.25; after=$(addrs); new=$(comm -13 <(echo "$before") <(echo "$after") | head -1); [[ -n $new ]] && return; done
}
d "hl.dsp.focus({ workspace = \"$ws\" })"; sleep 0.6
if [[ $(hyprctl activeworkspace -j | jq -r .id) != "$ws" || -n $(addrs) ]]; then echo "workspace $ws unavailable"; d "hl.dsp.focus({ workspace = \"$back\" })"; exit 1; fi
hyprctl eval 'hl.config({ general = { gaps_in = 7, gaps_out = 22, border_size = 2 } })' >/dev/null
launch foot -e nvim +12 /usr/share/omarchy/bin/omarchy-theme-set; A=$new
launch foot -e btop; B=$new
d "hl.dsp.focus({ window = \"address:$A\" })"; sleep 0.3
launch foot -D /usr/share/omarchy -e bash -c 'clear; eza -la --icons --group-directories-first; exec bash'; C=$new
d "hl.dsp.focus({ window = \"address:$B\" })"; sleep 0.3
launch folio "$(dirname "$(dirname "$(readlink -f "$0")")")"; D=$new
d "hl.dsp.focus({ window = \"address:$A\" })"
sleep 6
hyprctl clients -j | jq -c --argjson w $ws '.[]|select(.workspace.id==$w)|{class,at,size}'
grim "$out"
kill "${pids[@]}" 2>/dev/null; sleep 1
hyprctl eval 'hl.config({ general = { gaps_in = 0, gaps_out = 0, border_size = 1 } })' >/dev/null
d "hl.dsp.focus({ workspace = \"$back\" })"
echo "left on workspace: $(addrs | wc -w)"
