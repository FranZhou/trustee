#!/usr/bin/env python3
"""证据核验器：把勘察文档声称的『事实』回译到真实代码库逐条核对。

这是 SURVEY / VERIFY 的硬闸门——check_reality.py 只验『文档格式』，
本脚本验『文档说的事实是否真的成立』。二者必须同时过。

用法:
  python3 verify_evidence.py <reality-audit.md> <项目根目录> [--test-log <测试输出文件>]
                             [--mutation-report <muter 的 mutation.json>]
                             [--at <版本标识>]

`--at`：按**当时那一版**核对，而不是按现在的源码。勘察写的是改动前的事实，
到 VERIFY 拿改完的代码重跑，「命中 0 处」自然变成几十处，诚实的勘察被判失实
（实测 0 → 24）。所以 VERIFY 复核 SURVEY 的数字时必须绑快照。
版本标识可以是 git commit，也可以是非 git 项目的基线快照号 `snap-…`
（loopctl 存在 `.trustee/.snapshots/`；两种都取不到时退回当前源码并说明基准）。

核对项（确定性优先，避免口径误伤）:
  1. 现状侧/复用位置的『文件:行号』——文件存在、行号有效、附近含声称的符号
  2. 勘察证据的搜索命中数——仅对能回译的命令型检索（rg/grep/find-references）
     重跑等价搜索，声称数与实际数差异过大才报警；其他方法只核事实不猜口径
  3. 可见性自洽——声称 internal/private 但代码实际 public（越界风险评估失真）
  4. 基线结果——若传 --test-log，解析实际测试数与文档基线核对
  5. 变异存活——若传 --mutation-report，涉及文件存在存活变异体则『无回归』结论不可信
     （测试照着实现写时，正例永远绿；变异存活说明断言没咬住行为）

设计原则:
  - 静默即通过；失败才输出，避免把搜索结果塞进上下文。
  - 命中数用『数量级 + 上下界』判定，因为『调用方』口径本身有歧义，
    只对『声称 0/极少但实际大量』『声称很多但实际为 0』这类造假报警。
  - 不评路径评结果：不看作者怎么搜的，只看声称的事实是否成立。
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

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# 扫描范围：代码与文档同级。方法论、配置、文档驱动的仓库里，
# 勘察对象就是 md/yaml，只扫源码会让"命中数"恒为 0，把诚实文档判成幻觉。
EXTS = {".swift", ".m", ".h", ".mm", ".py", ".ts", ".tsx", ".js", ".jsx",
        ".java", ".kt", ".rb", ".go", ".rs", ".md", ".mdx", ".rst", ".json",
        ".yml", ".yaml", ".toml", ".sh", ".sql"}
SKIP_DIRS = {".build", "DerivedData", ".git", "Pods", ".swiftpm",
             "node_modules", "__pycache__", ".venv", "dist"}
LOC_RE = re.compile(r"([\w/.\-]+\.(?:swift|m|h|mm|py|ts|tsx|js|jsx|java|kt|rb|go|rs|"
                    r"md|mdx|rst|json|ya?ml|toml|sh|sql)):(\d+)")


def local_snapshot(workspace: Path, rev: str) -> Path | None:
    """非 git 项目的基线快照：`.trustee/.snapshots/<rev>/` 是当时的文本副本。

    拷到临时目录再返回：调用方可能合并/清理返回的目录（与 git 快照同一约定）。
    """
    src = workspace / ".trustee" / ".snapshots" / rev
    if not src.is_dir():
        return None
    tmp = Path(tempfile.mkdtemp(prefix="trustee-snap-"))
    try:
        shutil.copytree(src, tmp, dirs_exist_ok=True)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    return tmp


def snapshot_root(root: Path, rev: str, limit: int = 6000) -> Path | None:
    """把 rev 时刻的树铺到临时目录，让核对读到当时的字节。

    git 仓：只铺普通文件（blob），并且一次 `cat-file --batch` 拉完——逐个
    `git show` 在几千个文件的仓库上会把门禁拖成分钟级。
    非 git 项目：`--at snap-…` 直接读 loopctl 存下的文本快照副本。
    取不到副本时返回 None，调用方退回当前工作区（宁可沿用旧行为，也不要
    因为没有快照就静默判通过）。
    """
    if rev.startswith("snap-"):
        return local_snapshot(root, rev)
    # 端仓是同一个 git 仓的子目录（monorepo 式多仓）时，ls-tree 的默认路径相对 cwd，
    # 而 `rev:path` 取对象按仓库根解析——不先用 --full-name + show-prefix 对齐，
    # 子目录仓会取到父仓同名文件或直接缺对象。独立 git 仓 prefix 为空，行为不变。
    try:
        pref = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-prefix"],
                              capture_output=True, text=True, timeout=60)
        prefix = pref.stdout.strip() if pref.returncode == 0 else ""
        ls = subprocess.run(["git", "-C", str(root), "ls-tree", "-r", "--name-only",
                             "--full-name", rev],
                            capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    if ls.returncode != 0:
        return None
    names = [n for n in ls.stdout.splitlines()
             if n.strip() and n.startswith(prefix)][:limit]
    if not names:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="trustee-snap-"))
    try:
        proc = subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        assert proc.stdin and proc.stdout
        for full in names:
            proc.stdin.write(f"{rev}:{full}\n".encode())
            proc.stdin.flush()
            head = proc.stdout.readline().decode("utf-8", "replace").split()
            if len(head) < 3 or head[1] != "blob":
                continue                      # 子模块 / 取不到的对象：跳过
            size = int(head[2])
            body = proc.stdout.read(size)
            proc.stdout.read(1)               # 对象内容后的换行
            rel = full[len(prefix):]
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(body)
        proc.stdin.close()
        proc.wait(timeout=60)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    return tmp


def field(body: str, name: str) -> str:
    m = re.search(rf"^-\s*{re.escape(name)}[：:]\s*(.*)$", body, re.M)
    return m.group(1).strip() if m else ""


def parse_cases(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^##\s+(C-\d+).*$", text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def iter_files(root: Path, path_hint: str | None):
    base = root / path_hint if path_hint and (root / path_hint).exists() else root
    if base.is_file():
        yield base
        return
    for p in base.rglob("*"):
        if p.suffix in EXTS and not any(d in p.parts for d in SKIP_DIRS):
            yield p


def count_matches(root: Path, pattern: str, path_hints, exts: set[str] | None = None) -> int:
    # 口径必须和文档里那条搜索命令一致，否则"回译核对"会变成自己编一套算法再判文档造假。
    # 1) grep BRE 的 `a\|b` 与 rg/Python 的 `a|b` 是同一个意思；不归一化就会把
    #    第一个词当成带反斜杠的字面量，永远匹配不到（实测误报"声称 4 实际 1"）。
    # 2) `grep -rn "pat" src tests` 扫的是两个目录，只取第一个提示会把 tests 漏掉。
    # 3) `--include=*.py` 限定后缀；忽略它会把 .md / .json 一起数进去（实测 4 → 42）。
    pattern = pattern.replace(r"\|", "|")
    words = [w.strip() for w in pattern.split("|") if w.strip()] or [pattern]
    compiled: list[re.Pattern] = []
    for w in words:
        ident = bool(re.fullmatch(r"\w+", w))
        compiled.append(re.compile((r"\b" + re.escape(w) + r"\b") if ident else re.escape(w)))
    if isinstance(path_hints, str) or path_hints is None:
        path_hints = [path_hints]
    files: dict[Path, None] = {}
    for hint in path_hints or [None]:
        for f in iter_files(root, hint):
            if exts and f.suffix not in exts:
                continue
            files[f] = None
    total = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        total += sum(1 for line in text.splitlines() if any(rx.search(line) for rx in compiled))
    return total


def first_pattern(evidence: str) -> tuple[str, list[str] | None, set[str] | None]:
    """从勘察证据里提取被搜索的符号、**搜索范围**与**后缀限定**。

    范围与限定必须一并读出来：文档写 `grep ... --include=*.py src tests`，核对却
    整仓连 .md 一起数，等于自己换了一套口径再判文档失实。
    """
    tail = ""
    cmd = re.search(r"\b(?:rg|grep)\b(?:\s+-[\w]+)*\s+[\"'`]([^\"'`]+)[\"'`]", evidence)
    if cmd:
        pattern = cmd.group(1)
        tail = re.split(r"[`；;]|命中|\b\d+\s*(?:matches?|hits?|occurrences?)\b",
                        evidence[cmd.end():], flags=re.I)[0]
    else:
        lsp = re.search(r"find-references\s+[\"'`]([^\"'`]+)[\"'`]", evidence)
        if not lsp:
            # 非命令型检索（IDE / codegraph / MCP / 自然语言描述）：口径与范围
            # 无法回译，不做命中数核对——不能拿自己猜的一套口径判文档失实。
            return "", [], None
        pattern = lsp.group(1)
    # `--include=*.py` → 只数 .py；先取出来，再把整个 flag 从路径串里抹掉
    exts = {m.group(1) for m in re.finditer(r"--include[= ]\*(\.[\w]+)", tail)}
    tail = re.sub(r"--?[A-Za-z][\w-]*(?:=[^\s`]+)?", "", tail)
    hints = [t for t in re.findall(r"[\w./\-]+", tail) if "*" not in t and "?" not in t]
    if not hints:
        m = re.search(r"\b(Sources?|Tests?|src|tests|app|lib)(?:/[\w/\-]+)?", evidence)
        hints = [m.group(0).rstrip("/")] if m else []
    # 去重保序；返回 None 表示"整仓扫描"
    return pattern, list(dict.fromkeys(hints)) or None, exts or None


def claimed_counts(evidence: str) -> list[int]:
    # 一次扫完两种写法，不叠加两个正则：否则「命中 2 处」会被两条各记一次。
    return [int(a or b) for a, b in re.findall(
        r"命中\s*(\d+)\s*处|(?<![\w.])(\d+)\s*(?:matches?|hits?|occurrences?)\b",
        evidence, re.I)]


def search_claims(evidence: str) -> list[tuple[str, list[str] | None, set[str] | None, int]]:
    """把勘察证据里的「检索命令」与「命中 N 处」按出现顺序成对返回。

    一条勘察证据常写多次检索（`grep … tests/` 命中 0 处；`grep … calcure/` 命中 4 处）。
    只取第一条命令去配全部命中数，会把第二条命令的命中数算到第一条头上，
    把诚实的文档判成「疑似幻觉证据」。分段以 ；/;/换行 为界，反引号内的分隔符不算。
    """
    segs: list[str] = []
    cur: list[str] = []
    in_tick = False
    for ch in evidence:
        if ch == "`":
            in_tick = not in_tick
        if ch in "；;\n" and not in_tick:
            segs.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    segs.append("".join(cur))
    out: list[tuple[str, list[str] | None, set[str] | None, int]] = []
    for seg in segs:
        pattern, hints, exts = first_pattern(seg)
        counts = claimed_counts(seg)
        if not pattern or not counts:
            continue
        if len(counts) == 1:
            out.append((pattern, hints, exts, counts[0]))
        else:
            # 同一段里一条命令配多个数字：无从判断哪个属于它，沿用整段核对
            out.extend((pattern, hints, exts, c) for c in counts)
    if not out:
        # 切分后对不上任何一对：退回整字段一次性提取
        pattern, hints, exts = first_pattern(evidence)
        if pattern:
            out.extend((pattern, hints, exts, c) for c in claimed_counts(evidence))
    return out


def line_near(root: Path, loc: tuple[str, str], window: int = 3) -> str:
    rel, ln = loc
    p = root / rel
    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return ""
    i = int(ln) - 1
    if i < 0 or i >= len(lines):
        return ""
    return "\n".join(lines[max(0, i - window) : i + window + 1])


def actual_visibility(near: str) -> str:
    for v in ("public", "fileprivate", "private", "internal"):
        if re.search(r"\b" + v + r"\b", near):
            return v
    return "internal"  # Swift 默认


def parse_test_log(log_path: Path) -> int | None:
    """返回日志里的 case 数。优先逐 case 解析（平台无关），再退汇总行。

    逐 case 优先的理由：汇总行（"128 passed"）只能证明总数，且格式各平台不同；
    逐 case 日志与 replay_gate 用同一套解析器，口径才一致——两处各写一套，
    会出现"基线核对说 128、闸门说 0"的自相矛盾。
    """
    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    try:
        from replay_gate import detect_cases
        cases, _ = detect_cases(text, "auto", None)
        if cases:
            # 口径与 check_reality / codebase-reality.md 一致：只数「可执行且已通过」
            # 的用例；把 SKIPPED 算进 N 会让 956 passed + 25 skipped 的项目被
            # verify_evidence 判成「基线数字失实」（rich 实测撞到）。
            return sum(1 for status in cases.values() if status == "PASS")
    except Exception:
        pass
    m = re.search(r"Executed\s+(\d+)\s+tests?", text)
    if m:
        return int(m.group(1))
    nums = [int(n) for n in re.findall(r"(\d+)\s+passed", text, re.I)]
    return max(nums) if nums else None


def parse_test_failures(log_path: Path) -> int | None:
    """返回日志里的失败 case 数（口径同 replay_gate：只数 FAIL，SKIP 不算失败）。

    基线允许带既有失败，所以「失败数」和「通过数」一样要被回译核对：
    日志里明明有 1 条 FAIL，文档却只写「3 passed, 0 failed」是假陈述；写个
    「1 failed」才能让读者知道交付时还有一笔没还的债。
    """
    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    try:
        from replay_gate import detect_cases
        cases, _ = detect_cases(text, "auto", None)
        if cases:
            return sum(1 for status in cases.values() if status == "FAIL")
    except Exception:
        pass
    m = re.search(r"(\d+)\s+failed", text, re.I)
    return int(m.group(1)) if m else None


# ---------------- 变异测试报告（Muter） ----------------

def _is_survived(mutant: object) -> bool:
    if not isinstance(mutant, dict):
        return False
    if "survive" in str(mutant.get("status", "")).lower():
        return True
    return mutant.get("survived") is True


def _iter_groups(node: object, key: str = ""):
    """递归找出所有包含 mutants 列表的节点，产出 (文件路径, 变异体列表)。"""
    if isinstance(node, dict):
        if isinstance(node.get("mutants"), list):
            path = (node.get("path") or node.get("file")
                    or node.get("fileName") or node.get("filePath") or key)
            yield str(path or ""), node["mutants"]
        for k, v in node.items():
            yield from _iter_groups(v, str(k))
    elif isinstance(node, list):
        for v in node:
            yield from _iter_groups(v, key)


def parse_mutation_report(path: Path) -> dict[str, int]:
    """返回 {文件路径: 存活变异体数}。

    Muter 各版本的 JSON 结构有差异（顶层按文件名分组或按路径分组），
    所以不绑定 schema，只找 "mutants" 列表并向上找路径字段；
    JSON 解析失败时退化为文本扫描，保证旧版本报告也能用。
    """
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}

    out: dict[str, int] = {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        current = ""
        for line in raw.splitlines():
            m = re.search(r"([\w/.\-]+\.(?:swift|m|mm|kt|java|ts|js|py|go|rb))", line)
            if m:
                current = m.group(1)
            if "survived" in line.lower() and current:
                out[current] = out.get(current, 0) + 1
        return out

    for file_path, mutants in _iter_groups(data):
        n = sum(1 for m in mutants if _is_survived(m))
        if n and file_path:
            out[file_path] = out.get(file_path, 0) + n
    return out


def survived_for(report: dict[str, int], rel_path: str) -> int:
    """按完整路径或同名文件匹配（报告常用绝对路径，审计文档常用相对路径）。"""
    base = Path(rel_path).name
    for key, n in report.items():
        if key == rel_path or Path(key).name == base:
            return n
    return 0


def _option_values(args: list[str], flag: str) -> list[str]:
    vals: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == flag and i + 1 < len(args):
            vals.append(args[i + 1])
            i += 2
        else:
            i += 1
    return vals


def _norm_repo(repo: str) -> str:
    r = repo.strip().strip("`").strip()
    while r.startswith("./"):
        r = r[2:]
    return (r.rstrip("/") or ".")


def snapshot_multi(root: Path, at_vals: list[str]) -> tuple[Path | None, str]:
    """按 `--at [repo=]rev` 各铺一份快照，叠成需求根的同一视图。

    单仓（无 repo 前缀或 repo 为 `.`）走原行为；多仓逐仓铺到 `<tmp>/<repo>/`，
    文档里的路径仍按需求根写（`server/src/x.py`）。任一仓快照取不到就整份退回
    当前工作区——宁可沿用旧行为，也不要静默拿半份旧码判通过。
    """
    pairs: list[tuple[str, str]] = []
    for v in at_vals:
        if "=" in v:
            repo, rev = v.split("=", 1)
            pairs.append((_norm_repo(repo), rev.strip()))
        else:
            pairs.append((".", v.strip()))
    if len(pairs) == 1 and pairs[0][0] == ".":
        repo, rev = pairs[0]
        snap = snapshot_root(root, rev) if rev else None
        label = rev if rev.startswith("snap-") else rev[:7]
        if snap:
            return snap, f"（按 {label} 的源码核对）"
        return None, f"（{label or '指定版本'} 的快照取不到，按当前源码核对）"
    combined = Path(tempfile.mkdtemp(prefix="trustee-snap-root-"))
    ok = True
    labels: list[str] = []
    for repo, rev in pairs:
        if not rev:
            ok = False
            break
        base = root if repo == "." else root / repo
        # 非 git 快照存在需求根（.trustee/.snapshots）；git 仓在端仓目录里取对象。
        snap = (local_snapshot(root, rev) if rev.startswith("snap-")
                else snapshot_root(base, rev))
        if not snap:
            ok = False
            break
        dest = combined if repo == "." else combined / repo
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(snap, dest, dirs_exist_ok=True)
        shutil.rmtree(snap, ignore_errors=True)
        labels.append(f"{repo}@{rev[:7]}" if repo != "." else rev[:7])
    if not ok:
        shutil.rmtree(combined, ignore_errors=True)
        return None, "（按仓快照取不到，按当前源码核对）"
    return combined, f"（按 {'、'.join(labels)} 的源码核对）"


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 2:
        print("用法: python3 verify_evidence.py <reality-audit.md> <项目根目录> "
              "[--test-log <file>] [--mutation-report <mutation.json>] [--at <git rev>]")
        return 2
    audit, root = Path(args[0]), Path(args[1])
    if not audit.exists() or not root.exists():
        print(f"[ERROR] 文件/目录不存在: {audit} / {root}")
        return 2

    # 核对基准：给了 --at 就按那一版的文件核对。勘察记录的是改动前的现状，
    # 到 VERIFY 用改完的代码重数命中数，诚实的「0 处」会变成几十处——那不是造假，
    # 是核对的时间点错了。快照取不到时退回工作区，并在失败信息里说明基准。
    # 多仓：--at server=<sha> --at app=<sha> 逐仓铺快照，叠成需求根视图。
    snap = None
    basis = ""
    at_vals = _option_values(args, "--at")
    if at_vals:
        snap, basis = snapshot_multi(root, at_vals)
    read_root = snap or root

    text = audit.read_text(encoding="utf-8")
    problems: list[str] = []
    cases = parse_cases(text)

    mutation_report: dict[str, int] = {}
    if "--mutation-report" in args:
        mi = args.index("--mutation-report")
        mpath = Path(args[mi + 1]) if mi + 1 < len(args) else None
        if mpath and mpath.exists():
            mutation_report = parse_mutation_report(mpath)
        else:
            problems.append(f"变异报告不存在或未给出: {mpath} — 无法判断测试是否咬住实现")

    for cid, body in cases:
        # ---- 1. 文件:行号存在性 ----
        for label in ("现状侧", "复用位置"):
            value = field(body, label)
            if not value:
                continue
            for loc in LOC_RE.findall(value):
                rel, ln = loc
                p = read_root / rel
                if not p.exists():
                    problems.append(f"{cid} {label}指向的文件不存在: {rel} — 疑似幻觉定位")
                    continue
                try:
                    nlines = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except OSError:
                    nlines = 0
                if int(ln) > nlines:
                    problems.append(f"{cid} {label}行号越界: {rel}:{ln}（文件仅 {nlines} 行）")

        # ---- 2. 搜索命中数（数量级判定，避免口径误伤）----
        evidence = field(body, "勘察证据")
        for pattern, path_hints, exts, claim in search_claims(evidence):
            actual = count_matches(read_root, pattern, path_hints, exts)
            if claim == 0 and actual >= 3:
                problems.append(
                    f"{cid} 声称搜索『{pattern}』命中 0 处，实际 {actual} 处 — 勘察失实"
                )
            elif claim >= 3 and actual == 0:
                problems.append(
                    f"{cid} 声称搜索『{pattern}』命中 {claim} 处，实际 0 处 — 疑似幻觉证据"
                )
            elif claim >= 3 and actual > 0 and (actual / claim >= 3 or claim / actual >= 3):
                problems.append(
                    f"{cid} 搜索『{pattern}』命中数声称 {claim}、实际 {actual} — 差异超 3 倍，请核对口径"
                )

        # ---- 3. 可见性自洽（R5 声称与实际声明）----
        radius = body
        claimed_vis = None
        m = re.search(r"R5[^\n]*(?:internal|private|fileprivate|public)", radius, re.I)
        if m:
            claimed_vis = re.search(r"(internal|private|fileprivate|public)", m.group(0), re.I).group(1).lower()
        loc_m = LOC_RE.search(field(body, "现状侧"))
        if claimed_vis in ("internal", "private", "fileprivate") and loc_m:
            near = line_near(read_root, loc_m.groups())
            av = actual_visibility(near)
            if av == "public":
                problems.append(
                    f"{cid} Blast Radius R5 声称 {claimed_vis}，但 {loc_m.group(1)}:{loc_m.group(2)} 附近实际是 public — 越界风险被低估"
                )

        # ---- 5. 变异存活：涉及文件的测试不敏感时，"无回归"结论不成立 ----
        if mutation_report:
            touched = {rel for rel, _ in LOC_RE.findall(body)}
            touched |= set(re.findall(
                r"([\w/.\-]+\.(?:swift|m|mm|py|ts|js|java|kt|rb|go))", body))
            for rel in sorted(touched):
                n = survived_for(mutation_report, rel)
                if n:
                    problems.append(
                        f"{cid} 涉及文件 {rel} 有 {n} 个存活变异体 — "
                        "测试对实现变更不敏感（改实现测试仍绿），『无回归』结论不可信；"
                        "该文件相关的 auto 证据须降级为 review 并补断言")

    # ---- 4. 基线结果核对（可选）----
    # 多仓：--test-log 可重复，按各仓日志的通过数之和与文档声称的总数核对。
    log_vals = _option_values(args, "--test-log")
    if log_vals:
        total = 0
        parsed = 0
        failed_total = 0
        failed_parsed = 0
        for lg in log_vals:
            n = parse_test_log(Path(lg))
            if n is not None:
                total += n
                parsed += 1
            nf = parse_test_failures(Path(lg))
            if nf is not None:
                failed_total += nf
                failed_parsed += 1
        base_sec = re.search(r"^##\s+基线快照[^\n]*\n(.*?)(?=^##|\Z)", text, re.M | re.S)
        if parsed and base_sec:
            claimed = re.search(r"(\d+)\s*(?:passed|tests?\s*passed)", base_sec.group(1), re.I)
            if claimed and int(claimed.group(1)) != total:
                problems.append(
                    f"基线结果声称 {claimed.group(1)} passed，实际测试日志 {total} tests — 基线数字失实"
                )
            # 既有失败允许留在基线里，但必须如实写出失败数：写成「全绿」是假陈述，
            # 删掉失败数则让下游以为没有这笔债——两者都比多写一行更危险。
            if failed_parsed:
                claimed_f = re.search(r"(\d+)\s*failed", base_sec.group(1), re.I)
                if failed_total > 0:
                    if not claimed_f:
                        problems.append(
                            f"基线日志里有 {failed_total} 条失败用例，但基线结果没写失败数 — "
                            f"既有失败可以保留，但必须写成「{total} passed, {failed_total} failed」，"
                            "不能写成全绿")
                    elif int(claimed_f.group(1)) != failed_total:
                        problems.append(
                            f"基线结果声称 {claimed_f.group(1)} failed，实际测试日志 "
                            f"{failed_total} 条失败 — 基线数字失实")
                elif claimed_f and int(claimed_f.group(1)) != 0:
                    problems.append(
                        f"基线结果声称 {claimed_f.group(1)} failed，实际测试日志 0 条失败 — 基线数字失实")

    if not problems:
        return 0
    print(f"[EVIDENCE VERIFICATION FAILED] {audit} — {len(problems)} 项事实不符{basis}:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
