#!/bin/sh
# trustee 安装程序 —— 把技能放进客户端会扫描的目录，并在装完前自我证明可用。
#
# 设计约束（写给以后改它的人）:
#   1. 不写死解释器路径。按 python3.13 → python3 → python 顺序探测，只要求 >= 3.8。
#   2. 先装到临时目录并跑自检，通过后才原子替换。安装失败不能破坏已有安装。
#   3. 覆盖前必须确认目标是个 trustee 安装（含 SKILL.md），防止把用户目录当垃圾清掉。
#   4. 外部工具（Vale / Muter）默认不装，只有显式 --with-tools 才尝试，且失败不中断。
#   5. 往 AGENTS.md 注入入口属于改项目契约，只有显式 --with-agents 才做，且可用 --uninstall 撤销。
#   6. 不写死任何客户端的默认目录。技能目录因客户端而异，装到没人扫描的地方等于没装，
#      而且失败是静默的（文件在那儿，看起来装好了）。所以只探测，猜不出来就要用户点名。
set -eu

SKILL_NAME="trustee"
# 版本号以 SKILL.md frontmatter 为唯一基准，这一行必须与它一致（check_release.py 会拦）。
# 装上去的技能报出一个比真实版本旧的号，用户就会按旧版本的行为预期新版本。
VERSION="3.0.0"
PY_FLOOR_MINOR=8

SRC_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TARGET=""       # 空 = 交给 resolve_target 决定（探测或由 --claude/--workbuddy 指定）
CLIENT=""       # claude | workbuddy | 空（未指定）
SCOPE="user"    # user | project
PY=""
DRY_RUN=0
FORCE=0
WITH_TOOLS=0
WITH_AGENTS=0
AGENTS_DIR=""
DO_UNINSTALL=0
DO_WHERE=0

say()  { printf '%s\n' "$*"; }
info() { printf '  %s\n' "$*"; }
step() { printf '\n→ %s\n' "$*"; }
die()  { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<EOF
trustee ${VERSION} 安装程序

用法: ./install.sh [选项]

  --claude          装到 Claude Code 的技能目录（~/.claude/skills/${SKILL_NAME}）
  --codex           装到 Codex 的技能目录（~/.codex/skills/${SKILL_NAME}）
  --workbuddy       装到 WorkBuddy 的技能目录（~/.workbuddy/skills/${SKILL_NAME}）
  --project         装到当前项目内（配上面任一个，如 ./.claude/skills/${SKILL_NAME}）
  --target DIR      装到指定目录，跳过客户端探测（该目录将成为技能根）
  --python PATH     指定解释器（默认自动探测 python3.13 → python3 → python）
  --with-agents     把入口写进项目的 AGENTS.md（不依赖语义检索，最稳的命中路径）
  --agents-dir DIR  配合 --with-agents：写哪个项目（默认当前目录）
  --with-tools      尝试安装可选外部工具（Vale 散文检查；Muter 仅检测并给出指引）
  --force           目标已存在时覆盖（会先确认目标含 SKILL.md）
  --dry-run         只打印计划，不落盘
  --uninstall       从目标目录移除（同时带 --with-agents 则一并撤销 AGENTS.md 入口块）
  --where           只打印解析出的技能根（脚本里用它设 TRUSTEE），不做任何改动
  -h, --help        显示本帮助

不给 --target 也不给 --claude/--workbuddy 时，会探测本机实际装了的客户端；
只有一个才采用，零个或多个都会停下来要你点名——猜错的后果是静默的。

解释器要求: Python >= 3.${PY_FLOOR_MINOR}（零第三方依赖，只用标准库）
EOF
}

# ---------- 参数 ----------

