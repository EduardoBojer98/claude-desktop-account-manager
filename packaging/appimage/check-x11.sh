#!/usr/bin/env bash
# Starts the AppImage on a virtual X11 display and waits for its window. Usage: check-x11.sh <AppImage>
# Needs: xvfb-run and xwininfo. Runs with its own HOME, TMPDIR and no session bus, so it can't reach an installed copy.
set -euo pipefail
app="$(readlink -f "$1")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp" || true' EXIT
mkdir -m 700 "$tmp/run" "$tmp/home"
env -i PATH="$PATH" LANG=C.UTF-8 HOME="$tmp/home" TMPDIR="$tmp" XDG_RUNTIME_DIR="$tmp/run" \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/nonexistent QT_QPA_PLATFORM=xcb APPIMAGE_EXTRACT_AND_RUN=1 \
    xvfb-run -a -s "-screen 0 1280x800x24" bash -c '
        "$1" & pid=$!
        for _ in {1..60}; do
            if xwininfo -root -tree | grep "\"Claude Desktop Account Manager\".* [0-9]\{3,\}x[0-9]\{3,\}+"; then
                sleep 2                       # still alive once the window has been drawn
                kill -0 "$pid" 2>/dev/null && exit 0
                break
            fi
            kill -0 "$pid" 2>/dev/null || break
            sleep 0.5
        done
        echo "no window on X11" >&2; exit 1' check "$app"
