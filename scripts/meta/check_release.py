#!/usr/bin/env python3
"""发布自检：身份、描述、发布物、旧名残留。

用法: python3 scripts/meta/check_release.py [--root .]

为什么单独一个脚本:
  这类检查不随需求变化，只在发布时关心；混进 check_spec 会让日常门禁变慢变吵。
  但它们又必须自动化——"改名后忘了改某处"是长期维护最常见的事故。

检查:
  1. 发布物齐备：README.md / LICENSE / CHANGELOG.md
  2. README 含 安装 / 上手（一句话启动 或 快速开始）/ 验证 三节
  3. SKILL.md frontmatter：name 与目录名一致；description ≤ 500 字符，
     且含技能名与 ≥3 个口语场景词（决定用户的话能不能命中）
  4. 名字跨文件一致：SKILL.md / install.sh / README 标题三处不得互不相同
  5. 数字跨文件一致：SKILL 版本号 = README 徽章版本号 = CHANGELOG 最新条目；
     README 的 checks 徽章 = selftest/cases/*/expect.json 的 checks 总数。
     这两个数字每次发布都会变，却是纯手写——用例涨到 130 条、首页还挂着
     "89 checks"，就是本 skill 自己定义的"声明存在，机制缺失"。
  6. CHANGELOG 最新条目四段齐备（为什么改 / 改了什么 / 升级要做什么 / 验证）。
     写起来最省力的是「当时怎么想的」，于是没有裁决者的 CHANGELOG 一定会漂成
     设计说明书——而那些推导在 references/ 里已经有了第二份。

退出码: 0 = 可发布；1 = 有阻塞项
"""


from __future__ import annotations
import ast
import sys
from pathlib import Path

# 脚本按层分了目录，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各层目录一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]

import argparse
import io
import json
import os
import re
import sys
import tokenize
from pathlib import Path

SKILL_NAME = "trustee"
DESC_LIMIT = 500
# 命中门禁：description 是模型判断"这次任务该不该加载本 skill"的唯一输入。
# 只写方法论自述（"五层工件""门禁裁决"）时，用户说"按需求文档把功能做完"命中不了，
# skill 就静默降级成普通编码任务——照样改代码，但没有门禁、没有证据。
# 这与"门禁永远返回 0"是同一类失败：它看起来在工作。所以必须把口语场景词门禁化。
#
# 探针不再由发布者当场挑：它来自 `hints/cases.jsonl` 里攒下来的真实说法，且必须是那句
# 话里摘出来的词（有序子序列）——从 description 抄词会让「命中」在任何文案下都成立。
# 判定也逐条走：每条说法都要在 description 里找到落点，而不是「并集里凑够 3 个词」，
# 后者是发布者唯一能自己凑的数字。语料固定之后，改 description 会掉分，而改不掉语料。
#
# 这测的是词面可达性，不是模型召回率。召回率要另一个独立模型跑一遍；同一个人自测等于没测。
HINTS_FILE = "hints/cases.jsonl"
FALLBACK_TOKENS = [
    "需求文档", "按需求", "做完", "一次", "返工", "证明",
    "验收", "交付", "整个", "全程", "别问", "不要中途", "整套流程",
]
DESC_ENTRY_MIN = 3


def load_hints(root: Path) -> list[dict]:
    """读真实说法语料。读不到返回空——旧仓库没有这个文件时退回硬编码词表。"""
    path = root / HINTS_FILE
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _is_subsequence(needle: str, hay: str) -> bool:
    """needle 的每个字是否按顺序出现在 hay 里（允许跨字）。"""
    it = iter(hay)
    return all(ch in it for ch in needle)


def entry_cases(root: Path) -> tuple[list[dict], list[dict]]:
    """返回 (应命中的说法, 不该命中的说法)，读不到语料时都为空。"""
    hints = load_hints(root)
    return ([h for h in hints if h.get("expect") != "miss"],
            [h for h in hints if h.get("expect") == "miss"])
# 三节的实质是"能装上 / 能上手 / 能验证"。上手那节的名字会随版本改（快速开始 → 一句话启动），
# 所以只要求二者之一存在——把检查绑在营销标题上，改一次文案就得改一次门禁。
README_SECTIONS = ["安装", "验证"]
README_ENTRY = ["一句话启动", "快速开始"]
def frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if mm:
            out[mm.group(1)] = mm.group(2).strip()
    return out


def _walk(root: Path) -> list[Path]:
    """一次遍历全树，后续所有「找某个文件」都从这份索引里查。

    本脚本以前对同一棵树反复 rglob：实测 57 次 `*.md`，而且第 8c 条的
    `existing_md` 写在**每个被扫文档的循环里**——每个文件都重扫一遍全树。
    SSD 上 0.78s 感觉不到；FUSE / 网络盘 / CI 共享盘上一次遍历 ~8s，累计到分钟级，
    selftest 的 30s 超时必然命中，于是本地全绿、云沙箱永远 1 unexpected。
    裁决者自己挂掉比没有裁决者更贵：它看起来在跑。
    """
    skip = {".git", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache"}
    out: list[Path] = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in skip)
        out.extend(Path(d) / f for f in sorted(files))
    return out


def _under(paths: list[Path], base: Path) -> list[Path]:
    base = base.resolve()
    return [p for p in paths if p.resolve().is_relative_to(base)]


def _script_exists(scripts: set[str], name: str) -> bool:
    """脚本按层分目录后，裸名必须递归找一遍——只查 scripts/ 根会把所有真实脚本
    都判成「已删除」，于是这条守卫永远在报假警，直到有人把它关掉。"""
    return name in scripts


def changelog_sections(text: str, version: str) -> list[str]:
    """CHANGELOG 最新条目必须有固定四段，缺哪个报哪个。

    为什么值得一道门禁：CHANGELOG 的读者只有一种——从上一版升上来的人。他要的是
    「我要动什么」，而写起来最顺带的永远是「当时怎么想的」。1.4.0 曾经 520 行讲设计
    推导，升级清单一个字没有，而那些推导在 references/ 里全都有第二份。没有裁决者的
    文档，形状一定会漂回写起来最省力的那个。
    """
    order = re.findall(r"^## \[([0-9.]+)\]", text, flags=re.M)
    if version not in order:
        return []
    body = text.split(f"## [{version}]", 1)[1]
    nxt = re.search(r"^## \[", body, flags=re.M)
    if nxt:
        body = body[:nxt.start()]
    need = ["### 为什么改", "### 改了什么", "### 验证"]
    if order[-1] != version:
        # 首版没有「从哪升上来」，要求它交代升级路径等于逼人写空话。
        need.insert(2, "### 升级要做什么")
    missing = [h[4:] for h in need if h not in body]
    if not missing:
        return []
    return [f"CHANGELOG 的 [{version}] 缺「{'」「'.join(missing)}」小节 — "
            "读者只有从上一版升上来的人，四段各答一问；设计推导属于 references/"]


