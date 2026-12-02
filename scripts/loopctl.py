#!/usr/bin/env python3
"""持久化 loop 控制器：把状态、尝试次数、门禁结果外置到磁盘。

用法:
  python3 loopctl.py init <feature> [--root .]
  python3 loopctl.py status [--json]
  python3 loopctl.py next
  python3 loopctl.py enter <STATE>
  python3 loopctl.py gate <STATE> pass|fail [--note TEXT] [--artifact PATH]
  python3 loopctl.py escalate "问题" --option "做法A|代价" --option "做法B|代价" [--recommend 1]
  python3 loopctl.py answer <序号> [--rule "沉淀规则"]
  python3 loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason TEXT
  python3 loopctl.py reset

为什么需要它:
  SDD 工具链把状态留在对话里，上下文一断就得靠人复述，loop 无法跨会话持续。
  本脚本把状态外置成 JSON：任何新会话第一件事跑 `next`，就知道该做什么、卡在哪、还差几次。

设计约束:
  - 门禁只认脚本结果，不认自然语言（AI 自述"通过了"不改变状态）。
  - 同一状态连续失败 3 次 → BLOCKED，必须人工选择题，禁止无限自愈。
  - 所有变更 append-only 记录 history，事后可追责。
"""

from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

STATE_FILE = Path(".ai-workflow") / "state.json"

# 脚本装在哪、项目根在哪是两件事：安装后脚本在 <技能根>/scripts/，而 cwd 是用户项目。
# 输出里写 "python3 scripts/x.py"，用户会在自己项目里找一个不存在的文件。
SCRIPTS_DIR = Path(__file__).resolve().parent


def resolve_paths(text: str) -> str:
    """把输出里的 `python3 scripts/` 换成真实脚本目录。"""
    return text.replace("python3 scripts/", f"python3 {SCRIPTS_DIR}/")

STATES = ["CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY", "TRIAGE", "DONE", "BLOCKED"]
FORWARD = {
    "CHARTER": "SPEC",
    "SPEC": "SURVEY",
    "SURVEY": "DESIGN",
    "DESIGN": "IMPLEMENT",
    "IMPLEMENT": "VERIFY",
    "VERIFY": "DONE",
}
# 只允许从这些状态回退（返工），且必须指明目标
REWORK_SOURCES = {"VERIFY", "TRIAGE", "IMPLEMENT", "DESIGN", "SURVEY", "SPEC"}
REWORK_TARGETS = {"SPEC", "SURVEY", "DESIGN", "IMPLEMENT"}
MAX_ATTEMPTS = 3

# 这些状态的产物是"可以被悄悄改动的文档"。记 pass 时必须指到具体文件并留下指纹，
# 否则事后无法回答：这次放行是关于哪一版 spec 的？
# 凭一句话记 pass 等于伪造许可证——门禁脚本的结论必须能追到具体文件版本。
DOC_STATES = {"SPEC", "SURVEY", "DESIGN", "VERIFY"}
ARTIFACT_HINT = {
    "SPEC": "spec.md",
    "SURVEY": "reality-audit.md",
    "DESIGN": "workorders.md gwt.md",
    "VERIFY": "evidence.md convergence.md",
}
GATE_CMD = {
    "CHARTER": "python3 scripts/toolchain-probe.py",
    "SPEC": "python3 scripts/check_spec.py spec.md",
    "SURVEY": "python3 scripts/check_reality.py reality-audit.md && "
              "python3 scripts/verify_evidence.py reality-audit.md <项目根> --test-log <基线日志>",
    "DESIGN": "python3 scripts/check_units.py workorders.md && python3 scripts/check_units.py gwt.md",
    "IMPLEMENT": "构建 + 测试全绿 + diff 审计（无越界/夹带）",
    "VERIFY": "python3 scripts/check_evidence.py evidence.md spec.md && "
              "python3 scripts/rollup_coverage.py traceability.md reality-audit.md && "
              "python3 scripts/check_convergence.py convergence.md && "
              "python3 scripts/replay_gate.py <基线测试日志> <当前测试日志>",
}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load() -> dict:
    if not STATE_FILE.exists():
        sys.exit("[ERROR] 未找到 .ai-workflow/state.json — 先运行 loopctl.py init <feature>")
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save(state: dict) -> None:
    state["updated_at"] = now()
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def log(state: dict, event: str, **extra) -> None:
    entry = {"at": now(), "event": event, "state": state["state"], **extra}
    state.setdefault("history", []).append(entry)


