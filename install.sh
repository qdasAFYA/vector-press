#!/bin/bash
# macOS, also compatible with the system's Bash 3.2. Run without sudo.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
case "$*" in
    '') offline=no ;;
    --offline) offline=yes ;;
    -h|--help) echo 'bash install.sh [--offline]  离线模式要求已有 Pillow、NumPy 和 OpenCV，可选 RapidOCR。'; exit 0 ;;
    *) fail '不支持的参数。请使用 bash install.sh --help' ;;
esac
[[ "$(uname -s)" == Darwin ]] || fail "当前版本仅支持 macOS。"
[[ -n "${HOME:-}" && "$HOME" == /* && "$HOME" != / ]] || fail '无效的 HOME。'
[[ "$EUID" != 0 ]] || fail '请用自己的账户运行，无需 sudo。'
src="$(cd "$(dirname "$0")" && pwd -P)"
dest="$HOME/.agents/skills/vector-press"
base="$HOME/.local/share/vector-press/2.0"
for path in "$dest" "${CODEX_HOME:-$HOME/.codex}/skills/vector-press" "$base"; do
    if [[ -e "$path" || -L "$path" ]]; then
        fail "已存在 $path 。未覆盖。请先按 README 的升级说明备份。"
    fi
done
vc="${VECTORCRAFT_CLI:-$(command -v vectorcraft-cli || echo /Applications/VectorCraft.app/Contents/MacOS/vectorcraft-cli)}"
[[ -x "$vc" && -f "$vc" ]] || fail '请先将 VectorCraft 安装到“应用程序”，或设置 VECTORCRAFT_CLI 为可执行文件路径。'
export VECTORCRAFT_CLI="$(cd "$(dirname "$vc")" && pwd -P)/$(basename "$vc")"
"$VECTORCRAFT_CLI" --version
if [[ -n "${VP_PYTHON:-}" ]]; then
    py="$VP_PYTHON"
elif [[ "$offline" == yes ]]; then
    py=python3
else
    py=''
    for exe in python3.11 python3.12 python3; do
        if command -v "$exe" >/dev/null && "$exe" -c 'import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])'; then
            py="$exe"; break
        fi
    done
    if [[ -z "$py" ]] && command -v uv >/dev/null; then
        py="$(uv python find --offline --no-python-downloads 3.11 2>/dev/null || true)"
    fi
fi
[[ -n "$py" ]] && command -v "$py" >/dev/null || fail '请先安装 Python 3.11 或 3.12，可用 VP_PYTHON 指定路径。'
py="$("$py" -c 'import sys;print(sys.executable)')"
if [[ "$offline" == no ]]; then
    "$py" -c 'import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])' || fail '自动安装需要 Python 3.11 或 3.12。'
fi
umask 077
mkdir -p "$(dirname "$dest")" "$(dirname "$base")"
stage="$(mktemp -d "$(dirname "$dest")/.vp-XXXXXX")"
created=0
cleanup() {
    if [[ -n "$stage" ]]; then rm -rf -- "$stage"; fi
    if [[ "$created" == 1 ]]; then rm -rf -- "$base"; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
mkdir "$base"
created=1
cd "$src"
for item in SKILL.md LICENSE README.md requirements.txt run.sh agents/openai.yaml references/{recipes,rebuild}.md scripts/{assemble,check,geometry,inspect_ai,lettering,rapid,vector_press,verify_demo}.py scripts/vision.m examples/{panels,result,anchors}.svg; do
    [[ -f "$item" && ! -L "$item" ]] || fail "缺少源码文件 $item"
    mkdir -p "$stage/$(dirname "$item")"
    cp "$item" "$stage/$item"
done
if [[ "$offline" == no ]]; then
    echo '正在创建独立 Python 环境并安装依赖…'
    unset PYTHONPATH PYTHONHOME
    "$py" -m venv "$base/venv"
    py="$base/venv/bin/python"
    "$py" -m pip --disable-pip-version-check install --only-binary=:all: -r "$stage/requirements.txt"
    "$py" -m pip check
    "$py" -B -c 'from rapidocr_onnxruntime import RapidOCR'
fi
"$py" -B -c 'import PIL, numpy, cv2' || fail '缺少基础依赖。请使用默认安装，或检查 VP_PYTHON。'
printf '%s\n' "$py" > "$base/python-path"
printf '%s\n' "$VECTORCRAFT_CLI" > "$base/vectorcraft-path"
unset VP_PYTHON VECTORCRAFT_CLI
echo '正在验证矢量导出、活字和尺寸…'
bash "$stage/run.sh" --check
[[ ! -e "$dest" && ! -L "$dest" ]] || fail '目标目录已被占用，停止安装。'
mv "$stage" "$dest"
stage=''
created=0
echo "已安装 Vector Press 2.0 到 $dest"
echo '在 Codex 新对话中上传一张图，输入 $vector-press 图片转矢量图，保留可编辑文字。'
