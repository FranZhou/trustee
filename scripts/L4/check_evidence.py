#!/usr/bin/env python3
"""证据包裁决：每条验收是否真有证据、失败样例是否真写了、引用的日志是否真存在。

用法: python3 check_evidence.py <evidence.md> <spec.md>

设计原则（1.3.0 重写）:
  1. **按小节判，不按全文子串判。** 旧版用 `"test" in evidence.lower()` 判断
     「必要检查段存在」——`latest` 里就含 test，于是任意文档都能过。这不是弱门禁，
     是假门禁：它让 `gate VERIFY pass` 显示为绿，而证据包可以一个字都没有。
  2. **占位不算内容。** `无 / - / 待补 / tbd / {…}` 与留空等价。
  3. **说到就要做得到。** 文档里点了名的测试日志（`*.txt` / `*.log` / `*.xml`）
     必须真实存在——这是 verify.md 承诺过、旧版从未执行的那一条。
  4. 不做语义判断。证据好不好无法由脚本裁决，但"有没有"必须能。

失败才输出，成功静默。
"""


from __future__ import annotations
import sys
from pathlib import Path

# 脚本按层分了目录，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各层目录一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]

import re
import sys
from pathlib import Path

import paths          # 日志落点统一由它给：lint 基线与结果不在同一层目录
import lexicon

# 必需小节 → (可接受的标题写法, 是否必须有实质内容)。按 `## ` 标题匹配，不扫全文。
#
# 只有「失败样例」强制实质：证据包标准要求显式给出应判失败的样例，
# 写「无」意味着测试只跑过正确路径。而「残余风险：无」是合法结论——
# 若也强制实质，等于逼 AI 编造风险，门禁就成了反向激励。
REQUIRED_SECTIONS: dict[str, tuple[tuple[str, ...], bool]] = {
    "逐条验收证据": (("逐条验收", "验收证据"), False),
    # 链式交付的另外两本账：被触及的 Contract Edge 要双侧验证，端到端验收要挂回 Task Flow。
    "Contract Edge 验证": (("Contract Edge 验证", "Contract Edge", "契约边验证", "契约边"), False),
    "端到端验收": (("端到端验收", "端到端"), False),
    # 改动边界原来是一份独立的 diff-audit.md，没有任何脚本读过它一行——写完即归档。
    # 并进证据包后强制有内容：说不出"改了哪些文件"的交付，等于没做范围自检。
    # 「边界与红线」是上一版的写法，继续认：已发布项目里的证据包不必为一个标题返工。
    "改动边界": (("改动边界", "边界与红线"), True),
    "失败样例": (("失败样例",), True),
    "必要检查": (("必要检查", "必要测试"), False),
    # 回归裁决的结果要落在证据包里，和操作卡、模板列的小节一致。
    "回归裁决": (("回归裁决",), False),
    "残余风险": (("残余风险",), False),
}

# 与 rollup_coverage.py 的结果词表保持一致：那里 PARTIAL 有 0.5 权重，
# 这里只认 PASS/FAIL 会让同一条证据在两道门禁上得到相反结论。
# BLOCKED 在两处都是 0 分——它登记的正是「这一条这轮证明不了」。
VALID_RESULTS = {"PASS", "PARTIAL", "FAIL", "BLOCKED"}

# ── BLOCKED：依赖未就绪时的正规出口 ──────────────────────────────────────
# 没有它时「依赖还没到位」只能写成 FAIL 或 self → 被拒 → 重试 → 连败升级。
# 但放宽过头就变成「不想验就写 BLOCKED」，所以四条同时成立才认：
#   1. 写成 `BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（<说明>）`，目标必须在 spec 的链路
#      分片 / Contract Edge 表里；且它不能是本轮「改动」的片或双侧都在本轮交付面内的边——
#      本轮自己该做的不叫依赖；
#   2. 括号里的说明写清缺什么（可选，但写了要成句）；
#   3. 这一条的 RS-ID 必须在「残余风险」里逐条出现；
#   4. 整包不能只有 BLOCKED：一条都没验，那不是「部分未验证」，是没做。
BLOCKED_RE = re.compile(
    r"^BLOCKED\s*[:：]\s*依赖\s*(SL-\d{2,}|CT-\d{2,})\s*未就绪(?:\s*[（(](.+?)[）)])?\s*$",
    re.I)
BLOCKED_UNDEFINED_RE = re.compile(
    r"^(?:未知|待确认|待定|待补|TBD|TODO|\{.*\}|—+|-+|无|无\.|/|N/?A|na)$", re.I)

# 「必要检查」里的槽位行：`- [x] build：PASS（...）`；多仓按端仓各写一行：
# `- [x] build@server：PASS（...）`。槽位名本身不含 @，所以 @ 后缀是端仓限定。
SLOT_LINE_RE = re.compile(r"^\s*-\s*\[[xX]\]\s*([a-z][a-z/-]*)(?:@([\w./-]+))?\s*[：:]\s*(.+)$", re.M)


def delivery_repos(root: Path) -> list[str]:
    try:
        return paths.delivery_repos(root)
    except Exception:
        return ["."]


def slot_rows(sections, root: Path) -> dict[tuple[str, str], str]:
    """必要检查里的槽位结论 → {(槽位, 端仓): 结论}。

    单仓（delivery_repos 为 `.`）：未限定端仓的行按 `.` 读（老写法不变）。
    多仓：必须用 `槽位@端仓` 限定；未限定的行不落到任何一个仓上。
    """
    hit = find_section(sections, REQUIRED_SECTIONS["必要检查"][0])
    if not hit:
        return {}
    repos = delivery_repos(root)
    multi = repos != ["."]
    out: dict[tuple[str, str], str] = {}
    for m in SLOT_LINE_RE.finditer("\n".join(hit[1])):
        slot, repo, value = m.group(1).strip(), m.group(2), m.group(3).strip()
        if slot.startswith("lint"):
            slot = "lint"
        if repo:
            r = paths.norm_repo(repo)
        elif multi:
            continue
        else:
            r = "."
        out[(slot, r)] = value
    return out


def _rlabel(repo: str, multi: bool) -> str:
    return f"（端仓 {repo}）" if multi else ""

# 能证明「这个项目本来就能 build」的构建描述文件。有它们却说「无 build 槽位」，
# 就是把可探测的事实换成了一句声明——build 没跑，但证据包看起来齐了。
BUILD_MARKERS = ("Package.swift", "go.mod", "Cargo.toml", "Makefile",
                 "build.gradle", "build.gradle.kts", "pom.xml", "CMakeLists.txt",
                 "build.sbt")

# build 的日志与来源戳落点：与 evidence.md 同目录，不另立一套路径规则。
BUILD_LOG = "build.txt"

# 编译器告警是「未来的错误」：Swift 6 的并发告警、Java 的 unchecked、
# .NET 的 CS/NU 系列，现在 exit 0，升级工具链就变成 error。所以 build 的判据
# 不能是退出码，必须是**本轮新增了几条告警**——与 lint 同一个口径，同一个分母。
# 基线落 SURVEY：动手前的那一次 build 就是分母。
BUILD_BASELINE = "build-baseline.txt"

# 认「告警行」不认具体编译器：clang / swiftc / gcc 的 `: warning:`、MSBuild 的
# `warning CS0168:`、Gradle / CMake 的 `[warning]`、Kotlin 的 `w:` 都在里面。
# 不按格式解析是因为各工具链写法没有交集；按行比集合是唯一通用口径。
BUILD_WARN_RE = re.compile(r"(?i)\bwarnings?\b|\[warn\]|(?:^|\s)w:")

