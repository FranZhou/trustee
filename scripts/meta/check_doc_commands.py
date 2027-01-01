#!/usr/bin/env python3
"""文档命令检查：文档里教人敲的脚本命令，必须真的是脚本认得的命令。

用法: python3 scripts/meta/check_doc_commands.py [--root .]

为什么需要它:
  文档（README / SKILL / references）里手写了大量 `loopctl.py ...` 与
  `scripts/...py ...` 命令片段。路径与子命令清单各有门禁管，**参数名没有任何
  东西核对**：给 `gate` 起名 `--artifcat`、把 `--test-log` 挪到别的子命令、
  删掉 `--dry-run`，文档照旧写着，照着敲的人（或 AI）会拿到一条 argparse
  参数错误。本 skill 反对靠背参数；文档命令本身就是"靠机器不靠记忆"的入口。

它检查什么:
  1. 从 README.md / SKILL.md / references/**/*.md 抽取两类命令：
     - 围栏代码块里的整行命令（支持 `\\` 续行、`$ ` 提示符、`1. ` 序号）；
     - 行内反引号包住的命令片段（如 `loopctl.py gate SPEC pass --artifact spec.md`）。
  2. 脚本必须存在于 scripts/ 下（名字按 paths.SCRIPT_BUCKET / SCRIPT_SHARED 认）。
  3. 有子命令的（loopctl）子命令必须真实存在；每个 `--xxx` 参数必须属于当前
     子命令（或脚本全局），**不能拿另一个子命令的参数来用**——`next --artifact`
     这类错位最容易被"参数名看起来都见过"放过。
  4. 无 argparse 的手写 argv 脚本按源码里的字符串字面量核对参数名；占位符
     （`<状态>` / `...` / `…`）与说明性文字不当作命令。

不检查什么:
  - 位置参数的数量与取值（文档里常写占位符）；
  - 命令是否在某个项目里执行成功（那是门禁裁决的事，这里只保证命令学得对）；
  - install.sh 的参数（shell 脚本的参数校验方式与 Python 不同，另行维护）。

退出码: 0 = 文档命令全部对得上；1 = 有对不上的命令
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]
import paths  # noqa: E402

DOC_FILES = ("README.md", "SKILL.md")
PLACEHOLDERS = {"...", "…", ".."}
INTERP_RE = re.compile(r"^(?:python(?:\d+(?:\.\d+)?)?|sh|bash|zsh)$|/python(?:\d+(?:\.\d+)?)?$")
# argparse 构造在脚本的 main() 里，不调用它拿不到子解析器。这里在子进程里导入脚本、
# 拦住 parse_args 把 parser 对象留下来，再把 option strings / 子命令树 dump 成 JSON。
# 不改脚本接口，也不执行任何门禁逻辑（parse_args 被拦在解析前就抛异常中止）。
PROBE = r"""
import argparse, importlib.util, json, sys

class Stop(Exception):
    pass

captured = {}

def fake_parse(self, args=None, namespace=None):
    captured["parser"] = self
    raise Stop()

argparse.ArgumentParser.parse_args = fake_parse
path = sys.argv[1]
spec = importlib.util.spec_from_file_location("_doc_cmd_probe", path)
mod = importlib.util.module_from_spec(spec)
sys.argv = [path]
spec.loader.exec_module(mod)
try:
    mod.main()
except Stop:
    pass

def dump(p):
    opts = sorted({o for a in p._actions for o in a.option_strings})
    subs = {}
    for a in p._actions:
        if isinstance(a, argparse._SubParsersAction):
            for name, sp in a.choices.items():
                subs[name] = dump(sp)
    return {"opts": opts, "subs": subs}

if "parser" not in captured:
    raise SystemExit(3)
