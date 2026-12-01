#!/bin/sh
# trustee 安装程序 —— 把技能放进客户端会扫描的目录，并在装完前自证可用。
#
# 设计约束（写给以后改它的人）:
#   1. 不写死解释器路径。按 python3.13 → python3 → python 顺序探测，只要求 >= 3.8。
#   2. 先装到临时目录并跑自检，通过后才原子替换。安装失败不能破坏已有安装。
#   3. 覆盖前必须确认目标是个 trustee 安装（含 SKILL.md），防止把用户目录当垃圾清掉。
#   4. 外部工具（Vale / Muter）默认不装，只有显式 --with-tools 才尝试，且失败不中断。
set -eu

SKILL_NAME="trustee"
VERSION="1.0.0"
PY_FLOOR_MINOR=8

SRC_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TARGET="${HOME}/.workbuddy/skills/${SKILL_NAME}"
PY=""
DRY_RUN=0
FORCE=0
WITH_TOOLS=0
DO_UNINSTALL=0

say()  { printf '%s\n' "$*"; }
info() { printf '  %s\n' "$*"; }
step() { printf '\n→ %s\n' "$*"; }
die()  { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<EOF
trustee ${VERSION} 安装程序

用法: ./install.sh [选项]

  --target DIR      安装到指定目录（该目录将成为技能根，默认 ~/.workbuddy/skills/${SKILL_NAME}）
  --project         安装到当前项目的 .workbuddy/skills/${SKILL_NAME}（团队共享、随仓库提交）
  --claude          安装到 ~/.claude/skills/${SKILL_NAME}（Claude Code）
  --python PATH     指定解释器（默认自动探测 python3.13 → python3 → python）
  --with-tools      尝试安装可选外部工具（Vale 散文检查；Muter 仅检测并给出指引）
  --force           目标已存在时覆盖（会先确认目标含 SKILL.md）
  --dry-run         只打印计划，不落盘
  --uninstall       从目标目录移除
  -h, --help        显示本帮助

解释器要求: Python >= 3.${PY_FLOOR_MINOR}（零第三方依赖，只用标准库）
EOF
}

# ---------- 参数 ----------

while [ $# -gt 0 ]; do
    case "$1" in
        --target)    [ $# -ge 2 ] || die "--target 需要一个目录参数"; TARGET="$2"; shift 2 ;;
        --project)   TARGET="$(pwd)/.workbuddy/skills/${SKILL_NAME}"; shift ;;
        --claude)    TARGET="${HOME}/.claude/skills/${SKILL_NAME}"; shift ;;
        --python)    [ $# -ge 2 ] || die "--python 需要一个路径参数"; PY="$2"; shift 2 ;;
        --with-tools) WITH_TOOLS=1; shift ;;
        --force)     FORCE=1; shift ;;
        --dry-run)   DRY_RUN=1; shift ;;
        --uninstall) DO_UNINSTALL=1; shift ;;
        -h|--help)   usage; exit 0 ;;
        *)           die "未知选项: $1（用 --help 看用法）" ;;
    esac
done

# ---------- 解释器探测 ----------
# 不绑定某个固定版本：用户机器上装的是 3.13 还是 3.9 都行，只要满足下限。

probe_python() {  # probe_python <候选命令> → 打印版本号，成功返回 0
    "$1" -c "import sys; sys.exit(0 if sys.version_info >= (3, ${PY_FLOOR_MINOR}) else 1)" 2>/dev/null || return 1
    "$1" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])'
}

if [ -n "$PY" ]; then
    command -v "$PY" >/dev/null 2>&1 || die "--python 指定的解释器不存在: $PY"
    PY_VERSION=$(probe_python "$PY") || die "$PY 版本低于 3.${PY_FLOOR_MINOR}（当前 $("$PY" -V 2>&1)）"
else
    PY=""
    for cand in python3.13 python3.12 python3.11 python3.10 python3.9 python3 python; do
        command -v "$cand" >/dev/null 2>&1 || continue
        if PY_VERSION=$(probe_python "$cand"); then PY="$cand"; break; fi
        PY=""
    done
    [ -n "$PY" ] || die "未找到 Python >= 3.${PY_FLOOR_MINOR}。任选一种方式安装后重试:
    macOS (Homebrew):  brew install python@3.12
    Debian/Ubuntu:     sudo apt install python3
    pyenv:             pyenv install 3.12 && pyenv global 3.12
  或者用 --python /path/to/python3 指定一个已存在的解释器。"
fi

# ---------- 卸载 ----------

if [ "$DO_UNINSTALL" -eq 1 ]; then
    [ -d "$TARGET" ] || die "目标不存在: $TARGET"
    [ -f "$TARGET/SKILL.md" ] || die "$TARGET 不像 ${SKILL_NAME} 安装（无 SKILL.md），拒绝删除"
    if [ "$DRY_RUN" -eq 1 ]; then say "[dry-run] 将删除 $TARGET"; exit 0; fi
    rm -rf "$TARGET"
    say "✓ 已移除 $TARGET"
    exit 0
fi

# ---------- 计划 ----------