def gate_table_parity(root: Path, paths_mod, script_stems: set[str]) -> list[str]:
    """loop-controller.md 的「与门禁脚本的绑定」表 ↔ paths.GATE_OF / STATE_GATE_EXTRA。

    这张表是 AI 判断「哪道门禁该跑哪些脚本」的入口；它比 paths.py 少一个脚本，
    照表做的人就少跑一道检查，而表本身没有任何东西提醒它已经过期。两边的阶段
    集合与脚本集合都要对上：缺一行、缺脚本、多脚本都拒。
    """
    doc = root / "references" / "control" / "loop-controller.md"
    if not doc.exists() or paths_mod is None:
        return ["references/control/loop-controller.md 缺失 — 门禁绑定表没有核对对象"]
    lines = doc.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("## 与门禁脚本的绑定")), None)
    if start is None:
        return ["loop-controller.md 缺「与门禁脚本的绑定」一节 — 门禁表找不到，"
                "表与 paths.GATE_OF 的对拍会静默跳过"]
    rows: dict[str, str] = {}
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0] in ("状态", "") or set(cells[0]) <= set("-: "):
            continue
        rows[cells[0].strip("*` ")] = " ".join(cells[1:3])
    problems: list[str] = []
    extras_by_state = {}
    extra_stems: set[str] = set()
    for state, items in getattr(paths_mod, "STATE_GATE_EXTRA", {}).items():
        stems = set()
        for it in items:
            m = re.match(r"([a-z][a-z0-9_-]+)", str(it).strip())
            if m:
                stems.add(m.group(1))
        extras_by_state[state] = stems
        extra_stems |= stems
    known = set(script_stems) | extra_stems | {"check_l0_anchor"}
    for state, gates in paths_mod.GATE_OF.items():
        expected = {(g[:-3] if g.endswith(".py") else g) for g in gates} | extras_by_state.get(state, set())
        if state not in rows:
            problems.append(f"loop-controller.md 门禁表缺 {state} 一行 — paths.GATE_OF 里有它的门禁脚本")
            continue
        mentioned = set(re.findall(r"[a-z][a-z0-9_-]+", rows[state])) & known
        missing = sorted(expected - mentioned)
        extra = sorted(mentioned - expected)
        if missing or extra:
            bits = []
            if missing:
                bits.append("缺少 " + "、".join(missing))
            if extra:
                bits.append("多出 " + "、".join(extra))
            problems.append(
                f"loop-controller.md 的 {state} 门禁表与 paths.GATE_OF / STATE_GATE_EXTRA 不一致"
                f"（{'；'.join(bits)}）— 照表做的人会漏跑或多跑检查，改一边必须改另一边")
    return problems


