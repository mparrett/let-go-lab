#!/usr/bin/env bash
# scripts/play.sh — run a let-go-lab demo as a native TUI in the current
# terminal. The SAME <name>.lg as the browser build (serve.sh); only the input
# wiring differs (this path enters raw mode, the wasm shell feeds keys through
# xterm). Sixel output is terminal-agnostic.
#
# In Ghostty and kitty, mandelbrot and pathtrace draw with kitty graphics;
# elsewhere mandelbrot uses sixel and pathtrace the iTerm2 inline-image protocol
# (MB_GFX=kitty|sixel and PT_GFX=kitty|iip force one).
# Sixel demos need a SIXEL-CAPABLE terminal: WezTerm, foot, iTerm2, mlterm,
# recent xterm (-ti vt340), or recent kitty. Without one you get the status text
# but no image (the DCS is silently ignored).
#
# Usage: play.sh [demo] [flags...]   demo name under demos/ (default: mandelbrot);
#        flags go to the demo, e.g. play.sh mandelbrot --zoom 50 --x -0.745 --y 0.11
#
# LETGO defaults to ./let-go (symlink to your let-go checkout). Override LETGO=<path>.

set -euo pipefail

LAB="$(cd "$(dirname "$0")/.." && pwd)"
LETGO="${LETGO:-$LAB/let-go}"
# shellcheck source=scripts/lib/lg-path.sh
. "$LAB/scripts/lib/lg-path.sh"
LG="$(lg_path "$LETGO")"
DEMO="${1:-mandelbrot}"
LGFILE="$LAB/demos/$DEMO/$DEMO.lg"

[[ -f "$LGFILE" ]] || { echo "play: no demo at $LGFILE" >&2; exit 1; }
[[ -x "$LG" ]]     || { echo "play: no lg at $LG (set LETGO=<path-to-let-go>)" >&2; exit 1; }

exec env LETGO_SRC="$LETGO" "$LG" "$LGFILE" "${@:2}"
