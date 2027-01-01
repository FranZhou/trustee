#!/usr/bin/env python3
"""重放闸门：把『提案权』与『批准权』分离——AI 可改代码/回写文档，但能否转正由本闸门裁决。

依据：UIC + Capital One AI Lab (2026) 在 AppWorld / Terminal-Bench / τ²-Bench 上
对 383 个自我修复提案的裁决中，211 个（55%）属于『触发失败修好了，但原本正常的功能被破坏』。
没有独立重放闸门，这些回归会被写进长期记忆，成为之后所有任务的隐形前提。

用法:
  python3 replay_gate.py <baseline-log> <current-log> [--protected a,b,c]
                         [--allow-changed x,y] [--require-green]
                         [--format auto|xctest|swift-testing|pytest|go|cargo|jest|junit|tap|custom]
                         [--pattern <regex>]

判定:
  - 逐 test case 对比 baseline 与 current 的状态（passed / failed / 消失）
  - baseline PASS 的 case 在 current 变 FAIL 或消失 → 回归，否决
  - 若给 --protected，只对这些 case 做『受保护回放』（其余新增失败单独列出）
  - 若给 --allow-changed，这些 case 退出受保护范围并在输出里逐条列出；
    它们必须在 gwt.md 的 REG 块里登记过（loopctl 会替你传），不允许在命令行临时豁免
  - baseline 中 FAIL 且 current PASS → 记为修复，不算回归
  - baseline 中 FAIL 且 current FAIL → 记为「基线既有失败仍在」：不算本轮回归，
    但也不算全绿，必须在输出与证据里如实登记；靠删除 / 改名 / skip 让既有失败
    从日志里消失 → 否决（既有失败不是留给消掉的）
  - baseline PASS 但 current 被 skip → 单列为『证据缺口』，否决（跳过等于不再验证）
  - --require-green：当前不允许出现「不在基线既有失败中」的失败（新增用例挂红灯也不许）；
    基线既有失败是动手前就存在的债，不要求本轮顺带清零——逼人清零只会逼出删用例
  - 两侧都解析不到 case，或两边 case 交集为空 → 报错退出（拒绝在无可比证据时放行）

已知盲点（无法从日志发现，必须靠人）:
  - 断言被改松：用例名不变、状态从 FAIL 变 PASS，日志看起来是"修复"。
    闸门只能看到"这条现在还过"，看不到"它的断言变弱了"。防这一点的位置在
    diff 审计（IMPLEMENT 的改动边界）+ review 证据，不在本闸门。

设计原则:
  - 批准权不交给提案者：脚本只看两份真实测试日志，不看 AI 的自述。
  - 结果导向：不评 AI 走了什么路径、改了哪些文件，只看受保护行为是否保持。
  - 静默即通过。
  - 平台无关：解析器按格式注册，不绑定任何单一测试框架；认不出格式就明确报错，
    绝不静默放行（放行等于把 55% 回归放进来）。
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

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# ---------------------------------------------------------------------------
# 解析器注册表：每种格式一个纯函数，输入全文，输出 {case_name: PASS|FAIL|SKIP}
# 约定：只收录该格式特有的行，不做激进猜测；认不出返回空 dict 交给下一个。
# ---------------------------------------------------------------------------


def _norm(status: str) -> str:
    s = status.strip().lower()
    if s in ("passed", "pass", "ok", "success", "true"):
        return "PASS"
    if s in ("skipped", "skip", "ignored", "pending", "todo"):
        return "SKIP"
    return "FAIL"


def parse_xctest(text: str) -> dict:
    """XCTest: Test Case '-[Module.Class testName]' passed (0.001 seconds)."""
    out = {}
    for m in re.finditer(r"Test Case '-\[([^\]]+)\]' (passed|failed|skipped)", text):
        raw = m.group(1).strip()
        # '-[Class testFoo]' 里最后一段才是方法名；类名可能带模块前缀
        name = raw.split()[-1] if " " in raw else raw
        out[name] = _norm(m.group(2))
    return out


def parse_swift_testing(text: str) -> dict:
    """Swift Testing: ✔ Test foo() passed after 0.001 seconds / ✘ Test foo() ..."""
    out = {}
    for m in re.finditer(
        r"(?m)^\s*(✔|✘)\s+Test\s+(.+?)(?:\s+(?:passed|failed|recorded|skipped)\b.*)?$", text
    ):
        name = re.sub(r"\s*\(\)$", "", m.group(2).strip())
        if not name:
            continue
        out[name] = "PASS" if m.group(1) == "✔" else "FAIL"
    return out


def parse_pytest(text: str) -> dict:
    r"""pytest -v: tests/test_a.py::test_x PASSED   [ 50%]  /  ::TestCls::test_m FAILED

    parametrize 的 id 可以带空格（`test_split_text[💩 - ] PASSED`）：旧正则用
    `\S+::[^\s]+`，整行解析不到——rich 的 956 条 PASSED 里有 65 条因此被静默漏掉。
    改为非贪婪吃下整段 nodeid，再用行尾（可选进度百分比）锚定状态词。
    """
    out = {}
    pat = re.compile(
        r"(?m)^\s*(\S+?::.+?)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)"
        r"(?=\s*(?:\(.*\))?\s*(?:\[\s*\d+%\]\s*)?$)"
    )
    for m in pat.finditer(text):
        status = m.group(2)
        if status in ("XFAIL", "SKIPPED"):
            out[m.group(1)] = "SKIP"
        elif status == "XPASS":
            out[m.group(1)] = "PASS"
        else:
            out[m.group(1)] = _norm(status)
    return out


def parse_go(text: str) -> dict:
    """go test -v: --- PASS: TestAdd (0.00s)  /  --- FAIL: TestSub  /  缩进子测试同样收"""
    out = {}
    for m in re.finditer(r"(?m)^\s*---\s+(PASS|FAIL|SKIP):\s+(\S+)", text):
        out[m.group(2)] = _norm(m.group(1))
    return out


def parse_cargo(text: str) -> dict:
    """cargo test: test tests::add ... ok  /  test tests::sub ... FAILED  /  ... ignored"""
    out = {}
    for m in re.finditer(r"(?m)^test\s+(\S+)\s+\.\.\.\s+(ok|FAILED|ignored)\b", text):
        out[m.group(1)] = _norm(m.group(2))
    return out


def parse_jest(text: str) -> dict:
    """Jest / Vitest / node --test spec 报告: ✓ name (5 ms) / ✗ name / × name

    node --test 的 spec 报告输出 `✔ merge touching intervals (4.999125ms)`：
    时长是小数且紧贴 ms（Node 20/22 默认报告器），旧正则只认 `(5 ms)`，于是
    括号时长被当成 case 名的一部分——两次运行的时长不同，同一用例在基线与
    当前日志里变成两个名字，回归裁决必然误报「旧用例消失」。这里认小数时长，
    并跳过失败汇总标题 `✖ failing tests:`（它不是一条用例）。
    """
    out = {}
    pat = re.compile(
        r"(?m)^\s*([✓✔✗✘✖×])\s+(.+?)\s*(?:\([\d.]+\s*m?s\))?\s*$"
    )
    for m in pat.finditer(text):
        name = m.group(2).strip()
        # 汇总行形如 "5 tests passed"、"1 test failed"、失败清单标题 "✖ failing tests:"
        if re.match(r"^\d+\s+tests?\b", name) or name.endswith(":"):
            continue
        out[name] = "PASS" if m.group(1) in "✓✔" else "FAIL"
    return out


def parse_junit(text: str) -> dict:
    """JUnit XML: <testcase name="x" classname="c"><failure/></testcase>"""
    if "<testcase" not in text:
        return {}
    out = {}
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        # 截断或带命名空间的 XML 也尽量捞：退化为正则
        for m in re.finditer(
            r'<testcase\b[^>]*name="([^"]+)"[^>]*?(/>|>(.*?)</testcase>)', text, re.S
        ):
            body = m.group(3) or ""
            name = m.group(1)
            if "<failure" in body or "<error" in body:
                out[name] = "FAIL"
            elif "<skipped" in body:
                out[name] = "SKIP"
            else:
                out[name] = "PASS"
        return out
    for tc in root.iter():
        if not tc.tag.endswith("testcase"):
            continue
        name = tc.get("name") or tc.get("classname") or "?"
        tags = [c.tag.split("}")[-1] for c in list(tc)]
        if "failure" in tags or "error" in tags:
            out[name] = "FAIL"
        elif "skipped" in tags:
            out[name] = "SKIP"
        else:
            out[name] = "PASS"
    return out


def parse_unittest(text: str) -> dict:
    """标准库 unittest -v: `test_a (tests.test_x.TestX.test_a) ... ok`
    结果可能是 ok / FAIL / ERROR / skipped '...' / expected failure。

    两种行格式都得认：3.11 起括号里是**完整限定名**（含方法名），3.9/3.10 只到类
    （`test_a (tests.test_x.TestX)`）。只取括号里的串当 key 的话，同一个类的所有
    用例在 3.9 上塌成一个键——`Ran 5 tests` 会被解析成 1 个 case，基线里删掉一个
    测试也看不出来。所以括号里没有方法名时补上 group(1)。

    用例带 docstring 时 unittest 会把 docstring 另起一行、`... ok` 落在下一行：
        test_x (tests.mod.Cls.test_x)
        一行说明 ... ok
    必须按行回看下一行，否则带 docstring 的用例会被静默漏计。
    """
    out: dict[str, str] = {}
    lines = text.splitlines()
    head = re.compile(r"^(test\w*)\s+\(([\w.]+)\)(.*)$")
    tail = re.compile(
        r"\.\.\.\s*(ok|FAIL|ERROR|skipped\b.*|expected failure|unexpected success)\s*$")
    for i, ln in enumerate(lines):
        m = head.match(ln)
        if not m:
            continue
        method, qual, rest = m.groups()
        raw = None
        if "..." in rest:
            ms = tail.search(rest)
            raw = ms.group(1) if ms else None
        elif i + 1 < len(lines) and "..." in lines[i + 1]:
            ms = tail.search(lines[i + 1])
            raw = ms.group(1) if ms else None
        if raw is None:
            continue
        name = qual if qual.endswith("." + method) else f"{qual}.{method}"
        if raw in ("ok", "expected failure"):
            out[name] = "PASS"
        elif raw.startswith("skipped"):
            out[name] = "SKIP"
        else:
            out[name] = "FAIL"
    return out


def parse_tap(text: str) -> dict:
    """TAP: ok 1 - name  /  not ok 2 - name"""
    out = {}
    for m in re.finditer(r"(?m)^\s*(not ok|ok)\s+\d+\s*(?:-\s*)?(.+?)\s*$", text):
        out[m.group(2)] = "PASS" if m.group(1) == "ok" else "FAIL"
    return out


# 顺序即自动识别优先级：先特定格式，后通用符号格式（jest 的 ✓ 容易和别的撞，放后）
PARSERS = [
    ("xctest", parse_xctest),
    ("swift-testing", parse_swift_testing),
    ("pytest", parse_pytest),
    ("go", parse_go),
    ("cargo", parse_cargo),
    ("junit", parse_junit),
    ("jest", parse_jest),
    ("unittest", parse_unittest),
    ("tap", parse_tap),
]
PARSER_MAP = dict(PARSERS)
FORMAT_NAMES = [n for n, _ in PARSERS] + ["custom"]


def detect_cases(text: str, fmt: str, pattern: str | None) -> tuple[dict, str]:
    """返回 (cases, 实际使用的格式名)。fmt=auto 时逐个试。"""
    if pattern:
        return _parse_custom(text, pattern), "custom"
    if fmt != "auto":
        fn = PARSER_MAP.get(fmt)
        return (fn(text) if fn else {}), fmt
    for name, fn in PARSERS:
        got = fn(text)
        if got:
            return got, name
    return {}, "auto"


def _parse_custom(text: str, pattern: str) -> dict:
    """自定义正则：必须含 (?P<name>...) 与 (?P<status>...)。"""
    try:
        rx = re.compile(pattern, re.M)
    except re.error as ex:
        print(f"[ERROR] --pattern 不是合法正则: {ex}")
        return {}
    if "name" not in rx.groupindex or "status" not in rx.groupindex:
        print("[ERROR] --pattern 必须含命名组 (?P<name>...) 与 (?P<status>...)")
        return {}
    out = {}
    for m in rx.finditer(text):
        out[m.group("name").strip()] = _norm(m.group("status"))
    return out


def unparsable(path: Path) -> int:
    print("[ERROR] 未解析到任何 test case — 拒绝在无可比证据时放行")
    print("        这不是'没有回归'，而是'无法判断'。")
    print(f"        文件：{path}")
    print(f"        可用格式：{', '.join(FORMAT_NAMES)}")
    print("        框架不在列表里时，用自定义正则补充匹配：")
    print("          --pattern '(?P<name>[\\w.:/\\\\-]+)\\s+(?P<status>PASS|FAIL)'")
    return 2


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 2:
        print("用法: python3 replay_gate.py <baseline-log> <current-log> [--protected a,b,c] "
              "[--allow-changed x,y] [--require-green] "
              "[--format auto|" + "|".join(FORMAT_NAMES) + "] [--pattern <regex>]")
        return 2
    base, cur = Path(args[0]), Path(args[1])
    if not base.exists() or not cur.exists():
        print(f"[ERROR] 日志不存在: {base} / {cur}")
        return 2

    fmt = "auto"
    if "--format" in args:
        idx = args.index("--format")
        if idx + 1 < len(args):
            fmt = args[idx + 1]
            if fmt not in FORMAT_NAMES:
                print(f"[ERROR] 未知格式 {fmt}；可用: {', '.join(FORMAT_NAMES)}")
                return 2

    pattern = None
    if "--pattern" in args:
        idx = args.index("--pattern")
        if idx + 1 < len(args):
            pattern = args[idx + 1]

    before, fmt_a = detect_cases(base.read_text(encoding="utf-8", errors="ignore"), fmt, pattern)
    after, fmt_b = detect_cases(cur.read_text(encoding="utf-8", errors="ignore"), fmt, pattern)
    if not before:
        return unparsable(base)
    if not after:
        return unparsable(cur)

    # 交集为空 = 两份日志不是同一套用例（或格式识别不一致），此时"全部消失"是假象
    if not (set(before) & set(after)):
        print("[ERROR] 两份日志的 case 名零交集 — 无法区分回归与格式不匹配，拒绝放行")
        print(f"        基线 {len(before)} 个（格式 {fmt_a}），当前 {len(after)} 个（格式 {fmt_b}）")
        print(f"        基线示例: {', '.join(sorted(before)[:3])}")
        print(f"        当前示例: {', '.join(sorted(after)[:3])}")
        return 2

    protected: set[str] | None = None
    if "--protected" in args:
        idx = args.index("--protected")
        if idx + 1 < len(args):
            protected = {c.strip() for c in args[idx + 1].split(",") if c.strip()}

    # --allow-changed：登记为"按新规则应当改变"的基线用例。
    # 没有这个出口时，规格与基线真的冲突（封顶 30% vs 免单 100%）就只有两条路：
    # 偷偷改基线测试（篡改），或永远过不了门禁。登记位在 gwt.md 的 REG 块里，
    # loopctl 从那里读出来传进来——所以它不可能是一次附带夹带，必须写进验收契约。
    allowed: set[str] = set()
    if "--allow-changed" in args:
        idx = args.index("--allow-changed")
        if idx + 1 < len(args):
            allowed = {c.strip() for c in args[idx + 1].split(",") if c.strip()}
    unknown = sorted(c for c in allowed if c not in before)
    if unknown:
        print(f"[ERROR] --allow-changed 里的 case 不在基线中: {', '.join(unknown)}")
        print("        登记一个不存在的用例，等于把豁免额度留给以后随手用。")
        return 2

    require_green = "--require-green" in args

    regressions: list[str] = []
    fixes: list[str] = []
    newfails: list[str] = []
    skipped: list[str] = []
    removed_known: list[str] = []
    hidden_known: list[str] = []

    # 基线里本来就失败的 case：它们是动手前就存在的事实，不是本轮引入的问题。
    known_red = {n for n, st in before.items() if st == "FAIL"}
    for name in sorted(known_red - allowed):
        now = after.get(name)
        if now is None:
            removed_known.append(
                f"{name}: 基线既有失败用例在当前日志里消失（被删除、改名或未执行）")
        elif now == "SKIP":
            hidden_known.append(f"{name}: 基线既有失败用例当前被跳过 — 跳过不算修复")

    scope = (protected if protected is not None else set(before)) - allowed
    for name in sorted(scope):
        was = before.get(name)
        now = after.get(name)
        if was == "PASS" and now == "SKIP":
            skipped.append(name)
        elif was == "PASS" and now == "FAIL":
            regressions.append(f"{name}: 基线 PASS → 当前 FAIL（用例还在，跑挂了）")
        elif was == "PASS" and now is None:
            regressions.append(f"{name}: 基线 PASS → 当前日志里没有这条（被删除、改名或未执行）")
        elif was == "FAIL" and now == "PASS":
            fixes.append(name)

    for name in sorted(set(after) - set(before)):
        if after[name] == "FAIL":
            newfails.append(name)

    # --require-green：不只是"没破坏旧的"，还要"相对基线不新增失败"。
    # 基线既有失败（known_red）不要求本轮清零：存量债务是现状，逼清零只会逼出删用例。
    # 但基线之外出现的任何失败——新增用例挂红灯、原通过项变红——都不算实现完成。
    all_fails = sorted(n for n, st in after.items() if st == "FAIL")
    known_still_red = sorted(n for n in all_fails if n in known_red)
    new_fails = sorted(n for n in all_fails if n not in known_red)
    if require_green and new_fails and not regressions:
        print(f"[REPLAY GATE: 否决] 当前有 {len(new_fails)} 个新增失败用例（不在基线既有失败中）:")
        for i, n in enumerate(new_fails, 1):
            print(f"  {i}. {n}")
        if known_still_red:
            print(f"        注：基线既有失败另有 {len(known_still_red)} 项仍在，不属本轮新增")
        print("        实现完成的标准是「现有通过项零回归且不新增失败」。")
        return 1

    if regressions:
        print(f"[REPLAY GATE: 否决] {len(regressions)}/{len(scope)} 个受保护行为被破坏:")
        for i, r in enumerate(regressions, 1):
            print(f"  {i}. {r}")
        if skipped:
            print(f"  另有 {len(skipped)} 项基线通过、当前被跳过（等于不再验证）：{', '.join(skipped)}")
        if fixes:
            print(f"  附带修复 {len(fixes)} 项：{', '.join(fixes)} — 但不足以抵销回归")
        if newfails:
            print(f"  另新增失败 {len(newfails)} 项：{', '.join(newfails)}")
        if known_still_red:
            print(f"  另基线既有失败 {len(known_still_red)} 项仍在（不计入受保护范围）")
        return 1

    if skipped:
        print(f"[REPLAY GATE: 否决] {len(skipped)}/{len(scope)} 项基线通过、当前被跳过 — 跳过等于不再验证:")
        for i, r in enumerate(skipped, 1):
            print(f"  {i}. {r}")
        print("  确属环境不可用时，须在证据里登记为 manual 并说明缺口，不能算 auto 通过。")
        return 1

    broken_known = removed_known + hidden_known
    if broken_known:
        print(f"[REPLAY GATE: 否决] 基线既有失败 {len(known_red)} 项里 {len(broken_known)} 项靠消失/跳过被「处理」了:")
        for i, r in enumerate(broken_known, 1):
            print(f"  {i}. {r}")
        print("  既有失败留在基线里是事实：修好了应是 FAIL → PASS；本轮不修就保持 FAIL 并如实登记。")
        return 1

    print(f"[REPLAY GATE: 通过] 受保护行为 {len(scope)} 项无回归（格式 {fmt_a}）"
          + (f"，修复 {len(fixes)} 项" if fixes else ""))
    # 基线既有失败仍在：不算本轮回归，但也绝不能当作「全绿」交给下游。
    if known_still_red:
        print(f"  基线既有失败 {len(known_still_red)} 项仍在（不算本轮回归，但也不是全绿；"
              "须在证据里如实登记，不得写成 0 failed）:")
        for i, n in enumerate(known_still_red, 1):
            print(f"    {i}. {n}")
    # 登记过的变更必须打在输出里，不能静默少算：读者要能一眼看出
    # "这次放行是从哪几个旧行为上松的手"。
    if allowed:
        print(f"  已登记变更 {len(allowed)} 项（不计入受保护范围，须在 gwt.md 的 REG 块可查）:")
        for i, n in enumerate(sorted(allowed), 1):
            now = after.get(n, "缺失")
            print(f"    {i}. {n} — 当前 {now}")
    if newfails:
        print(f"  注意：{len(newfails)} 个新增 case 失败（非受保护）：{', '.join(newfails)}")
    return 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
