#!/usr/bin/env python3
"""命令契约探针：验证 AGENTS.md 里的五槽位命令真的能跑，并给出去问用户什么。

设计转变（v1.10.0）:
  1.8–1.9 的做法是「识别平台 → 加载该平台的适配包 → 抄命令」。它把平台知识写进
  skill（7 个包、32KB），代价有三层：
    - 用户没提平台时会被塞一套默认命令，而那些命令未必能在他机器上跑；
    - 加一个平台要改四处（新包 + 两处注册 + 解析器 + 用例），没人愿意加；
    - 最要命的是「识别对了 ≠ 命令能跑」——适配包里的命令来自别人的机器。

  本版把平台知识整个拿掉，只留一个确定性动作：**执行**。
  命令从哪来只有三条路，且都不需要 skill 认识平台：
    1. 项目 AGENTS.md 的「命令契约」段（用户写的、或用户口述后写下的）——最可信；
    2. 用户口述，AI 转写进契约；
    3. 用户不答，AI 自己探索（读构建文件、试命令），写进契约并标注来源。
  探针不猜平台、不提供默认命令，只回答一个问题：
  **这份契约里的命令，现在这台机器上跑得通吗？**

用法:
  python3 toolchain-probe.py [--root .] [--json] [--emit-agents] [--no-smoke] [--timeout N]

  --emit-agents  没有契约时打印待填模板 + 三个必答问题（直接拿去问用户）；
                 已有契约时原样回显并附实测状态。

状态:
  AVAILABLE   实测跑通
  DEGRADED    跑通但不能作为裁决依据（如 test 产出 0 个可解析用例）
  UNAVAILABLE 跑不通 / 未配置

退出码:
  0  契约完整（test 可执行）
  1  有契约但 test 跑不通 —— CHARTER 不放行
  2  没有契约 —— 绿地放行，但必须先问用户或先补测试

探针只读，不改系统设置。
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


def read_contract(root: Path) -> dict[str, str]:
    """从 AGENTS.md 取五槽位命令。解析器与 runtests.py 共用，避免两套口径。"""
    try:
        from runtests import contract_path_command
    except Exception:
        return {}
    out: dict[str, str] = {}
    for name in SLOT_ORDER:
        cmd = contract_path_command(root, name)
        if cmd:
            out[name] = cmd
    return out


def evaluate(root: Path, contract: dict[str, str], smoke: bool = True,
             timeout: int = SMOKE_TIMEOUT) -> dict[str, dict]:
    """逐槽位实测。没有命令 = UNAVAILABLE，命令跑不通 = UNAVAILABLE + 首行原因。"""
    result: dict[str, dict] = {}
    for name in SLOT_ORDER:
        cmd = (contract.get(name) or "").strip()
        if not cmd:
            result[name] = slot("", "UNAVAILABLE", "未在 AGENTS.md 配置")
            continue
        if not smoke:
            result[name] = slot(cmd, "AVAILABLE", "未实测（--no-smoke）")
            continue

        rc, out = run(cmd, root, timeout)
        n, fmt = count_cases(out)
        if name == "test-log":
            # 这个槽位的唯一职责是产出可解析的逐 case 日志。跑通但解析不出，
            # 在闸门眼里等于没有——DEGRADED 而不是 AVAILABLE。
            if rc == 0 and n:
                result[name] = slot(cmd, "AVAILABLE", f"已实测：{n} 个 case（{fmt}）")
            elif rc == 0:
                result[name] = slot(cmd, "DEGRADED",
                                    "跑通但没有可解析的逐 case 行；闸门读不到结果")
            else:
                result[name] = slot(cmd, "UNAVAILABLE", _first_line(out, rc))
            continue

        if rc == 0 and not n:
            result[name] = slot(cmd, "AVAILABLE", "已实测：运行成功但当前没有用例")
        elif n:
            # CHARTER 问的是「能不能自动验收」，不是「现在是否全绿」。
            # 红着的基线同样有意义（改完还是这些红），所以只要能解析出用例就算可用。
            result[name] = slot(
                cmd, "AVAILABLE",
                f"已实测：{n} 个 case（{fmt}）" + ("" if rc == 0 else f"，当前 exit {rc}（有失败用例）"))
        else:
            result[name] = slot(cmd, "UNAVAILABLE", _first_line(out, rc))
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


def emit_template() -> None:
    """没有契约时：给一份待填模板 + 三个问题。这是「问用户」的载体。"""
    print(f"<!-- trustee: contract template generated={date.today().isoformat()} -->")
    print(CONTRACT_HEADER + "\n")
    for name in SLOT_ORDER:
        mark = "  ← 必须填" if name in REQUIRED else ""
        print(f"- {name}：未配置{mark}")
    print()
    print("> 三个必答问题（去问用户，不要替她选默认值）：")
    for i, q in enumerate(QUESTIONS, 1):
        print(f"> {i}. {q}")
    print(">")
    print("> 用户不回答时：读构建文件（package.json / pyproject.toml / go.mod /")
    print("> *.xcodeproj / Cargo.toml / pom.xml …）自己试，把试通的命令写进来，")
    print("> 并在行尾标 `← agent 探测，未确认`——人写的与人没确认的，可信度不同。")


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
    emit = "--emit-agents" in argv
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

    contract = read_contract(root)

    if not contract:
        # 没有契约 = 还没问过用户。绿地项目允许立项，但不许假装验证过。
        if emit:
            emit_template()
            return 2
        msg = {
            "error": "AGENTS.md 里没有命令契约",
            "root": str(root),
            "questions": QUESTIONS,
            "next": ("先问用户这三个问题（或让 AI 自行探索构建文件后填写），"
                     "写进 AGENTS.md 的「命令契约」段再重跑本探针"),
        }
        if as_json:
            print(json.dumps(msg, ensure_ascii=False, indent=2))
        else:
            print(f"[WARN] {msg['error']}（{root}）")
            print("       三个必答问题：")
            for i, q in enumerate(QUESTIONS, 1):
                print(f"         {i}. {q}")
            print(f"       {msg['next']}")
            print("       模板：python3 toolchain-probe.py --root . --emit-agents")
        return 2

    slots = evaluate(root, contract, smoke, timeout)
    caps = capabilities()

    if emit:
        emit_contract(root, slots)
        return 0 if slots["test"]["status"] != "UNAVAILABLE" else 1

    if as_json:
        print(json.dumps({"root": str(root), "contract": contract, "slots": slots,
                          "capabilities": caps}, ensure_ascii=False, indent=2))
        return 0 if slots["test"]["status"] != "UNAVAILABLE" else 1

    mark = {"AVAILABLE": "OK ", "DEGRADED": "!! ", "UNAVAILABLE": "XX "}
    print(f"=== 命令契约实测（{root}）===")
    for name in SLOT_ORDER:
        s = slots[name]
        shown = s["command"] or "（未配置）"
        print(f"[{mark[s['status']]}] {name:<10}: {shown}")
        if s["note"]:
            print(f"       {s['note']}")

    bad = slots["test"]["status"]
    print()
    if bad == "UNAVAILABLE":
        print("[BLOCKED] test 槽位跑不通：VERIFY 无法自动执行，整个 loop 会在最后一层退回问人。")
        print("          修法只有两条：把命令改到能跑，或让用户给出他机器上的那条命令。")
        return 1
    if not slots["build"]["command"]:
        print("[WARN] build 未配置。可以继续，但 IMPLEMENT 无法确认工程整体能起来。")
    print("契约已实测。写入 AGENTS.md 后，VERIFY 从这里取命令，不再回头问人。")
    return 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
