#!/usr/bin/env python3
"""测试执行器：把「跑测试」与「写日志」合成一步，并给日志盖上来源戳。

用法:
  python3 runtests.py [--root .] [--slot test-log] [--out <日志路径>]
                      [--cmd "<命令>"] [--timeout 3600]

为什么需要它（v1.3.0）:
  在它之前，`gate --test-log` 收到的是一个「AI 交给它的文本文件」。整条批准权链
  ——replay 裁决、回归结论、放行——都建立在这个文件上，却没有任何东西证明它来自
  一次真实执行。把基线日志复制成当前日志，闸门照样放行。

  本脚本是整条链里唯一真正执行测试的地方：命令按「本轮 → 项目」逐槽位合并取
  （本轮 = `.trustee/crosscut/CHARTER/commands.md`，项目 = `AGENTS.md` 的命令契约段），
  输出由自己去捕获，跑完写两个文件：
     <out>            原始逐 case 输出（喂 replay_gate）
     <out>.meta.json  命令、退出码、HEAD、时间、日志的 sha256

  gate 认 sidecar，不认自述：日志被改过（sha 不符）或那一次执行不是 exit 0，
  都不能作为放行依据。

  它不判断测试是否够多、断言是否够强——那是 replay_gate 与 review 的事。
  它只回答一个此前没人回答的问题：**这份日志是哪一次执行产生的。**

退出码: 与测试命令一致。这是测试结果，不是本脚本的成败——日志无论如何都会写下来。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]
import paths  # noqa: E402

SLOTS = ("build", "test", "test-log", "lint", "coverage")
# 契约里的 test-log 槽位自带「导出到文件」的尾巴（`... 2>&1 | tee baseline_tests.txt`）。
# 本脚本自己捕获输出，这条尾巴必须摘掉，否则会写出一个固定文件名、与 --out 打架。
TEE_TAIL = re.compile(r"\s*(?:2>&1\s*)?\|\s*tee\s+\S+\s*$")


def _strip_tee(command: str) -> str:
    return TEE_TAIL.sub("", command).strip()


# 命令契约分两级，不是一个文件：
#   PROJECT  项目根 `AGENTS.md` 的「命令契约」段——跨会话、跨工具，别的 agent 也要用。
#            项目自己维护，本 skill **只读不写**。
#   RUN      `.trustee/crosscut/CHARTER/commands.md`——本次开发自己的取值：临时加的
#            `--run-tests`、换过的 scheme、只在这台机器上成立的参数。skill 产出，我们写。
# 合并规则：逐槽位覆盖，RUN 有就用 RUN，RUN 没配就落回 PROJECT。「只写一个家」说的是
# **写入**；读取要看全两处，否则本次的临时取值会顶掉项目长期事实，或者反过来。
#
# 覆盖必须登记。RUN 与 PROJECT 对同一槽位给了不同命令时，RUN 那份就是一次**偏离**，
# 要在 `commands.md` 的「与 PROJECT 的偏离」表里写清为什么、影响面多大。没有登记表
# 的偏离等于悄悄换了验收基准：VERIFY 的结论和项目历史对不上，事后没人解释得了。
LEVEL_PROJECT = "PROJECT"
LEVEL_RUN = "RUN"
DIVERGENCE_HEADER = "与 PROJECT 的偏离"


# 多仓工作区：一个需求根下若干端仓（server/、app/…）。commands.md 里每个端仓
# 一节 `## 仓库：server/`，节内仍是同样的五槽位；顶层槽位只属于需求根自身
# 就是仓库的单仓情形（`repo="."`）。单仓与多仓共用下面一套解析，不另设模式。
REPO_HEAD_RE = re.compile(r"^##\s*仓库\s*[：:]\s*(.+?)\s*$")


def _repo_sections(text: str) -> tuple[str, dict[str, str]]:
    """把 commands.md 拆成（顶层正文, {端仓路径: 仓节正文}）。"""
    top: list[str] = []
    sections: dict[str, list[str]] = {}
    cur: str | None = None
    for line in text.splitlines():
        m = REPO_HEAD_RE.match(line.strip())
        if m:
            cur = paths.norm_repo(m.group(1))
            sections.setdefault(cur, [])
            continue
        if cur is None:
            top.append(line)
        else:
            sections[cur].append(line)
    return "\n".join(top), {k: "\n".join(v) for k, v in sections.items()}


def _run_chunk(root: Path, repo: str) -> str:
    """本轮契约里属于这个仓的正文：单仓取顶层，多仓取对应的仓节。"""
    doc = paths.target(paths.COMMANDS_NAME, root)
    if not doc.is_file():
        return ""
    top, sections = _repo_sections(doc.read_text(encoding="utf-8", errors="ignore"))
    r = paths.norm_repo(repo)
    return top if r == "." else sections.get(r, "")


def contract_command(root: Path, slot: str, repo: str = ".") -> tuple[str | None, str]:
    """取一个槽位的命令，连同来源（RUN / PROJECT / 空串）。

    RUN：commands.md 里该仓的那一节（单仓是顶层）；PROJECT：该仓自己的
    AGENTS.md（单仓是需求根 AGENTS.md）。不跨仓回落——命令的 cwd 是端仓，
    拿另一仓的命令来跑，跑的就不是这件东西。
    """
    chunk = _run_chunk(root, repo)
    if chunk:
        cmd = _parse_slot(chunk, slot)
        if cmd:
            return cmd, LEVEL_RUN
    proj_doc = paths.repo_dir(root, paths.norm_repo(repo)) / "AGENTS.md"
    if proj_doc.is_file():
        cmd = _parse_slot(proj_doc.read_text(encoding="utf-8", errors="ignore"), slot)
        if cmd:
            return cmd, LEVEL_PROJECT
    return None, ""


def contract_path_command(root: Path, slot: str, repo: str = ".") -> str | None:
    """只要命令，不要来源。逐槽位合并：RUN 覆盖 PROJECT，RUN 没配落回 PROJECT。"""
    return contract_command(root, slot, repo)[0]


def _divergence_registered(table: str, repo: str, slot: str) -> bool:
    """偏离表登记判定：单仓兼容老的 `| 槽位 |` 行；多仓按 `| 仓库 | 槽位 |` 行。"""
    r = paths.norm_repo(repo)
    legacy = bool(re.search(rf"^\|\s*{re.escape(slot)}\s*\|", table, re.M))
    if r == ".":
        return legacy or bool(re.search(
            rf"^\|\s*\.\s*\|\s*{re.escape(slot)}\s*\|", table, re.M))
    return bool(re.search(
        rf"^\|\s*{re.escape(r)}/?\s*\|\s*{re.escape(slot)}\s*\|", table, re.M))


def divergences(root: Path, repo: str = ".") -> list[dict]:
    """RUN 覆盖了 PROJECT 且取值不同的槽位，连同是否已在偏离表里登记。

    只比「两边都配了且不一样」的情况：RUN 独有某个槽位不算偏离（那是本次新增的
    事实），PROJECT 独有也不算（本轮没动它）。
    """
    r = paths.norm_repo(repo)
    run_doc = paths.target(paths.COMMANDS_NAME, root)
    proj_doc = paths.repo_dir(root, r) / "AGENTS.md"
    if not (run_doc.is_file() and proj_doc.is_file()):
        return []
    run_text = run_doc.read_text(encoding="utf-8", errors="ignore")
    proj_text = proj_doc.read_text(encoding="utf-8", errors="ignore")
    chunk = _run_chunk(root, r)
    table = _divergence_section(run_text)
    out: list[dict] = []
    for slot in ("build", "test", "test-log", "lint", "coverage"):
        run_cmd = _parse_slot(chunk, slot)
        proj_cmd = _parse_slot(proj_text, slot)
        if not (run_cmd and proj_cmd) or run_cmd == proj_cmd:
            continue
        out.append({"slot": slot, "project": proj_cmd, "run": run_cmd,
                    "repo": r, "registered": _divergence_registered(table, r, slot)})
    return out


def _divergence_section(text: str) -> str:
    """取「与 PROJECT 的偏离」小节正文。没有这一节就是空串——即"一条都没登记"。"""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith("#") and DIVERGENCE_HEADER in line:
            body: list[str] = []
            for nxt in lines[i + 1:]:
                if nxt.lstrip().startswith("#"):
                    break
                body.append(nxt)
            return "\n".join(body)
    return ""


def _parse_slot(text: str, slot: str) -> str | None:
    for line in text.splitlines():
        m = re.match(r"\s*[-*]\s*" + re.escape(slot) + r"\s*[：:]\s*(.+)$", line)
        if not m:
            continue
        raw = m.group(1).strip()
        if raw.startswith("未配置"):
            return None
        if raw.startswith("`") and raw.endswith("`"):
            raw = raw[1:-1]
        raw = raw.split("←")[0].strip().strip("`").strip()
        return raw or None
    return None


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head(root: Path) -> tuple[str, bool]:
    """返回 (HEAD, 工作区是否有未提交改动)。不是 git 仓库时返回 ("", False)。"""
    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=10)
        if head.returncode != 0:
            return "", False
        dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                               capture_output=True, text=True, timeout=20)
        return head.stdout.strip(), bool(dirty.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return "", False


def count_cases(text: str) -> tuple[int, str]:
    """用 replay_gate 自己的解析器数用例——口径必须与裁决端一致，不能各算一套。"""
    try:
        import replay_gate
        cases, fmt = replay_gate.detect_cases(text, "auto", None)
        return len(cases), fmt
    except Exception:            # 解析器自己坏了不该让执行结果丢失
        return 0, "unknown"


def count_warnings(slot: str, text: str) -> int:
    """数告警行，用裁决端（check_evidence）的解析器。

    两处各写一套正则，迟早会一个说 33 条、一个说 0 条，然后没人知道该信哪个。
    只有 build 与 lint 有告警概念；其余槽位返回 0。
    """
    try:
        import check_evidence
        if slot == "build":
            return len(check_evidence.build_warnings(text))
        if slot == "lint":
            return len(check_evidence.lint_findings(text))
    except Exception:            # 解析器坏掉不能连带丢掉执行结果
        return 0
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="执行测试命令并写入带来源戳的日志")
    ap.add_argument("--root", default=".")
    ap.add_argument("--repo", default=".",
                    help="端仓路径（相对需求根）；多仓工作区按仓执行，单仓留空即 .")
    ap.add_argument("--slot", default="test-log", choices=SLOTS)
    ap.add_argument("--out", default="", help="日志路径；默认按槽位与阶段落 .trustee/ 下")
    ap.add_argument("--cmd", default="", help="直接给命令，跳过命令契约")
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    repo = paths.norm_repo(args.repo)
    repo_root = paths.repo_dir(root, repo)
    if repo != "." and not repo_root.is_dir():
        print(f"[ERROR] 端仓目录不存在: {repo_root}")
        return 2
    command = args.cmd.strip() or contract_path_command(root, args.slot, repo)
    # test-log 没单独配置时退到 test：多数框架的默认输出本来就含逐条用例行，
    # 逼用户额外维护一个「导出日志」的槽位，是把 skill 的方便成本转嫁给他。
    if not command and args.slot == "test-log":
        command = contract_path_command(root, "test", repo)
    if not command:
        where = "" if repo == "." else f"（端仓 {repo}）"
        print(f"[ERROR] 两级契约里都没有可用的 `{args.slot}` 命令 — 不猜命令{where}")
        print(f"        本轮：{paths.target(paths.COMMANDS_NAME, root)}"
              + (f" 的「## 仓库：{repo}」节" if repo != "." else ""))
        print(f"        项目：{repo_root / 'AGENTS.md'} 的「命令契约」段")
        print("        CHARTER 阶段先生成本轮契约：")
        print("          python3 <技能根>/scripts/L0/toolchain-probe.py --root . --write")
        print("        或本次显式指定：runtests.py --cmd \"<你的测试命令>\"")
        return 2

    command = _strip_tee(command)
    out = Path(args.out) if args.out else paths.repo_target("current_tests.txt", repo, root)
    if not out.is_absolute():
        # 相对路径按**项目根**展开，不从 cwd 算：cwd 可能不是项目根（`kickoff --root`
        # 允许在别处启动），那时 log 会写到另一个目录，而门禁按 root 去找同一份文件，
        # 结果是「明明跑过却报日志不存在」。
        # 裸文件名只对**登记过的工件名**走统一解析（与 `gate --test-log` 同一套落点）；
        # 随便一个名字不能因为「裸」就被塞进 `.trustee/`，那是别的口径。
        bare = out.parent == Path(".")
        out = paths.resolve(out, root) if bare and paths.stage_for(out.name) else (root / out)
    out.parent.mkdir(parents=True, exist_ok=True)

    started = datetime.now().astimezone()
    t0 = time.monotonic()
    try:
        proc = subprocess.run(command, shell=True, cwd=str(repo_root),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=args.timeout)
        body, code, timed_out = proc.stdout or "", proc.returncode, False
    except subprocess.TimeoutExpired as ex:
        body = (ex.output or "") if isinstance(ex.output, str) else ""
        code, timed_out = 124, True
    except OSError as ex:
        body, code, timed_out = f"[runtests] 无法执行: {ex}\n", 127, False

    out.write_text(body, encoding="utf-8")
    head, dirty = git_head(repo_root)
    n, fmt = count_cases(body)
    meta = {
        "tool": "runtests.py",
        "tool_version": 1,
        "slot": args.slot,
        "cmd": command,
        "cwd": str(repo_root),
        "repo": repo,
        "exit": code,
        "timed_out": timed_out,
        "log": str(out),
        "log_sha": sha256_of(out),
        "git_head": head,
        "git_dirty": dirty,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_s": round(time.monotonic() - t0, 2),
        "cases": n,
        "format": fmt,
        # 告警条数写进来源戳：build 的退出码为 0 时，这一项才是「编得干不干净」的唯一数字。
        "warnings": count_warnings(args.slot, body),
    }
    meta_path = Path(str(out) + ".meta.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rel = paths.display(str(out), root) if out.is_relative_to(root) else str(out)
    # lint 的退出码语义与测试不同：非 0 表示「有告警」，不是「这件事没成」。
    # 拿测试的词去描述它，会让人以为这份日志废了——它恰恰是基线比对要用的。
    if args.slot == "lint":
        state_word = "超时" if timed_out else ("无告警" if code == 0 else "有告警")
    else:
        state_word = "超时" if timed_out else ("通过" if code == 0 else "失败")
    if meta["warnings"]:
        state_word += f"，{meta['warnings']} 条告警"
    print(f"[{'OK' if code == 0 else 'FAIL'}] {args.slot} {state_word}：exit {code}，"
          f"解析到 {n} 个用例（{fmt}）")
    print(f"       日志 {rel}")
    print(f"       来源 {meta_path.name}：sha256 {meta['log_sha'][:16]}…"
          + (f"，HEAD {head[:7]}" if head else "") + (f"，工作区有未提交改动" if dirty else ""))
    if code != 0:
        if args.slot == "lint":
            print("       有告警不影响这份日志的效力：裁决比的是与基线的「新增」，不是总数。")
        elif args.slot == "test-log":
            print("       测试没通过时日志照样留下——它是事实，不是草稿；基线允许带既有失败，"
                  "当前日志里的新增失败由 replay_gate 相对基线裁决。")
        else:
            print("       测试没通过时日志照样留下——它是证据，不是草稿；但 gate 不会认它。")
    return code


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
