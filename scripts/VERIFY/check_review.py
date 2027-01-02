#!/usr/bin/env python3
"""独立审查裁决：发现能不能落到行、P0/P1 有没有被处置、裁决与发现是否自相矛盾。

用法: python3 check_review.py <review.md>

为什么值得一道门禁（而不是让它继续只活在文档里）：
  `review.md` 是 VERIFY 唯一「不是作者自己写」的产物。evidence 是作者自我证明的产物，
  backcheck 是作者回看，convergence 是作者的闭合账——三者都可能有同一种偏差：
  按自己的理解验收自己。独立审查是唯一可能不同频的一路，所以它不能是可选项。

  但脚本判不了「审得准不准」。它判的是可判的那几件事：
  1. **落没落到行**：`文件:行` 都指不出来的意见，作者无法处置，读者无法核对。
  2. **发现有没有被处置**：P0/P1/P2 都要在『处置』里逐条交代（已改 / 不修：理由 / 关掉），
     报了问题却不回填处置等于审查结果没人接；P2 以前可留空，结果是大多数代码质量问题
     被制度性放过——它们恰恰是单元级代码审查要处理的那一层。
  3. **裁决与发现是否矛盾**：零 P0 说 APPROVED 合法；有 P0 还说 APPROVED 就是自我否决。
  4. **分级有没有锚点**：P0 必须指出不可逆的那一步，P1 必须指到 RS/AC 或一个阈值。
     指不出来的降级——分级错了，处置的优先级跟着错，而"感觉严重"无法被任何人反驳。
  5. **缺陷类型有没有整类缺失**：八类（ODC）逐类表态。八个维度是看的角度，可以挑着看；
     类别挑着看的结果是整类丢失，而"没有这类问题"和"没看这类"在文本上一模一样。

  「写了假话」挡不住——那只能靠审查者与实现者不同上下文。脚本负责让「连写都
  没写」不再能过门禁。

失败才输出，成功静默。
"""


from __future__ import annotations
import sys
from pathlib import Path

# 脚本按阶段分桶，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各阶段桶一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import hashlib
import json
import re
import sys
from pathlib import Path

import paths
import lexicon

# 日志来源戳的后缀与 runtests 一致（`<日志>.meta.json`）。
META_SUFFIX = ".meta.json"

# 发现条目必须自带 ID，否则「处置」表无从对应。
# 例：`### [P0-1] 续费分支没有回滚`
FINDING_RE = re.compile(r"^###\s*\[(P[012])-(\d+)\]\s*(\S.*)$")

# `- 文件：src/billing.py:88`。只认带行号的定位——目录级或文件级定位落不到具体改动。
FILE_LINE_RE = re.compile(r"[\w./\\\-]*\w:\d+")

# 审查输入里必须出现的路径样子（扩展名或目录分隔符）
PATHLIKE_RE = re.compile(r"[.\w\-]+(?:[/\\][\w.\-]+)+|[\w\-]+\.(?:md|py|ts|tsx|js|jsx|go|rs|java|kt|rb|php|cs|cpp|c|h|sql|yml|yaml|json|toml|sh)")

PLACEHOLDERS = {"", "-", "—", "–", "无", "none", "n/a", "na", "待定", "待补",
                "tbd", "todo", "…", "..."}

REQUIRED_SECTIONS = {
    "审查输入": ("审查输入", "输入"),
    "需求侧发现": ("需求侧发现", "需求侧", "需求发现"),
    "发现": ("发现", "findings"),
    # 「通用质量维度」不列在这里：它要逐行逐维判，专门的第 3.5 节会一并报「缺表」，
    # 列两处会让同一个缺失报两遍。
    "处置": ("处置", "disposition", "处理"),
    "裁决": ("裁决", "结论", "verdict"),
}

# 每个维度 = (表里怎么写, 该看什么)。提示语不是装饰：审查者拿到 diff 时，
# 「并发与时序」这四个字不会自动变成检查动作，后面那句才会。
QUALITY_DIMENSIONS = (
    ("并发与时序", "共享状态 / 锁粒度 / 原子性 / 回调与重试的先后 / 主线程阻塞"),
    ("资源生命周期", "句柄、连接、监听器、临时文件、缓存——谁释放、有没有上限"),
    ("错误处理", "异常被忽略 / 没有超时 / 重试无退避 / 部分失败没回滚 / 错误当成功返回"),
    ("数据与状态边界", "空值、越界、精度、编码、时区、重复执行（幂等）、旧数据迁移"),
    ("安全", "输入未校验、越权、凭据进日志或代码、路径穿越、反序列化"),
    ("性能", "循环里发请求、无界遍历、热点分配、同步阻塞 IO"),
    ("可维护性", "重复逻辑、死代码、命名与行为不符、隐藏副作用、调试残留"),
    ("测试有效性", "断言是否对着 AC / 有没有 mock 掩盖、写死结果、删弱断言 / 新测试是否只走正确路径"),
)

