#!/usr/bin/env bash
# Install from this checkout for the current user: venv, launcher, menu entry, icons. Nothing system-wide.
#   scripts/install-linux.sh               install / update
#   scripts/install-linux.sh --uninstall   remove launcher, menu entry, icons, start-at-login entry.
#                                          Keeps settings, profiles, history and backups.
#   scripts/install-linux.sh --purge       uninstall, then offer to delete app data; backups are asked separately
# Never touches Claude Desktop (~/.config/Claude) or Claude Code (~/.claude).
set -euo pipefail
root="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
bin="${XDG_BIN_HOME:-$HOME/.local/bin}"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
cfg="${XDG_CONFIG_HOME:-$HOME/.config}"
app_dir="$cfg/claude-desktop-account-manager"
name=claude-desktop-account-manager
icons="$data/icons/hicolor"
sizes=(16 22 24 32 48 64 128 256 512)
py="$root/.venv/bin/python"
files=("$bin/$name" "$data/applications/$name.desktop" "$icons/scalable/apps/$name.svg"
       "$icons/symbolic/apps/$name-symbolic.svg" "$cfg/autostart/$name.desktop")
for s in "${sizes[@]}"; do files+=("$icons/${s}x${s}/apps/$name.png"); done

ask() {  # ask "question" -> 0 only on an explicit yes typed in a terminal
  [[ -t 0 ]] || return 1
  local reply
  read -r -p "$1 [y/N] " reply
  [[ "$reply" =~ ^[Yy]([Ee][Ss])?$ ]]
}

app() { [[ -x "$py" ]] && PYTHONPATH="$root" "$py" -m switcher "$@"; }

# The pid of this checkout's running app, or nothing. Only a process of ours whose command line is exactly
# this checkout's "python -m switcher" counts; anything else (stale file, reused pid) is ignored.
verified_pid() {
  local f="${XDG_RUNTIME_DIR:-$HOME/.cache}/$name.pid" pid cmd
  [[ -r "$f" ]] || return 0
  pid="$(head -c 16 "$f" | tr -dc 0-9)"
  if [[ -n "$pid" && -r "/proc/$pid/cmdline" && "$(stat -c %u "/proc/$pid")" == "$(id -u)" ]]; then
    cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline")"
    cmd="${cmd% }"
    if [[ "$cmd" == "$py -m switcher" || "$cmd" == "$py -m switcher "* ]]; then echo "$pid"; return 0; fi
  fi
  rm -f "$f"   # stale: points at no process of this app
}

stop_running_app() {
  local running=0 pid
  app --running 2>/dev/null && running=1
  pid="$(verified_pid)"
  [[ $running == 0 && -z "$pid" ]] && return 0
  echo "Claude Desktop Account Manager is running${pid:+ (pid $pid)}."
  if ! ask "Quit it now? A switch in progress would be cancelled and recorded."; then
    echo "Not uninstalled. Quit it from the tray (right-click > Quit), then run this again." >&2
    exit 1
  fi
  app --quit 2>/dev/null || true
  for _ in $(seq 20); do
    if ! app --running 2>/dev/null && [[ -z "$(verified_pid)" ]]; then return 0; fi
    sleep 0.5
  done
  echo "It did not quit within 10 s. Nothing was stopped by force; quit it from the tray and run this again." >&2
  exit 1
}

refresh_caches() {
  if command -v update-desktop-database >/dev/null; then update-desktop-database -q "$data/applications" 2>/dev/null || true; fi
  if command -v gtk-update-icon-cache >/dev/null && [[ -f "$icons/index.theme" ]]; then gtk-update-icon-cache -q "$icons" 2>/dev/null || true; fi
}

uninstall() {
  stop_running_app
  for f in "${files[@]}"; do if [[ -e "$f" || -L "$f" ]]; then rm -f "$f"; echo "removed $f"; fi; done
  refresh_caches
  echo "Uninstalled. Your settings, profiles, history and backups are kept in $app_dir."
}

purge() {
  [[ -d "$app_dir" ]] || { echo "No app data in $app_dir."; return 0; }
  [[ -t 0 ]] || { echo "--purge needs a terminal to confirm; nothing deleted." >&2; exit 1; }
  local n=0 size=""
  if [[ -d "$app_dir/backups" ]]; then
    n="$(find "$app_dir/backups" -mindepth 1 -maxdepth 1 -type d | wc -l)"
    size="$(du -sh "$app_dir/backups" | cut -f1)"
  fi
  echo "App data in $app_dir: settings, account profiles, switch history, logs; $n backup(s)${size:+, $size}."
  if ask "Delete settings, profiles, history and logs?"; then
    find "$app_dir" -mindepth 1 -maxdepth 1 ! -name backups -exec rm -rf {} +
    echo "deleted settings, profiles, history and logs"
  fi
  if [[ $n -gt 0 ]]; then
    echo "Backups hold earlier copies of Claude Desktop's session list. Without them those states can't be restored."
    if ask "Also delete all $n backup(s)?"; then rm -rf "$app_dir/backups"; echo "deleted backups"; fi
  fi
  rmdir "$app_dir" 2>/dev/null || true
}

case "${1:-}" in
  --uninstall) uninstall; exit 0 ;;
  --purge) uninstall; purge; exit 0 ;;
  "") ;;
  *) echo "usage: $0 [--uninstall | --purge]" >&2; exit 2 ;;
esac

command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
[[ -x "$py" ]] || python3 -m venv "$root/.venv"
"$py" -m pip install --quiet "PySide6-Essentials>=6.8"   # no network when already present
mkdir -p "$bin" "$data/applications" "$icons/scalable/apps" "$icons/symbolic/apps"
ln -sfn "$root/bin/$name" "$bin/$name"
# Absolute Exec: some launchers don't have ~/.local/bin on their PATH.
sed "s|^Exec=$name$|Exec=$bin/$name|" "$root/packaging/linux/$name.desktop" > "$data/applications/$name.desktop"
chmod 0644 "$data/applications/$name.desktop"
install -m 0644 "$root/assets/$name.svg" "$icons/scalable/apps/"
if [[ -f "$root/assets/$name-symbolic.svg" ]]; then install -m 0644 "$root/assets/$name-symbolic.svg" "$icons/symbolic/apps/"; fi
for s in "${sizes[@]}"; do
  png="$root/assets/icons/$name-$s.png"
  if [[ -f "$png" ]]; then install -D -m 0644 "$png" "$icons/${s}x${s}/apps/$name.png"; fi
done
refresh_caches
echo "Installed. Start it from your launcher or run: $name"
echo "Start at login: Settings > Startup, or tray menu > Start at login."