print(json.dumps(dump(captured["parser"])))
"""


def known_scripts(root: Path) -> list[str]:
    """按 paths.py 的登记表认脚本名（不扫目录，避免把测试夹具里的脚本算进来）。"""
    names = set(paths.SCRIPT_BUCKET) | set(paths.SCRIPT_SHARED) | {"install.sh"}
    return sorted(names, key=len, reverse=True)


def script_flags_static(path: Path) -> dict:
    """手写 argv 脚本/fallback：从源码字符串字面量里找 `--xxx` 参数名。

    用 AST 而不是正则的原因是注释里会写反例（"以前支持 --old"），注释不是参数。
    shell 脚本（install.sh）退化为全文正则。
    """
    text = path.read_text(encoding="utf-8", errors="ignore")
    flags: set[str] = set()
    tree = None
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        doc = ast.get_docstring(tree, clean=False)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if doc and node.value == doc:
                    continue
                for m in re.finditer(r"(?<![\w-])(--[a-z][a-z0-9-]*)(?![\w-])",
                                     node.value):
                    flags.add(m.group(1))
    if not flags:
        for m in re.finditer(r"(?<![\w-])(--[a-z][a-z0-9-]*)(?![\w-])", text):
            flags.add(m.group(1))
    return {"opts": sorted(flags), "subs": {}}


def probe_parser(path: Path) -> dict | None:
    try:
        proc = subprocess.run([sys.executable, "-c", PROBE, str(path)],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    if isinstance(data, dict) and "opts" in data:
        return data
    return None


def shell_flags(path: Path) -> dict:
    """install.sh 这类 shell 脚本：只认 case 分支里真正被解析的选项名。

    不能全文扫 `--xxx`：install.sh 的 usage/提示文本里带着 kickoff 的参数
    （--from / --accept …），全文扫会把它们误当成本脚本支持的选项。
    """
    text = path.read_text(encoding="utf-8", errors="ignore")
    flags = set()
    for m in re.finditer(r"(?m)^\s*(?:-h\|)?(--[a-z][a-z0-9-]*)\)", text):
        flags.add(m.group(1))
    flags.add("--help")
    return {"opts": sorted(flags), "subs": {}}


def parser_info(root: Path, name: str, names: list[str]) -> dict:
    """脚本的参数结构：argparse 脚本走真实 parser 探针，手写 argv 走源码字面量。"""
    if name == "install.sh":
        path = root / "install.sh"
    else:
        found = paths.script(name)
        path = Path(found) if found else None
    if path is None or not path.exists():
        return {"opts": [], "subs": {}, "exists": False}
    if name.endswith(".py"):
        data = probe_parser(path)
        # 探针可能因脚本自身导入/入口形态失败：fallback 到源码扫描，至少保证参数名存在
        if data is None:
            data = script_flags_static(path)
    elif name.endswith(".sh"):
        data = shell_flags(path)
    else:
        data = script_flags_static(path)
    data["exists"] = True
    return data


def _is_placeholder(tok: str) -> bool:
    return (tok in PLACEHOLDERS or tok.startswith("<") or tok.endswith(">")
            or "…" in tok or "<" in tok)


def _split_command(tokens: list[str], names: set[str]) -> tuple[str, list[str]] | None:
    if not tokens:
        return None
    i = 0
    if INTERP_RE.match(tokens[0]):
        i = 1
    if i >= len(tokens):
        return None
    base = tokens[i].rsplit("/", 1)[-1]
    if base not in names:
        return None
    return base, tokens[i + 1:]


def extract_fenced(text: str, names: set[str], line_no: int = 1) -> list[tuple[int, str, list[str]]]:
    """抽围栏代码块里的命令行。返回 (行号, 原逻辑行, tokens)。"""
    out: list[tuple[int, str, list[str]]] = []
    in_fence = False
    mark = ""
    pending = ""
    start_no = 0
    for off, raw in enumerate(text.splitlines()):
        s = raw.strip()
        if not in_fence:
            if s.startswith("```") or s.startswith("~~~"):
                in_fence, mark = True, s[:3]
            continue
        if s.startswith(mark):
            in_fence = False
            pending = ""
            continue
        body = raw.rstrip()
        if not pending:
            start_no = line_no + off
        if body.endswith("\\"):
            pending += body[:-1] + " "
            continue
        logical = (pending + body).strip()
        pending = ""
        if not logical or logical.startswith("#"):
            continue
        logical = re.sub(r"^\s*(?:\$\s+)?(?:\d+[.)、]\s+)?", "", logical)
        try:
            tokens = shlex.split(logical, comments=True, posix=True)
        except ValueError:
            continue
        got = _split_command(tokens, names)
        if got:
            out.append((start_no, logical, [got[0], *got[1]]))
    return out


def extract_inline(text: str, names: set[str], line_no: int = 1) -> list[tuple[int, str, list[str]]]:
    """抽行内反引号里的命令片段（只认以脚本名/解释器开头的）。"""
    out: list[tuple[int, str, list[str]]] = []
    for off, line in enumerate(text.splitlines()):
        for m in re.finditer(r"`([^`\n]+)`", line):
            span = m.group(1).strip()
            if not span:
                continue
            try:
                tokens = shlex.split(span, comments=False, posix=True)
            except ValueError:
                continue
            got = _split_command(tokens, names)
            if not got:
                continue
            # 只写脚本名（路径引用）不算命令；至少要有一个后续 token
            if not got[1]:
                continue
            out.append((line_no + off, span, [got[0], *got[1]]))
    return out


def validate(script: str, tokens: list[str], info: dict) -> list[str]:
    """核对一条命令的子命令与 `--flag`。返回问题列表（空 = 通过）。"""
    problems: list[str] = []
    subs: dict = info.get("subs") or {}
    root_opts = set(info.get("opts") or []) | {"-h", "--help", "--root"}
    left = list(tokens)

    if subs:
        # 有子命令的脚本：找第一个非选项 token 当子命令（跳过 --root <值>）
        idx = None
        i = 0
        while i < len(left):
            t = left[i]
            if t == "--root":
                i += 2
                continue
            if t.startswith("-"):
                i += 1
                continue
            idx = i
            break
        if idx is None:
            return problems
        sub = left[idx]
        if _is_placeholder(sub) or "/" in sub:
            return problems
        if sub not in subs:
            near = ", ".join(sorted(subs)[:12])
            return [f"未知子命令 `{sub}`（{script} 支持: {near} …）"]
        allowed = root_opts | set(subs[sub].get("opts") or [])
        # 子命令自身再带子命令的情况（当前没有，留好递归口）
        scan = left[:idx] + left[idx + 1:]
    else:
        allowed = root_opts | set(info.get("opts") or [])
        scan = left

    i = 0
    while i < len(scan):
        t = scan[i]
        if t == "--root":
            i += 2
            continue
        if t.startswith("-") and t not in ("-", "--"):
            name = t.split("=", 1)[0]
            if re.match(r"^--[a-z][a-z0-9-]*$", name):
                if name not in allowed:
                    # 分清「另一个子命令的参数」与「完全不存在」，修法不同
                    elsewhere = sorted(
                        s for s, v in subs.items()
                        if name in (v.get("opts") or []) and s != (sub if subs else "")
                    )
                    if elsewhere:
                        problems.append(
                            f"参数 `{name}` 不属于子命令 `{sub if subs else ''}`"
                            f"（它属于: {', '.join(elsewhere)}）")
                    else:
                        problems.append(f"未知参数 `{name}`")
        i += 1
    return problems


def docs_of(root: Path) -> list[Path]:
    out: list[Path] = []
    for name in DOC_FILES:
        p = root / name
        if p.exists():
            out.append(p)
    refs = root / "references"
    if refs.is_dir():
        out.extend(sorted(refs.rglob("*.md")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="文档里的脚本命令必须能被真实参数解析器认出来")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    args = ap.parse_args()
    root = Path(args.root).resolve()

    names_list = known_scripts(root)
    names = set(names_list)
    infos: dict[str, dict] = {}

    def info_of(name: str) -> dict:
        if name not in infos:
            infos[name] = parser_info(root, name, names_list)
        return infos[name]

    problems: list[str] = []
    seen_commands = 0
    used_scripts: set[str] = set()

    for doc in docs_of(root):
        rel = doc.relative_to(root).as_posix()
        text = doc.read_text(encoding="utf-8", errors="ignore")
        cmds = extract_fenced(text, names) + extract_inline(text, names)
        for lineno, raw, toks in cmds:
            script, rest = toks[0], toks[1:]
            if not info_of(script).get("exists"):
                problems.append(f"{rel}:{lineno} 命令 `{raw}` 用了不存在的脚本 `{script}`")
                continue
            seen_commands += 1
            used_scripts.add(script)
            for prob in validate(script, rest, info_of(script)):
                problems.append(f"{rel}:{lineno} 命令 `{raw}`：{prob} — 照文档敲会得到参数错误")

    if not problems:
        print(f"[OK] 文档命令 {seen_commands} 条全部对得上脚本、子命令与参数"
              f"（覆盖 {len(used_scripts)} 个脚本）")
        return 0
    print(f"[DOC COMMAND CHECK FAILED] {len(problems)} 项需修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    print("  改命令或改脚本时两边同步；文档与 argparse 是同一份契约，不是两套记忆。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