# 缺陷类型分母来自 ODC（IBM, Chillarege et al. 1992）的八类。原文按缺陷类型做归因统计，
# 这里只借类型清单做事前逐类检查：**上一节的八个维度是「看的角度」，这一节是「缺陷的类别」**。
# 角度可以挑着看，类别不能——某一类整行 N/A，意味着它没进视野，而不是它没问题。
DEFECT_TYPES = (
    ("赋值与初始化", "新字段、新变量的初值、默认值、空态", ("赋值", "初始化")),
    ("检查与条件", "参数校验、边界条件、错误分支的判定", ("检查", "条件")),
    ("接口", "模块间调用、协议字段、对外契约变更", ("接口",)),
    ("时序与串行化", "并发、重放、回调顺序、超时", ("时序", "串行")),
    ("算法与数据结构", "计算口径、集合操作、复杂度", ("算法", "数据结构")),
    ("功能", "与 RS/AC 的语义一致性、分支缺失", ("功能",)),
    ("构建 / 打包 / 合并", "依赖、锁文件、生成物、冲突残留", ("构建", "打包", "合并")),
    ("文档", "行为变更处的注释与文档同步", ("文档",)),
)

# `- 级别依据：…`。P0/P1 必须给：分级不是形容词，是判据。
LEVEL_RE = re.compile(r"级别依据[:：]\s*(.+)$")
IRREVERSIBLE_LINE_RE = re.compile(r"不可逆(?:步骤|依据)[:：]\s*(.+)$")

# P0 的判据是「不可逆」——这一步错了回不来。是不是不可逆由审查者判定，
# 但必须写在显式字段 `- 不可逆步骤：…` 里（模板写明要求）；脚本不靠词表
# 猜「级别依据」里像不像不可逆——同一句话换个措辞不该翻结论。
IRREVERSIBLE_MIN_CHARS = 8

# P1 的判据是「本迭代内产生可观测错误」——要能指到契约条款或一个阈值。
CONTRACT_RE = re.compile(
    r"RS[-_ ]?\d|AC[-_ ]?[\w]+|GWT|BR[-_ ]?\d|条款|验收|clause|acceptance|requirement", re.I)
THRESHOLD_RE = re.compile(
    r"[<>≤≥]\s*\d|\d+\s*(?:ms\b|毫秒|milliseconds?\b|s\b|秒|seconds?\b|secs?\b|"
    r"%|MB\b|KB\b|GB\b|bytes?\b|QPS\b|fps\b|times?\b|items?\b|requests?\b|"
    r"倍|条|次|行)", re.I)

# 维度结论里的 OK 必须标注证据类型。二者不是一回事，而这个区别正是"审查覆盖度"
# 唯一能落到地面的地方：
#   OK(tool: <命令或测试名>) —— 跑过。命令必须能在本轮 build/test 日志或其来源戳里找到，
#                                编不出来；并发、时序、泄漏只有这一条路能验。
#   OK(code: 文件:行)        —— 只读过。有重量，但它证明的是"我看了这一段"，
#                                不是"这段在那个场景下没问题"。
OK_RE = re.compile(r"^OK\s*[（(]\s*([A-Za-z\u4e00-\u9fff]+)\s*[:：]?\s*([^）)]*)[）)]",
                   re.S | re.I)
OK_KINDS = {"tool": "tool", "命令": "tool", "测试": "tool", "跑过": "tool",
            "command": "tool", "test": "tool", "ran": "tool", "executed": "tool",
            "code": "code", "读码": "code", "代码": "code", "读过": "code",
            "read": "code", "source": "code"}


def parse_ok(verdict: str) -> tuple[str, str] | None:
    """`OK(tool: swift build)` → ("tool", "swift build")；裸 OK 返回 None。"""
    m = OK_RE.match(verdict.strip())
    if not m:
        return None
    kind = OK_KINDS.get(m.group(1).strip().lower(), "")
    if not kind:
        return None
    return kind, m.group(2).strip()


