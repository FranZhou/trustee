#!/usr/bin/env python3
"""命令契约探针：验证五槽位命令真的能跑，并给出去问用户什么。

设计转变（v1.3.0）:
  1.8–1.9 的做法是「识别平台 → 加载该平台的适配包 → 抄命令」。它把平台知识写进
  skill（7 个包、32KB），代价有三层：
    - 用户没提平台时会被塞一套默认命令，而那些命令未必能在他机器上跑；
    - 加一个平台要改四处（新包 + 两处注册 + 解析器 + 用例），没人愿意加；
    - 最要命的是「识别对了 ≠ 命令能跑」——适配包里的命令来自别人的机器。

  本版把平台知识整个拿掉，只留一个确定性动作：**执行**。
  命令从哪来只有三条路，且都不需要 skill 认识平台：
    1. 已有契约（用户写的、或口述后写下的）——最可信；
    2. 用户口述，AI 转写进契约；
    3. 用户不答，AI 自己探索（读构建文件、试命令），写进契约并标注来源。
  探针不猜平台、不提供默认命令，只回答一个问题：
  **这份契约里的命令，现在这台机器上跑得通吗？**

  契约分两级，不是一个文件：
    项目级  项目根 `AGENTS.md` 的「命令契约」段。跨会话、跨工具——别的 agent 起手
            也要 build/test，所以它属于项目，不随本轮结束而失效。项目自己维护，
            本 skill **只读不写**。
    本轮级  `.trustee/crosscut/CHARTER/commands.md`。本次开发自己的取值：临时加的
            `--run-tests`、换过的 scheme、只在这台机器上成立的参数。skill 产出，我们写。
  逐槽位合并，本轮覆盖项目。「产物只落一个家」约束的是**写入**；读取要看全两处——
  否则一次临时取值会顶掉项目长期事实，或者反过来没人记得本轮改过什么。

用法:
  python3 toolchain-probe.py [--root .] [--json] [--emit-contract] [--write]
                             [--no-smoke] [--timeout N]

  --emit-contract  没有契约时打印待填模板 + 三个必答问题（直接拿去问用户）；
                   已有契约时原样回显并附实测状态。（旧名 --emit-agents 仍可用）
  --write          把待填模板写到 `.trustee/crosscut/CHARTER/commands.md`（仅当文件不存在）。
                   写完仍是「未配置」，要走 CHARTER 门禁还得把命令填进去。

状态:
  AVAILABLE   实测跑通
  DEGRADED    跑通但不能作为裁决依据（如 test 产出 0 个可解析用例）
  UNAVAILABLE 跑不通 / 未配置

退出码:
  0  契约完整（test 可执行）
  1  有契约但 test 跑不通 —— CHARTER 不放行
  2  没有契约 —— 绿地放行，但必须先问用户或先补测试

探针只读，不改系统设置；唯一的写盘动作是显式的 --write 建模板。
"""

from __future__ import annotations
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]
import paths  # noqa: E402

SLOT_ORDER = ["build", "test", "test-log", "lint", "coverage"]
# 只有这几个槽位真正参与裁决。build 用来确认工程能起来，lint/coverage 缺省只登记缺口。
REQUIRED = ("test",)
# 是否实测。--no-smoke 是超大测试套件的逃生口：关掉后 AVAILABLE 只代表
# 「命令拼得出来」，不代表跑得通——必须自知。
SMOKE = True
SMOKE_TIMEOUT = 180

QUESTIONS = [
    "这个项目怎么构建？",
    "测试怎么跑？给完整命令（带参数）。",
    "测试结果怎么看到逐条用例？（多数框架不用单独配，跑测试就够了）",
]

CONTRACT_HEADER = "## 命令契约"

# 偏离小节的名字与解析都住在 runtests.py：读契约的地方只有它，改名字只该改一处。
try:
    from runtests import DIVERGENCE_HEADER, LEVEL_PROJECT, LEVEL_RUN
except Exception:                       # 单文件拷出来跑时不该炸
    DIVERGENCE_HEADER, LEVEL_PROJECT, LEVEL_RUN = "与 PROJECT 的偏离", "PROJECT", "RUN"


def run(cmd: str, root: Path, timeout: int) -> tuple[int, str]:
    try:
        r = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True, text=True,
                           timeout=timeout, cwd=str(root))
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as ex:
        return 124, str(ex)