# 汇总行随条数变化，每次都像「新增」，但它不是一条告警。
BUILD_SUMMARY_RE = re.compile(
    r"(?i)(?:^|\s)(?:\d+|no)\s+warnings?\b"
    r"|warnings?\s+generated"
    r"|with\s+\d+\s+warnings?"
    r"|warning\(s\)"
    r"|treating\s+warnings?"
    r"|^\*+\s*(?:build|compile|clean)")

# lint 的日志与来源戳。两份分开：动手前（基线）与交付时（结果）。
#
# 判「新增几条」而不是「总共几条」：绝大多数存量项目的 lint 本来就不干净，
# 要求 exit 0 等于要求先替历史还一遍债，结果是人把 lint 槽位写成「未配置」——
# 一个恒假的绿灯，比没有这一项更糟。而「本轮新增 0 条」既可判，也不要求他清历史。
LINT_LOG = "lint.txt"
LINT_BASELINE = "lint-baseline.txt"

# 能证明「这个项目本来就有 lint」的配置描述文件。有它们却说「未配置」，
# 与 build 那边同一条理由：能探测到的事实不能靠一句声明抹掉。
# 不收 pyproject.toml / setup.cfg：几乎每个 Python 项目都有，但里面未必配了 lint，
# 把它们算成证据会让「未配置：纯脚本项目没有 lint」这句真话被判成谎报。
LINT_MARKERS = (".swiftlint.yml", ".swift-format", ".eslintrc", ".eslintrc.js",
                ".eslintrc.json", ".eslintrc.yaml", ".eslintrc.yml",
                "eslint.config.js", "eslint.config.mjs", ".golangci.yml",
                ".golangci.yaml", "ruff.toml", ".ruff.toml", ".pylintrc",
                ".flake8", "biome.json", ".rubocop.yml", ".clang-tidy")

# 汇总行随条数变化，每次都像"新增"，但它不是一条发现。
LINT_SUMMARY_RE = re.compile(
    r"(?:\d+\s+(?:problems?|errors?|warnings?|violations?|issues?)\b"
    r"|Found\s+\d+\s+(?:error|warning|violation))", re.I)

# lint 这一行常写成 `lint/format`（接的是 swiftlint + swiftformat 一类的组合），
# 所以键不写死成 `lint`，否则最贴近真实项目的写法反而读不到。
LINT_LINE_RE = re.compile(r"^\s*-\s*\[[xX]\]\s*lint(?:\s*/\s*[a-z]+)?\s*[：:]\s*(.+)$", re.M)

PLACEHOLDERS = {"", "-", "—", "–", "无", "none", "n/a", "na", "待定", "待补",
                "tbd", "todo", "…", "..."}

# 文档里点名引用的日志文件
LOG_REF_RE = re.compile(r"[\w./\-]+\.(?:txt|log|xml)")


def parse_sections(text: str) -> list[tuple[str, list[str]]]:
    """按 `## ` 切分，返回 [(标题, 行...)]。首个标题之前的内容不算任何小节。"""
    out: list[tuple[str, list[str]]] = []
    title: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if title is not None:
                out.append((title, buf))
            title, buf = line[3:].strip(), []
        elif title is not None:
            buf.append(line)
    if title is not None:
        out.append((title, buf))
    return out


def find_section(sections: list[tuple[str, list[str]]], aliases: tuple[str, ...]):
    for title, lines in sections:
        if any(a in title for a in aliases):
            return title, lines
    return None


def is_marker(line: str) -> bool:
    """空行、表格分隔行不算内容。"""
    s = line.strip()
    if not s:
        return True
    cells = [c.strip() for c in s.strip("|").split("|")] if s.startswith("|") else []
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def has_reason(row: str, labels: str) -> bool:
    """「未配置/不适用」后面是否给出了非占位的理由。

    按去掉空白后的实质字符数判定，而不是 `\\S{6,}` 的连续非空白段：
    中文理由常带空格（如「仓库未接入 lint 工具」），一个连续段可能不足 6 字，
    会把已经写清楚的说明判成「没给理由」。占位词仍按 PLACEHOLDERS 拦截。
    """
    m = re.search(rf"(?:{labels})\s*[：:（(]\s*(.+)$", row, re.I)
    if not m:
        return False
    reason = re.sub(r"\s+", "", m.group(1)).strip("）)")
    if not reason or reason.lower() in PLACEHOLDERS:
        return False
    return len(reason) >= 6


def is_placeholder(value: str) -> bool:
    v = value.strip().strip("`").strip()
    # `{占位}` 形式与空等价
    return v.lower() in PLACEHOLDERS or (v.startswith("{") and v.endswith("}"))


def strip_marks(line: str) -> str:
    """去掉列表符与复选框，留下正文。"""
    return re.sub(r"^\s*(?:[-*+]|\d+\.)\s*", "", re.sub(r"^\s*- \[[ xX]\]\s*", "", line))


def substantive_lines(lines: list[str]) -> list[str]:
    return [ln for ln in lines if not is_marker(ln) and not is_placeholder(strip_marks(ln))]


