#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd -P)"
base="$HOME/.local/share/vector-press/2.0"
py="${VP_PYTHON:-}"
if [[ -z "$py" && -f "$base/python-path" ]]; then
    IFS= read -r py < "$base/python-path"
fi
py="${py:-python3}"
if [[ -z "${VECTORCRAFT_CLI:-}" && -f "$base/vectorcraft-path" ]]; then
    IFS= read -r VECTORCRAFT_CLI < "$base/vectorcraft-path"
    export VECTORCRAFT_CLI
fi
export VECTORCRAFT_NO_PREFS=1
unset PYTHONOPTIMIZE
case "${1:-}" in
    --check) shift; exec "$py" -B "$root/scripts/check.py" "$@" ;;
    --assemble) shift; exec "$py" -B "$root/scripts/assemble.py" "$@" ;;
    --demo)
        if [[ $# != 2 ]]; then echo '用法 bash run.sh --demo 全新目录' >&2; exit 2; fi
        vc="${VECTORCRAFT_CLI:-$(command -v vectorcraft-cli || echo /Applications/VectorCraft.app/Contents/MacOS/vectorcraft-cli)}"
        tmp="$(mktemp -d)"
        trap 'rm -rf -- "$tmp"' EXIT
        "$vc" --safe-mode convert "$root/examples/panels.svg" "$tmp/panels.png" --width 1800 >/dev/null
        "$py" -B "$root/scripts/vector_press.py" "$tmp/panels.png" --grid 3x3 --mode diagram --ocr on --width-mm 300 -o "$2"
        "$py" -B "$root/scripts/verify_demo.py" "$2"
        ;;
    *) exec "$py" -B "$root/scripts/vector_press.py" "$@" ;;
esac