while [ $# -gt 0 ]; do
    case "$1" in
        --target)    [ $# -ge 2 ] || die "--target 需要一个目录参数"; TARGET="$2"; shift 2 ;;
        --project)   SCOPE="project"; shift ;;
        --claude)    CLIENT="claude"; shift ;;
        --codex)     CLIENT="codex"; shift ;;
        --workbuddy) CLIENT="workbuddy"; shift ;;
        --python)    [ $# -ge 2 ] || die "--python 需要一个路径参数"; PY="$2"; shift 2 ;;
        --with-agents) WITH_AGENTS=1; shift ;;
        --agents-dir)  [ $# -ge 2 ] || die "--agents-dir 需要一个目录参数"; WITH_AGENTS=1; AGENTS_DIR="$2"; shift 2 ;;
        --with-tools) WITH_TOOLS=1; shift ;;
        --force)     FORCE=1; shift ;;
        --dry-run)   DRY_RUN=1; shift ;;
        --uninstall) DO_UNINSTALL=1; shift ;;
        --where)     DO_WHERE=1; shift ;;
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

# ---------- 目标目录 ----------
# 技能目录是客户端的事实，不是我们的偏好。写死任何一个都是在替用户决定他的工具链；
# 而装错位置的代价恰好最难发现——文件齐了、自检也过了，只是没有客户端扫描它。
# 所以这里的规则是：能探测就探测，探测不出唯一答案就停下来问，绝不猜。

CLIENTS="claude codex workbuddy"

client_label() {
    case "$1" in
        claude)    printf 'Claude Code' ;;
        codex)     printf 'Codex' ;;
        workbuddy) printf 'WorkBuddy' ;;
        *)         printf '%s' "$1" ;;
    esac
}

client_dotdir() { printf '.%s' "$1"; }                                    # claude → .claude
client_root()  { printf '%s/%s/skills' "$HOME" "$(client_dotdir "$1")"; }  # claude → ~/.claude/skills

installed_at() { [ -f "$(client_root "$1")/${SKILL_NAME}/SKILL.md" ]; }

# 打印唯一"真的装着 trustee"的客户端名；多处装着打印 MULTI，没有打印空。
# 比"哪个客户端存在"更准：用户可能三个客户端都装着，但只往一个里面装过。
installed_client() {
    hit=""
    for c in $CLIENTS; do
        if installed_at "$c"; then
            if [ -n "$hit" ]; then printf 'MULTI'; return 0; fi
            hit="$c"
        fi
    done
    printf '%s' "$hit"
}

client_hint() {  # 供报错信息复用：列出三个可选项，注释列对齐
    for c in $CLIENTS; do
        printf '    ./install.sh --%s%*s# %s/%s\n' \
            "$c" $((10 - ${#c})) '' "$(client_root "$c")" "${SKILL_NAME}"
    done
    printf '    ./install.sh --target DIR # 任意目录\n'
}

resolve_target() {
    # 注意：不能写 `[ -n "$TARGET" ] && return 0`。条件为假时整条复合命令返回 1，
    # set -e 会把脚本直接杀掉——这个脚本里所有判断都必须写成 if。
    if [ -n "$TARGET" ]; then return 0; fi     # --target 优先，探测完全跳过

    if [ -n "$CLIENT" ]; then
        if [ "$SCOPE" = "project" ]; then
            TARGET="$(pwd)/$(client_dotdir "$CLIENT")/skills/${SKILL_NAME}"
        else
            TARGET="$(client_root "$CLIENT")/${SKILL_NAME}"
        fi
        return 0
    fi

    if [ "$SCOPE" = "project" ]; then
        die "--project 要知道装给哪个客户端：
    ./install.sh --project --claude
    ./install.sh --project --codex
    ./install.sh --project --workbuddy
  或者直接用 --target ./some/dir 指定项目内任意位置"
    fi

    # 卸载和 --where 都问的是"装在哪"，答案优先取已安装的那份——
    # 用户三个客户端都装着时，"哪个客户端存在"是干扰项，"哪个装了 trustee"才是答案。
    if [ "$DO_UNINSTALL" -eq 1 ] || [ "$DO_WHERE" -eq 1 ]; then
        HIT=$(installed_client)
        if [ "$HIT" = "MULTI" ]; then
            VERB="--uninstall"
            if [ "$DO_WHERE" -eq 1 ]; then VERB="--where"; fi
            die "多个位置都装着 ${SKILL_NAME}，指定哪一个：
    ./install.sh ${VERB} --claude
    ./install.sh ${VERB} --codex
    ./install.sh ${VERB} --workbuddy"
        fi
        if [ -n "$HIT" ]; then
            CLIENT="$HIT"
            TARGET="$(client_root "$CLIENT")/${SKILL_NAME}"
            DETECT_NOTE="已安装于 $(client_label "$CLIENT")"
            return 0
        fi
        if [ "$DO_UNINSTALL" -eq 1 ]; then
            die "没找到已安装的 ${SKILL_NAME}（探测过：$(for c in $CLIENTS; do printf '%s ' "$(client_root "$c")/${SKILL_NAME}"; done | sed 's/ $//')）。
  用 --target 指定其它位置，或用 --uninstall --claude / --codex / --workbuddy"
        fi
        # --where 且哪儿都没装：继续说"将要装到哪"，下面走常规探测
    fi

    DETECTED=""
    for c in $CLIENTS; do
        if [ -d "${HOME}/$(client_dotdir "$c")" ]; then DETECTED="${DETECTED}${c} "; fi
    done

    case "$(printf '%s' "$DETECTED" | wc -w | tr -d ' ')" in
        0)
            die "没探测到任何已安装的客户端，因此没有默认安装位置。
  技能目录因客户端而异，装到没人扫描的地方等于没装——而且看不出来。
  请点名一个:
$(client_hint)"
            ;;
        1)
            CLIENT=$(printf '%s' "$DETECTED" | tr -d ' ')
            TARGET="$(client_root "$CLIENT")/${SKILL_NAME}"
            DETECT_NOTE="探测到 $(client_label "$CLIENT")（唯一命中，自动采用）"
            ;;
        *)
            die "探测到多个客户端：$(printf '%s' "$DETECTED" | sed 's/ *$//')
  装给哪个需要你决定——猜错的后果是静默的（文件在，但没有客户端扫描它）:
$(client_hint)"
            ;;
    esac
}