def count_cases(output: str) -> tuple[int, str]:
    """用 replay_gate 自己的解析器数用例——口径必须与裁决端一致。"""
    try:
        from replay_gate import detect_cases
        cases, fmt = detect_cases(output, "auto", None)
        return len(cases), fmt
    except Exception:
        return 0, "unknown"


def slot(cmd: str, status: str, note: str = "") -> dict:
    return {"command": cmd, "status": status, "note": note}


def read_contract(root: Path, repo: str = ".") -> dict[str, tuple[str, str]]:
    """取五槽位命令，连同来源级别（本轮 / 项目）。解析器与 runtests.py 共用。

    逐槽位合并而不是整份文件二选一：本轮往往只覆盖一两个槽位（临时加个
    `--run-tests`、换一次 scheme），其余仍是项目长期事实。整份覆盖会让「这次只改
    test」顺带抹掉项目级的 build/lint，而没人会注意到。

    repo 是端仓路径（相对需求根）：`.` 单仓取顶层槽位；多仓取 `## 仓库：<repo>`
    那一节的槽位与该仓 AGENTS.md。
    """
    try:
        from runtests import contract_command
    except Exception:
        return {}
    out: dict[str, tuple[str, str]] = {}
    for name in SLOT_ORDER:
        cmd, level = contract_command(root, name, repo)
        if cmd:
            out[name] = (cmd, level)
    return out


def repo_list(root: Path) -> list[str]:
    """要实测哪些端仓：commands.md 里声明的仓节；有顶层槽位就含 "."。"""
    try:
        from runtests import _repo_sections, _parse_slot
    except Exception:
        return ["."]
    doc = paths.target(paths.COMMANDS_NAME, root)
    if not doc.is_file():
        return ["."]
    top, sections = _repo_sections(doc.read_text(encoding="utf-8", errors="ignore"))
    repos = [r for r in sections if r != "."]
    has_top = any(_parse_slot(top, slot) for slot in SLOT_ORDER)
    if has_top or not repos:
        repos.insert(0, ".")
    return repos


def evaluate(root: Path, contract: dict[str, tuple[str, str]], smoke: bool = True,
             timeout: int = SMOKE_TIMEOUT) -> dict[str, dict]:
    """逐槽位实测。没有命令 = UNAVAILABLE，命令跑不通 = UNAVAILABLE + 首行原因。

    note 一律以来源级别开头（`本轮｜` / `项目｜`）：一份契约里混着两级取值时，
    "这条命令是这次临时改的还是项目一直如此的"必须一眼看得出，否则下次有人把它
    抄进 AGENTS.md，临时参数就变成了长期契约。
    """
    result: dict[str, dict] = {}
    for name in SLOT_ORDER:
        cmd, level = contract.get(name, ("", ""))
        cmd = (cmd or "").strip()
        if not cmd:
            result[name] = slot("", "UNAVAILABLE", "两级契约里都没配置")
            continue
        if not smoke:
            result[name] = slot(cmd, "AVAILABLE", f"{level}｜未实测（--no-smoke）")
            continue

        rc, out = run(cmd, root, timeout)
        n, fmt = count_cases(out)
        if name == "test-log":
            # 这个槽位的唯一职责是产出可解析的逐 case 日志。跑通但解析不出，
            # 在闸门眼里等于没有——DEGRADED 而不是 AVAILABLE。
            if rc == 0 and n:
                result[name] = slot(cmd, "AVAILABLE", f"{level}｜已实测：{n} 个 case（{fmt}）")
            elif rc == 0:
                result[name] = slot(cmd, "DEGRADED",
                                    f"{level}｜跑通但没有可解析的逐 case 行；闸门读不到结果")
            else:
                result[name] = slot(cmd, "UNAVAILABLE", f"{level}｜{_first_line(out, rc)}")
            continue

        if rc == 0 and not n and name == "test":
            # 0 个用例不是「能自动验收」：SURVEY 的基线为空，replay_gate 没有受保护行为
            # 可比，项目会在 IMPLEMENT/VERIFY 被判死——与 test-log 解析不出同性质，
            # 提前在 CHARTER 判 DEGRADED，不让它拖到最后变成一条「格式不认」的误报。
            result[name] = slot(cmd, "DEGRADED", f"{level}｜跑通但解析出 0 个用例；"
                                "基线为空，replay_gate 没有可保护的行为可比")
        elif rc == 0 and not n:
            result[name] = slot(cmd, "AVAILABLE", f"{level}｜已实测：运行成功")
        elif n:
            # CHARTER 问的是「能不能自动验收」，不是「现在是否全绿」。
            # 红着的基线同样有意义（改完还是这些红），所以只要能解析出用例就算可用。
            result[name] = slot(
                cmd, "AVAILABLE",
                f"{level}｜已实测：{n} 个 case（{fmt}）"
                + ("" if rc == 0 else f"，当前 exit {rc}（有失败用例）"))
        else:
            result[name] = slot(cmd, "UNAVAILABLE", f"{level}｜{_first_line(out, rc)}")

    # test 跑通但解析出 0 行，不等于「基线为空」：逐 case 日志可能本来就由 test-log
    # 槽位产出（常见契约：test 用 `pytest -q` 只打汇总，test-log 用 `pytest -v`）。
    # 基线来自 test-log，这种契约能跑完全程——只有在 test / test-log 都拿不出用例时
    # 才算「没有任何可保护行为」，判 DEGRADED。否则它会把一类合法契约误杀在 CHARTER。
    t = result.get("test") or {}
    tl = result.get("test-log") or {}
    if (t.get("status") == "DEGRADED" and "0 个用例" in t.get("note", "")
            and tl.get("status") == "AVAILABLE"):
        level = t.get("note", "").split("｜")[0]
        detail = tl.get("note", "").split("｜")[-1]
        result["test"] = slot(t.get("command", ""), "AVAILABLE",
                              f"{level}｜跑通但输出无可解析用例；逐 case 由 test-log 产出（{detail}）")
    return result