def gate_of(state: dict, name: str | None = None) -> dict | None:
    return state.get("gates", {}).get(name or state["state"])


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def gate_stale(state: dict, name: str | None = None) -> str:
    """门禁放行后产物又被改过？返回失效原因，否则空串。

    没有这一步，"门禁 pass"只证明"某个时刻某次运行通过了"，
    而文档在那之后可以被随意修改，旧的绿灯继续为新版本背书。
    """
    gate = gate_of(state, name)
    if not gate or gate.get("result") != "pass":
        return ""
    # 一个状态可能绑定多份产物（DESIGN 同时管 workorders.md 与 gwt.md）。
    # 只记最后一份会让先前那份在放行后被随意改动——旧绿灯继续为它背书。
    recorded = gate.get("artifacts") or []
    if not recorded and gate.get("artifact"):
        recorded = [{"path": gate["artifact"], "sha": gate.get("artifact_sha", "")}]
    for item in recorded:
        art, sha = item.get("path") or "", item.get("sha") or ""
        if not art or not sha:
            continue
        p = Path(art)
        if not p.exists():
            return f"产物已不存在: {art}"
        if fingerprint(p) != sha:
            return f"产物在放行后被修改: {art}（放行时 {sha}，现在 {fingerprint(p)}）"
    return ""


def cmd_init(args) -> int:
    if STATE_FILE.exists() and not args.force:
        print(f"[SKIP] 已存在 {STATE_FILE}；如需重建加 --force")
        return 1
    state = {
        "version": 1,
        "feature": args.feature,
        "state": "CHARTER",
        "attempts": {},
        "gates": {},
        "escalation": None,
        "rules": [],
        "history": [],
    }
    log(state, "init", feature=args.feature)
    save(state)
    print(f"[OK] 初始化 {args.feature} → CHARTER；下一步：{resolve_paths(GATE_CMD['CHARTER'])}")
    return 0


def cmd_status(args) -> int:
    state = load()
    if args.json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0
    gate = gate_of(state)
    attempts = state["attempts"].get(state["state"], 0)
    print(f"feature : {state['feature']}")
    print(f"state   : {state['state']}")
    print(f"attempts: {attempts}/{MAX_ATTEMPTS}")
    line = f"gate    : {gate['result'] if gate else '未运行'}"
    if gate and gate.get("note"):
        line += f"  ({gate['note']})"
    arts = (gate.get("artifacts") or []) if gate else []
    for item in arts:
        line += f"\n          artifact: {item['path']} @{item['sha']}"
    print(line)
    stale = gate_stale(state)
    if stale:
        print(f"          失效: {stale} — 需重跑门禁")
    if state.get("escalation"):
        esc = state["escalation"]
        print(f"escalate: {esc['question']}")
        for i, opt in enumerate(esc["options"], 1):
            print(f"  [{i}] {opt}")
    if state.get("rules"):
        print(f"rules   : {len(state['rules'])} 条已沉淀")
    return 0


def cmd_enter(args) -> int:
    state = load()
    target = args.state.upper()
    if target not in STATES:
        print(f"[ERROR] 未知状态 {target}；合法值: {', '.join(STATES)}")
        return 1
    current = state["state"]
    allowed = {FORWARD.get(current)} | ({"TRIAGE"} if current == "VERIFY" else set())
    if target not in allowed:
        legal = sorted(x for x in allowed if x)
        print(f"[DENY] {current} → {target} 非法；允许: {', '.join(legal) if legal else '（无，本层只能 rework）'}")
        if current == "TRIAGE":
            print("       TRIAGE 只能定向回退: loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '归因'")
        elif target in REWORK_TARGETS:
            print("       返工请用: loopctl.py rework <目标> --reason ...")
        return 1
    gate = gate_of(state)
    # TRIAGE 是验证失败的出口，不要求 VERIFY 门禁通过
    if target != "TRIAGE" and (not gate or gate["result"] != "pass"):
        print(f"[DENY] {current} 门禁尚未通过，不能进入 {target}；先运行: {resolve_paths(GATE_CMD.get(current, ''))}")
        return 1
    stale = gate_stale(state)
    if stale:
        print(f"[DENY] {current} 的放行已失效：{stale}")
        print(f"        产物改动后必须重跑门禁并重新记录: "
              f"loopctl.py gate {current} pass --artifact <产物路径>")
        return 1
    state["state"] = target
    state["attempts"][target] = 0
    log(state, "enter", target=target)
    save(state)
    print(f"[OK] 进入 {target}")
    return 0


