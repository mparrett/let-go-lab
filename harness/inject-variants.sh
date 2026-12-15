#!/usr/bin/env bash
# harness/inject-variants.sh — inject a build-variant switcher (an HTML fragment,
# written by scripts/build-pages.sh) into a bundle just before </body>.
#
# Pages builds each demo more than one way (TinyGo or stock Go, lowered or VM),
# each in its own directory; the fragment links the page to its siblings.
#
# Transactional + idempotent, mirroring inject-coi.sh: sentinel-wrapped, built
# in a temp, validated, atomically moved, original mode preserved.
#
# Usage: inject-variants.sh <index.html> <fragment.html>

set -euo pipefail

INDEX="${1:?usage: inject-variants.sh <index.html> <fragment.html>}"
FRAG="${2:?usage: inject-variants.sh <index.html> <fragment.html>}"

START="<!--LETGO-LAB-VARIANTS-START-->"
END="<!--LETGO-LAB-VARIANTS-END-->"

[[ -f "$INDEX" ]] || { echo "inject-variants: no $INDEX" >&2; exit 1; }
[[ -f "$FRAG" ]]  || { echo "inject-variants: no $FRAG" >&2; exit 1; }
[[ "$(grep -c "</body>" "$INDEX" || true)" -eq 1 ]] || {
  echo "inject-variants: need exactly one </body> in $INDEX" >&2; exit 1; }

# Accept only an un-injected file (0/0) or a single matched pair (1/1).
sc=$(grep -cF "$START" "$INDEX" || true)
ec=$(grep -cF "$END" "$INDEX" || true)
if ! { [[ "$sc" -eq 0 && "$ec" -eq 0 ]] || [[ "$sc" -eq 1 && "$ec" -eq 1 ]]; }; then
  echo "inject-variants: malformed sentinels in $INDEX (start=$sc end=$ec); refusing" >&2
  exit 1
fi

strip_tmp="$(mktemp "${INDEX}.vstrip.XXXXXX")"
out_tmp="$(mktemp "${INDEX}.vout.XXXXXX")"
trap 'rm -f "$strip_tmp" "$out_tmp"' EXIT

if [[ "$sc" -eq 1 ]]; then
  awk -v s="$START" -v e="$END" '
    index($0, s) { skip = 1 }
    !skip { print }
    index($0, e) { skip = 0 }
  ' "$INDEX" > "$strip_tmp"
else
  cp "$INDEX" "$strip_tmp"
fi

# Insert the fragment on its own lines before </body>, which may share a line
# with other markup.
awk -v start="$START" -v end="$END" -v fragfile="$FRAG" '
  !done && (i = index($0, "</body>")) {
    if (i > 1) print substr($0, 1, i - 1)
    print start
    while ((getline line < fragfile) > 0) print line
    print end
    print substr($0, i)
    done = 1
    next
  }
  { print }
' "$strip_tmp" > "$out_tmp"

osc=$(grep -cF "$START" "$out_tmp" || true)
oec=$(grep -cF "$END" "$out_tmp" || true)
if [[ "$osc" -ne 1 || "$oec" -ne 1 ]] || ! grep -q "</body>" "$out_tmp"; then
  echo "inject-variants: built output failed validation (start=$osc end=$oec); $INDEX unchanged" >&2
  exit 1
fi

# GNU stat (-c) first, BSD/macOS (-f) fallback; see inject-coi.sh.
orig_mode="$(stat -c '%a' "$INDEX" 2>/dev/null || stat -f '%Lp' "$INDEX" 2>/dev/null)"
mv "$out_tmp" "$INDEX"
[[ -n "$orig_mode" ]] && chmod "$orig_mode" "$INDEX"
echo "inject-variants: injected variant switcher into $INDEX"