say "${SKILL_NAME} ${VERSION} · 安装程序"
say ""
info "源目录   ${SRC_DIR}"
info "目标     ${TARGET}"
info "解释器   ${PY} (${PY_VERSION})"
# 不能写成 `[ ... ] && info ...`：条件为假时复合命令返回 1，set -e 会直接杀掉脚本
if [ "$WITH_TOOLS" -eq 1 ]; then info "外部工具 将尝试安装 Vale"; fi

[ -f "$SRC_DIR/SKILL.md" ] || die "源目录里没有 SKILL.md，这不是一个可安装的技能"

# 覆盖保护：目标非空时必须能证明它是个 trustee 安装
if [ -d "$TARGET" ] && [ -n "$(ls -A "$TARGET" 2>/dev/null || true)" ]; then
    if [ "$FORCE" -ne 1 ]; then
        die "目标已存在且非空: $TARGET
  覆盖请加 --force（会保留旧版本到 ${TARGET}.bak 直到安装成功）
  或换一个位置: ./install.sh --target /some/other/dir"
    fi
    [ -f "$TARGET/SKILL.md" ] || die "目标非空但不含 SKILL.md，拒绝覆盖: $TARGET
  这可能是你放错路径的其他目录。请手动确认后删除，或换一个 --target。"
fi

if [ "$DRY_RUN" -eq 1 ]; then
    say ""
    say "[dry-run] 将执行:"
    info "1. 复制技能文件到临时目录（排除 __pycache__/.git/.github）"
    info "2. 写入安装元数据 _user_meta.json"
    info "3. 在临时目录跑 scripts/selftest.py 自检"
    info "4. 自检通过后原子替换 $TARGET"
    exit 0
fi

# ---------- 安装：先 staging，再原子替换 ----------
# 直接往目标目录写的话，任何一步失败都会留下半个安装——那时的 skill 比没装更难查。

STAGE=$(mktemp -d "${TMPDIR:-/tmp}/${SKILL_NAME}.XXXXXX")
BAK="${TARGET}.bak"
cleanup() { rm -rf "$STAGE"; }
trap cleanup EXIT INT TERM

step "复制技能文件"
mkdir -p "${STAGE}/${SKILL_NAME}"
(
    cd "$SRC_DIR"
    tar -cf - \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.git' \
        --exclude='.github' \
        --exclude='.DS_Store' \
        . 2>/dev/null | ( cd "${STAGE}/${SKILL_NAME}" && tar -xf - )
) || die "复制失败"
info "$(find "${STAGE}/${SKILL_NAME}" -type f | wc -l | tr -d ' ') 个文件"

step "写入安装元数据"
cat > "${STAGE}/${SKILL_NAME}/_user_meta.json" <<EOF
{
  "name": "${SKILL_NAME}",
  "version": "${VERSION}",
  "installedAt": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "source": "userImport",
  "installPath": "${TARGET}"
}
EOF
info "_user_meta.json (source=userImport)"

step "运行门禁自检"
SELFTEST_LOG="${STAGE}/selftest.log"
if ! "$PY" "${STAGE}/${SKILL_NAME}/scripts/selftest.py" > "$SELFTEST_LOG" 2>&1; then
    sed 's/^/    /' "$SELFTEST_LOG" | tail -20 >&2
    die "自检未通过，已放弃安装（目标目录未改动）"
fi
info "$(tail -1 "$SELFTEST_LOG")"

step "原子替换目标目录"
mkdir -p "$(dirname "$TARGET")"
if [ -d "$TARGET" ]; then
    rm -rf "$BAK"
    mv "$TARGET" "$BAK"
fi
mv "${STAGE}/${SKILL_NAME}" "$TARGET"
rm -rf "$BAK"
info "已就位: $TARGET"

# ---------- 可选外部工具 ----------

if [ "$WITH_TOOLS" -eq 1 ]; then
    step "可选工具"

    if command -v vale >/dev/null 2>&1; then
        info "Vale 已存在: $(vale --version 2>&1 | head -1)"
    elif command -v brew >/dev/null 2>&1; then
        info "安装 Vale（brew）..."
        brew install vale >/dev/null 2>&1 && info "Vale $(vale --version 2>&1 | head -1)" \
            || info "Vale 安装失败——不影响使用，check_spec.py 会自动退回内置词表"
    else
        info "未找到 brew，跳过 Vale。手动安装: https://vale.sh/docs/vale-cli/installation/"
    fi

    if command -v muter >/dev/null 2>&1; then
        info "Muter 已存在（变异测试，Swift 项目可选）"
    elif command -v swift >/dev/null 2>&1; then
        info "未装 Muter。Swift 项目想要变异存活率证据时: brew install muter"
    else
        info "未检测到 Swift 工具链，Muter 不适用（它只测 Swift）"
    fi
fi

# ---------- 完成 ----------

say ""
say "✓ ${SKILL_NAME} ${VERSION} 安装完成"
say ""
say "下一步："
say "  1) 重启客户端或新开一个会话（技能在启动时扫描目录）"
say "  2) 在项目里初始化 loop:"
say "     ${PY} ${TARGET}/scripts/loopctl.py init <feature-name>"
say "  3) 之后每个新会话的第一句:"
say "     ${PY} ${TARGET}/scripts/loopctl.py next"
say ""
say "卸载: ./install.sh --uninstall --target ${TARGET}"