DETECT_NOTE=""
resolve_target

# 只回答"装在哪"，不落盘：让脚本和文档都能用 $(./install.sh --where) 取路径，
# 而不是手抄一个可能过期的字面量。
if [ "$DO_WHERE" -eq 1 ]; then say "$TARGET"; exit 0; fi

# ---------- 卸载 ----------

# 只删「确认是 trustee 安装」的目录。
# 原先只验 TARGET 下有没有 SKILL.md——那意味着 --target 指错时，任何恰好含
# SKILL.md 的目录（家目录、别的能力目录）都会被整目录 rm -rf。判据按强度降级：
#   1) 安装元数据 _user_meta.json 的 name —— 最强，由 install.sh 自己写入
#   2) 无元数据时，验 SKILL.md frontmatter 的 name 字段，而不是只看文件存不存在
_is_our_install() {
    if [ -f "$1/_user_meta.json" ]; then
        grep -q "\"name\": *\"${SKILL_NAME}\"" "$1/_user_meta.json" && return 0
        return 1
    fi
    [ -f "$1/SKILL.md" ] || return 1
    grep -qE "^name:[[:space:]]*${SKILL_NAME}[[:space:]]*$" "$1/SKILL.md"
}

if [ "$DO_UNINSTALL" -eq 1 ]; then
    [ -d "$TARGET" ] || die "目标不存在: $TARGET"
    _is_our_install "$TARGET" \
        || die "$TARGET 不是 ${SKILL_NAME} 的安装目录（安装元数据与 SKILL.md 的 name 均对不上），拒绝删除"
    if [ "$DRY_RUN" -eq 1 ]; then say "[dry-run] 将删除 $TARGET"; exit 0; fi
    REMOVE_HOOK="$TARGET/scripts/control/agents_hook.py"
    if [ "$WITH_AGENTS" -eq 1 ] && [ -f "$REMOVE_HOOK" ]; then
        "$PY" "$REMOVE_HOOK" remove "${AGENTS_DIR:-$(pwd)}/AGENTS.md" || true
    fi
    rm -rf "$TARGET"
    say "✓ 已移除 $TARGET"
    if [ "$WITH_AGENTS" -ne 1 ]; then
        say "  若曾用 --with-agents 注入过入口，AGENTS.md 里的块不会被自动清理；"
        say "  重跑一次卸载并带上 --with-agents 即可移除。"
    fi
    exit 0