def _first_line(output: str, rc: int) -> str:
    head = " | ".join([ln for ln in (output or "").splitlines() if ln.strip()][:2])
    return f"exit {rc}：{head[:180]}" if head else f"exit {rc}，无输出"


def capabilities() -> list:
    """与平台无关的本机能力，供 SURVEY 勘察证据用。"""
    rows = []
    for tool in ("rg", "grep"):
        found = shutil.which(tool)
        rows.append({
            "capability": f"搜索工具 {tool}",
            "status": "AVAILABLE" if found else "UNAVAILABLE",
            "detail": found or "未安装：勘察证据里不要写该命令，改用另一个",
        })
    for tool, purpose, cmd in (
        ("vale", "文档词表检查（INCOSE R7/R8/R9）", "vale --config=assets/vale/.vale.ini spec.md"),
        ("oft", "OpenFastTrace 严格追溯（revision/predated/outdated）", "oft trace doc src"),
    ):
        found = shutil.which(tool)
        rows.append({
            "capability": f"外部工具·{tool}",
            "status": "AVAILABLE" if found else "UNAVAILABLE",
            "detail": purpose + (f"｜{found}" if found else "｜未安装，降级为脚本自带规则"),
            "command": cmd,
        })
    return rows


def emit_template(to: list[str] | None = None) -> list[str]:
    """没有契约时：给一份待填模板 + 三个问题。这是「问用户」的载体。

    返回行列表而不是直接 print：`--write` 要用同一份文本落盘，两处各拼一遍
    就会漂——模板里少一个槽位，填出来的契约就永远过不了门禁。
    """
    out = to if to is not None else []
    out.append(f"<!-- trustee: contract template generated={date.today().isoformat()} -->")
    out.append(CONTRACT_HEADER + "\n")
    out.append("> 契约分两级：`PROJECT` 在 `AGENTS.md` 的「命令契约」段（项目自己维护，")
    out.append("> 本 skill 只读不写），`RUN` 在本文件（本次开发的取值）。读取逐槽位合并，")
    out.append("> `RUN` 优先——所以**只写这次要改的槽位**，把 `PROJECT` 的五槽位抄一遍就会漂。\n")
    out.append("> 多仓工作区（一个需求根下有 server/、app/ 等端仓）：每个端仓起一节")
    out.append("> `## 仓库：server/`，节内仍是同样的五槽位；顶层槽位只给需求根自身就是")
    out.append("> 仓库的单仓情形（`.`）。命令在该端仓目录里执行。\n")
    for name in SLOT_ORDER:
        mark = "  ← 必须填" if name in REQUIRED else ""
        out.append(f"- {name}：未配置{mark}")
    out.append("")
    out.append("> 三个必答问题（去问用户，不要替她选默认值）：")
    for i, q in enumerate(QUESTIONS, 1):
        out.append(f"> {i}. {q}")
    out.append(">")
    out.append("> 用户不回答时：读构建文件（package.json / pyproject.toml / go.mod /")
    out.append("> *.xcodeproj / Cargo.toml / pom.xml …）自己试，把试通的命令写进来，")
    out.append("> 并在行尾标 `← agent 探测，未确认`——人写的与人没确认的，可信度不同。")
    out.append("")
    out.append(f"## {DIVERGENCE_HEADER}")
    out.append("")
    out.append("RUN 与 PROJECT（`AGENTS.md` 的命令契约段）对同一槽位给了不同命令时，")
    out.append("这里必须逐条登记。未登记的偏离 CHARTER 不放行——换过验收基准而没人知道，")
    out.append("事后解释不了「这条用例当时是用哪条命令跑出来的」。")
    out.append("")
    out.append("| 槽位 | PROJECT | RUN | 为什么 | 影响面 |")
    out.append("|---|---|---|---|---|")
    return out


