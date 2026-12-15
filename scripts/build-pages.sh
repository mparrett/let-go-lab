#!/usr/bin/env bash
# scripts/build-pages.sh — build every browser demo and the index into a Pages site dir.
#
# Produces a self-contained, offline, header-less-hostable site:
#   _site/index.html            the index: a screenshot tile per demo (site/index.html)
#   _site/img/                  its screenshots (site/img/)
#   _site/<demo>/index.html     each demo (wasm + xterm inlined, COI bootstrap in <head>):
#                               TinyGo, with the program lowered to Go (lg compile -w)
#   _site/<demo>/go/            the same lowered program built with stock Go
#   _site/mandelbrot/vm/        TinyGo on the bytecode VM (lg -w), for comparison
#   _site/<demo>/[<variant>/]coi-serviceworker.js  re-adds COOP/COEP within that page's scope
#   _site/microgpt/             pretrained sampler + its scoped COI service worker
#   _site/coi-serviceworker.js  kept at the root: browsers that visited when
#                               mandelbrot lived there still have it registered
#   _site/.nojekyll             tell Pages not to run Jekyll (serve files verbatim)
#
# Pages can't set COOP/COEP, which let-go's SharedArrayBuffer input ring needs;
# the service worker supplies them (see harness/coi-serviceworker.js). Each demo
# is single-page in its own directory and registers its SW by a relative path, so
# the site works under a project subpath (https://<user>.github.io/<repo>/).
#
# Each page carries a switcher linking it to its demo's other variants
# (harness/inject-variants.sh). The TinyGo variants need tinygo on PATH; the
# toolchain is chosen per variant here, so LETGO_USE_TINYGO in the environment
# only affects microgpt's build.
#
# Usage: build-pages.sh [out-dir]   (default: _site)
# LETGO=<path> selects the lg checkout (default ./let-go).

set -euo pipefail

LAB="$(cd "$(dirname "$0")/.." && pwd)"
LETGO="${LETGO:-$LAB/let-go}"
# shellcheck source=scripts/lib/lg-path.sh
. "$LAB/scripts/lib/lg-path.sh"
LG="$(lg_path "$LETGO")"
OUT="${1:-$LAB/_site}"
# Browser demos under demos/, each served at /<demo>/. Keep in step with the
# tiles in site/index.html.
DEMOS=(mandelbrot mandelbrot-sixel pathtrace ptcanvas)

[[ -x "$LG" ]] || { echo "build-pages: no lg at $LG (set LETGO=<path>)" >&2; exit 1; }
# grep -q would exit at the first match and SIGPIPE lg mid-write, which pipefail
# turns into an intermittently failed probe, so read the whole help text.
"$LG" -h 2>&1 | grep -- '-w-shell' >/dev/null || {
  echo "build-pages: $LG predates -w-shell (#245); point LETGO at upstream main or later" >&2; exit 1; }

command -v tinygo >/dev/null || {
  echo "build-pages: tinygo not on PATH; the default pages are TinyGo builds" >&2; exit 1; }

RESOLVED_SHELL="$(mktemp "${TMPDIR:-/tmp}/lg-shell-XXXXXX")"
NAV="$(mktemp "${TMPDIR:-/tmp}/lg-nav-XXXXXX")"
trap 'rm -f "$RESOLVED_SHELL" "$NAV"' EXIT

# A demo's variants: "" is the default page at <demo>/, the rest are subdirs.
variants_of() {
  case $1 in
    mandelbrot) echo " go vm" ;;
    *)          echo " go" ;;
  esac
}
variant_label() {
  case $1 in
    "") echo "TinyGo · lowered" ;;
    go) echo "Go · lowered" ;;
    vm) echo "TinyGo · VM" ;;
  esac
}