fi

# ---------- 常驻入口的目标目录 ----------
# 安装通常是在 trustee 克隆目录里跑的，$(pwd) 是克隆目录而不是用户项目。
# 在这种情况下注入等于往一个无人阅读的地方写指引——比不做更糟，因为看起来做了。
if [ "$WITH_AGENTS" -eq 1 ]; then
    [ -n "$AGENTS_DIR" ] || AGENTS_DIR="$(pwd)"
    if [ "$(CDPATH= cd -- "$AGENTS_DIR" && pwd)" = "$SRC_DIR" ]; then
        die "--with-agents 的目标是 trustee 源码目录（${SRC_DIR}），注入到这里没有意义。
  请在你自己项目的目录里跑，或显式指定:
    ./install.sh --with-agents --agents-dir /path/to/your-project"
    fi
    AGENTS_DIR=$(CDPATH= cd -- "$AGENTS_DIR" && pwd)
fi

# ---------- 计划 ----------

say "${SKILL_NAME} ${VERSION} · 安装程序"
say ""
info "源目录   ${SRC_DIR}"
info "目标     ${TARGET}"
if [ -n "$DETECT_NOTE" ]; then info "客户端   ${DETECT_NOTE}"; fi
info "解释器   ${PY} (${PY_VERSION})"
# 不能写成 `[ ... ] && info ...`：条件为假时复合命令返回 1，set -e 会直接杀掉脚本
if [ "$WITH_TOOLS" -eq 1 ]; then info "外部工具 将尝试安装 Vale"; fi
if [ "$WITH_AGENTS" -eq 1 ]; then info "常驻入口 将写入 ${AGENTS_DIR}/AGENTS.md"; fi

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
    info "3. 在临时目录跑 scripts/dev/selftest.py 自检"
    info "4. 自检通过后原子替换 $TARGET"
    if [ "$WITH_AGENTS" -eq 1 ]; then info "5. 往 ${AGENTS_DIR}/AGENTS.md 注入入口块"; fi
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
if ! "$PY" "${STAGE}/${SKILL_NAME}/scripts/dev/selftest.py" > "$SELFTEST_LOG" 2>&1; then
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

# ---------- 常驻入口（显式开启）----------
# 卸载/移动技能后，AGENTS.md 里的入口会指向空处，所以注入的块里记录绝对路径，
# 由 agents_hook.py check 后备：路径失效时明确报错，而不是留一段死的指引。

if [ "$WITH_AGENTS" -eq 1 ]; then
    step "写入常驻入口"
    if "$PY" "$TARGET/scripts/control/agents_hook.py" inject "$AGENTS_DIR/AGENTS.md" --skill-root "$TARGET"; then
        info "校验: $("$PY" "$TARGET/scripts/control/agents_hook.py" check "$AGENTS_DIR/AGENTS.md" 2>&1 | head -1)"
    else
        info "入口注入失败——不影响技能安装，可稍后手动重跑 --with-agents"
    fi
fi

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
if [ "$WITH_AGENTS" -eq 1 ]; then
    say "     本项目已注入常驻入口，下次会话读到 AGENTS.md 即知道走 trustee"
else
    say "     想让入口更稳（不依赖语义检索），重跑: ./install.sh --with-agents"
fi
say "  2) 在项目里起步（有需求文档走 kickoff，它同时生成人轨入口 README）:"
say "     ${PY} ${TARGET}/scripts/control/kickoff.py --feature <名字> --from <需求文档路径> --goal \"...\" --not-do \"...\" --accept \"...\"" 
say "     没有文档才用: ${PY} ${TARGET}/scripts/control/loopctl.py init <feature-name>"
say "  3) 之后每个新会话的第一句:"
say "     ${PY} ${TARGET}/scripts/control/loopctl.py next"
say ""
say "卸载: ./install.sh --uninstall --target ${TARGET}"