def _loopctl_mode_roles(root: Path) -> dict[str, str] | None:
    """读 loopctl.py 的 MODE_ROLES 字面量（AST 求值，不 import 脚本、不碰状态文件）。"""
    lp = root / "scripts" / "control" / "loopctl.py"
    if not lp.exists():
        return None
    try:
        tree = ast.parse(lp.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        if any(isinstance(t, ast.Name) and t.id == "MODE_ROLES" for t in targets if t is not None):
            try:
                val = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                return None
            return val if isinstance(val, dict) else None
    return None


def _mode_role_tokens(value: str) -> list[str]:
    """把 MODE_ROLES 的值拆成角色名：去掉括号注记与 ×3，按 + 分隔。"""
    s = re.sub(r"（[^）]*）", "", str(value))
    out: list[str] = []
    for part in s.split("+"):
        p = re.sub(r"\s*×\s*\d+\s*$", "", part.strip()).strip()
        if p:
            out.append(p)
    return out


def role_card_parity(root: Path, paths_mod, mode_roles: dict[str, str] | None) -> list[str]:
    """角色卡 ↔ loopctl.MODE_ROLES ↔ paths.ROLE_CARDS 三方对拍。

    角色卡是 multi 模式派给 subagent 的唯一职责来源：缺一张卡、卡缺固定小节、
    角色名在 loopctl 与卡之间漂了，派单方就拿不到完整契约——「不同身份互相比对」
    会退化成口头分派。所以它与门禁表对拍同级：改一边必须改另一边。
    """
    probs: list[str] = []
    if paths_mod is None:
        return probs
    cards = dict(getattr(paths_mod, "ROLE_CARDS", {}))
    sections = tuple(getattr(paths_mod, "ROLE_CARD_SECTIONS", ()))
    if not cards:
        return ["paths.ROLE_CARDS 为空 — 角色卡表失踪，角色卡对拍会静默跳过"]
    cards_dir = root / "references" / "roles"
    for name, pair in cards.items():
        stage, rel = (pair if isinstance(pair, (tuple, list)) and len(pair) == 2 else ("", ""))
        path = root / "references" / rel
        if not path.exists():
            probs.append(f"角色 {name} 的角色卡 references/{rel} 不存在 — 派单方按卡加载会走进 404")
            continue
        text = path.read_text(encoding="utf-8")
        m = re.search(r"^-\s*角色[：:]\s*(.+?)\s*$", text, re.M)
        got = m.group(1) if m else "缺失"
        if got != name:
            probs.append(f"角色卡 references/{rel} 的「- 角色：」应写 {name}（实得 {got}）— "
                         "元数据与 paths.ROLE_CARDS 不一致")
        ms = re.search(r"^-\s*阶段[：:]\s*([A-Za-z\-]+)", text, re.M)
        got_stage = ms.group(1) if ms else "缺失"
        if got_stage != stage:
            probs.append(f"角色卡 references/{rel} 的「- 阶段：」应写 {stage}（实得 {got_stage}）")
        heads = [ln.lstrip("#").strip() for ln in text.splitlines() if ln.startswith("## ")]
        missing = [sec for sec in sections if not any(h.startswith(sec) for h in heads)]
        if missing:
            probs.append(f"角色卡 references/{rel} 缺少固定小节：{'、'.join(missing)} — "
                         "职责 / 边界 / 输出契约不完整就不是可派单的卡")
    if cards_dir.is_dir():
        listed = {rel for _, rel in cards.values()}
        for p in sorted(cards_dir.glob("*.md")):
            rel = p.relative_to(root / "references").as_posix()
            if rel not in listed:
                probs.append(f"references/{rel} 没有登记在 paths.ROLE_CARDS — "
                             "没人派到的卡不会生效，要么登记进角色表，要么删掉")
    if mode_roles is None:
        probs.append("loopctl.py 里读不到 MODE_ROLES — 角色卡与执行模式的对应无法核对")
        return probs
    by_stage: dict[str, set[str]] = {}
    for name, (stage, _) in cards.items():
        by_stage.setdefault(stage, set()).add(name)
    for stage in sorted(set(mode_roles) | set(by_stage)):
        if stage not in mode_roles:
            probs.append(f"阶段 {stage} 有角色卡但 loopctl.MODE_ROLES 没有这个阶段 — "
                         "next 不会打印本阶段角色与角色卡")
            continue
        tokens = [t for t in _mode_role_tokens(mode_roles[stage]) if t != "主 Agent"]
        actual, expected = set(tokens), by_stage.get(stage, set())
        if actual - expected:
            probs.append(f"{stage} 的 loopctl.MODE_ROLES 提到 {sorted(actual - expected)}，"
                         "但 paths.ROLE_CARDS 里没有对应角色卡 — 派单时该角色没有卡可读")
        if expected - actual:
            probs.append(f"paths.ROLE_CARDS 给 {stage} 登记了 {sorted(expected - actual)}，"
                         "但 loopctl.MODE_ROLES 里没有 — next 打印的角色与角色卡对不上")
    return probs


def main() -> int:
    ap = argparse.ArgumentParser(description="发布自检")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    problems: list[str] = []

    # 全树只走一次，下面每条检查都从这份索引里查（原因见 _walk 的注释）。
    all_files = _walk(root)
    md_files = [p for p in all_files if p.suffix == ".md"]
    py_files = [p for p in all_files if p.suffix == ".py"]
    script_names = {p.name for p in _under(py_files, root / "scripts")}
    by_name: dict[str, Path] = {}
    for p in all_files:
        by_name.setdefault(p.name, p)

    # 1. 发布物
    for name in ("README.md", "LICENSE", "CHANGELOG.md"):
        if not (root / name).exists():
            problems.append(f"缺少发布物 {name}")

    # 2. README 三节
    readme = root / "README.md"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        for sec in README_SECTIONS:
            if sec not in text:
                problems.append(f"README 缺少『{sec}』一节 — 访问者 5 分钟内无法判断怎么用")
        if not any(x in text for x in README_ENTRY):
            problems.append("README 缺少上手一节（『" + "』或『".join(README_ENTRY) +
                            "』）— 访问者不知道第一条命令该敲什么")

    # 3. frontmatter
    skill = root / "SKILL.md"
    if skill.exists():
        meta = frontmatter(skill.read_text(encoding="utf-8"))
        name = meta.get("name", "")
        if name != SKILL_NAME:
            problems.append(f"SKILL.md 的 name 是『{name or '空'}』，应为『{SKILL_NAME}』")
        desc = meta.get("description", "")
        if len(desc) > DESC_LIMIT:
            problems.append(
                f"description 长度 {len(desc)} > {DESC_LIMIT} 字符 — "
                "描述是技能匹配的唯一信号，过长会稀释『何时使用』")
        if SKILL_NAME not in desc:
            problems.append(
                f"description 未含技能名『{SKILL_NAME}』— "
                "用户显式点名时无法命中，只剩语义检索一条路")
        # 独立判定，不位于上面那个 if 的 else 里：两个问题要一次报全，
        # 否则修掉一个才看得见另一个，人要多跑一轮。
        hit_cases, miss_cases = entry_cases(root)
        if not hit_cases:
            # 没有语料：退回旧口径。只在仓库还没攒下真实说法时发生。
            got = [tok for tok in FALLBACK_TOKENS if tok in desc]
            if len(got) < DESC_ENTRY_MIN:
                problems.append(
                    f"description 只含 {len(got)} 个口语场景词（需 ≥ {DESC_ENTRY_MIN}）：{got} — "
                    "纯方法论自述会让『按需求文档把功能做完』这类说法检索不到，"
                    "skill 静默不加载")
        else:
            # 判据从「并集里凑够 3 个词」改成「每一条真实说法都有落点」。
            # 并集是发布者唯一能自己凑的数字：随便挑三个词都进 description 就过关；
            # 逐条判则要求每条说法都能在 description 里找到对应的词——凑不出来。
            for case in hit_cases:
                say = case.get("say", "")
                probes = case.get("probes") or []
                bad = [p for p in probes if not _is_subsequence(p, say)]
                if bad:
                    problems.append(
                        f"probe {bad} 不是「{say}」里的词 — probe 只能从这句真实说法里摘；"
                        "从 description 里抄词，会让「命中」在任何文案下都成立")
                if not probes:
                    problems.append(
                        f"「{say}」没有 probe — 没有探针的用例证明不了任何事")
                elif not any(p in desc for p in probes):
                    problems.append(
                        f"「{say}」在 description 里没有任何落点（{probes}）— "
                        "用户这样说时检索不到，skill 静默降级成普通编码")
        # 反方向：琐碎任务不该被这套协议接住。机械套用比不加载更糟——改个文案也要五层工件，
        # 用户第一次就把它关掉了。语料里标 miss 的说法，一个探针都不许出现在 description。
        for case in miss_cases:
            leaked = [k for k in (case.get("probes") or []) if k and k in desc]
            if leaked:
                problems.append(
                    f"description 含了琐碎任务的触发词 {leaked}（{case.get('say', '')}）— "
                    "改文案、写正则这类事不该被本协议接住；机械套用会让门禁变成噪音")

    # 4. 名字跨文件一致
    # 改名时最容易漏的不是正文，是这三个地方：脚本常量、文档标题、安装脚本里的名字。
    # 它们互不相同的话，装上去的技能会和一个不存在的名字对不上。
    install = root / "install.sh"
    if install.exists():
        m = re.search(r'^SKILL_NAME="([^"]+)"', install.read_text(encoding="utf-8"), re.M)
        got = m.group(1) if m else ""
        if got != SKILL_NAME:
            problems.append(f"install.sh 的 SKILL_NAME 是『{got or '空'}』，应为『{SKILL_NAME}』")

    if readme.exists():
        first_line = readme.read_text(encoding="utf-8").splitlines()[0].strip()
        if not first_line.startswith(f"# {SKILL_NAME}"):
            problems.append(f"README 标题是『{first_line}』，应以『# {SKILL_NAME}』开头")

    # 5. 手写数字的一致性。徽章与 CHANGELOG 都是人写的，人一忙就会滞后；
    #    把「算得出来的数」改成「从工件读出来的数」，才不会再出现
    #    "89 checks" 挂在已经跑 130 条用例的首页上。
    version = ""
    if skill.exists():
        version = frontmatter(skill.read_text(encoding="utf-8")).get("version", "")
    if not version:
        problems.append("SKILL.md frontmatter 缺 version — 版本号是唯一基准，其余各处都向它对齐")
    if readme.exists():
        badge_version = re.search(r"version-([0-9]+\.[0-9]+\.[0-9]+)-",
                                  readme.read_text(encoding="utf-8"))
        if not badge_version:
            problems.append("README 缺 version 徽章 — 首页显示的版本将无法与 SKILL.md 对齐")
        elif version and badge_version.group(1) != version:
            problems.append(
                f"README 徽章版本 {badge_version.group(1)} ≠ SKILL.md 版本 {version} — "
                "用户按徽章找 CHANGELOG 会翻到错误的一段")
    changelog = root / "CHANGELOG.md"
    if changelog.exists() and version:
        changelog_text = changelog.read_text(encoding="utf-8")
        if f"## [{version}]" not in changelog_text:
            problems.append(
                f"CHANGELOG.md 没有 [{version}] 条目 — 版本升了但没写为什么改/改了什么/升级要做什么")
        else:
            problems.extend(changelog_sections(changelog_text, version))

    # install.sh 的版本也向 SKILL.md 对齐。这里原先只校验 install.sh 的 SKILL_NAME，
    # 于是 1.2.0 发版时 install.sh 还写着上一版，而 CI 全绿——安装器会向用户报出
    # 一个错误的版本组合。这正是本 skill 最反对的那类问题：声称与事实不一致，
    # 且没有任何机器裁决者拦它。
    if install.exists() and version:
        ivtxt = install.read_text(encoding="utf-8")
        mver = re.search(r'^VERSION="([^"]*)"', ivtxt, re.M)
        if not mver:
            problems.append('install.sh 没有 VERSION="..." — 安装器打印的版本无法与 SKILL.md 对齐')
        elif mver.group(1) != version:
            problems.append(
                f"install.sh 的 VERSION 是『{mver.group(1)}』，SKILL.md 是『{version}』 — "
                "升版本时这两处必须同步；安装器报旧版本会让人按旧行为预期新版本")

    cases_dir = root / "selftest" / "cases"
    if cases_dir.is_dir():
        total = 0
        for f in sorted(cases_dir.glob("*/expect.json")):
            try:
                total += len(json.loads(f.read_text(encoding="utf-8")).get("checks", []))
            except (ValueError, OSError) as ex:
                problems.append(f"{f.name} 无法读取: {ex}")
        if readme.exists():
            m = re.search(r"gates-(\d+)%20checks", readme.read_text(encoding="utf-8"))
            if not m:
                problems.append("README 缺 gates-<N>%20checks 徽章 — 自测规模无法核对")
            elif int(m.group(1)) != total:
                problems.append(
                    f"README 徽章写 {m.group(1)} checks，expect.json 实际 {total} 条 — "
                    "用例增减后必须同步，否则首页数字是假的")
            readme_text = readme.read_text(encoding="utf-8")
            mm = re.search(r"^(\d+) checks, 0 unexpected", readme_text, re.M)
            if not mm:
                problems.append(
                    "README 缺「N checks, 0 unexpected」示例输出 — 声明被删或改写后"
                    "这条检查会静默跳过；示例输出与徽章是同一条数字的两种写法，都要在")
            elif int(mm.group(1)) != total:
                problems.append(
                    f"README 正文写 {mm.group(1)} checks，expect.json 实际 {total} 条 — "
                    "示例输出是复制粘贴来的，最容易忘改")
            # 目录树里的那句「N 个用例集 / N 条检查」：同一份数字的第三种写法，
            # 前三处都有人管、只有它漂了（154 条时它还写着 154，改成 194 时没跟上）。
            tm = re.search(r"（(\d+) 个用例集 / (\d+) 条检查）", readme_text)
            if not tm:
                problems.append(
                    "README 目录树缺「（N 个用例集 / N 条检查）」声明 — "
                    "声明没了这条检查就会静默跳过，而不是算作通过")
            else:
                n_cases_now = len(list(cases_dir.glob("*/expect.json")))
                if int(tm.group(1)) != n_cases_now or int(tm.group(2)) != total:
                    problems.append(
                        f"README 目录树写 {tm.group(1)} 个用例集 / {tm.group(2)} 条检查，"
                        f"实际 {n_cases_now} / {total} — 同一份数字有四种写法，都要同步")

            # SKILL.md 里的用例数以前无人校验，于是首页徽章早已是 154，SKILL.md 还写着
            # "89 条用例 / 25 个用例集"——按本 skill 自己的分类，这就是 F12：声明存在、
            # 机制缺失。README 有裁决者而 SKILL.md 没有，等于只给客人修门锁。
            if skill.exists():
                skill_text = skill.read_text(encoding="utf-8")
                sm = re.search(r"(\d+) 条(?:检查|用例)\s*/\s*(\d+) 个用例集", skill_text)
                if not sm:
                    problems.append(
                        "SKILL.md 缺「N 条检查 / N 个用例集」声明 — "
                        "删掉或改写后这条检查会静默跳过，用例增减时无人核对")
                else:
                    if int(sm.group(1)) != total:
                        problems.append(
                            f"SKILL.md 写 {sm.group(1)} 条检查，expect.json 实际 {total} 条 — "
                            "用例增减后 SKILL.md 也要同步")
                    n_cases = len(list(cases_dir.glob("*/expect.json")))
                    if int(sm.group(2)) != n_cases:
                        problems.append(
                            f"SKILL.md 写 {sm.group(2)} 个用例集，实际 {n_cases} 个 — 同上")

    # 6. 规模数字：脚本数、文档数、阶段目录数、gate 自动调用数。
    #    这几处在 1.2.0 之前连续漂了三次（脚本 20→21、用例 155→187→191→194、
    #    阶段 7→6），每次都是人肉同步。数字写错不会让程序崩，只会让读者
    #    按错误的心智模型估算成本——所以跟用例数一样必须有裁决者。
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        n_scripts = len(_under(py_files, scripts_dir)) + (1 if (root / "install.sh").exists() else 0)
        try:
            sys.path.insert(0, str(scripts_dir))
            import paths as _paths
            # gate 自动调用的裁决器 = 各阶段门禁脚本 ∪ {runtests.py}
            gate_called = {g for gs in _paths.GATE_OF.values() for g in gs} | {"runtests.py"}
        except Exception:
            gate_called = set()
        n_gate = len(gate_called)
        n_docs = len(_under(md_files, root / "references")) if (root / "references").is_dir() else 0
        # 模板数：本版删掉 human-cards.template.md 后，README 两处「13 个」原地不动，
        # 而 check_release 当时不数模板——数字漂了整整一个版本没人发现。数量类断言
        # 一律从目录读，不从人写的文字里读。
        n_templates = (len([p for p in _under(md_files, root / "assets")
                            if p.name.endswith(".template.md")])
                       if (root / "assets").is_dir() else 0)

        checks = [
            (readme, r"(\d+) 个脚本", n_scripts, "README 的脚本数"),
            (readme, r"(\d+) 个可复制模板", n_templates, "README 的模板数"),
            (readme, r"模板在 `assets/`（(\d+) 个）", n_templates, "README 门禁段的模板数"),
            (skill, r"(\d+) 个脚本里你只手敲", n_scripts, "SKILL.md 的脚本数"),
            (skill, r"其余 (\d+) 个是被 `gate` 自动调用", n_gate, "SKILL.md 的「gate 自动调用」数"),
            (skill, r"(\d+) 篇文档里没有", n_docs, "SKILL.md 的文档数"),
        ]
        for path, pattern, actual, label in checks:
            if not path.exists():
                continue
            m = re.search(pattern, path.read_text(encoding="utf-8"))
            if not m:
                problems.append(
                    f"{label}找不到扫描锚点（模式 {pattern}）— 声明被删或改写后"
                    "这条检查会静默跳过，而不是算作通过")
            elif int(m.group(1)) != actual:
                problems.append(
                    f"{label}写 {m.group(1)}，实际 {actual} — 增减后要同步，"
                    "读者按错误的数量估算成本")

    # 6b. 每份工件必须声明读者，而且声明要能兑现。
    #     「这份文档谁看」以前没人回答，于是 这一版之前 20 份工件里有 11 份没有任何读者：
    #     脚本不读、人也不看，AI 每轮照写。这批文件贵的不是磁盘，是它们让
    #     "这一轮到底交了什么"失去边界——写完的门禁全绿，却有一半文档从未被打开。
    #     所以读者的每一种取值都要绑一条可验证的兑现路径。
    if scripts_dir.is_dir():
        try:
            sys.path.insert(0, str(scripts_dir))
            import paths as _pmap  # noqa: PLC0415
            artifacts = set(_pmap.STAGE_OF)
            readers = dict(getattr(_pmap, "READER_OF", {}))
            legal = tuple(getattr(_pmap, "READERS", ()))
            layers = dict(getattr(_pmap, "LAYER_OF", {}))
            purposes = dict(getattr(_pmap, "PURPOSE_OF", {}))
            dir_of_layer = dict(getattr(_pmap, "DIR_OF_LAYER", {}))
            feedback_name = getattr(_pmap, "FEEDBACK_NAME", "feedback.md")
        except Exception:
            artifacts, readers, legal = set(), {}, ()
            layers, purposes, dir_of_layer, feedback_name = {}, {}, {}, ""
        if artifacts:
            for name in sorted(artifacts - set(readers)):
                problems.append(
                    f"工件 {name} 没声明读者 — 写进 paths.py 的 READER_OF"
                    f"（{'/'.join(legal) or 'machine/ai'}），"
                    "否则它就是你每轮无效、无人打开的那种文件")
            for name in sorted(set(readers) - artifacts):
                problems.append(f"READER_OF 里的 {name} 不在 STAGE_OF 中 — 读者表指向了不存在的工件")
            for name, who in sorted(readers.items()):
                if legal and who not in legal:
                    problems.append(f"{name} 的读者『{who}』不合法 — 只能是 {'/'.join(legal)}")
            # 层表与说明表的覆盖：缺 LAYER_OF 时 pair_of 返回 None，target() 会静默
            # 落回 `.trustee/<文件名>`——两级布局被破坏，而没有任何门禁报错；
            # 缺 PURPOSE_OF 会让视图第四节无声缺一格的说明。
            for name in sorted(artifacts - set(layers)):
                problems.append(
                    f"工件 {name} 没声明层 — 写进 paths.py 的 LAYER_OF；"
                    "缺了它会静默落到 .trustee/<文件名>，破坏「层/阶段」两级布局")
            for name in sorted(set(layers) - artifacts):
                problems.append(f"LAYER_OF 里的 {name} 不在 STAGE_OF 中 — 层表指向了不存在的工件")
            for name, layer in sorted(layers.items()):
                if layer not in dir_of_layer:
                    problems.append(
                        f"{name} 的层『{layer}』没有目录名 — DIR_OF_LAYER 里没有这个映射"
                        f"（只能是 {'/'.join(sorted(dir_of_layer)) or 'L0–L4/AS-IS/横切'}）")
            for name in sorted(artifacts - set(purposes)):
                problems.append(
                    f"工件 {name} 没有一句话说明 — 写进 paths.py 的 PURPOSE_OF；"
                    "loopctl view 的说明书会缺这一格")
            for name in sorted(set(purposes) - artifacts - {feedback_name}):
                problems.append(
                    f"PURPOSE_OF 里的 {name} 不在 STAGE_OF 中"
                    f"（根级文件 {feedback_name} 除外）— 说明表指向了不存在的工件")
            for name, desc in sorted(purposes.items()):
                if not str(desc).strip():
                    problems.append(f"{name} 的说明是空的 — 视图会出现一格空白说明")
            # machine 的兑现路径：真有一个**校验脚本**读它。这里只认 check_*.py 与
            # 几个裁决器——登记表、迁移器、状态机、启动器都不算：它们或只搬文件名，
            # 或只把内容写到磁盘，从不解读，拿它们当"读者"就是自欺（kickoff 写出
            # charter.md，charter.md 却从来没人回读）。唯一例外是 intake.md：
            # 它是启动器解析的输入，天然没有独立校验器。
            CHECKER_EXTRA = {"verify_evidence.py", "rollup_coverage.py", "replay_gate.py",
                             "runtests.py"}
            READ_EXEMPT = {"intake.md": "kickoff.py 解析条件表"}
            consumers = {}
            # 本文件自己也要排除：它的注释里举了工件名当例子，把自己算成"读者"
            # 就会让这条检查永远成立（charter.md 曾经因此漏判）。
            for py in _under(py_files, scripts_dir):
                if py.name == "check_release.py":
                    continue
                if not (py.name.startswith("check_") or py.name in CHECKER_EXTRA):
                    continue
                try:
                    consumers[py.name] = py.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
            for name, who in sorted(readers.items()):
                if who != "machine" or name in READ_EXEMPT:
                    continue
                if not any(name in t for t in consumers.values()):
                    problems.append(
                        f"{name} 声明读者是 machine，但没有校验脚本读它 — "
                        "要么给它一个 check_*.py，要么改成 ai 并写进 loopctl.STAGE_READS")
            # ai 的兑现路径：next 会点名。写在流程文档里不算——跨会话时 AI 只读 next。
            reads_block = ""
            lp = by_name.get("loopctl.py")
            if lp and lp.resolve().is_relative_to(scripts_dir.resolve()):
                m = re.search(r"^STAGE_READS = \{(.*?)^\}", lp.read_text(encoding="utf-8"),
                              re.S | re.M)
                reads_block = m.group(1) if m else ""
            for name, who in sorted(readers.items()):
                if who == "ai" and f'"{name}"' not in reads_block:
                    problems.append(
                        f"{name} 声明读者是 ai，但不在 loopctl.STAGE_READS 里 — "
                        "next 不会点名它，下一轮 AI 照样读不到")

    # 7. references 索引完整性：任何一篇 references 文档都必须被**某个索引**收录。
    #    这一版起索引是 DOC-MAP.md（表 A 阶段必读/按需 + 表 B 横切登记），SKILL.md
    #    只留四条导航——逐篇列举 28 篇会把入口撑成目录，而"手抄一份清单"本身就是
    #    漂移源：曾经重写布局节时删掉对 harness-survey.md 的唯一引用，它当场变孤儿。
    #    所以查的是「任一索引提到」，不是「SKILL.md 提到」；反向的漏登由第 12 条后备
    #    （那条比名字匹配强：它比对的是登记表与真实目录）。
    refs_dir = root / "references"
    if refs_dir.is_dir():
        index_text = "\n".join(
            p.read_text(encoding="utf-8")
            for p in (root / "SKILL.md", refs_dir / "DOC-MAP.md", refs_dir / "ARTIFACT-MAP.md")
            if p.exists())
        for md in _under(md_files, refs_dir):
            if md.name not in index_text:
                problems.append(
                    f"{md.relative_to(root)} 未被任何索引收录 — 它永远不会被加载，"
                    "等于不存在；补进 paths.py 的 CROSS_DOCS / GUIDE_OF 再重新生成")

    # 8. 文档里引用的仓库内路径必须真实存在。
    #    这条的写法完全由一次真实误报史决定——手写审计脚本报了 7 处"失效引用"，
    #    其中 5 处是审计工具自己的错。所以先列明**不算失效**的合法情形，再检查：
    #      · CHANGELOG：历史条目记录当时存在、后来删掉的文件，是保真不是 bug
    #      · 通配符 / 尖括号 / 花括号 / 省略号：模式或占位符，不是具体路径
    #      · 隐藏文件（assets/vale/.vale.ini）：Python 的 glob 默认不匹配点开头
    #        文件，用 glob 判断会把它误判成不存在——这里必须用 os.path.exists
    #      · 扩展名前缀重叠（cases.json vs cases.jsonl）：正则会贪婪吃到 cases.json
    #        就停下，于是"引用"了一个根本不存在的名字——用 (?![A-Za-z0-9]) 收口
    #      · 刻意示例路径：见 DOC_PATH_EXEMPT，豁免必须显式带理由，不靠模糊放过
    DOC_PATH_EXEMPT = {
        # SKILL.md 用它泛指"scripts 目录下的任意脚本"，不是对某个脚本的引用
        "scripts/x.py",
    }
    doc_pat = re.compile(
        r"((?:references/|assets/|scripts/|selftest/"
        r"|(?:references/)?(?:L0|L1|L2|L3|L4|AS-IS|crosscut|control|meta)/)"
        r"[A-Za-z0-9_\-./]*[A-Za-z0-9_\-]"
        r"\.(?:md|py|txt|json|jsonl|sh|ini|yml|toml|cfg))(?![A-Za-z0-9])")
    TRUSTEE_PREFIX = ".trustee/"
    skip_files = {"CHANGELOG.md"}
    # 扫描面不止 .md：CI 工作流（.github/workflows/gates.yml）与 install.sh 同样
    # 逐字写着脚本路径。资料按层分片后 selftest.py 搬进 scripts/dev/、check_release.py
    # 搬进 scripts/meta/，两处 YAML 没跟着改，CI 从此每次都在第一步报
    # "can't open file 'scripts/selftest.py'"——而本地全绿，谁也不会去看 Actions。
    # 路径引用不跟着搬，是这一版最高频的缺陷，所以扫描面按「会写路径的文件」定，
    # 而不是按「文档」定。
    scan_files = [p for p in all_files if p.suffix in (".md", ".yml", ".yaml", ".sh")]
    # 仓库里现有文档名：8c 逐条判「引用的文档名是否存在」。以前它在**每个被扫文档的
    # 循环里**重建一次集合，于是 223 个文档各扫一遍全树——这是慢 FS 上最大的那一项。
    existing_md = {p.name for p in md_files}
    if True:
        for md in scan_files:
            rel = md.relative_to(root).as_posix()
            # 排除条件必须对"根相对路径"成立：rel 形如 selftest/cases/x/SKILL.md，
            # 开头没有前导斜杠，所以不能用 "/selftest/cases/" in rel —— 那样永远
            # 匹配不到，负向用例里故意造的失效引用会被当成真缺陷报出来。
            if rel in skip_files or rel.startswith("selftest/cases/") or ".git/" in rel:
                continue
            try:
                text = md.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            seen_m: set[str] = set()
            for mm in doc_pat.finditer(text):
                m = mm.group(1)
                if m in seen_m:
                    continue
                seen_m.add(m)
                # `.trustee/` 下的路径是**运行时产物**，仓库里本来就没有：产物的
                # 层目录名（`L0/`、`crosscut/`）与 references 的层目录同名，正则
                # 一定会把它们当成本仓库路径。判据只能看它前面有没有 `.trustee/`。
                if text[max(0, mm.start() - len(TRUSTEE_PREFIX)):mm.start()] == TRUSTEE_PREFIX:
                    continue
                if m in DOC_PATH_EXEMPT or any(ch in m for ch in "*<>{}…"):
                    continue
                # 解析基准有三个：仓库根、引用它的那个文件所在目录（references 内部
                # 常用相对写法）、以及 references/（文档里写 `L1/spec.md` 时，
                # 真身在 references/<层>/ 下，而正文常写成相对 references/ 的短路径）。
                # 宁可多一个基准也不要误报——误报会让人学会忽略这条门禁。
                candidates = [root / m, md.parent / m]
                if m.split("/")[0] in {"L0", "L1", "L2", "L3", "L4", "AS-IS",
                                       "crosscut", "control", "meta"}:
                    candidates.append(root / "references" / m)
                if not any(os.path.exists(c) for c in candidates):
                    problems.append(
                        f"{rel} 引用了不存在的路径 {m} — 文档指向一个空位置，"
                        "按它操作的人会走进 404")

            # 8a. 相对链接（`../crosscut/x.md`、`./x.md`）按文档自己的目录解析。
            #     上面那条正则只认"以 references/ 开头"的写法，相对链接一条都匹配不到。
            #     目录按层重排时最容易漏的就是这一种：文件搬走了，正文里的相对路径
            #     不会自己跟着走，于是 1.4.0 里 5 条断链静默活了一整版。
            for m in sorted(set(re.findall(
                    r"`((?:\.{1,2}/)+[A-Za-z0-9_\-./]+\.(?:md|py|sh|txt|json|yml))`", text))):
                if not (md.parent / m).exists():
                    problems.append(
                        f"{rel} 引用了不存在的相对路径 {m} — 文件搬过层目录，"
                        "链接没跟着改；按它打开的人会走进 404")

            # 8b. 裸脚本名（不带 scripts/ 前缀）同样要存在。
            #     上面那条正则漏掉了所有"裸名字"引用：1.3.0 删掉 detect_platform.py 后，
            #     README 的示例输出与两篇阶段文档仍在教人跑它，而门禁一声不吭——
            #     因为 `detect_platform.py` 前面没有 `scripts/`，正则根本没匹配。
            #     只认 trustee 自己的脚本命名，避免把示例项目的 test_foo.py 当成缺失。
            for name in set(re.findall(
                    r"\b((?:check|detect)_[a-z0-9_]+|replay_gate|rollup_coverage|toolchain-probe|"
                    r"kickoff|loopctl|selftest|runtests|migrate_layout|agents_hook|paths|cli)\.py\b",
                    text)):
                if not _script_exists(script_names, name + ".py"):
                    problems.append(
                        f"{rel} 提到 {name}，但 scripts/ 下没有这个文件 — "
                        "删脚本时必须清理所有教人跑它的地方")

            # 8c. 裸文档名（不带 references/ 前缀）同样要存在。
            #     8 只看带目录前缀的路径，于是 `triage.md` 这类裸名字死了四次都没人发现：
            #     归桶表早就搬进 SKILL.md，三篇文档还在让人"见 triage.md 的沉淀步骤"。
            #     豁免必须点名：.trustee/ 产物（charter.md 等）不是 references 文档，
            #     Spec Kit 的 plan.md / tasks.md / requirements.md 是外部对照物，
            #     删除史里被提到的那几份是记录而非指引。
            try:
                sys.path.insert(0, str(scripts_dir))
                import paths as _pnames  # noqa: PLC0415
                STAGE_OF_NAMES = set(_pnames.STAGE_OF)
                PROJECT_SIDE_MD = {_pnames.FEEDBACK_NAME}
            except Exception:
                STAGE_OF_NAMES = set()
                PROJECT_SIDE_MD = set()
            doc_artifact_names = set(STAGE_OF_NAMES) | PROJECT_SIDE_MD
            DOC_NAME_EXEMPT = doc_artifact_names | {
                "plan.md", "tasks.md", "requirements.md",          # Spec Kit 三件套
                "human-cards.md", "diff-audit.md", "convergence-spec.md",  # 本版删除史
            }
            for name in set(re.findall(r"`([A-Za-z0-9_\-]+\.md)`", text)):
                if name in DOC_NAME_EXEMPT or name in existing_md:
                    continue
                problems.append(
                    f"{rel} 引用 `{name}`，但仓库里没有这个文档 — "
                    "文档被合并/删掉后，指向它的句子必须改成新位置或删掉")

    # 9. CLI 与文档的命令清单必须覆盖同一组子命令。
    #    SKILL.md 曾手抄一份 `init|next|status|gate|enter|rework|answer|amend|rule`，
    #    漏了 escalate 与 reset——按文档找命令的人会以为它们不存在，而"手抄一份清单"
    #    这个动作本身就是漂移源。argparse 是唯一权威，从代码读，不从文档读。
    # 同样按名字找：脚本按层分目录后 loopctl.py 在 scripts/control/，写死根路径会让
    # 整条第 9 项形同虚设——它不报错、也不检查，看起来一切正常。
    scripts_root = root / "scripts"
    # 没有 scripts/ 的夹具（负向用例里常见）不该被报"loopctl 失踪"——那不是它的缺陷。
    loopctl = by_name.get("loopctl.py")
    if loopctl is not None and not loopctl.resolve().is_relative_to(scripts_root.resolve()):
        loopctl = None
    if loopctl is None and scripts_root.is_dir():
        problems.append(
            "scripts 下找不到 loopctl.py — 第 9 项（命令清单覆盖）会形同虚设，"
            "文档漏掉子命令也不会有人报")
    elif loopctl is not None:
        subs = sorted(set(re.findall(r'add_parser\(\s*"([a-z][a-z\-]*)"',
                                     loopctl.read_text(encoding="utf-8"))))
        # SKILL.md 是速查表，loop-controller.md 是完整命令表——两处都必须能查到
        # 每个子命令。只校验其中一处，等于允许另一处悄悄漏项。
        # 按名字递归找，不写死 references/loop-controller.md：资料按层分目录后它搬到了
        # references/control/，写死的路径让这条守卫在 moved 之后静默跳过——门禁"看起来在跑"。
        ctrl_doc = by_name.get("loop-controller.md")
        if ctrl_doc is not None and not ctrl_doc.resolve().is_relative_to(
                (root / "references").resolve()):
            ctrl_doc = None
        if ctrl_doc is None:
            problems.append(
                "references 下找不到 loop-controller.md — 完整命令表失踪，"
                "子命令覆盖检查会静默跳过（这不是通过，是没人查）")
        for doc in (skill, ctrl_doc):
            if doc is None or not doc.exists():
                continue
            doc_text = doc.read_text(encoding="utf-8")
            missing = [s for s in subs if s not in doc_text]
            if missing:
                problems.append(
                    f"loopctl 的子命令 {', '.join(missing)} 没出现在 {doc.name} — "
                    "命令清单漏项等于告诉用户它不存在；改命令时同步更新命令表")

    # 9b. 脚本里写死的仓库路径必须存在。
    #     第 8 条只管文档 → 文件，脚本里的 `root / "references" / "loop-controller.md"`
    #     没人管。资料按层分目录后，本文件自己的第 9 项就指向了搬走前的
    #     `references/loop-controller.md`——它不报错，只是从此不再检查任何东西，
    #     而 CI 全绿。门禁"看起来在跑"比门禁没写更贵，所以脚本侧的路径也要有裁决者。
    SCRIPTS_PATH_EXEMPT = {
        # 运行时产物落 .trustee/，仓库里本来就没有
        "charter.md", "intake.md", "constraints.md", "change-log.md",
        "feedback.md", "requirements-checklist.md",
    }

    def _code_only(src: str) -> str:
        """去掉注释再匹配：注释里举反例（"这里以前写死 references/loop-controller.md"）
        会被当成真的写死路径，而注释又修不掉——只能不看注释。"""
        try:
            toks = tokenize.generate_tokens(io.StringIO(src).readline)
            return " ".join(t.string for t in toks if t.type != tokenize.COMMENT)
        except (tokenize.TokenError, IndentationError):
            return src

    for py in _under(py_files, root / "scripts"):
        try:
            src = _code_only(py.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        for d, name in sorted(set(re.findall(
                r'(?:SKILL_ROOT|ROOT|root)\s*/\s*"([A-Za-z0-9_.\-]+)"\s*/\s*"([A-Za-z0-9_.\-]+)"',
                src))):
            if name in SCRIPTS_PATH_EXEMPT or not (root / d).is_dir():
                continue
            if not (root / d / name).exists():
                problems.append(
                    f"{py.relative_to(root).as_posix()} 写死了 {d}/{name}，仓库里没有这个文件 — "
                    "这段逻辑会静默跳过（不报错、也不检查）；路径搬过家就按名字递归找")

    # 10. 文档里的「小节引用」必须指到真标题。
    #     路径校验管不到这一层：文件都在，只是 `SKILL.md「某某节」` 那个标题已经不叫
    #     这个名字了。SKILL.md 重写时改掉标题，agents_hook.py 注入每个项目
    #     AGENTS.md 的那句就指空了整整一个版本——而它恰好是"跨会话不丢失"的唯一常驻
    #     钩子。文件存在、内容正确、测试全绿，只是让人去翻一个不存在的章节。
    anchor_pat = re.compile(r"([A-Za-z0-9_./-]+\.md)\s*(?:中|里|的)?\s*「([^」]{2,40})」")
    heading_cache: dict[Path, list[str]] = {}

    def headings_of(path: Path) -> list[str]:
        if path not in heading_cache:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                lines = []
            heading_cache[path] = [ln.lstrip("#").strip() for ln in lines if ln.startswith("#")]
        return heading_cache[path]

    # 本文件自己讲规则时会引用章节名作例子（"某某节"），扫它只会自我误报。
    SELF_EXEMPT = {"scripts/meta/check_release.py"}
    for src in md_files + _under(py_files, root / "scripts"):
        rel = src.relative_to(root).as_posix()
        if rel in skip_files or rel in SELF_EXEMPT or rel.startswith("selftest/cases/"):
            continue
        try:
            text = src.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for target_name, section in set(anchor_pat.findall(text)):
            cands = [root / target_name, src.parent / target_name, root / "references" / target_name]
            target = next((c for c in cands if c.exists()), None)
            if target is None:
                continue  # 不存在由第 8 条报，这里不重复
            # 允许前缀匹配：文档常写短名（「命令从哪来」），标题带副题（「命令从哪来：…」）
            if not any(h.startswith(section) for h in headings_of(target)):
                problems.append(
                    f"{rel} 引用 {target_name}「{section}」，但该文件没有这个标题 — "
                    "按它去翻的人会找不到；改标题时必须全仓搜一遍引用（含注入到项目 AGENTS.md 的文案）")

    # 11. 自称"由脚本生成"的文档，必须真的能被重新生成且与脚本输出一致。
    #     ARTIFACT-MAP.md 开头写着「由 paths.py 直接生成，改了下一次会被覆盖」，
    #     而 paths.py 只往 stdout 打印——没有任何代码写过它。表当时是对的，靠人手工
    #     同步；下一次改 STAGE_OF 就会静默漂。声明与机制不符，是本 skill 自己的 F12。
    #     DOC-MAP.md（资料布局）同理：两张表都必须能被重新生成。
    paths_mod = None
    if (root / "scripts" / "paths.py").exists():
        sys.path.insert(0, str(root / "scripts"))
        try:
            import paths as paths_mod  # noqa: PLC0415
        except (ImportError, OSError) as exc:
            problems.append(f"scripts/paths.py 无法导入（{exc}）— "
                            "索引失去唯一来源，等于两张表重新回到手抄状态")

    map_doc = root / "references" / "ARTIFACT-MAP.md"
    if map_doc.exists() and paths_mod is not None:
        try:
            drift = paths_mod.artifact_map_table(map_doc) != paths_mod.index_table()
        except (OSError, IndexError) as exc:
            problems.append(f"references/ARTIFACT-MAP.md 无法核对（{exc}）— "
                            "标记块坏了等于这张表重新回到手抄状态")
            drift = False
        if drift:
            problems.append(
                "references/ARTIFACT-MAP.md 的总表与 paths.py 的四张表不一致 — "
                "跑 `python3 scripts/paths.py --write-artifact-map` 重新生成")

    ref_dir = root / "references"
    if ref_dir.is_dir() and paths_mod is not None:
        doc_map = ref_dir / "DOC-MAP.md"
        if not doc_map.exists():
            problems.append(
                "references/DOC-MAP.md 缺失 — 资料布局没有索引，「这个阶段读什么」"
                "只能靠记；跑 `python3 scripts/paths.py --write-doc-map` 生成")
        else:
            try:
                a_now, b_now, c_now = paths_mod.doc_map_tables(doc_map)
                a_new = paths_mod.stage_read_table()
                b_new = paths_mod.cross_doc_table()
                c_new = paths_mod.file_layer_table()
            except (OSError, IndexError) as exc:
                problems.append(f"references/DOC-MAP.md 无法核对（{exc}）— "
                                "标记块坏了，三张表重新回到手抄状态")
            else:
                if a_now != a_new or b_now != b_new or c_now != c_new:
                    problems.append(
                        "references/DOC-MAP.md 的表 A/B/C 与 paths.py 不一致 — "
                        "跑 `python3 scripts/paths.py --write-doc-map` 重新生成")

                # 表 C 是"按层查这一层有哪些东西"，所以一个路径只能占一行。
                # 生成器过去按登记次数摊行：一篇被两个阶段列为按需读的文档会出现两遍，
                # 而表与生成器始终一致，上面那条比对永远发现不了——重复行必须单独查。
                seen_paths: set[str] = set()
                dup: list[str] = []
                for line in c_new.splitlines():
                    cells = [c.strip() for c in line.strip().strip("|").split("|")]
                    if len(cells) != 4 or not cells[3].startswith("`"):
                        continue
                    where = cells[3].strip("`")
                    if where in seen_paths:
                        dup.append(where)
                    seen_paths.add(where)
                for where in sorted(set(dup)):
                    problems.append(
                        f"DOC-MAP 表 C 里 {where} 出现多次 — 一个路径只能一行；"
                        "同一篇文档被多个阶段列为按需读是正常的，表里仍只该有一条")

        # 12. 索引不落后于目录：references 下每篇文档都要登记。
        #     新写一篇文档时「记得更新索引」靠的是记性；索引一旦落后，按索引加载
        #     的人就永远读不到它——那篇文档等于没写。两个方向分开报，因为修法不同。
        # 索引与目录必须双向一致：漏登记、登记了却没文件、脚本躺错层、模板没主，
        # 一次全报。规则写在 paths.layer_dir_mismatch，这里只负责转成可修的句子。
        # 13. loop-controller.md 的「与门禁脚本的绑定」表 ↔ paths.GATE_OF 对拍。
        #     同一份门禁清单有两个读者：代码按 paths.GATE_OF 跑，AI 按文档表知道
        #     每道门该跑什么。两边漂了，文档表就成了一本过期的操作手册。
        script_stems = {n[:-3] for n in script_names if n.endswith(".py")}
        problems.extend(gate_table_parity(root, paths_mod, script_stems))

        # 14. 角色卡 ↔ loopctl.MODE_ROLES ↔ paths.ROLE_CARDS 三方对拍。
        #     角色卡是 multi 模式派给 subagent 的唯一职责来源；缺卡 / 缺小节 / 角色名漂移
        #     时派单只剩口头描述，独立性最强的执行模式反而最没有专业边界。
        problems.extend(role_card_parity(root, paths_mod, _loopctl_mode_roles(root)))

        try:
            for msg in paths_mod.layer_dir_mismatch():
                problems.append(f"{msg} — 目录即结构，图和实物对不上等于没图")
        except OSError:
            pass

    if not problems:
        return 0
    print(f"[RELEASE CHECK FAILED] {len(problems)} 项需修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