# write_nav <demo> <current variant>: the switcher fragment, with links relative
# to the current page. Links keep the page's query string (a start view).
write_nav() {
  local demo=$1 cur=$2 v href up=""
  [[ -n "$cur" ]] && up="../"
  {
    echo '<nav id="lab-variants" aria-label="Build variant">'
    echo '<style>#lab-variants{position:fixed;right:8px;bottom:8px;z-index:10;display:flex;gap:2px;padding:3px;font:12px/1.4 "IBM Plex Mono",Menlo,Consolas,monospace;background:rgba(18,18,16,.88);border:1px solid #2f2f2a;border-radius:6px}#lab-variants a{color:#8f8d85;text-decoration:none;padding:2px 7px;border-radius:4px}#lab-variants a:hover{color:#ecebe4}#lab-variants a[aria-current]{color:#0b0b0a;background:#d7a65b}</style>'
    # shellcheck disable=SC2046  # word splitting is the point: one variant per word
    for v in "" $(variants_of "$demo"); do
      href="$up${v:+$v/}"; [[ -z "$href" ]] && href="./"
      if [[ "$v" == "$cur" ]]; then
        echo "<a href=\"$href\" aria-current=\"page\">$(variant_label "$v")</a>"
      else
        echo "<a href=\"$href\">$(variant_label "$v")</a>"
      fi
    done
    echo '<script>for (const a of document.querySelectorAll("#lab-variants a")) a.search = location.search;</script>'
    echo '</nav>'
  } > "$NAV"
}

# build_variant <demo> <variant>: "" and go lower the program to Go with
# lg compile -w; vm runs it on the bytecode VM with plain lg -w.
build_variant() {
  local demo=$1 v=$2 src="$LAB/demos/$1"
  local build="$LAB/dist/pages/$demo${v:+-$v}" dest="$OUT/$demo${v:+/$v}"
  local tiny=1 cmd=(compile -w "$build")
  [[ "$v" == go ]] && tiny=
  [[ "$v" == vm ]] && cmd=(-w "$build")
  echo "==> build: $demo${v:+/$v}: ${tiny:+TinyGo }lg ${cmd[*]} -w-shell none $demo.lg"
  rm -rf "$build"; mkdir -p "$build"
  if [[ -n "$tiny" ]]; then
    (cd "$src" && LETGO_SRC="$LETGO" LETGO_USE_TINYGO=1 LETGO_TINYGO_OPT=2 \
      "$LG" "${cmd[@]}" -w-shell none "$demo.lg")
  else
    (cd "$src" && env -u LETGO_USE_TINYGO -u LETGO_TINYGO_OPT LETGO_SRC="$LETGO" \
      "$LG" "${cmd[@]}" -w-shell none "$demo.lg")
  fi
  # Inject the shell (with the vendored xterm assets inlined, so it works
  # offline), the COI bootstrap into <head>, then the variant switcher.
  "$LAB/harness/inject-shell.sh" "$build/index.html" "$RESOLVED_SHELL"
  "$LAB/harness/inject-coi.sh"   "$build/index.html" "$LAB/harness/coi-bootstrap.html"
  write_nav "$demo" "$v"
  "$LAB/harness/inject-variants.sh" "$build/index.html" "$NAV"
  mkdir -p "$dest"
  cp "$build/index.html" "$dest/index.html"
  cp "$LAB/harness/coi-serviceworker.js" "$dest/coi-serviceworker.js"
}

build_demo() {
  local demo=$1 src="$LAB/demos/$1" v
  [[ -f "$src/$demo.lg" ]]   || { echo "build-pages: no demo at $src/$demo.lg" >&2; exit 1; }
  [[ -f "$src/shell.html" ]] || { echo "build-pages: no shell at $src/shell.html" >&2; exit 1; }
  "$LAB/harness/inline-assets.sh" "$src/shell.html" > "$RESOLVED_SHELL"
  rm -rf "${OUT:?}/$demo"
  # shellcheck disable=SC2046
  for v in "" $(variants_of "$demo"); do build_variant "$demo" "$v"; done
}

mkdir -p "$OUT"
for demo in "${DEMOS[@]}"; do build_demo "$demo"; done
LETGO="$LETGO" "$LAB/scripts/build-microgpt-pages.sh" "$OUT/microgpt"

cp "$LAB/site/index.html" "$OUT/index.html"
rm -rf "$OUT/img"
cp -R "$LAB/site/img" "$OUT/img"
cp "$LAB/harness/coi-serviceworker.js" "$OUT/coi-serviceworker.js"
touch "$OUT/.nojekyll"

echo "==> Pages site ready in $OUT/"
missing=0
pages=()
for demo in "${DEMOS[@]}"; do
  # shellcheck disable=SC2046
  for v in "" $(variants_of "$demo"); do pages+=("$demo/${v:+$v/}index.html"); done
done
for f in .nojekyll index.html coi-serviceworker.js "${pages[@]}" microgpt/index.html; do
  if [[ -e "$OUT/$f" ]]; then echo "    $f ($(wc -c < "$OUT/$f") bytes)"
  else echo "    MISSING: $f" >&2; missing=1; fi
done
exit "$missing"