def parse_table(lines: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """取小节内第一张表，返回 (表头, 行字典列表)。列数不符的行带 `_cols` 标记。"""
    header: list[str] = []
    rows: list[dict[str, str]] = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            if header:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if is_marker(line):
            continue
        row = dict(zip(header, cells))
        row["_cols"] = str(len(cells))
        rows.append(row)
    return header, rows


def col_of(header: list[str], *names: str) -> str | None:
    """列名匹配：先精确、再包含。

    只按包含会让「结果」命中「用户可观察结果」这类更长的列名，把描述读成结果词表——
    表格列序一变就整表误判，而文档本身没错。
    """
    for h in header:
        if h.strip() in names:
            return h
    for h in header:
        if any(n in h for n in names):
            return h
    return None


# 工程文件与生成物：pod install、IDE、代码生成器会整块重写它们。
#
# 真实项目里「只保留相关改动」「MockNetworkScenario 的被带进去了」「先整体从 commit 移除」
# 来回纠正了六轮。原因不是没审 diff，是**这类文件不在 diff 的可读范围内**：评审看源码，
# 而无关行全在工程文件与锁文件里，一眼扫过去只看到"一行版本号变了"。
# 所以它们必须单列，且列了就要一句"为什么它必须进这次提交"。
ENGINEERING_RE = re.compile(
    r"\.pbxproj|\.xcodeproj|\.xcworkspace|Podfile(?:\.lock)?\b|package-lock\.json|"
    r"yarn\.lock|pnpm-lock\.yaml|go\.sum|Cargo\.lock|poetry\.lock|Gemfile\.lock|"
    r"composer\.lock|pubspec\.lock|\.lock\b", re.I)
GENERATED_RE = re.compile(
    r"(?:^|/)(?:Generated|generated|Pods|node_modules|dist|build)(?:/|$)|"
    r"\.g\.dart$|\.pb\.swift$|\.designer\.cs$|\.generated\.", re.I)
NO_CHANGE = {"无", "无变更", "无。", "-", "—", "none", "none.", "no change",
             "no changes", "n/a", "not applicable"}
# 「未配置」是 build/lint 槽位的固定结论；英文写法同义近似接受。
NOT_CONFIGURED_RE = re.compile(r"未配置|不适用|not configured|not applicable|\bn/?a\b", re.I)
NO_NEW_RE = re.compile(r"不新增|no new\b", re.I)


def check_boundary(sections, problems: list[str]) -> None:
    """「改动边界」必须是逐片表：每片改了哪些文件、工程/生成文件动没动、本片 build+test 跑没跑。

    两个要求合成一张表，因为它们回答的是同一个问题：**这一片交付了什么**。
    一句「越界：无」说不出是哪一片动了工程文件；而"逐片自检"放在这里，就不必等到
    最后一次性补 review——哪一片没编译，表格里那一行当场是空的。
    """
    hit = find_section(sections, REQUIRED_SECTIONS["改动边界"][0])
    if not hit:
        return                      # 缺小节由第 1 项统一报，不重复
    title, lines = hit
    header, rows = parse_table(lines)
    if not rows:
        problems.append(
            f"『{title}』不是逐片表 — 必须是 | 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |。"
            "一句「越界：无」说不出哪一片动了工程文件，而无关行恰恰全在那里")
        return
    cols = {"切片": col_of(header, "切片"), "源码": col_of(header, "源码"),
            "工程与锁文件": col_of(header, "工程"), "生成物": col_of(header, "生成"),
            "本片自检": col_of(header, "自检", "检查")}
    missing = [k for k, v in cols.items() if not v]
    if missing:
        problems.append(
            f"『{title}』缺列 {', '.join(missing)} — 工程文件与生成物必须单列："
            "依赖安装与 IDE 重写产生的无关行，在源码列里无法看到")
        return

    for row in rows:
        part = (row.get(cols["切片"]) or "").strip()
        src = (row.get(cols["源码"]) or "").strip()
        eng = (row.get(cols["工程与锁文件"]) or "").strip()
        gen = (row.get(cols["生成物"]) or "").strip()
        chk = (row.get(cols["本片自检"]) or "").strip()
        tag = part or "（未写切片）"
        if not re.match(r"(?:DS|W|U|T)-\d+", part):
            problems.append(f"『{title}』有一行的切片是『{part or '空'}』— 写 DS-xx；"
                            "说不出属于哪一片的改动，就是没在做范围自检")
        if is_placeholder(src):
            problems.append(f"{tag} 的源码列空着 — 这一片改了哪些源文件？只动工程文件不算实现")
        elif ENGINEERING_RE.search(src) or GENERATED_RE.search(src):
            problems.append(f"{tag} 的源码列里出现了工程/生成文件 — 挪到「工程与锁文件」"
                            "或「生成物」列，并写一句为什么它必须进这次提交")
        for label, val in (("工程与锁文件", eng), ("生成物", gen)):
            if val.strip().lower() in NO_CHANGE:
                continue
            if is_placeholder(val):
                problems.append(f"{tag} 的「{label}」列空着 — 没动就写「无」，动了就写文件 + 理由")
                continue
            if not re.search(r"[（(][^）)]{6,}[）)]", val):
                problems.append(
                    f"{tag} 的「{label}」列了 {val} 却没给理由 — 括号里写一句它为什么必须进"
                    "这次提交（「IDE 自动更新」这类空话不算：那是它为什么变了，不是它为什么要提交）")
        if not chk:
            problems.append(f"{tag} 没写「本片自检」— 这一片的 build 与 test 跑没跑？")
        elif "build" not in chk.lower():
            problems.append(f"{tag} 的「本片自检」没提 build — 测试绿不代表工程能编译；"
                            "逐片跑一次，才查得出是哪一片引入的")


TICK_RE = re.compile(r"`([^`\n]+)`")


def _norm_path(s: str) -> str:
    s = s.strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _looks_like_path(s: str) -> bool:
    return "/" in s or bool(re.search(r"\.[A-Za-z0-9]{1,8}$", s))


def declared_files(sections) -> set[str]:
    """「改动边界」表里申报过的文件：只取三个文件列，理由里的括注不算。"""
    hit = find_section(sections, REQUIRED_SECTIONS["改动边界"][0])
    if not hit:
        return set()
    header, rows = parse_table(hit[1])
    cols = [col_of(header, "源码"), col_of(header, "工程"), col_of(header, "生成")]
    cols = [c for c in cols if c]
    out: set[str] = set()
    for row in rows:
        for c in cols:
            for tok in TICK_RE.findall(row.get(c) or ""):
                tok = _norm_path(tok)
                if _looks_like_path(tok):
                    out.add(tok)
    return out


NOT_AVAILABLE_RE = re.compile(
    r"^\s*[-*]\s*改动清单\s*[：:]\s*(?:不可用|unavailable)\s*[（(]\s*(.{6,}?)\s*[）)]",
    re.M | re.I)


def in_git_repo(root: Path) -> bool:
    """项目根在不在 git 工作区里。只用来分辨「清单该有却没有」与「清单根本生不出来」。"""
    try:
        import subprocess                                       # noqa: PLC0415
        p = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(root),
                           capture_output=True, text=True, timeout=10)
    except Exception:                                           # noqa: BLE001
        return False
    return p.returncode == 0


def check_diff_coverage(sections, changed_path: Path, problems: list[str],
                        root: Path | None = None) -> None:
    """边界表与改动清单对账——覆盖度的分母不能由被审者提供。

    「改动边界」是作者写的表，它只能证明"他说改了这些"。分母一旦由被审者提供，
    覆盖度就恒等于 100%，所以 IMPLEMENT 出口另算了一份清单（git 仓用 git diff，
    非 git 项目用 `.trustee/.snapshots/` 文件快照；都带来源戳）。
    两个方向都要报：
      · 改了没申报 —— 这些文件不会进任何一片的自检，夹带就出现在这里；
      · 申报了没改 —— 谎报比漏报更贵：它让"我核对过范围"这句话失去重量。

    清单不存在时分两种情况，过去一律 [WARN] 放过：
      · 在 git 仓里，或走 `.trustee/` 分层布局（非 git 项目此刻本该有文件快照）——
        说明 IMPLEMENT 出口没跑过。基线在，清单就该在，这是异常。
      · 旧布局（`evidence.md` 等摊在项目根、没有 `.trustee/`，loopctl 不建快照）——
        这门判据整轮不存在（「夹带」没有任何机械出口）。这时
        要求在「改动边界」里写一句 `- 改动清单：不可用（<为什么>）`：不是流于形式，
        而是把这个「判据不存在」的事实写成必须有人看见的一句话。与 build 的
        「未配置：<理由>」同一个口径——沉默等于没人想过这件事。
    """
    root = root or Path.cwd()
    if not changed_path.exists():
        hit = find_section(sections, REQUIRED_SECTIONS["改动边界"][0])
        body = "\n".join(hit[1]) if hit else ""
        if in_git_repo(root):
            problems.append(
                "改动清单不存在（项目在 git 仓库里，它本该由 IMPLEMENT 出口生成）— "
                "「改了没申报」这条判据这轮没有分母。重记一次 IMPLEMENT 门禁即可生成")
        elif (root / ".trustee").is_dir():
            problems.append(
                "改动清单不存在（项目不在 git 仓，但走 .trustee/ 分阶段布局，基线该由"
                "文件快照 snap-… 承担，它本该由 IMPLEMENT 出口生成）— 「改了没申报」"
                "这条判据这轮没有分母。重记一次 IMPLEMENT 门禁即可生成")
        elif not NOT_AVAILABLE_RE.search(body):
            problems.append(
                "改动清单不存在，且「改动边界」里没有交代 — 这一轮「改了没申报」的判据"
                "整轮不存在，而它是最贵的一条（夹带就存在于未申报的改动中）。"
                "生不出清单就在「改动边界」写一句 `- 改动清单：不可用（<为什么>）`，"
                "让这个缺口至少被人看见")
        else:
            print("[WARN] 改动清单不可用（已声明）—「夹带」这一条本轮靠人核对，"
                  "别让交付说明里省掉这一句")
        return
    changed = {_norm_path(l) for l in changed_path.read_text(encoding="utf-8").splitlines()
               if l.strip()}
    declared = declared_files(sections)
    if not changed and not declared:
        return

    def covered(p: str, pool: set[str]) -> bool:
        # 项目可能只是仓库的一个子目录，两边路径基准不一定相同：任一侧是后缀即认。
        return any(p == q or p.endswith("/" + q) or q.endswith("/" + p) for q in pool)

    missing = sorted(c for c in changed if not covered(c, declared))
    phantom = sorted(d for d in declared if not covered(d, changed))

    def show(items: list[str]) -> str:
        return "、".join(items[:5]) + (f" 等 {len(items)} 个" if len(items) > 5 else "")

    if missing:
        problems.append(
            f"改动清单里有 {len(missing)} 个文件没在「改动边界」申报（{show(missing)}）— "
            "没申报的改动不会进任何一片的自检；确实该改就写进对应的 DS，不该改就撤回")
    if phantom:
        problems.append(
            f"「改动边界」列了 {len(phantom)} 个这一轮根本没改的文件（{show(phantom)}）— "
            "谎报和漏报一样让覆盖度失效：它让「我核对过范围」变成一句没有对象的话")


