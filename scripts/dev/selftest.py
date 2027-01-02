#!/usr/bin/env python3
"""门禁自检矩阵：证明"门禁会拦"与"合规不误报"。

用法:
  python3 scripts/dev/selftest.py [--verbose] [--case NAME] [--list] [--jobs N]
                                  [--strict-tools]

为什么需要它（这是本 skill 的第一性要求）:
  一个永远返回 0 的门禁，和没有门禁没有区别，但它让人更放心——这比没有更危险。
  harness 纪律要求"评结果不评路径"：门禁本身也必须是可被评测的对象。
  因此每个 case 都用 expect.json 声明期望，脚本只做对齐，不做解释。

case 目录约定:
  selftest/cases/<case>/expect.json
  {
    "why": "这条用例防的是什么失效",
    "checks": [
      {"script": "check_spec.py", "args": ["spec.md"], "exit": 0, "contains": []}
    ]
  }
  - exit: 期望退出码（0 = 应放行，1 = 应拦截）
  - contains: 期望出现在 stdout+stderr 的关键词（用于确认"拦对了地方"，而非只是崩了）
  - not_contains: 不应出现的内容。用来钉住"过期提示不许回来"——只断言存在
    的护栏放行不了这类回归：多打一行错的命令，关键词仍然全在。
  - file_contains / file_not_contains: 形如 "路径::内容"，断言脚本跑完后**写出来的
    文件**里有没有这句话。有些承诺不在 stdout 里，而在 `.trustee/README.md` 这种
    「用户唯一会看」的文件里——只看 stdout 的用例发现不了它已经停在第一天。
  - cwd: 相对用例目录的执行位置，默认用例根。真实工程里命令是从
    `.trustee/SPEC/` 这类阶段目录敲出来的，「换个目录就找不到根」必须能测。
  - requires: 该条检查依赖的外部命令名列表（如 ["node"]）。本机没有时标为
    SKIP 而不是 FAIL——install.sh 会在用户机器上跑整份自检，依赖非 Python
    工具链的用例（多语言工程 e2e）缺工具不该让安装失败。CI 与开发机用
    `--strict-tools` 把 SKIP 当失败，保证覆盖不会静默消失。

退出码: 0 = 全部符合期望；1 = 有偏差；2 = 用法/环境错误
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

import argparse
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "selftest" / "cases"
# 单条检查的默认超时。复制整仓的用例（doc-index-guard 每个场景一份干净副本）
# 会稳定跑到 30s 上下，用默认值等于让"机器慢一点"变成"门禁回归失败"。
# expect.json 里可以按条覆盖，别把默认值调大——那会让真卡死的用例多等。
TIMEOUT = 30


def discover(only: str | None) -> list[Path]:
    if not CASES.exists():
        return []
    dirs = sorted(p for p in CASES.iterdir() if p.is_dir() and (p / "expect.json").exists())
    return [d for d in dirs if only is None or d.name == only]


def build_cmd(check: dict) -> tuple[list[str], Path]:
    """按 runner 组装命令。

    默认 python（scripts/ 下的门禁）；sh 用于发布物本身——install.sh 坏了，
    新用户在第一步就失败，而且它带有 rm -rf，比任何门禁都需要回归测试。
    """
    args = [str(a) for a in check.get("args", [])]
    runner = check.get("runner", "python")
    if runner == "python":
        # 脚本按阶段分桶后，用例只写裸名：这里按名字找，找到哪一层是索引的事。
        path = next(iter(sorted((ROOT / "scripts").rglob(check["script"]))), None) \
            or (ROOT / "scripts" / check["script"])
        return [sys.executable, str(path), *args], path
    if runner == "sh":
        path = ROOT / check["script"]
        return ["sh", str(path), *args], path
    raise SystemExit(f"[ERROR] 未知 runner: {runner}")


def build_env(case_dir: Path, check: dict) -> dict[str, str]:
    """子进程环境：隔离宿主 git 配置（GIT_CONFIG_GLOBAL/NOSYSTEM），再按 check.env 覆盖。"""
    env = os.environ.copy()
    # 并发跑用例时不要在仓库里写 __pycache__：既污染 git status，也让并行进程互踩。
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # 用例里的 `git init` / `git commit` 必须只受用例自己控制。
    # 原先它们继承宿主机（或 Agent 环境）的全局配置，于是同一个仓库在两台机器上
    # 结论不同：装了 commit-msg 钩子要求 Co-authored-by 的环境、开了 commit.gpgsign
    # 而没配签名密钥的环境、把 init.defaultBranch 设成别的名字的环境，各让一批用例
    # 失败——实测一份「提交必须带 trailer」的全局钩子能让 7 个用例同时变红，而它们
    # 测的门禁逻辑一条都没错。这类失败最坏的后果不是误报本身，是人开始习惯
    # 「自检有几条红的，正常」。要测环境相关的行为，用例自己用 env 声明。
    # 注意是**覆盖**不是 setdefault：宿主或 Agent 环境一旦设了 GIT_CONFIG_GLOBAL，
    # setdefault 就会把它原样传下去，隔离当场失效（实测：父进程设了指向敌意配置的
    # GIT_CONFIG_GLOBAL，7 条用例照旧全红）。要测环境相关的行为，用例自己用 env 声明，
    # 那一层在下面覆盖，晚于这里。
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    for k, v in (check.get("env") or {}).items():
        env[str(k)] = str(v).replace("{case}", str(case_dir))
    return env


def _seed_handoff_doc(role: str, perspective: bool = False) -> str:
    """槽位产物的交接体占位（视角槽位写 `## 理解条目` 表，其余写 `## 交接` 四节）。"""
    if perspective:
        return ("\n## 理解条目\n\n| ID | 条目 | 依据 |\n|---|---|---|\n"
                "| P-01 | 夹具理解条目 | raw.md 第 1 节 |\n")
    return "\n".join([
        "",
        "## 交接",
        "",
        "### 产出与落点",
        "- 夹具占位：产出已按阶段落盘",
        "",
        "### 关键发现",
        "- 夹具占位：无（本文件只用于让门禁通过，不参与断言）",
        "",
        "### 未决与风险",
        "- 无",
        "",
        "### 对下游的约束",
        "- 遵守 spec.md 与各阶段产物",
        "",
    ])


def _seed_code_review_doc() -> str:
    """单元记录的 `## 代码审查` 节占位：gate coder_unit 要核它（结构，不判质量）。"""
    return "\n".join([
        "",
        "## 代码审查",
        "",
        "- 审查者：代码审查者（夹具占位）",
        "- 独立性：独立 — 载体：selftest 夹具",
        "- 审查对象：本单元改动（夹具占位）",
        "",
        "### 发现",
        "",
        "- 无实质发现 — 夹具预置：门禁的结构核查由 selftest 覆盖",
        "",
    ])


def seed_handoffs(target: Path) -> int:
    """给夹具铺一套结构合规的槽位产物交接体（夹具专用，不是产品行为）。

    两种模式同一规则：gate 核本槽位的交接体；流程夹具要测的是门禁本身，不该被
    「没写交接节」挡住；隔离复制后默认给各 handoff 槽位产物补上占位交接节。
    要测「缺交接被拒」的用例，在 expect.json 写 `"seed_handoffs": false`
    （或像 multi-handoff 那样自建项目目录）。已有文件不覆盖正文：夹具可以先放
    畸形产物再调用本函数只补缺的交接节。coder 的单元按 workorders.md 的 `## DS-xx` 生成。
    """
    import paths  # noqa: PLC0415

    units: list[str] = []
    for wo in sorted(target.rglob("workorders.md")):
        if ".git" in wo.parts:
            continue
        text = wo.read_text(encoding="utf-8", errors="ignore")
        for uid in re.findall(r"^##\s+(DS-\d+)", text, flags=re.M):
            if uid not in units:
                units.append(uid)

    def seed_one(name: str, perspective: bool = False) -> None:
        p = paths.target(name, target)
        p.parent.mkdir(parents=True, exist_ok=True)
        block = _seed_handoff_doc(name, perspective)
        is_unit = paths.is_unit_slot(name)
        if not p.exists():
            text = f"# {name}（夹具占位）\n" + block
            if is_unit:
                text += _seed_code_review_doc()
            p.write_text(text, encoding="utf-8")
            return
        text = p.read_text(encoding="utf-8", errors="ignore")
        if perspective:
            if "## 理解条目" in text and "P-01" in text:
                return
        elif "## 交接" in text:
            if is_unit and "## 代码审查" not in text:
                p.write_text(text.rstrip("\n") + "\n" + _seed_code_review_doc(),
                             encoding="utf-8")
            return
        text = text.rstrip("\n") + "\n" + block
        if is_unit and "## 代码审查" not in text:
            text += _seed_code_review_doc()
        p.write_text(text, encoding="utf-8")

    for s in paths.SLOTS:
        if not s.get("handoff"):
            continue
        if s.get("block") == "per_unit":
            for uid in units:
                seed_one(s["id"].replace("<DS>", uid), False)
        else:
            seed_one(s["id"], s["id"].startswith("SPEC-perspective-"))
    # 三视角合并产物不是 handoff 槽位，但 SPEC 阶段必过；夹具流程要测的是门禁本身，
    # 不该被「视角合并还没写」挡住。
    pm = paths.target("perspective-merge.md", target)
    if not pm.exists():
        pm.parent.mkdir(parents=True, exist_ok=True)
        pm.write_text(
            "# 视角比对\n\n## 理解视角比对\n\n"
            "| ID | A 功能视角 | B 场景视角 | C 约束反例视角 | 一致 | 消解依据 |\n"
            "|---|---|---|---|---|---|\n"
            "| P-01 | 功能：跑通流程 | 场景：按夹具走一遍 | 反例：空档保持断开 | yes | — |\n",
            encoding="utf-8")
    return 0


def run_check(case_dir: Path, check: dict) -> tuple[bool, str, list[str], list[str]]:
    """返回 (ok, reason, cmd, missing_tools)。缺 requires 工具时 ok=True + missing 非空。"""
    cmd, script = build_cmd(check)
    if not script.exists():
        return False, f"脚本不存在: {check['script']}", cmd, []
    missing_tools = [t for t in (check.get("requires") or []) if not shutil.which(str(t))]
    if missing_tools:
        return True, "", cmd, missing_tools
    # env: 覆盖单条检查的环境变量。值里的 {case} 展开成用例目录——
    # 没有它就没法测"按 HOME 探测客户端目录"这类行为，只能测不需要环境的路径。
    env = build_env(case_dir, check)
    limit = int(check.get("timeout") or TIMEOUT)
    # cwd: 默认在用例根跑。要钉「在阶段目录里跑也成立」时必须能站在别处——
    # AI 在真实工程里就是从 `.trustee/SPEC/` 这种目录敲命令的。
    cwd = case_dir
    if check.get("cwd"):
        cwd = (case_dir / str(check["cwd"])).resolve()
        if not cwd.is_dir():
            return False, f"cwd 不存在: {check['cwd']}", cmd, []
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=limit, env=env,
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, f"超时 {limit}s", cmd, []
    output = (proc.stdout or "") + (proc.stderr or "")
    want_exit = check.get("exit", 0)
    missing = [k for k in check.get("contains", []) if k not in output]
    # not_contains：护栏不能只证「有」，还要能证「没有」。
    # 上一轮就是这样漏的——next 多打了一行过期的「另一份也要记一次」，而用例只
    # 断言 gwt.md 出现过，于是输出里多一条会指挥第二次 gate 的命令，检查依然全绿。
    banned = [k for k in check.get("not_contains", []) if k in output]
    if proc.returncode != want_exit:
        return False, f"期望 exit {want_exit} 实得 {proc.returncode}", cmd, []
    if missing:
        return False, "缺少关键词: " + ", ".join(missing), cmd, []
    if banned:
        return False, "出现了不该有的内容: " + ", ".join(banned), cmd, []
    # file_contains / file_not_contains：有些承诺不在 stdout 里，而在写出来的文件里。
    # `.trustee/README.md` 就属于这类——1.3.0 之前它只在 kickoff 那一刻生成，之后
    # 永远停在第一天，任何只看 stdout 的用例都不会发现「用户唯一会看的那页已经不
    # 描述当前状态了」。
    for key, want in (("file_contains", True), ("file_not_contains", False)):
        spec = check.get(key)
        if not spec:
            continue
        rel, _, needle = spec.partition("::")
        f = case_dir / rel
        if not f.exists():
            return False, f"文件不存在: {rel}", cmd, []
        hit = needle in f.read_text(encoding="utf-8")
        if hit != want:
            return False, (f"{rel} 应{'包含' if want else '不包含'}『{needle}』"), cmd, []
    return True, "", cmd, []


def main() -> int:
    ap = argparse.ArgumentParser(description="门禁自检矩阵")
    ap.add_argument("--verbose", action="store_true", help="失败时打印脚本原始输出")
    ap.add_argument("--case", help="只跑某个 case")
    ap.add_argument("--list", action="store_true", help="列出全部 case")
    ap.add_argument("--jobs", type=int, default=0,
                    help="并发用例数（默认 0=自动：min(8, CPU)；1=串行，便于逐条调试）")
    ap.add_argument("--strict-tools", action="store_true",
                    help="把缺 requires 工具的 SKIP 当成失败（CI 用，防覆盖静默消失）")
    args = ap.parse_args()

    cases = discover(args.case)
    if not cases:
        print(f"[ERROR] 未找到用例目录 {CASES}" + (f"（--case {args.case}）" if args.case else ""))
        return 2
    if args.list:
        for c in cases:
            meta = json.loads((c / "expect.json").read_text(encoding="utf-8"))
            print(f"{c.name:<24} {meta.get('why', '')}")
        return 0

    def run_case(case: Path) -> tuple[list[tuple], Path | None]:
        meta = json.loads((case / "expect.json").read_text(encoding="utf-8"))
        workdir = case
        tmp: Path | None = None
        # isolate：用例会写文件时，先复制到临时目录再跑。
        # 否则第二次运行会读到上一次的产物，把"状态残留"误判成"门禁行为变了"。
        if meta.get("isolate"):
            tmp = Path(tempfile.mkdtemp(prefix=f"selftest-{case.name}-"))
            workdir = tmp / case.name
            # 上一次失败的运行会在用例目录里留下 .trustee/（状态 + 生成的工件），
            # 复制进去会让"干净机器上通过、脏机器上失败"。隔离必须从干净状态开始；
            # 旧布局的 .trustee/ 一并忽略，避免历史残留参与判定。
            # keep_state：用例的夹具本身就是 .trustee/state.json（测状态篡改/指纹失效）。
            # 不复制它，用例就没有被测对象；而就地跑会让写入落到仓库里。
            ignore = [".ai-workflow", "__pycache__", "*.pyc"]
            shutil.copytree(case, workdir, ignore=shutil.ignore_patterns(*ignore))
            if not meta.get("keep_state"):
                for stale in (".trustee/state.json", ".trustee/README.md"):
                    fp = workdir / stale
                    if fp.exists():
                        fp.unlink()
            # 夹具默认铺一份结构合规的交接单：流程夹具要测的是门禁本身，
            # 不是「要不要写交接单」；要测缺失就在 expect.json 写 "seed_handoffs": false。
            if meta.get("seed_handoffs", True) and not meta.get("keep_state"):
                seed_handoffs(workdir)
        rows: list[tuple] = []
        for check in meta.get("checks", []):
            label = " ".join([check["script"], *map(str, check.get("args", []))])
            ok, reason, cmd, missing_tools = run_check(workdir, check)
            rows.append((case.name, label, f"{check.get('exit', 0)}", ok, reason, cmd,
                         workdir, check, missing_tools))
        return rows, tmp

    # 用例之间互不共享工作目录（会写的都 isolate 到自己的临时目录），按用例并发：
    # 一个用例内部的 check 仍按顺序跑（同一个夹具可能前后依赖），只是多条用例同时跑。
    #
    # 提交顺序按「声明的最长超时」降序（长任务先跑）：按用例名顺序时，1500 文件大仓
    # 与全流程 E2E 这类十几秒的用例可能排在队尾，前面几轮短任务跑完后只剩它一个在
    # 耗着，尾部延迟白等。结果仍按原用例顺序归一，输出表不乱。
    def _weight(case: Path) -> int:
        try:
            meta = json.loads((case / "expect.json").read_text(encoding="utf-8"))
            return max((int(c.get("timeout") or TIMEOUT) for c in meta.get("checks", [])),
                       default=TIMEOUT)
        except (OSError, ValueError):
            return TIMEOUT

    jobs = args.jobs or min(8, os.cpu_count() or 1)
    jobs = max(1, min(jobs, len(cases)))
    if jobs == 1:
        results = [run_case(c) for c in cases]
    else:
        order = sorted(range(len(cases)), key=lambda i: (-_weight(cases[i]), i))
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            got = list(pool.map(run_case, [cases[i] for i in order]))
        by_idx = dict(zip(order, got))
        results = [by_idx[i] for i in range(len(cases))]
    rows: list[tuple] = []
    temps: list[Path] = []
    for case_rows, tmp in results:
        rows.extend(case_rows)
        if tmp is not None:
            temps.append(tmp)

    width = max(len(r[1]) for r in rows)
    print(f"{'CASE':<24}{'CHECK':<{width + 2}}{'WANT':<6}{'RESULT'}")
    print("-" * (24 + width + 2 + 12))
    unexpected = 0
    skipped = 0
    for case, label, want, ok, reason, cmd, workdir, check, missing_tools in rows:
        if missing_tools:
            names = "/".join(missing_tools)
            if args.strict_tools:
                unexpected += 1
                ok = False
                result = f"FAIL 缺依赖工具 {names}（--strict-tools）"
            else:
                skipped += 1
                result = f"SKIP(本机无 {names})"
        elif ok:
            result = "PASS(放行)" if want == "0" else "PASS(拦截)"
        else:
            unexpected += 1
            result = "FAIL " + reason
        print(f"{case:<24}{label:<{width + 2}}{want:<6}{result}")
        if not ok and args.verbose:
            # 用真实命令重放，而不是从 label 反解析——参数含空格时反解析会跑成别的命令
            limit = int(check.get("timeout") or TIMEOUT)
            case_dir = workdir
            try:
                proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                                      timeout=limit, env=build_env(case_dir, check))
                print((proc.stdout + proc.stderr).rstrip())
            except subprocess.TimeoutExpired:
                print(f"[超时 {limit}s]")
            print()

    for tmp in temps:
        shutil.rmtree(tmp, ignore_errors=True)

    total = len(rows)
    print("-" * (24 + width + 2 + 12))
    tail = f", {skipped} skipped" if skipped else ""
    print(f"{total} checks, {unexpected} unexpected{tail}")
    if skipped:
        print(f"缺依赖工具的 {skipped} 条检查未运行（本机没有对应命令）；CI 用 --strict-tools 禁止跳过")
    if unexpected:
        print("门禁行为与期望不符：要么该拦没拦（危险），要么合规被误报（会训练用户绕过门禁）")
        return 1
    return 0


if __name__ == "__main__":
    # 夹具脚本（verify.sh / e2e.py）自建项目目录时用它补交接单；不进 argparse 的
    # 公开用法，避免被当成用户命令。
    if len(sys.argv) == 3 and sys.argv[1] == "--seed-handoffs":
        sys.exit(seed_handoffs(Path(sys.argv[2]).resolve()))
    sys.exit(main())