# 每个产物由哪个脚本裁决。记 pass 时**必须实际执行**，不能只验文件存在——
# 否则 gate 变成了"AI 说它跑过了"的登记处，正是本 skill 要消灭的那种自证。
# 值 = (必需文件, [命令 argv...])；命令的 cwd 是当前工作目录（项目根）。
ARTIFACT_CHECKS = {
    "spec.md": (
        ["spec.md"],
        [["check_spec.py", "spec.md"], ["check_granularity.py", "spec.md"]],
    ),
    "reality-audit.md": (
        ["reality-audit.md"],
        [["check_reality.py", "reality-audit.md"]],
    ),
    "workorders.md": (
        ["workorders.md", "traceability.md"],
        [["check_units.py", "workorders.md", "traceability.md"],
         ["check_granularity.py", "workorders.md"]],
    ),
    "gwt.md": (
        ["gwt.md", "traceability.md"],
        [["check_units.py", "gwt.md", "traceability.md"],
         ["check_granularity.py", "gwt.md"]],
    ),
    "evidence.md": (
        ["evidence.md", "spec.md"],
        [["check_evidence.py", "evidence.md", "spec.md"]],
    ),
    "convergence.md": (
        ["convergence.md"],
        [["check_convergence.py", "convergence.md"]],
    ),
}