def check_required_checks(sections, ev_dir: Path, root: Path) -> list[str]:
    """「必要检查」：契约里配了的槽位必须真跑过，build 尤其不能只写一句 PASS。

    为什么只盯 build（test 已有来源戳链）：
      test 有 `runtests.py` 写的 `.meta.json`（命令 / exit / HEAD / sha256）与
      `replay_gate` 的逐 case 对比，编不出来。build 没有这条路——它一直以来只是
      evidence.md 里的一行 `build：PASS`。于是最典型的现场是：单测全绿、工程其实
      编译不过（增量缓存命中了旧目标、测试目标不含出错模块）。**测试跑的是产物，
      build 跑的是能不能产出产物**，前者绿不蕴含后者。

    判三件事（每个交付仓各判一次）：
      1. 契约配了 build → 必须有 build 行、结论 PASS、且同目录有 build[.<仓>].txt.meta.json
         并 exit 0。没有 sidecar 的 PASS，与「AI 说它跑过了」同价。
      2. 契约没配 build → 必须写「未配置：<理由>」，且理由不是占位。
      3. 项目里有构建描述文件却声明未配置 → 拒。留空不能成为绕开门禁的办法。
    """
    hit = find_section(sections, REQUIRED_SECTIONS["必要检查"][0])
    if not hit:
        return []          # 缺小节由第 1 项统一报，不重复
    rows = slot_rows(sections, root)
    repos = delivery_repos(root)
    multi = repos != ["."]
    problems: list[str] = []

    for repo in repos:
        tag = _rlabel(repo, multi)
        build_cmd = ""
        try:
            import runtests                                    # noqa: PLC0415
            build_cmd = runtests.contract_path_command(root, "build", repo) or ""
        except Exception:                 # 契约读取失败不该让证据裁决整体崩掉
            build_cmd = ""

        build_row = rows.get(("build", repo))
        if build_row is None:
            problems.append(f"{tag}『必要检查』里没有 build 这一行 — build 与 test 是两件事："
                            "测试绿不代表工程能编译。没有可跑的 build 也要写"
                            f"「未配置：<理由>」{('（多仓按端仓各写一行，如 build@%s：PASS）' % repo) if multi else ''}"
                            "，沉默等于没人想过这件事")
        elif "PASS" in build_row.upper():
            log_name = paths.repo_artifact_name(BUILD_LOG, repo)
            log = _repo_log(BUILD_LOG, repo, ev_dir, root)
            meta = log.with_name(log_name + ".meta.json")
            if not meta.exists():
                problems.append(f"{tag}build 写了 PASS，但 {log_name}.meta.json 不存在 — "
                                "没有来源戳的 PASS 与「AI 说它跑过了」同价。"
                                "用 `loopctl.py gate VERIFY pass --run-checks` 跑一次，"
                                "它会连同来源戳一起写下日志"
                                + misplaced_hint(ev_dir, log_name))
            else:
                try:
                    import json                                     # noqa: PLC0415
                    import hashlib                                  # noqa: PLC0415
                    info = json.loads(meta.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    info = {}
                    problems.append(f"{tag}{log_name}.meta.json 读不出来 — 来源戳已损坏")
                if info:
                    if info.get("exit") != 0:
                        problems.append(f"{tag}build 来源戳里 exit={info.get('exit')} — "
                                        "那一次执行本身就没成功")
                    # runtests.py 写的字段是 `log_sha`；兼容一下早先的 `sha256`。
                    sealed = info.get("log_sha") or info.get("sha256")
                    if not log.exists():
                        problems.append(f"{tag}{log_name} 不存在，但来源戳在 — "
                                        "来源戳不能独立于它描述的那份日志")
                    elif sealed and hashlib.sha256(log.read_bytes()).hexdigest() != sealed:
                        problems.append(f"{tag}{log_name} 与来源戳的 sha 不符 — "
                                        "日志在盖章之后被改过")
        elif NOT_CONFIGURED_RE.search(build_row):
            if build_cmd:
                problems.append(f"{tag}契约里配了 build 命令，但『必要检查』写「未配置」— "
                                "配了就要跑，不跑等于让门禁形同虚设")
            elif not has_reason(build_row, r"未配置|not configured|not applicable"):
                problems.append(f"{tag}build 写了「{build_row}」，但没给理由 — "
                                "要写成「未配置：<为什么这个项目没有可跑的 build>」")
            repo_root = paths.repo_dir(root, repo)
            markers = [m for m in BUILD_MARKERS if (repo_root / m).exists()]
            markers += [p.name for p in repo_root.glob("*.xcodeproj")] + \
                       [p.name for p in repo_root.glob("*.xcworkspace")]
            if markers:
                problems.append(f"{tag}声明 build 未配置，但项目里有构建描述文件"
                                f"（{', '.join(sorted(set(markers))[:3])}）— "
                                "能探测到的事实不能靠声明抹掉，把 build 命令写进契约再跑")
        else:
            problems.append(f"{tag}build 的结论「{build_row}」不成形 — "
                            "只认 PASS（配来源戳）或「未配置：理由」")
    return problems


def _repo_log(base_name: str, repo: str, ev_dir: Path, root: Path) -> Path:
    """按仓定位已登记日志（base_name 为登记名，如 build.txt / lint-baseline.txt）。

    单仓沿用 resolve（含旧布局回退）；多仓用 repo_target 的落点，找不到时再试
    证据包同目录（放错阶段的提示由 check_required_checks 负责）。
    """
    r = paths.norm_repo(repo)
    if r == ".":
        return paths.resolve(base_name, root)
    p = paths.repo_target(base_name, r, root)
    if p.exists():
        return p
    alt = ev_dir / p.name
    return alt if alt.exists() else p


def build_warnings(text: str) -> set[str]:
    """把 build 输出里的告警行拆成可比的行。

    与 `lint_findings` 同一个口径：按行比集合，不比条数、不解析格式。这样
    「行号漂移算不算新增」这个老问题只有一种答案——算，于是要么顺带改掉，
    要么在证据里说清它为什么不算这一轮带来的。
    """
    out: set[str] = set()
    for raw in text.splitlines():
        s = raw.strip()
        if not s or len(s) > 400:
            continue          # 极长的行是命令行回显，不是诊断
        if BUILD_SUMMARY_RE.search(s):
            continue          # 汇总行不是一条告警
        if BUILD_WARN_RE.search(s):
            out.add(s)
    return out


def check_build_warnings(sections, ev_dir: Path, root: Path,
                         changed_path: Path | None = None) -> list[str]:
    """build 写了 PASS 只说明「编过了」，不说明「编得干净」。

    现场：Swift 6 的并发告警（Sendable / 跨 actor 传递）一次 33 条，退出码 0，
    agent 连报数次 build pass。这些告警在 Swift 6 语言模式下就是未来的 error，
    而门禁当时只看退出码，等于把「明年会崩」记成了「今天没问题」。

    判据与 lint 同构，两种打法：
      1. 有 SURVEY 基线 → 比集合差，**本轮新增必须为 0**。存量告警是历史债务，
         要求清零只会让人把 build 槽位写成「未配置」。
      2. 没有基线 → 退一步只看**本轮改动文件上的告警**：那些一定是这一轮带来的。
         同时提示补基线，否则下一次又只能退到这条不够准的判据。
    """
    rows = slot_rows(sections, root)
    repos = delivery_repos(root)
    multi = repos != ["."]
    problems: list[str] = []
    for repo in repos:
        tag = _rlabel(repo, multi)
        row = rows.get(("build", repo))
        if row is None or "PASS" not in row.upper():
            continue                 # 缺行 / 未配置 / 结论不成形都由 check_required_checks 报

        log = _repo_log(BUILD_LOG, repo, ev_dir, root)
        if not log.exists():
            continue                 # 同上：PASS 没有日志由 check_required_checks 报
        cur = build_warnings(log.read_text(encoding="utf-8", errors="ignore"))
        if not cur:
            continue

        def show(items: list[str]) -> str:
            head = "；".join(sorted(items)[:3])
            return head + (f" 等 {len(items)} 条" if len(items) > 3 else "")

        base_path = _repo_log(BUILD_BASELINE, repo, ev_dir, root)
        if base_path.exists():
            base = build_warnings(base_path.read_text(encoding="utf-8", errors="ignore"))
            added = sorted(cur - base)
            if not added:
                continue
            problems.append(f"{tag}build 相对基线新增 {len(added)} 条告警（{show(added)}）— "
                            f"退出码为 0 不代表没问题：这些告警是本轮带进来的。"
                            f"要么修掉，要么说清为什么它不算（基线 {len(base)} 条，"
                            f"现在 {len(cur)} 条）")
            continue

        # 没有基线：只能拿「本轮改过的文件」当分母。改过的文件上冒出的告警一定是新的——
        # 没改过的文件上的告警，至少在时间上不是这一轮的事。
        base_shown = paths.repo_artifact_name(BUILD_BASELINE, repo) if paths.norm_repo(repo) != "." else paths.display(BUILD_BASELINE, root)
        problems.append(f"{tag}没有 build 基线 {base_shown} — "
                        "「新增 0 条」没有分母；先 `gate SURVEY pass` 跑一次基线")
        if changed_path is not None and changed_path.exists():
            files = [l.strip() for l in changed_path.read_text(encoding="utf-8").splitlines() if l.strip()]
            if paths.norm_repo(repo) != ".":
                prefix = repo.rstrip("/") + "/"
                files = [f[len(prefix):] for f in files
                         if f.startswith(prefix) or f == repo.rstrip("/")]
            names = {Path(f).name for f in files}
            hits = sorted(w for w in cur if any(n and n in w for n in names))
            if hits:
                problems.append(f"{tag}本轮改动文件上出现 {len(hits)} 条编译告警（{show(hits)}）— "
                                "改过的文件上冒出来的告警没有别的来源")
            else:
                # 只在未改动的文件上有存量告警：不给基线前无从判定
                problems = [p for p in problems if not p.startswith(f"{tag}没有 build 基线")]
    return problems


def lint_findings(text: str) -> set[str]:
    """把 lint 输出拆成可比的行。

    不解析任何 linter 的格式：swiftlint / eslint / ruff / golangci-lint / detekt
    的行格式各不相同，按行比是唯一通用口径。代价是行号漂移会被算成本轮新增——
    那正好逼人要么顺带修掉，要么在证据里说清它为什么不算新增。
    """
    out: set[str] = set()
    for raw in text.splitlines():
        s = raw.strip()
        if not s or LINT_SUMMARY_RE.search(s):
            continue          # 汇总行与空行不是发现
        out.add(s)
    return out


def check_lint(sections, ev_dir: Path, root: Path) -> list[str]:
    """lint 行只能有三种结论，其余都不成形。

    1. `PASS` —— 真跑过且 exit 0，要 `lint.txt` + 来源戳。
    2. `不新增：N 条` —— 真跑过，有存量的项目走这条。判据是**本轮新增**，
       与 SURVEY 的底座比；总数多少不管。存量告警不是这一轮弄出来的，
       要求清零等于让人先把与本次无关的历史债务还完，结果只会是「未配置」。
    3. `未配置：<理由>` —— 契约里也确实没有 lint。契约配了还写未配置，拒。
    """
    hit = find_section(sections, REQUIRED_SECTIONS["必要检查"][0])
    if not hit:
        return []          # 缺小节由第 1 项统一报，不重复
    rows = slot_rows(sections, root)
    rows_fallback = {"lint": m.group(1).strip()
                     for m in LINT_LINE_RE.finditer("\n".join(hit[1]))}
    repos = delivery_repos(root)
    multi = repos != ["."]
    problems: list[str] = []
    for repo in repos:
        tag = _rlabel(repo, multi)
        row = rows.get(("lint", repo))
        if row is None and not multi:
            row = rows_fallback.get("lint")
        if row is None:
            problems.append(f"{tag}『必要检查』里没有 lint 这一行 — 静态能判的那部分质量没人表态："
                            "没有 lint 的项目写「未配置：<理由>」，沉默等于没人想过这件事")
            continue

        lint_cmd = ""
        try:
            import runtests                                    # noqa: PLC0415
            lint_cmd = runtests.contract_path_command(root, "lint", repo) or ""
        except Exception:                 # 契约读取失败不该让证据裁决整体崩掉
            lint_cmd = ""

        # 「不适用」是同一件事的另一种说法：没有 lint。两者都要求给理由。
        if NOT_CONFIGURED_RE.search(row):
            if lint_cmd:
                problems.append(f"{tag}契约里配了 lint 命令，但『必要检查』写「未配置/不适用」— "
                                "配了就要跑，不跑等于让门禁形同虚设")
                continue
            if not has_reason(row, r"未配置|不适用|not configured|not applicable"):
                problems.append(f"{tag}lint 写了「{row}」，但没给理由 — "
                                "要写成「未配置：<为什么这个项目没有 lint>」")
            repo_root = paths.repo_dir(root, repo)
            markers = [m for m in LINT_MARKERS if (repo_root / m).exists()]
            if markers:
                problems.append(f"{tag}声明 lint 未配置，但项目里有 lint 配置"
                                f"（{', '.join(sorted(markers)[:3])}）— "
                                "能探测到的事实不能靠声明抹掉，把命令写进契约再跑")
            continue

        log_name = paths.repo_artifact_name(LINT_LOG, repo)
        log = _repo_log(LINT_LOG, repo, ev_dir, root)
        meta = log.with_name(log_name + ".meta.json")
        if not meta.exists():
            problems.append(f"{tag}lint 有结论但没有 {log_name}.meta.json — 没有来源戳的结论与"
                            "「AI 说它跑过了」同价。用 `loopctl.py gate VERIFY pass --run-checks` 跑一次")
            continue
        try:
            import json                                         # noqa: PLC0415
            import hashlib                                      # noqa: PLC0415
            info = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            problems.append(f"{tag}{log_name}.meta.json 读不出来 — 来源戳已损坏")
            continue
        if not log.exists():
            problems.append(f"{tag}{log_name} 不存在，但来源戳在 — 来源戳不能独立于它描述的那份日志")
            continue
        sealed = info.get("log_sha") or info.get("sha256")
        if sealed and hashlib.sha256(log.read_bytes()).hexdigest() != sealed:
            problems.append(f"{tag}{log_name} 与来源戳的 sha 不符 — 日志在盖章之后被改过")
            continue
        if info.get("exit") in (126, 127):
            problems.append(f"{tag}lint 那一次执行 exit={info.get('exit')} — 命令根本没跑起来"
                            "（工具不在 PATH / 脚本不存在），这个结论不成立")
            continue

        if "PASS" in row.upper():
            if info.get("exit") != 0:
                problems.append(f"{tag}lint 写了 PASS，但来源戳里 exit={info.get('exit')} — "
                                "那一次执行本身就没通过")
            continue

        if not NO_NEW_RE.search(row):
            problems.append(f"{tag}lint 的结论「{row}」不成形 — 只认 PASS（配来源戳）、"
                            "「不新增：N 条（基线 M 条）」或「未配置：理由」")
            continue

        base_path = _repo_log(LINT_BASELINE, repo, ev_dir, root)
        if not base_path.exists():
            base_shown = paths.repo_artifact_name(LINT_BASELINE, repo) if paths.norm_repo(repo) != "." else paths.display(LINT_BASELINE, root)
            problems.append(f"{tag}写了「不新增」，但找不到基线 {base_shown} — "
                            "没有分母就没有「新增」。先 `gate SURVEY pass` 跑一次基线")
            continue
        added = sorted(lint_findings(log.read_text(encoding="utf-8", errors="ignore"))
                       - lint_findings(base_path.read_text(encoding="utf-8", errors="ignore")))
        if added:
            shown = "；".join(added[:3])
            more = f" 等 {len(added)} 条" if len(added) > 3 else ""
            problems.append(f"{tag}lint 相对基线新增 {len(added)} 条（{shown}{more}）— "
                            "这些是本轮带进来的，要么修掉，要么别写「不新增」")
    return problems


def check_blocked(blocked: list[tuple[str, str]], sections, spec_path: Path) -> list[str]:
    """BLOCKED 行的判据：目标必须真实、且确实不在本轮交付面之内。"""
    if not blocked:
        return []
    problems: list[str] = []
    chain = {"slices": {}, "edges": {}}
    if spec_path.exists():
        try:
            import check_spec                                  # noqa: PLC0415
            chain = check_spec.chain_model(
                spec_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            chain = {"slices": {}, "edges": {}}

    risk = find_section(sections, REQUIRED_SECTIONS["残余风险"][0])
    risk_text = "\n".join(risk[1]) if risk else ""

    for rid, raw in blocked:
        m = BLOCKED_RE.match(raw)
        if not m:
            problems.append(
                f"{rid} 的结果写成「{raw[:20]}」— BLOCKED 要写成"
                "`BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（<说明>）`，让读者知道在等哪一片/"
                "哪条契约，以及它为什么不在本轮交付面内")
            continue
        target = m.group(1).strip()
        note = (m.group(2) or "").strip()
        if note and len(re.sub(r"\s+", "", note)) < 4:
            problems.append(f"{rid} 的 BLOCKED 说明太短（「{note}」）— 写清缺什么或何时能补验")
        if rid not in risk_text:
            problems.append(f"{rid} 标了 BLOCKED，但「残余风险」里没有它 — 未验证项必须逐条"
                            "登记（依赖什么、就绪后补验哪一条）。只写「无」的残余风险，"
                            "等于宣布这一轮每条都验过了")
        slices = chain.get("slices") or {}
        edges = chain.get("edges") or {}
        if not slices:
            continue                    # 旧夹具缺 spec 链路表：只判格式，不重复报缺表
        if target.startswith("SL-"):
            info = slices.get(target)
            if not info:
                problems.append(f"{rid} 标了 BLOCKED 依赖 {target}，但 spec 的链路分片表里"
                                f"没有它 — 目标对不上，就不知道在等谁")
            elif info.get("status") == "本轮改动":
                problems.append(f"{rid} 标了 BLOCKED 依赖 {target}，但 {target} 正是本轮"
                                "「本轮改动」的链片 — 本轮自己该做的不叫依赖，"
                                "做不了就如实写 FAIL 并说明原因")
            elif info.get("status") == "本轮沿用":
                problems.append(f"{rid} 标了 BLOCKED 依赖 {target}，但 {target} 是本轮"
                                "「本轮沿用」的链片 — 沿用片已经存在，不是未就绪的依赖")
        else:
            info = edges.get(target)
            if not info:
                problems.append(f"{rid} 标了 BLOCKED 依赖 {target}，但 spec 的 Contract Edge 表里"
                                f"没有它 — 目标对不上，就不知道在等哪份契约")
            else:
                sides = [info.get("producer"), info.get("consumer")]
                if all((slices.get(s) or {}).get("status") in ("本轮改动", "本轮沿用")
                       for s in sides):
                    problems.append(f"{rid} 标了 BLOCKED 依赖 {target}，但它两侧的链片都在"
                                    "本轮交付面内（改动/沿用）— 该 Contract Edge 本轮就能验证，"
                                    "不是外部未就绪的依赖")
    return problems


def check_chain_evidence(sections, spec_path: Path, problems: list[str]) -> None:
    """Contract Edge 验证与端到端验收：按 spec 的 SL/CT/E2E 表对账。"""
    if not spec_path.exists():
        return
    try:
        import check_spec                                      # noqa: PLC0415
        chain = check_spec.chain_model(spec_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return
    slices = chain.get("slices") or {}
    edges = chain.get("edges") or {}
    e2es = chain.get("e2es") or {}
    if not slices and not edges and not e2es:
        return
    changed = {sid for sid, v in slices.items() if v.get("status") == "本轮改动"}
    out_slices = {sid for sid, v in slices.items() if v.get("status") in ("另一轮", "不做")}

    def rows_of(section_keys):
        hit = find_section(sections, section_keys)
        if not hit:
            return None, [], []
        header, rows = parse_table(hit[1])
        return hit, header, rows

    # ---- Contract Edge 验证 ----
    hit, header, rows = rows_of(("Contract Edge 验证", "Contract Edge", "契约边验证", "契约边"))
    ct_col = col_of(header, "Contract Edge", "契约边", "CT", "ID") if header else None
    prod_col = col_of(header, "生产侧结果", "生产侧") if header else None
    cons_col = col_of(header, "消费侧结果", "消费侧") if header else None
    concl_col = col_of(header, "结论") if header else None
    ev_col = col_of(header, "证据", "验证", "方法") if header else None
    risk = find_section(sections, REQUIRED_SECTIONS["残余风险"][0])
    risk_text = "\n".join(risk[1]) if risk else ""
    seen_ct: dict[str, dict[str, str]] = {}
    if hit is not None and rows:
        need = (("Contract Edge", ct_col), ("生产侧结果", prod_col), ("消费侧结果", cons_col),
                ("证据", ev_col), ("结论", concl_col))
        missing_cols = [label for label, c in need if c is None]
        if missing_cols:
            problems.append(
                "『Contract Edge 验证』表头缺少列: " + "、".join(missing_cols) +
                " — 按侧给结果：| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |")
        else:
            for row in rows:
                ctid = (row.get(ct_col) or "").strip().strip("`")
                if not re.fullmatch(r"CT-\d{2,}", ctid):
                    continue
                seen_ct[ctid] = {
                    "prod": (row.get(prod_col) or "").strip(),
                    "cons": (row.get(cons_col) or "").strip(),
                    "evidence": (row.get(ev_col) or "").strip(),
                    "conclusion": (row.get(concl_col) or "").strip(),
                }
    elif hit is not None and header and not rows and edges:
        # 有 Contract Edge 表却一行不填：被触及的边下面会逐条报「没有验证结果」
        pass

    def _res_word(cell: str) -> str:
        head = re.match(r"[A-Za-z]+", cell or "")
        return head.group(0).upper() if head else ""

    valid_side: dict[str, dict[str, str]] = {}
    for cid in sorted(seen_ct):
        info = seen_ct[cid]
        words: dict[str, str] = {}
        for key, label in (("prod", "生产侧"), ("cons", "消费侧")):
            rw = _res_word(info[key])
            words[key] = rw
            if rw not in VALID_RESULTS:
                problems.append(f"Contract Edge {cid} 的{label}结果无效: {info[key] or '（空）'}；"
                                f"只能是 {'/'.join(sorted(VALID_RESULTS))}")
        cw = _res_word(info["conclusion"])
        if cw not in VALID_RESULTS:
            problems.append(f"Contract Edge {cid} 的「结论」无效: {info['conclusion'] or '（空）'}；"
                            f"只能是 {'/'.join(sorted(VALID_RESULTS))}")
        if not info["evidence"] or is_placeholder(info["evidence"]):
            problems.append(f"Contract Edge {cid} 的「证据」列是空的 — 两侧验证都要给出可复现的命令或产物")
        if cw in ("PASS", "PARTIAL"):
            bad = [lbl for key, lbl in (("prod", "生产侧"), ("cons", "消费侧"))
                   if words.get(key) in ("FAIL", "BLOCKED")]
            if bad:
                problems.append(f"Contract Edge {cid} 的结论写 {cw}，但{'/'.join(bad)}是 FAIL/BLOCKED — "
                                "结论不能盖过没通过的一侧")
        if "BLOCKED" in words.values() and cid not in risk_text:
            problems.append(f"Contract Edge {cid} 有一侧是 BLOCKED，但「残余风险」里没有它 — "
                            "未验证的一侧必须逐条登记（依赖什么、就绪后补验哪一侧）")
        valid_side[cid] = words

    required_ct = list(chain.get("touched_cts") or [])
    if not required_ct:
        required_ct = [cid for cid, info in edges.items()
                       if {info.get("producer"), info.get("consumer")} & changed]
    for cid in sorted(required_ct):
        if cid not in seen_ct:
            problems.append(f"Contract Edge {cid} 被本轮改动触及，但证据包『Contract Edge 验证』里没有它 — "
                            "按侧给结果：生产侧、消费侧各一格结果，并给出可复现证据；"
                            "只测一侧或只在文档里写契约不算数")
    for cid in sorted(set(seen_ct) - set(edges)):
        problems.append(f"『Contract Edge 验证』里的 {cid} 在 spec 的 Contract Edge 表里不存在 — 悬空验证项")

    # ---- 端到端验收 ----
    hit, header, rows = rows_of(("端到端验收", "端到端"))
    e_col = col_of(header, "端到端", "E2E", "ID") if header else None
    res_col = col_of(header, "结果", "结论") if header else None
    ev_col = col_of(header, "证据", "验证", "方法") if header else None
    seen_e: dict[str, tuple[str, str]] = {}
    if hit is not None and header:
        for row in rows:
            eid = (row.get(e_col) or "").strip().strip("`") if e_col else ""
            if not re.fullmatch(r"E2E-\d{2,}", eid):
                continue
            result = (row.get(res_col) or "").strip() if res_col else ""
            evidence = (row.get(ev_col) or "").strip() if ev_col else ""
            seen_e[eid] = (result, evidence)

    def involved_slices(einfo: dict) -> set[str]:
        out: set[str] = set()
        for ref in re.findall(r"(?:SL|CT)-\d{2,}", einfo.get("refs") or ""):
            if ref in slices:
                out.add(ref)
            elif ref in edges:
                out.add(edges[ref].get("producer") or "")
                out.add(edges[ref].get("consumer") or "")
        out.discard("")
        return out

    risk = find_section(sections, REQUIRED_SECTIONS["残余风险"][0])
    risk_text = "\n".join(risk[1]) if risk else ""
    in_scope_e2es = set(chain.get("in_scope_e2es") or
                        [eid for eid, info in e2es.items()
                         if not (involved_slices(info) & out_slices)])
    for eid, info in e2es.items():
        if eid not in seen_e:
            if eid not in in_scope_e2es:
                # 依赖另一轮/不做链片的 E2E 本轮不可能闭合；允许不写，但写了不许 PASS。
                continue
            problems.append(f"端到端验收 {eid} 没有在证据包『端到端验收』里给出结果 — "
                            "本轮交付面内的用户可观察结果必须有证据或如实 FAIL")
            continue
        result, evidence = seen_e[eid]
        head = re.match(r"[A-Za-z]+", result or "")
        rw = head.group(0).upper() if head else ""
        if rw not in VALID_RESULTS:
            problems.append(f"端到端验收 {eid} 的结果无效: {result or '（空）'}；"
                            f"只能是 {'/'.join(sorted(VALID_RESULTS))}")
        if not evidence or is_placeholder(evidence):
            problems.append(f"端到端验收 {eid} 的「证据」列是空的 — 端到端结论也要有可复现证据")
        if involved_slices(info) & out_slices:
            if rw in ("PASS", "PARTIAL"):
                problems.append(f"端到端验收 {eid} 依赖了标为「另一轮/不做」的链片，"
                                "却写成了 PASS/PARTIAL — 链路没有闭合，不得声称完成")
            if eid not in risk_text:
                problems.append(f"端到端验收 {eid} 因另一轮/不做链片未闭合，"
                                "但「残余风险」里没有登记")
    for eid in sorted(set(seen_e) - set(e2es)):
        problems.append(f"『端到端验收』里的 {eid} 在 spec 的端到端验收表里不存在 — 悬空验收项")


def _log_reference_exists(ref: str, roots: list[Path]) -> bool:
    """证据里点名的日志存在吗：先看证据目录/根，再按统一解析与按仓落点找。"""
    if any((r / ref).exists() for r in roots):
        return True
    try:
        if paths.resolve(ref).exists():
            return True
    except OSError:
        pass
    root = Path.cwd()
    for base in paths.ARTIFACT_NAMES:
        if not base.endswith((".txt", ".log")):
            continue
        for repo in delivery_repos(root):
            if paths.repo_artifact_name(base, repo) != ref:
                continue
            try:
                if paths.repo_target(base, repo, root).exists():
                    return True
            except Exception:
                pass
    return False


def check(ev_path: Path, spec_path: Path, changed_path: Path | None = None) -> list[str]:
    evidence = ev_path.read_text(encoding="utf-8")
    problems: list[str] = []
    level, detail = lexicon.parse_independence(evidence)
    if level in ("missing", "invalid"):
        problems.append(detail)
    sections = parse_sections(evidence)

    # ---- 1. 必需小节：按标题找，强制实质的还要有内容 ----
    for label, (aliases, need_body) in REQUIRED_SECTIONS.items():
        hit = find_section(sections, aliases)
        if not hit:
            heads = "、".join(f"「{t}」" for t, _ in sections[:6]) or "（无二级标题）"
            problems.append(f"缺少小节「{label}」— 现有二级标题: {heads}")
            continue
        title, lines = hit
        if need_body and not substantive_lines(lines):
            problems.append(f"小节「{title}」没有实质内容 — "
                            "只跑正确路径的测试不能证明断言有效")

    # ---- 1.5 改动边界：逐片、工程与生成文件单列、每片自检 ----
    check_boundary(sections, problems)
    if changed_path is not None:
        check_diff_coverage(sections, changed_path, problems, Path.cwd())

    # ---- 2. 逐条验收表：每条需求有证据、结果合法 ----
    ev_sec = find_section(sections, REQUIRED_SECTIONS["逐条验收证据"][0])
    header: list[str] = []
    rows: list[dict[str, str]] = []
    if ev_sec:
        header, rows = parse_table(ev_sec[1])
        if not rows:
            problems.append("『逐条验收证据』里没有表格行 — 没有逐条证据就不是证据包")

    res_col = col_of(header, "结果", "结论")
    ev_col = col_of(header, "证据", "验证", "方法")
    id_row = re.compile(r"(?<![A-Za-z])(?:RS|R)-\d{2,}")
    blocked: list[tuple[str, str]] = []
    passed = 0

    for row in rows:
        rid_m = id_row.search(" ".join(v for k, v in row.items() if k != "_cols"))
        if not rid_m:
            continue                       # 非证据行（说明行）不裁
        rid = rid_m.group(0)
        if res_col is None:
            problems.append(f"{rid} 所在表没有「结果」列 — 无法判断这条验收是否通过")
            break
        raw_result = (row.get(res_col) or "").strip()
        # 结论后面可以带解释（BLOCKED 必须带），词表只判打头那一个词。
        # 认 `BLOCKED（…）` 这类写法，是为了让「格式不对」报到 BLOCKED 的格式判据上，
        # 而不是报成「结果无效」——后者会让人以为自己填错了列。
        head = re.match(r"[A-Za-z]+", raw_result)
        result = head.group(0).upper() if head else ""
        if result not in VALID_RESULTS:
            problems.append(f"{rid} 结果无效: {raw_result or '（空）'}；"
                            f"只能是 {'/'.join(sorted(VALID_RESULTS))}")
        elif result == "PASS":
            passed += 1
        elif result == "BLOCKED":
            blocked.append((rid, raw_result))
        if ev_col:
            value = row.get(ev_col) or ""
            if is_placeholder(value):
                problems.append(f"{rid} 的「{ev_col}」列是空的 — 这条验收没有证据")

    # ---- 2.5 BLOCKED：依赖未就绪时的正规出口，但不能整包都是它 ----
    problems.extend(check_blocked(blocked, sections, spec_path))
    # ---- 2.6 Contract Edge 验证与端到端验收：链闭合的两本账 ----
    check_chain_evidence(sections, spec_path, problems)
    if blocked and not passed:
        problems.append(f"逐条验收里有 {len(blocked)} 条 BLOCKED、却没有任何一条 PASS — "
                        "那不是「部分未验证」，是这一轮一条都没验：依赖全都未就绪时先别进门禁，"
                        "去把依赖推到位，或者把本轮范围改成不依赖它的那部分")

    # ---- 3. 覆盖：规格里的每条需求都要在证据包出现 ----
    if spec_path.exists():
        spec_ids = set(re.findall(r"(?<![A-Za-z])(?:RS|R)-\d{2,}", spec_path.read_text(encoding="utf-8")))
        ev_ids = set(re.findall(r"(?<![A-Za-z])(?:RS|R)-\d{2,}", evidence))
        missing = sorted(spec_ids - ev_ids)
        if missing:
            problems.append(f"以下需求在证据包中无对应证据: {', '.join(missing)}")
    else:
        problems.append(f"规格文件不存在: {spec_path} — 覆盖无从核对")

    # ---- 4. FAIL 必须交代：失败样例或残余风险里要有说明 ----
    fail_sec = find_section(sections, REQUIRED_SECTIONS["失败样例"][0])
    if re.search(r"\bFAIL\b", evidence):
        risk = find_section(sections, REQUIRED_SECTIONS["残余风险"][0])
        if not (fail_sec and substantive_lines(fail_sec[1])) and not (risk and substantive_lines(risk[1])):
            problems.append("存在 FAIL 但未在『失败样例』或『残余风险』中说明")

    # ---- 5.5 必要检查：build 必须真跑过，不是写在纸上 ----
    # 顺序在这里：先判「勾没勾」，再判「勾了的那件事有没有发生」。
    # 契约按工作目录读（gate 与 selftest 都以项目根为 cwd，口径一致）。
    problems.extend(check_required_checks(sections, ev_path.parent, Path.cwd()))
    # 退出码只证明「编过了」，不证明「编得干净」。编译器告警是未来的 error，
    # 判据放在**新增**上：有基线比集合差，没基线只看改动文件上的。
    problems.extend(check_build_warnings(sections, ev_path.parent, Path.cwd(), changed_path))
    # lint 与 build 判两件事：build 看「能不能产出产物」，lint 看「有没有把已知的
    # 坏形状又写一遍」。后者只在有 lint 的项目里有意义，所以它有自己的三种结论，
    # 不与 build 共用一套。
    problems.extend(check_lint(sections, ev_path.parent, Path.cwd()))

    # ---- 6. 点名引用的日志必须真实存在 ----
    # verify.md 承诺本脚本「检查测试日志是否被引用」，旧版从未实现；这里落地为
    # 「说到就要在」。不强制要求写日志，但写了就必须找得到——否则它只是一句自述。
    # 日志落点也是统一解析的：v4 布局下 current_tests.txt 在
    # `.trustee/AS-IS/VERIFY/`、build.txt 在 `.trustee/L4/VERIFY/`，
    # 而证据包在 `.trustee/L4/VERIFY/`。只看证据目录与项目根会把
    # 裸名 `current_tests.txt` 判成不存在——文档与模板让人写的就是裸名。
    roots = [ev_path.parent, Path.cwd()]
    for ref in sorted(set(LOG_REF_RE.findall(evidence))):
        if _log_reference_exists(ref, roots):
            continue
        problems.append(f"引用的日志不存在: {ref} — 证据里点了名就应当能找到")

    # ---- 7. gwt 里点名的证据路径必须落地 ----
    # 实测现场：契约写着 `docs/evidence/pty-snapshot.txt`，实际存到了 `.trustee/L4/`。
    # 契约里的路径与真实位置对不上时，「证据在此」就只是一句承诺——审查者按图索骥
    # 找不到，等于没交。只查带目录的二进制/日志类后缀：`.md`/源码后缀是引用不是证据。
    problems.extend(check_declared_evidence_paths(roots))
    return problems


EVIDENCE_FILE_RE = re.compile(
    r"(?<![\w/.-])([\w./-]+/[^\s`'\"|]*\.(?:txt|log|json|jsonl|csv|png|jpe?g|gif|html|xml|pdf))(?![\w])")


def misplaced_hint(ev_dir: Path, name: str) -> str:
    """这份日志其实躺在布局规定的落点里吗——「写对阶段、放错目录」的典型现场。

    证据包在实现期写，落点却是 VERIFY 目录。放错时门禁只说「build.txt 不存在」，
    人看不出真正的原因是把证据包写进了 `.trustee/L4/IMPLEMENT/`；实测那次因此
    复制了三份日志去凑。这里把它点名，且不自动改读别处——落点错就是落点错。
    """
    try:
        want = paths.target(name)
    except Exception:
        return ""
    try:
        if want.exists() and want.parent.resolve() != ev_dir.resolve():
            return (f"（顺带：{paths.display(name)} 确实存在——证据包要放进它所在的目录，"
                    "而不是另起一个阶段目录）")
    except OSError:
        return ""
    return ""


def check_declared_evidence_paths(roots: list[Path]) -> list[str]:
    """gwt 的证据列写了路径，就得在交付时找得到。读不到 gwt 就跳过（旧布局降级）。"""
    try:
        gwt = paths.resolve("gwt.md")
        if not gwt.exists():
            return []
        text = gwt.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return []
    out: list[str] = []
    for ref in sorted(set(EVIDENCE_FILE_RE.findall(text))):
        if ref.startswith("http") or any((r / ref).exists() for r in roots):
            continue
        out.append(f"gwt 声明的证据不存在: {ref} — 路径写了就要在交付时找得到（"
                   "另存到别处等于没交；真写错位置就回 DESIGN 改契约）")
    return out


def main() -> int:
    if len(sys.argv) not in (3, 4):
        print("用法: python3 check_evidence.py <evidence.md> <spec.md> [changed.txt]")
        return 2
    ev_path, spec_path = Path(sys.argv[1]), Path(sys.argv[2])
    changed_path = Path(sys.argv[3]) if len(sys.argv) == 4 else None
    if not ev_path.exists():
        print(f"[ERROR] 证据文件不存在: {ev_path}")
        return 2

    problems = check(ev_path, spec_path, changed_path)
    level, detail = lexicon.parse_independence(ev_path.read_text(encoding="utf-8"))
    if level == "degraded":
        print(f"[EVIDENCE CHECK] {ev_path} — 提醒（不阻塞）："
              f"{lexicon.independence_warning(detail)}")
    if not problems:
        return 0
    print(f"[EVIDENCE CHECK FAILED] {ev_path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