def write_template(root: Path) -> int:
    """把待填模板落到契约该在的位置。已存在就**不覆盖**——那是人/AI 填过的。"""
    target = paths.target(paths.COMMANDS_NAME, root)
    if target.is_file():
        print(f"[INFO] 契约已存在，未覆盖：{target.relative_to(root)}")
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(emit_template()) + "\n", encoding="utf-8")
    print(f"[OK] 模板已写入 {target.relative_to(root)}")
    print("     下一步：把五槽位填成实测跑通的命令，再跑 --root . 复验。")
    return 2


def emit_contract(root: Path, slots: dict[str, dict]) -> None:
    print(f"<!-- trustee: contract verified={date.today().isoformat()} -->")
    print(CONTRACT_HEADER + "\n")
    for name in SLOT_ORDER:
        s = slots[name]
        if not s["command"]:
            print(f"- {name}：未配置")
        else:
            print(f"- {name}：`{s['command']}`")
    bad = [n for n, s in slots.items() if s["status"] == "UNAVAILABLE" and s["command"]]
    if bad:
        print(f"\n> 实测未通过：{', '.join(bad)}。先把命令修到能跑，再写进契约。")


def main() -> int:
    argv = sys.argv[1:]
    root = Path(".")
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 < len(argv):
            root = Path(argv[i + 1])
    as_json = "--json" in argv
    # --emit-agents 是 1.11 及以前的名字（契约曾住在 AGENTS.md）。留别名不是懒，
    # 而是文档散落在三个客户端里，改名的当天一定有人照旧文档敲一次。
    emit = "--emit-contract" in argv or "--emit-agents" in argv
    write = "--write" in argv
    smoke = SMOKE
    if "--no-smoke" in argv:
        smoke = False
    timeout = SMOKE_TIMEOUT
    if "--timeout" in argv:
        i = argv.index("--timeout")
        if i + 1 < len(argv):
            try:
                timeout = max(5, int(argv[i + 1]))
            except ValueError:
                pass

    root = root.expanduser().resolve()
    if not root.is_dir():
        print(f"[ERROR] 目录不存在: {root}")
        return 2

    repos = repo_list(root)
    contracts = {repo: read_contract(root, repo) for repo in repos}
    if not any(contracts.values()):
        # 没有契约 = 还没问过用户。绿地项目允许立项，但不得虚报验证过。
        if write:
            return write_template(root)
        if emit:
            for line in emit_template():
                print(line)
            return 2
        msg = {
            "error": "`.trustee/` 里没有命令契约",
            "expect": str(paths.target(paths.COMMANDS_NAME, root)),
            "root": str(root),
            "questions": QUESTIONS,
            "next": ("先问用户这三个问题（或让 AI 自行探索构建文件后填写），"
                     "写进 .trustee/crosscut/CHARTER/commands.md 再重跑本探针"),
        }
        if as_json:
            print(json.dumps(msg, ensure_ascii=False, indent=2))
        else:
            print(f"[WARN] {msg['error']}（{root}）")
            print(f"       期望位置：{msg['expect']}")
            print("       三个必答问题：")
            for i, q in enumerate(QUESTIONS, 1):
                print(f"         {i}. {q}")
            print(f"       {msg['next']}")
            print("       建模板：python3 toolchain-probe.py --root . --write")
        return 2

    results: dict[str, dict] = {}
    for repo in repos:
        slots = evaluate(paths.repo_dir(root, repo), contracts[repo], smoke, timeout)
        results[repo] = {"slots": slots, "divergences": _divergences(root, repo)}
    caps = capabilities()
    multi = repos != ["."]

    def test_states() -> tuple[list[str], list[str], list[tuple[str, str]]]:
        unavail = [r for r in repos if results[r]["slots"]["test"]["status"] == "UNAVAILABLE"]
        degraded = [r for r in repos if results[r]["slots"]["test"]["status"] == "DEGRADED"]
        unreg = [(r, d["slot"]) for r in repos for d in results[r]["divergences"]
                 if not d["registered"]]
        return unavail, degraded, unreg

    if emit:
        for repo in repos:
            if multi:
                print(f"## 仓库：{repo}\n")
            emit_contract(repo_dir(root, repo), results[repo]["slots"])
        unavail, degraded, _ = test_states()
        return 0 if not (unavail or degraded) else 1

    if as_json:
        if multi:
            payload = {"root": str(root),
                       "repos": {r: {"contract": contracts[r], **results[r]} for r in repos},
                       "capabilities": caps}
        else:
            payload = {"root": str(root), "contract": contracts["."],
                       "slots": results["."]["slots"],
                       "divergences": results["."]["divergences"], "capabilities": caps}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        unavail, degraded, _ = test_states()
        return 0 if not (unavail or degraded) else 1

    mark = {"AVAILABLE": "OK ", "DEGRADED": "!! ", "UNAVAILABLE": "XX "}
    for repo in repos:
        if multi:
            print(f"=== 仓库 {repo}（{paths.repo_dir(root, repo)}）===")
        else:
            print(f"=== 命令契约实测（{root}）===")
        for name in SLOT_ORDER:
            s_ = results[repo]["slots"][name]
            shown = s_["command"] or "（未配置）"
            head, _, rest = s_["note"].partition("｜")
            level = head if rest else ""
            print(f"[{mark[s_['status']]}] {name:<10}: {shown}" + (f"   〔{level}〕" if level else ""))
            if rest:
                print(f"       {rest}")
        divs = results[repo]["divergences"]
        if divs:
            print()
            print(f"=== RUN 覆盖 PROJECT 的槽位（偏离登记见 {paths.COMMANDS_NAME} 的「{DIVERGENCE_HEADER}」）===")
            for d in divs:
                flag = "已登记" if d["registered"] else "未登记"
                print(f"[{'OK ' if d['registered'] else '!! '}] {d['slot']:<10}: {flag}")
                print(f"       PROJECT：{d['project']}")
                print(f"       RUN    ：{d['run']}")
        if multi:
            print()

    unavail, degraded, unreg = test_states()

    def repo_label(r: str) -> str:
        return "" if r == "." else f"（端仓 {r}）"

    if unavail:
        print(f"[BLOCKED] test 槽位跑不通{repo_label(unavail[0])}：VERIFY 无法自动执行，"
              "整个 loop 会在最后一层退回问人。")
        print("          修法只有两条：把命令改到能跑，或让用户给出他机器上的那条命令。")
        return 1
    if degraded:
        print(f"[BLOCKED] test 槽位跑通但解析出 0 个用例{repo_label(degraded[0])}：基线为空，"
              "replay_gate 没有可保护的行为，SURVEY 建不出基线、IMPLEMENT/VERIFY 会被拒死。")
        print("          先让 test 命令真的执行到用例（补一条基线测试，或修 discovery 路径）。")
        return 1
    if unreg:
        names = "、".join(s_ if r == "." else f"{r} 的 {s_}" for r, s_ in unreg)
        print(f"[BLOCKED] RUN 覆盖了 PROJECT 的 {names}，但没有登记偏离。")
        print(f"          在 {paths.target(paths.COMMANDS_NAME, root)} 的「{DIVERGENCE_HEADER}」")
        print("          表里写清：项目级是什么、本轮是什么、为什么改、影响面多大。")
        print("          （多仓工作区按 | 仓库 | 槽位 | … 行登记；单仓沿用 | 槽位 | … ）")
        print("          不登记就等于悄悄换了验收基准——影响不可控，不能作为放行依据。")
        return 1
    if all(not results[r]["slots"]["build"]["command"] for r in repos):
        print("[WARN] build 未配置。VERIFY 会要求证据包写「build：未配置：<理由>」——"
              "项目里若有 Package.swift / *.xcodeproj / go.mod 等构建描述文件，"
              "这句声明会被拒：能探测到的事实不能靠一句声明抹掉。")
    print(f"契约已实测。VERIFY 从 {paths.target(paths.COMMANDS_NAME, root)} 取命令，不再回头问人。")
    return 0


def repo_dir(root: Path, repo: str) -> Path:
    return paths.repo_dir(root, repo)


def _divergences(root: Path, repo: str = ".") -> list[dict]:
    try:
        from runtests import divergences
    except Exception:
        return []
    return divergences(root, repo)


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