def run_artifact_checks(ap: Path) -> list[str]:
    """跑产物对应的校验器。返回阻塞原因列表（空 = 全部通过）。"""
    spec = ARTIFACT_CHECKS.get(ap.name)
    if not spec:
        return [f"没有为 {ap.name} 登记校验器 —— 未知产物不能获得放行"
                f"（已登记: {', '.join(sorted(ARTIFACT_CHECKS))}）"]
    required, cmds = spec
    reasons = []
    for name in required:
        if not Path(name).exists():
            reasons.append(f"缺少 {name} —— {ap.name} 的裁决依赖它，不能单独放行")
    if reasons:
        return reasons
    for argv in cmds:
        script = SCRIPTS_DIR / argv[0]
        if not script.exists():
            reasons.append(f"校验器不存在: {script} —— 缺了裁决者的放行没有意义")
            continue
        proc = subprocess.run([sys.executable, str(script), *argv[1:]],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            body = (proc.stdout + proc.stderr).strip()
            reasons.append(f"{argv[0]} exit {proc.returncode}:\n" +
                           "\n".join("        " + ln for ln in body.splitlines()[:12]))
    return reasons


def cmd_gate(args) -> int:
    state = load()
    target = args.state.upper()
    if target != state["state"]:
        print(f"[ERROR] 当前状态是 {state['state']}，不能记录 {target} 的门禁")
        return 1
    if target == "TRIAGE":
        print("[ERROR] TRIAGE 不设门禁 — 它是归因分流层，出口是 rework 到具体某一层")
        print("        用法: loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '归因结论'")
        return 1
    result = args.result.lower()
    if result not in ("pass", "fail"):
        print("[ERROR] 门禁结果只能是 pass 或 fail")
        return 1

    artifact, art_sha = "", ""
    if args.artifact:
        ap = Path(args.artifact)
        if not ap.exists():
            print(f"[ERROR] --artifact 指向的文件不存在: {ap}")
            print("        不能为一份不存在的产物记放行——那是最隐蔽的伪造。")
            return 1
        artifact, art_sha = str(ap.resolve()), fingerprint(ap)

    if result == "pass" and target in DOC_STATES and not artifact:
        print(f"[ERROR] {target} 记 pass 必须带 --artifact（应含 {ARTIFACT_HINT[target]}）")
        print("        凭一句话记 pass 等于伪造许可证：门禁结论必须能追到具体的文件版本。")
        print(f"        通过后应为: loopctl.py gate {target} pass --artifact {ARTIFACT_HINT[target].split()[0]}")
        return 1

    # 记 pass 之前先真的跑裁决脚本。跳过这一步，gate 就只是"AI 说它跑过了"的登记处。
    if result == "pass" and artifact:
        blocking = run_artifact_checks(Path(artifact))
        if blocking:
            print(f"[DENY] {target} 不能放行：产物未通过裁决脚本")
            for i, reason in enumerate(blocking, 1):
                print(f"  {i}. {reason}")
            print("        门禁不接受『我看过了』；只接受脚本 exit 0。")
            return 1

    prev = state.setdefault("gates", {}).get(target) or {}
    recorded = list(prev.get("artifacts") or []) if prev.get("result") == "pass" else []
    if artifact:
        recorded = [r for r in recorded if r.get("path") != artifact]
        recorded.append({"path": artifact, "sha": art_sha})
    state["gates"][target] = {
        "result": result, "at": now(), "note": args.note or "",
        "artifact": artifact, "artifact_sha": art_sha,
        "artifacts": recorded,
    }
    if result == "pass":
        state["attempts"][target] = 0
        log(state, "gate_pass", note=args.note or "")
        save(state)
        nxt = FORWARD.get(target)
        print(f"[OK] {target} 门禁通过" + (f"；下一步: loopctl.py enter {nxt}" if nxt else ""))
        return 0

    attempts = state["attempts"].get(target, 0) + 1
    state["attempts"][target] = attempts
    log(state, "gate_fail", attempt=attempts, note=args.note or "")
    if attempts >= MAX_ATTEMPTS:
        state["state"] = "BLOCKED"
        state["escalation"] = {
            "question": f"{target} 连续 {attempts} 次未通过门禁：{args.note or '原因未记录'}",
            "options": ["继续在本层修（需给出新假设）", "回退到上层修正规格", "人工接手"],
            "recommend": 1,
            "state": target,
            "at": now(),
        }
        log(state, "blocked", attempts=attempts)
        print(f"[BLOCKED] {target} 连续 {attempts} 次失败 → 已升级，等待人工回答")
        print(f"          用 loopctl.py escalate / answer 记录决策")
    else:
        print(f"[RETRY] {target} 第 {attempts}/{MAX_ATTEMPTS} 次失败；修复后重跑门禁")
    save(state)
    return 0


def cmd_next(args) -> int:
    state = load()
    current = state["state"]
    if current == "BLOCKED":
        esc = state.get("escalation") or {}
        print("[BLOCKED] 等待人工决策：" + esc.get("question", "未记录问题"))
        for i, opt in enumerate(esc.get("options", []), 1):
            print(f"  [{i}] {opt}")
        print("回答后运行: loopctl.py answer <序号>")
        return 1
    if current == "DONE":
        print("[DONE] 已收敛；如需新需求，运行 init 另建 feature")
        return 0
    if current == "TRIAGE":
        # TRIAGE 没有前向状态，唯一出口是定向回退；
        # 这里若沿用 FORWARD.get(current, "DONE") 会输出一条 enter 必然拒绝的指令。
        print("[TRIAGE] 先归因，再定向回退到出问题的那一层：")
        print("       loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '根因与归桶结论'")
        return 1
    stale = gate_stale(state)
    if stale:
        print(f"[STALE] {current} 的放行已失效：{stale}")
        print(f"        重跑门禁后重新记录: loopctl.py gate {current} pass --artifact <产物路径>")
        return 1
    gate = gate_of(state)
    if gate and gate["result"] == "pass":
        nxt = FORWARD.get(current, "DONE")
        print(f"[NEXT] 门禁已通过 → loopctl.py enter {nxt}")
        return 0
    hint = f" --artifact {ARTIFACT_HINT[current].split()[0]}" if current in DOC_STATES else ""
    if current in DOC_STATES:
        # 文档类产物的裁决由 gate 自己执行，人/AI 不必先跑一遍再"报告通过"。
        print(f"[NEXT] 当前 {current}：产物写好，直接记门禁（gate 会自己跑裁决脚本）")
        print(f"       loopctl.py gate {current} pass{hint}")
        print(f"       失败时未通过项会直接打出来，按提示修产物而不是改期望")
    else:
        print(f"[NEXT] 当前 {current}：运行门禁")
        print(f"       {resolve_paths(GATE_CMD.get(current, '按 references/execution-flows.md 执行'))}")
        print(f"       通过后: loopctl.py gate {current} pass{hint}")
    print(f"       失败后: loopctl.py gate {current} fail --note '失败原因'")
    return 0


def cmd_escalate(args) -> int:
    state = load()
    # 先抓住"从哪一层升上来的"。原实现先把自己改成 BLOCKED 再读 state["state"]，
    # 于是 answer 之后回到 BLOCKED —— 人答完选择题，状态机却原地死锁。
    origin = state["state"]
    if origin == "BLOCKED" and state.get("escalation"):
        origin = state["escalation"].get("state", "BLOCKED")
    state["state"] = "BLOCKED"
    options = args.option or ["继续修复", "回退上层", "人工接手"]
    state["escalation"] = {
        "question": args.question,
        "options": options,
        "recommend": args.recommend,
        "state": origin,
        "at": now(),
    }
    log(state, "escalate", question=args.question)
    save(state)
    print(f"[BLOCKED] 已登记问题：{args.question}")
    return 0


def cmd_answer(args) -> int:
    state = load()
    if state["state"] != "BLOCKED" or not state.get("escalation"):
        print("[ERROR] 当前没有待回答的升级事项")
        return 1
    esc = state["escalation"]
    if not 1 <= args.choice <= len(esc["options"]):
        print(f"[ERROR] 选项序号超出范围 1..{len(esc['options'])}")
        return 1
    choice = esc["options"][args.choice - 1]
    if args.rule:
        state["rules"].append({"at": now(), "question": esc["question"],
                               "choice": choice, "rule": args.rule})
    log(state, "answer", choice=choice, rule=args.rule or "")
    state["state"] = esc.get("state", "SPEC")
    state["attempts"][state["state"]] = 0
    state["escalation"] = None
    save(state)
    print(f"[OK] 采纳「{choice}」→ 回到 {state['state']}"
          + ("；规则已沉淀" if args.rule else "；注意：未沉淀规则，同类问题会再问一次"))
    return 0


def cmd_rework(args) -> int:
    state = load()
    if state["state"] not in REWORK_SOURCES:
        print(f"[DENY] 当前 {state['state']} 不允许返工")
        return 1
    target = args.target.upper()
    if target not in REWORK_TARGETS:
        print(f"[ERROR] 返工目标必须是 {', '.join(sorted(REWORK_TARGETS))}")
        return 1
    state["state"] = target
    state["attempts"][target] = 0
    state["gates"].pop(target, None)
    log(state, "rework", target=target, reason=args.reason)
    save(state)
    print(f"[OK] 返工到 {target}；原因已记录。修正后重跑该层门禁")
    return 0


def cmd_reset(args) -> int:
    state = load()
    state["state"] = "CHARTER"
    state["attempts"] = {}
    state["gates"] = {}
    state["escalation"] = None
    log(state, "reset")
    save(state)
    print("[OK] 状态已重置为 CHARTER（历史保留）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="持久化 loop 控制器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("feature"); p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("status"); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    sub.add_parser("next").set_defaults(func=cmd_next)

    p = sub.add_parser("enter"); p.add_argument("state"); p.set_defaults(func=cmd_enter)

    p = sub.add_parser("gate"); p.add_argument("state"); p.add_argument("result")
    p.add_argument("--note", default=""); p.add_argument("--artifact", default="")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("escalate"); p.add_argument("question")
    p.add_argument("--option", action="append"); p.add_argument("--recommend", type=int, default=1)
    p.set_defaults(func=cmd_escalate)

    p = sub.add_parser("answer"); p.add_argument("choice", type=int)
    p.add_argument("--rule", default=""); p.set_defaults(func=cmd_answer)

    p = sub.add_parser("rework"); p.add_argument("target"); p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_rework)

    sub.add_parser("reset").set_defaults(func=cmd_reset)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
