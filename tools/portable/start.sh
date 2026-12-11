#!/bin/sh
# pySHAPE portable: starts the browser interface and opens it in the browser.
# Run it in a terminal (./start.sh) and keep the terminal open while you use pySHAPE;
# press Ctrl+C there to stop it. Started from a file manager, it opens a terminal itself.
# Options are passed on, e.g.: ./start.sh --port 8100 --no-browser
here=$(cd "$(dirname "$0")" && pwd) || exit 1

# No terminal (double-clicked) but a graphical session: open a terminal to run in, so the
# messages can be read and Ctrl+C stops the server.
if [ ! -t 1 ] && [ -z "$PYSHAPE_IN_TERMINAL" ] && { [ -n "$DISPLAY" ] || [ -n "$WAYLAND_DISPLAY" ]; }; then
    export PYSHAPE_IN_TERMINAL=opened
    for terminal in x-terminal-emulator gnome-terminal konsole xterm; do
        command -v "$terminal" >/dev/null 2>&1 || continue
        if [ "$terminal" = gnome-terminal ]; then
            exec gnome-terminal -- "$here/start.sh" "$@"
        fi
        exec "$terminal" -e "$here/start.sh" "$@"
    done
fi

cd "$here" || exit 1   # .pyshape-temp (Scan page) next to start.sh
export PYSHAPE_START_COMMAND="./start.sh (in $here)"
# -I: only the packages in this folder (no PYTHONPATH, no user site-packages)
"$here/python/bin/python3" -I -m pyshape.web "$@"
status=$?
if [ "$status" -ne 0 ] && [ "$PYSHAPE_IN_TERMINAL" = opened ]; then
    printf 'pySHAPE stopped with an error. Press Enter to close this window. '
    read -r _
fi
exit "$status"