def certified_texts(rev_dir: Path) -> str:
    """本轮真正跑出来的东西：日志正文 + 来源戳里的命令。

    日志**不按「review.md 同目录」找**。日志按阶段分住：基线在 `SURVEY/`，本轮的
    `current_tests.txt` / `build.txt` 在 `VERIFY/`，多仓产物还按端仓命名——只按
    「同目录」找就会漏读。读不到时本函数返回空串，而 `tool_not_attested()`
    约定「没有日志就不判」，两道合起来的结果是：**review 里随手写一条跑过的测试名，
    没有任何东西会来核对**。夹具以前把日志摆在与 review 同目录的用例根下，所以这条
    失效在自测里看不见。

    现在按 `paths.resolve()` 取权威位置（含 v3 / v2 / v1 回退），同目录只作为旧布局
    的回退处理：v3 项目里 VERIFY 本来就只有 `.trustee/VERIFY/` 一级。

    多仓工作区里日志按端仓命名（`build.<仓>.txt` / `current_tests.<仓>.txt`）：
    只认两个裸文件名会一份都读不到，多仓项目的这一维核对就静默失效——所以按
    `paths.delivery_repos()` 展开每个交付仓的日志名，全部读进来。
    """
    parts: list[str] = []
    root = None
    try:
        root = paths.root_of(rev_dir / "review.md")
    except Exception:                  # 路径推导失败时退回旧行为，不因它挡审查
        root = None
    repos = ["."]
    if root is not None:
        try:
            repos = paths.delivery_repos(root) or ["."]
        except Exception:
            repos = ["."]
    jobs: list[tuple[str, str, str]] = []      # (base, repo, 按仓落盘名)
    for repo in repos:
        for base in ("build.txt", "current_tests.txt"):
            name = paths.repo_artifact_name(base, repo)
            if not any(n == name for _, _, n in jobs):
                jobs.append((base, repo, name))
    for base, repo, name in jobs:
        cands: list[Path] = []
        if root is not None:
            # 新布局按仓落点；单仓再走 resolve 拿 v3/v2/v1 回退（多仓没有旧布局）
            cands.append(paths.repo_target(base, repo, root))
            if repo == ".":
                cands.append(paths.resolve(base, root))
        cands.append(rev_dir / name)
        for f in cands:
            if not f.exists():
                continue
            try:
                parts.append(f.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                pass
            meta = Path(str(f) + META_SUFFIX)
            if meta.exists():
                try:
                    parts.append(str(json.loads(meta.read_text(encoding="utf-8")).get("cmd", "")))
                except Exception:
                    pass
            break                      # 同一份日志只认命中的那一处，不要读两遍
    return "\n".join(parts)


def tool_not_attested(detail: str, rev_dir: Path) -> str | None:
    """声明的命令/测试名必须真的出现在本轮日志里。

    没有日志就不判——日志是否存在由 check_evidence 与 replay_gate 负责，这里不重复
    报同一个缺失，也不因为读不到日志就把"没跑过"当成事实。
    """
    text = certified_texts(rev_dir)
    if not text.strip():
        return None
    low = text.lower()
    for tok in re.split(r"[,，;；、]\s*", detail):
        tok = tok.strip().strip("`").strip()
        if len(tok) < 3:
            continue
        cands = {tok.lower(), tok.split("/")[-1].lower(),
                 tok.split("::")[-1].lower(), tok.split()[-1].lower()}
        if any(c and c in low for c in cands):
            return None
    return (f"标注了 OK(tool: {detail})，但本轮 build / test 日志里找不到它 — "
            "没跑过的检查写成跑过，比不写更糟：它让「这一维已验」看起来成立")


def evidence_mix(path: Path) -> tuple[int, int]:
    """(跑过的维度数, 只读过的维度数)。给 gate 出口打一行用，不参与裁决。"""
    sections = parse_sections(path.read_text(encoding="utf-8"))
    hit = find_section(sections, ("通用质量维度", "质量维度"))
    if not hit:
        return 0, 0
    header, rows = parse_table(hit[1])
    col_res = col_of(header, "结论")
    if not rows or not col_res:
        return 0, 0
    ran = read = 0
    for r in rows:
        ok = parse_ok((r.get(col_res) or "").strip())
        if not ok:
            continue
        if ok[0] == "tool":
            ran += 1
        else:
            read += 1
    return ran, read


# `- spec 没写的需求：2` / `：0`。这个数字不必是真的，但必须存在——
# 存在就必须回答"为什么是 0"，而回答本身会迫使人回头看一眼原文。
REQ_GAP_RE = re.compile(
    r"(?:spec\s*没写|missing from spec|spec\s*missing)[^：:\n]*[：:]\s*(\d+)|"
    r"requirements?\s+missing[^：:\n]*[：:]\s*(\d+)", re.I)


def parse_sections(text: str) -> list[tuple[str, list[str]]]:
    """按 `## ` 切分，返回 [(标题, 行...)]。"""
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
    """先精确匹配标题，再退回包含匹配。

    只做包含匹配会串味：`需求侧发现` 含「发现」，位置在前就把真正的『发现』小节
    顶掉了——于是"没写发现"和"小节不存在"两件事被混成一件。
    """
    for title, lines in sections:
        if any(a.lower() == title.lower() for a in aliases):
            return title, lines
    for title, lines in sections:
        if any(a.lower() in title.lower() for a in aliases):
            return title, lines
    return None


def is_placeholder(value: str) -> bool:
    v = value.strip().strip("`").strip()
    return v.lower() in PLACEHOLDERS or (v.startswith("{") and v.endswith("}"))


def strip_marks(line: str) -> str:
    return re.sub(r"^\s*(?:[-*+]|\d+\.)\s*", "", line).strip()


def parse_table(lines: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """取小节内第一张表，返回 (表头, 行)。列数不足的行缺键，取值时给空串。"""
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
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(dict(zip(header, cells)))
    return header, rows


def col_of(header: list[str], *names: str) -> str | None:
    for h in header:
        if any(n in h for n in names):
            return h
    return None


def parse_findings(lines: list[str]) -> list[dict]:
    """把发现节切成 [{id, sev, title, file, facts, level}]。"""
    items: list[dict] = []
    cur: dict | None = None
    for line in lines:
        m = FINDING_RE.match(line.strip())
        if m:
            cur = {"id": f"{m.group(1)}-{m.group(2)}", "sev": m.group(1),
                   "title": m.group(3).strip(), "file": "", "facts": [], "level": "",
                   "irreversible": ""}
            items.append(cur)
            continue
        if cur is None:
            continue
        s = strip_marks(line)
        fm = re.match(r"文件[:：]\s*(.+)$", s)
        lm = LEVEL_RE.match(s)
        im = IRREVERSIBLE_LINE_RE.match(s)
        if fm:
            cur["file"] = fm.group(1).strip()
        elif im:
            cur["irreversible"] = im.group(1).strip()
        elif lm:
            # 级别依据单列：混进 facts 会让「有没有事实」被它顺带满足。
            cur["level"] = lm.group(1).strip()
        elif s and not s.startswith(">"):
            cur["facts"].append(s)
    return items


def parse_dispositions(lines: list[str]) -> dict[str, tuple[str, str]]:
    """取处置表：{发现 ID: (处置, 依据)}。"""
    out: dict[str, tuple[str, str]] = {}
    header: list[str] = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        key = cells[0].strip("`").strip()
        if re.fullmatch(r"P[012]-\d+", key):
            out[key] = (cells[1] if len(cells) > 1 else "",
                        cells[2] if len(cells) > 2 else "")
    return out


EXT_ALIASES = ("外部输入", "脚本输入", "机器输入")

# `- 输入指纹：a1b2c3d4e5f60718`。记任何 ≥8 位的十六进制前缀都认（sha256sum 会给全 64 位）。
INPUT_FP_RE = re.compile(r"输入指纹\s*[:：]\s*`?([0-9a-fA-F]{8,64})`?")


def check_input_fingerprint(path: Path, sections, problems: list[str]) -> None:
    """review.md 记的输入指纹必须等于本轮 review-input.md 的指纹。

    为什么需要：check_external_input 只要求 review-input 里的 ⚠ 条目名在「外部输入」
    里被提到——条目名逐轮稳定时，上一轮写的 review.md 能原样替这一轮的实现背书。
    指纹把审查绑到**这一版**输入上：返工后重新 IMPLEMENT，review-input.md 被重算，
    旧 review 的指纹对不上，必须重审。它挡不住「复制一个新指纹但没重看」的蓄意
    绕行——那和「写了假话」一样在脚本能力之外；它挡的是静默的旧审替新实现作保。
    """
    ext = path.parent / "review-input.md"
    if not ext.exists():
        return
    full = hashlib.sha256(ext.read_bytes()).hexdigest()
    hit = find_section(sections, ("审查输入", "输入"))
    m = INPUT_FP_RE.search("\n".join(hit[1]) if hit else "")
    if not m:
        problems.append(
            "『审查输入』没写输入指纹 — 审查必须绑定本轮 review-input.md，"
            f"在「审查输入」下写一行 `- 输入指纹：{full[:16]}`（当前值）")
        return
    got = m.group(1).lower()
    if not full.startswith(got):
        problems.append(
            f"『审查输入』的输入指纹 {got} 与本轮 review-input.md（{full[:16]}）不一致 — "
            "这份审查写的是上一版输入；输入重算过就必须重审，旧结论不能替新实现背书")


def check_external_input(path: Path, sections, problems: list[str]) -> None:
    """review-input.md 在同目录时必须被逐条处置。

    1.5.0 的 OK(tool)/OK(code:file:line) 挡住的是"没写"，挡不住"看漏"。看漏的根因不在
    态度，在**输入**：实现者给的需求、diff、自述，三样都出自同一个人。这份文件是机器
    现算的第四样——测试缺口、返工热点、申报少掉的调用方、别处已有的同名实现。它不解题，
    只回答一句：**这次审查里，有没有实现者之外的信息。**
    """
    ext = path.parent / "review-input.md"
    if not ext.exists():
        return
    keys: list[str] = []
    for line in ext.read_text(encoding="utf-8").splitlines():
        if "⚠" not in line or not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        key = (cells[0] if cells else "").strip("`").strip()
        if key and key != "（无）":
            keys.append(key)
    hit = find_section(sections, EXT_ALIASES)
    if not hit:
        problems.append(
            f"缺少小节「外部输入」— 同目录 review-input.md 里有 {len(keys)} 项脚本现算的输入"
            "（业务坐标 / 改动规模 / 测试缺口 / 测试改动 / 返工热点 / 申报少掉的调用方 / "
            "已有同名实现 / 结构原语分散 / 全局现状与同期改动 / 本轮约束）。它们实现者不会主动说；不处置就等于这次审查只看了被审者递过来的材料")
        return
    body = strip_marks("\n".join(hit[1]))
    for key in keys:
        name = key.split("/")[-1]
        if name not in body:
            problems.append(
                f"外部输入里的 `{name}` 没被处置 — 要么说明为什么它不是问题，要么开一条发现；"
                "跳过它，这次审查和没做一样")


def _after_colon(text: str) -> str:
    """取第一个冒号之后的内容；没有冒号返回空串（`覆盖` 三个字不算核查点）。"""
    parts = re.split(r"[：:]", text, maxsplit=1)
    return parts[1].strip() if len(parts) == 2 else ""


def check_defect_types(sections, findings: list[dict], problems: list[str],
                       warnings: list[str]) -> None:
    """八类缺陷逐类表态。

    为什么在八个维度之外还要这一节：维度是**看的角度**，可以凭注意力挑着看；类型是
    **缺陷的类别**，挑着看的结果就是整类丢失，而丢失在文本上完全看不出来——「没有这类
    问题」和「没看这类」写出来一模一样。逐类表态把后者变成一格空白。
    """
    hit = find_section(sections, ("缺陷类型覆盖", "缺陷类型", "odc"))
    if not hit:
        problems.append(
            "缺少小节「缺陷类型覆盖」— 八个质量维度是看的角度，八类缺陷是缺陷的类别。"
            "少了这一节，「某一类从来没查」和「某一类确实没有问题」在文本上分不开")
        return
    header, rows = parse_table(hit[1])
    col_t = col_of(header, "类型")
    col_r = col_of(header, "结论", "判定")
    if not rows or not col_t or not col_r:
        problems.append("『缺陷类型覆盖』需要一张表，列为「类型 / 本次核查点 / 结论」— "
                        "散文写「各类都看过」无法逐类核对")
        return
    ids = {f["id"] for f in findings}
    na = 0
    for label, hint, keys in DEFECT_TYPES:
        row = next((r for r in rows if any(k in (r.get(col_t) or "") for k in keys)), None)
        if row is None:
            problems.append(f"『缺陷类型覆盖』缺「{label}」— {hint}")
            continue
        verdict = (row.get(col_r) or "").strip()
        if not verdict:
            problems.append(f"「{label}」没给结论 — 空着的类型等于没查这一类")
            continue
        # N/A 判定要在占位符之前：`N/A` 本身是结论，只是缺理由，报错得说对是哪一种。
        if verdict.lower().startswith(("n/a", "不适用")):
            na += 1
            if len(_after_colon(verdict)) < 8:
                problems.append(f"「{label}」判了 N/A，但没给理由 — "
                                "「这一类在这一片不存在」本身是个判断，要说清凭什么")
        elif is_placeholder(verdict):
            problems.append(f"「{label}」的结论是占位符「{verdict}」— 空着的类型等于没查这一类")
        elif re.match(r"(?:见|see)\s*P[012]-\d", verdict, re.I):
            ref = re.match(r"(?:见|see)\s*(P[012]-\d+)", verdict, re.I).group(1)
            if ref not in ids:
                problems.append(f"「{label}」指向 {ref}，但『发现』里没有这一条 — "
                                "凭空的引用会让这一格看起来查过")
        elif verdict.startswith("覆盖") or verdict.lower().startswith("covered"):
            if len(_after_colon(verdict)) < 6:
                problems.append(f"「{label}」只写了「覆盖」，没说覆盖的是什么 — "
                                "核查点不写出来，这一格和 N/A 没有区别")
        else:
            problems.append(f"「{label}」的结论「{verdict}」不成形 — "
                            "只认 覆盖：<核查点> / N/A：<理由> / 见 Pn-m")
    if na >= 6:
        warnings.append(
            f"『缺陷类型覆盖』有 {na}/8 类判了 N/A — 若这一片真的只动一个纯函数就照实说明；"
            "若不是，多数 N/A 通常就是整类没看的样子")


def check(path: Path) -> tuple[list[str], list[str]]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    warnings: list[str] = []

    # ---- 0. 模板没填：花括号占位还在 ----
    left = re.findall(r"\{[^{}\n]{1,60}\}", text)
    if left:
        shown = "、".join(left[:3])
        problems.append(f"模板占位符未替换（{len(left)} 处，如 {shown}）— 这份文件还是模板")
        return problems, warnings    # 后面的检查没有意义，直接返回

    # 独立性两级声明：格式由脚本核（写载体/原因），降级不阻断但记提醒。
    level, detail = lexicon.parse_independence(text)
    if level in ("missing", "invalid"):
        problems.append(detail)
    elif level == "degraded":
        warnings.append(lexicon.independence_warning(detail))

    sections = parse_sections(text)
    # 日志与 review.md 同目录（.trustee/VERIFY/）：OK(tool: …) 要拿它们对账。
    rv_dir = path.parent

    # ---- 1. 必需小节 ----
    found: dict[str, tuple[str, list[str]]] = {}
    for label, aliases in REQUIRED_SECTIONS.items():
        hit = find_section(sections, aliases)
        if not hit:
            heads = "、".join(f"「{t}」" for t, _ in sections[:6]) or "（无二级标题）"
            problems.append(f"缺少小节「{label}」— 现有二级标题: {heads}")
        else:
            found[label] = hit

    # ---- 1.5 外部输入：同目录有 review-input.md 时，每一项都要有去处 ----
    check_external_input(path, sections, problems)

    # ---- 2. 审查输入：必须真列了输入，且至少一条是路径 ----
    if "审查输入" in found:
        lines = found["审查输入"][1]
        saw, unseen = "", ""
        for line in lines:
            s = strip_marks(line)
            if s.startswith(("看了", "read", "seen", "reviewed")):
                saw = s
            elif s.startswith(("没看", "not read", "not reviewed", "unread", "skipped")):
                unseen = s
        if not saw or is_placeholder(saw.split("：", 1)[-1].split(":", 1)[-1]):
            problems.append("『审查输入』没写看了什么 — 没列输入就下的结论是猜")
        elif not PATHLIKE_RE.search(saw):
            problems.append("『审查输入』里没有具体路径 — 写「相关代码」等于没写")
        if not unseen:
            problems.append("『审查输入』没写没看什么 — 说不出边界的输入，通常是无边界的")
        # 审查者只看 spec 时，"spec 漏掉的需求"这一整类问题不在他的视野里：
        # 他能证明"实现符合契约"，证明不了"契约符合用户原话"。
        if "raw.md" not in saw and "原文" not in saw:
            problems.append("『审查输入』没列需求原文（`raw.md`）— 只看契约的审查，"
                            "查不出「契约本身漏了一条需求」。这条只有对着原话才看得见")
        # 列了输入还不够：得是**这一版**输入。指纹对不上就是上一轮的审查。
        check_input_fingerprint(path, sections, problems)

    # ---- 2.5 需求侧发现：必须回答「spec 少写了什么」 ----
    if "需求侧发现" in found:
        body = [strip_marks(ln) for ln in found["需求侧发现"][1] if strip_marks(ln)]
        joined = "\n".join(body)
        m = REQ_GAP_RE.search(joined)
        if not m:
            problems.append("『需求侧发现』没写「spec 没写的需求：N 条」— "
                            "这一节存在的唯一目的就是这个数字；不写等于没看原文")
        else:
            n = int(m.group(1) or m.group(2))
            # 计数行本身也是 `- ` 开头，必须排掉，否则「说有 N 条」这句话自己就充当了清单。
            bullets = [b for b in body
                       if b.lstrip().startswith(("-", "*"))
                       and REQ_GAP_RE.search(b) is None
                       and len(b) > 4]
            if n > 0 and not bullets:
                problems.append(f"『需求侧发现』说有 {n} 条 spec 漏写的需求，却没列出来 — "
                                "列一条也好，否则这个数字只是装饰")
            if n == 0:
                reason = next((b for b in body if b.startswith("理由") or b.startswith("- 理由")), "")
                if len(reason) < 10:
                    problems.append("『需求侧发现』说 0 条，但没写理由 — "
                                    "「我看过原文，没有漏」这个结论本身就是判断，要说依据")

    # ---- 3. 发现：编号、定位、事实 ----
    findings: list[dict] = []
    if "发现" in found:
        findings = parse_findings(found["发现"][1])
        body = [strip_marks(ln) for ln in found["发现"][1] if strip_marks(ln)]
        if not findings:
            # 允许「无发现」，但必须是明确声明，而不是留空
            said_none = any(b.lower() in ("无", "无发现", "无实质问题", "none",
                                          "no findings", "no issues") for b in body)
            if not said_none:
                problems.append("『发现』里既没有 `### [P0-1]` 形式的条目，也没有写「无」"
                                "— 空着不等于审过了")
        for f in findings:
            if not f["title"]:
                problems.append(f"{f['id']} 没有一句话问题描述")
            if not f["file"]:
                problems.append(f"{f['id']} 缺 `- 文件：path:line` — 落不到行的意见无法处置")
            elif not FILE_LINE_RE.search(f["file"]):
                problems.append(f"{f['id']} 的定位「{f['file']}」没有行号 — 至少要 file:line")
            if not f["facts"]:
                problems.append(f"{f['id']} 只有标题没有事实 — 「有问题」不是发现，事实才是")
            # 分级判据：P0 指不出不可逆的那一步就降 P1，P1 挂不上条款/阈值就降 P2。
            # 这条能反证——说得出，别人就能去核对；说不出，就只是感觉。
            if f["sev"] in ("P0", "P1"):
                lv = f["level"]
                if not lv:
                    problems.append(
                        f"{f['id']} 缺 `- 级别依据：…` — "
                        + ("P0 要说清哪一步不可逆" if f["sev"] == "P0"
                           else "P1 要指到违反的 RS/AC 或超出的阈值"))
                elif f["sev"] == "P0":
                    step = f["irreversible"]
                    if len(step) < IRREVERSIBLE_MIN_CHARS:
                        problems.append(
                            f"{f['id']} 标为 P0，但缺 `- 不可逆步骤：…`（或太短）— "
                            "P0 的门槛是「错了回不来」：写清哪一步不可逆"
                            "（数据丢失或损坏、越权、凭据泄露、崩溃、资损、回滚不了）。"
                            "写不出这一步就降 P1：分级错了，处置的优先级也跟着错")
                else:
                    if not (CONTRACT_RE.search(lv) or THRESHOLD_RE.search(lv)):
                        problems.append(
                            f"{f['id']} 标为 P1，但级别依据「{lv}」没指到契约条款或阈值 — "
                            "P1 的门槛是「本迭代内产生可观测错误」：写 RS/AC 编号，或写清超了哪个数。"
                            "都指不到就降 P2")

    # ---- 3.5 通用质量维度：逐个维度表态，不许只对着需求看 ----
    #
    # 为什么这一节必须单列：审查者的注意力被 spec 吸走是必然的——输入里有需求、有
    # 验收契约，逐条对着看，看完就 APPROVED。而需求里没写的（竞态、泄漏、忽略异常、
    # N+1），门禁不问，注意力也不会去。这不是「审得不够细」，是**分母由需求定义**：
    # 需求之外的东西没有分母，就等于不存在。
    #
    # 脚本判不了「查得准不准」，只判「有没有逐个维度表态」。全写 OK 是合法结论，
    # 但那时必须给得出具体文件——说不出打开过哪个文件的 OK，等于没查。
    dim_hit = find_section(sections, ("通用质量维度", "质量维度"))
    if not dim_hit:
        problems.append("缺少小节「通用质量维度」— 只看需求的审查查不出并发、资源、"
                        "错误传播这些非业务问题：它们不在任何一条 RS 的分母里")
    else:
        header, rows = parse_table(dim_hit[1])
        col_dim = col_of(header, "维度")
        col_res = col_of(header, "结论")
        col_why = col_of(header, "依据", "查了什么")
        if not rows or not col_dim or not col_res:
            problems.append("『通用质量维度』需要一张表，列为「维度 / 结论 / 依据」— "
                            "散文写「都看过了」无法逐项核对")
        else:
            ids = {f["id"] for f in findings}
            seen: list[str] = []
            for label, hint in QUALITY_DIMENSIONS:
                row = next((r for r in rows
                            if any(k in (r.get(col_dim) or "") for k in label.split("/"))), None)
                if row is None:
                    problems.append(f"『通用质量维度』缺「{label}」— {hint}")
                    continue
                seen.append(label)
                verdict = (row.get(col_res) or "").strip()
                basis = (row.get(col_why) or "").strip() if col_why else ""
                if not verdict:
                    problems.append(f"「{label}」没给结论 — 不表态的维度等于没查")
                elif verdict.lower().startswith(("n/a", "不适用")):
                    reason = verdict.split("：", 1)[-1].split(":", 1)[-1].strip()
                    if len(reason) < 8 and len(basis) < 8:
                        problems.append(f"「{label}」判了 N/A，但没给理由 — "
                                        "为什么这个维度在这份 diff 上不存在，本身要说清")
                elif re.match(r"(?:见|see)\s*P[012]-\d+", verdict, re.I):
                    ref = re.match(r"(?:见|see)\s*(P[012]-\d+)", verdict, re.I).group(1)
                    if ref not in ids:
                        problems.append(f"「{label}」指向 {ref}，但『发现』里没有这一条 — "
                                        "凭空的引用会让这一格看起来查过")
                elif not verdict.upper().startswith("OK"):
                    problems.append(f"「{label}」的结论「{verdict}」不成形 — "
                                    "只认 OK(tool: …) / OK(code: …) / 见 Pn-m / N/A：理由")
                else:
                    ok = parse_ok(verdict)
                    if ok is None:
                        problems.append(
                            f"「{label}」只写了「{verdict}」— OK 必须标注证据类型："
                            "`OK(tool: <命令或测试名>)` 是跑过，`OK(code: 文件:行)` 是只读过。"
                            "两者不是一回事，混成一个 OK 就分不清哪一维真的被验过")
                    elif ok[0] == "code":
                        if not FILE_LINE_RE.search(f"{ok[1]} {basis}"):
                            problems.append(f"「{label}」标了 OK(code: …)，却没给 `文件:行` — "
                                            "读码结论的唯一重量是定位")
                    elif len(ok[1]) < 4:
                        problems.append(f"「{label}」标了 OK(tool: …)，但没写命令或测试名 — "
                                        "「跑过了」要说是哪条命令")
                    else:
                        miss = tool_not_attested(ok[1], rv_dir)
                        if miss:
                            problems.append(f"「{label}」{miss}")
                    if len(basis) < 8 and len(ok[1]) < 8:
                        problems.append(f"「{label}」判了 OK，但没写依据 — 查了哪个文件的"
                                        "哪一处，是这一格唯一的重量")
            # 八个维度全 OK、一条发现都没有：这是「什么都没查」最常见的形状。
            # 不能直接判失败（真的可能没问题），但要求依据里有具体文件路径——
            # 打开过文件才写得出路径，「已通读 diff」写不出。
            if len(seen) == len(QUALITY_DIMENSIONS) and not findings:
                kinds = [parse_ok((r.get(col_res) or "").strip()) for r in rows]
                if not any(k and k[0] == "tool" for k in kinds):
                    problems.append(
                        "八个维度全判 OK 且零发现，却没有一条 OK(tool: …) — "
                        "读码读得出被吞的异常，读不出竞态、时序和资源泄漏。"
                        "说「都没问题」之前，至少让一条可执行的检查替你说")

    # ---- 3.6 缺陷类型覆盖：八类逐类表态 ----
    check_defect_types(sections, findings, problems, warnings)

    # ---- 4. 处置：P0 / P1 / P2 逐条有交代 ----
    # P2 也必须交代（已改 / 不修：理由 / 关掉：理由），不许无声消失；但它不抬裁决——
    # 裁决只被 P0/P1 抬到 NEEDS CHANGES，否则命名与结构问题会把每轮审查都变成返工。
    blocking = [f for f in findings if f["sev"] in ("P0", "P1")]
    need = [f for f in findings if f["sev"] in ("P0", "P1", "P2")]
    if "处置" in found:
        disp = parse_dispositions(found["处置"][1])
        for f in need:
            got = disp.get(f["id"])
            if not got:
                problems.append(f"{f['id']} 在『处置』里没有对应行 — 报了问题没人接，"
                                "门禁不该放行（已改 / 不修：理由 / 关掉：理由）")
                continue
            action, basis = got
            if is_placeholder(action):
                problems.append(f"{f['id']} 的处置是空的 — 写「已改」或「关掉：理由」"
                                "（或「不修：理由」并落进残余风险 / evolve 候选）")
            elif not (action.startswith(("已改", "已修", "改掉", "关掉", "不修"))
                      or action.lower().startswith(("fixed", "closed", "addressed",
                                                    "resolved", "waived", "wontfix",
                                                    "won't fix"))):
                problems.append(f"{f['id']} 的处置「{action}」不成形 — "
                                "只认「已改」「不修：理由」或「关掉：理由」")
            if f["sev"] in ("P0", "P1") and action.strip(" `").startswith("不修"):
                problems.append(f"{f['id']} 是 {f['sev']} 却写「不修」— "
                                "P0/P1 只能已改，或关掉并说明原判为什么不成立")
            if is_placeholder(basis):
                problems.append(f"{f['id']} 的处置没有依据 — 改在哪，或为什么原判不成立")

    # ---- 5. 裁决与发现不能自相矛盾 ----
    if "裁决" in found:
        lines = [strip_marks(ln) for ln in found["裁决"][1]]
        joined = " ".join(lines)
        approved = "APPROVED" in joined
        needs = "NEEDS CHANGES" in joined
        p0 = [f for f in findings if f["sev"] == "P0"]
        if approved and needs:
            problems.append("『裁决』同时出现 APPROVED 与 NEEDS CHANGES — 这是模板未选定的样子")
        elif not approved and not needs:
            problems.append("『裁决』没有结论 — 必须明确 APPROVED 或 NEEDS CHANGES")
        elif approved and p0:
            problems.append(f"裁决是 APPROVED，但有 {len(p0)} 条 P0 — 二者不能同时成立")
        elif needs and not blocking:
            problems.append("裁决是 NEEDS CHANGES，但 P0/P1 都是 0 — 要么补出发现，要么改判")

    return problems, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python3 check_review.py <review.md>")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 审查文件不存在: {path}")
        return 2

    problems, warnings = check(path)
    # 提醒也要打出来：只写在代码里、被 exit 0 忽略的警告等于没有。
    if warnings:
        print(f"[REVIEW CHECK] {path} — {len(warnings)} 项提醒（不阻塞）:")
        for w in warnings:
            print(f"  - {w}")
    if not problems:
        return 0
    print(f"[REVIEW CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
