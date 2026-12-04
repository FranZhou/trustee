#!/usr/bin/env python3
"""命令契约探针：CHARTER 阶段探测本机真实可用的验收命令，输出可直接写入 AGENTS.md 的五槽位契约。

设计转变（v1.1.0）：旧版只输出"能力矩阵"（能否 build/test/模拟器），且整套探测写死了
Swift/Xcode。后果是：换一个平台，矩阵几乎全是 UNAVAILABLE，AI 拿不到可执行命令，
最后只能回过头问人"你们测试怎么跑"——验收因此退化成人工触发。

本版只做一件事：按平台给出 build / test / test-log / lint / coverage 五个槽位的
**可直接复制执行的命令**。命令由探测得出，不由人告知。契约规范见 references/command-contract.md。

用法:
  python3 toolchain-probe.py [--root <项目根>] [--platform <name>] [--json] [--emit-agents]

  --emit-agents  直接输出可粘贴进项目 AGENTS.md 的命令契约片段。
                 平台由脚本自动判定，人不需要回答"这是什么平台"；
                 --platform 只在脚本误判时用于覆盖。

状态:
  AVAILABLE  实测可跑，命令可直接用
  DEGRADED   能跑但需附加参数/需补占位符（必须原样带上，否则每次都失败）
  UNAVAILABLE 本机没有，该槽位降级（test 缺失则整个 loop 升级）

探针只读，不修改系统设置（用 DEVELOPER_DIR 环境变量，不改 xcode-select）。
"""

from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

XCODE_DEV = "/Applications/Xcode.app/Contents/Developer"
SLOT_ORDER = ["build", "test", "test-log", "lint", "coverage"]
# 是否实测 test 槽位。关掉（--no-smoke）只在超大测试套件上作为逃生口，
# 关掉后 AVAILABLE 只代表「命令拼得出来」，不代表跑得通——必须自知。
SMOKE = True
SMOKE_TIMEOUT = 180


def run(cmd: list, env: dict = None, timeout: int = 25, cwd=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=e, cwd=str(cwd) if cwd else None)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as ex:
        return 1, str(ex)


def smoke_test(cmd: str, root: Path, timeout: int) -> tuple[bool, str, int]:
    """真的把 test 命令跑一次。产出逐 case 结果才算 AVAILABLE。

    只看「依赖里有没有 jest」就标 AVAILABLE 是假绿：命令可能因语法/配置/
    缺少运行参数直接失败，而契约是 VERIFY 唯一的命令来源，写错了就退回问人。
    """
    if not cmd:
        return False, "无命令", 0
    rc, out = run(["/bin/sh", "-c", cmd], timeout=timeout, cwd=root)
    try:
        from replay_gate import detect_cases
        cases, fmt = detect_cases(out, "auto", None)
    except Exception:
        cases, fmt = {}, "auto"
    if cases:
        return True, f"已实测：{len(cases)} 个 case（{fmt}）", len(cases)
    zero = re.search(r"(Ran 0 tests|NO TESTS RAN|no tests ran|collected 0 items|0 total)", out)
    if rc == 0 or zero:
        return True, "已实测：运行成功但当前没有用例（新项目/尚未写测试）", 0
    head = " | ".join((out or "").strip().splitlines()[:2])
    return False, f"实测失败：{head[:200]}", 0


def has(binary: str) -> bool:
    return shutil.which(binary) is not None


def slot(cmd: str, status: str, note: str = "", source: str = "") -> dict:
    return {"command": cmd, "status": status, "note": note, "source": source}


# ---------------------------------------------------------------------------
# 各平台槽位构造：只依据"文件存在 + 可执行文件存在"，不猜。
# 返回 {slot_name: slot_dict}
# ---------------------------------------------------------------------------

def slots_ios(root: Path) -> dict:
    dev_env = {"DEVELOPER_DIR": XCODE_DEV} if os.path.isdir(XCODE_DEV) else None
    has_dev = os.path.isdir(XCODE_DEV)
    out = {}

    pkg = (root / "Package.swift").exists()
    proj = list(root.glob("*.xcodeproj")) or list(root.glob("*.xcworkspace"))

    # build
    if pkg and has("swift"):
        prefix = f"DEVELOPER_DIR={XCODE_DEV} " if has_dev else ""
        out["build"] = slot(f"{prefix}swift build --disable-sandbox", "AVAILABLE",
                            note="受限环境须 --disable-sandbox（sandbox_apply 拒绝）", source="adapter:ios")
    elif proj and has("xcodebuild"):
        out["build"] = slot(
            "xcodebuild -list -project <PROJECT>.xcodeproj  # 先取 scheme",
            "DEGRADED", note="工程缺 scheme/设备名，须人工确认一次并写回 AGENTS.md", source="adapter:ios")
    else:
        out["build"] = slot("", "UNAVAILABLE", note="未找到 Package.swift 或可用的 xcodebuild")

    # test / test-log
    if pkg and has("swift"):
        prefix = f"DEVELOPER_DIR={XCODE_DEV} " if has_dev else ""
        test_cmd = f"{prefix}swift test --disable-sandbox"
        out["test"] = slot(test_cmd, "AVAILABLE", source="adapter:ios")
        out["test-log"] = slot(
            f'{test_cmd} 2>&1 | grep -E "Test Case.*(passed|failed|skipped)" | tee baseline_tests.txt',
            "AVAILABLE", note="XCTest 逐 case 行，replay_gate 可解析", source="adapter:ios")
    elif proj and has("xcodebuild"):
        out["test"] = slot(
            "xcodebuild test -project <PROJECT>.xcodeproj -scheme <SCHEME> -destination '<DEST>'",
            "DEGRADED", note="scheme 与 destination 无法自动推断，须确认后写回", source="adapter:ios")
        out["test-log"] = slot(
            "xcodebuild test ... 2>&1 | grep -E \"Test Case.*(passed|failed|skipped)\" | tee baseline_tests.txt",
            "DEGRADED", note="同 test 槽位的占位符", source="adapter:ios")
    else:
        out["test"] = slot("", "UNAVAILABLE", note="缺测试工具链，VERIFY 无法自动执行")

    # lint / coverage
    out["lint"] = (slot("swiftlint lint --quiet", "AVAILABLE", source="adapter:ios")
                   if has("swiftlint") else
                   slot("", "UNAVAILABLE", note="未安装 swiftlint，L4 静态门禁降级"))
    out["coverage"] = slot(
        "xcrun xccov view --report <result.xcresult>", "DEGRADED",
        note="需先以 -resultBundlePath 跑测试", source="adapter:ios")
    return out


def py_runner(root: Path) -> tuple[str, str]:
    """返回 (解释器命令, 来源说明)。

    Python 的"解释器"不是全局事实，是项目事实：绝大多数项目把依赖装在
    .venv 里，PATH 上的裸 pytest 根本不存在。只查 PATH 会让探针在
    最常见的布局上误报 UNAVAILABLE，于是 VERIFY 退回问人——正是本 skill
    承诺不做的事。按确定性别序探测，每一步都是"文件/工具真的存在"。
    """
    for rel in (".venv/bin/python", "venv/bin/python", "env/bin/python"):
        cand = root / rel
        if cand.exists():
            return f"./{rel}", "项目内虚拟环境"
    if (root / "uv.lock").exists() and has("uv"):
        return "uv run python", "uv 项目"
    if (root / "poetry.lock").exists() and has("poetry"):
        return "poetry run python", "poetry 项目"
    if (root / "pdm.lock").exists() and has("pdm"):
        return "pdm run python", "pdm 项目"
    if has("python3"):
        return "python3", "系统解释器"
    if has("python"):
        return "python", "系统解释器"
    return "", ""


def slots_python(root: Path) -> dict:
    out = {}
    py, src = py_runner(root)
    source = f"adapter:python/{src}" if py else "adapter:python"
    out["build"] = (slot(f"{py} -m compileall -q .", "AVAILABLE",
                         note="语法级校验，不是类型检查", source=source)
                    if py else slot("", "UNAVAILABLE"))
    if py and (root / "manage.py").exists():
        test_cmd = f"{py} manage.py test -v 2"
    elif py:
        test_cmd = f"{py} -m pytest -v"
    else:
        test_cmd = ""
    pytest_ok = bool(py) and run([*py.split(), "-m", "pytest", "--version"], cwd=root)[0] == 0
    # pytest 缺席不等于「没有测试可跑」：标准库 unittest 永远可用，是零依赖项目的天然基线。
    # 少了这条回退，最简单的 Python 工程会在 CHARTER 直接死掉（test 槽位不可用）。
    unittest_ok = bool(py) and run([*py.split(), "-m", "unittest", "--help"], cwd=root)[0] == 0
    if not pytest_ok and unittest_ok:
        test_cmd = f"{py} -m unittest discover -v"
        runner_note = "标准库 unittest（未安装 pytest）；replay_gate 可解析"
        runner_src = f"{source}/stdlib-unittest"
    else:
        runner_note = "pytest -v 逐 case 行，replay_gate 可解析"
        runner_src = source
    test_ok = pytest_ok or unittest_ok
    smoke_ok, smoke_note, _n = (smoke_test(test_cmd, root, SMOKE_TIMEOUT)
                                if test_ok and SMOKE else (True, "", 0))
    out["test"] = (slot(test_cmd, "AVAILABLE", note=smoke_note, source=runner_src)
                   if test_ok and smoke_ok
                   else slot(test_cmd, "UNAVAILABLE", note=smoke_note or
                             f"既无 pytest 也无可用 unittest（探测到 {src or '无解释器'}）",
                             source=runner_src) if test_cmd else
                   slot("", "UNAVAILABLE", note="无 Python 解释器"))
    out["test-log"] = (slot(f"{test_cmd} 2>&1 | tee baseline_tests.txt", "AVAILABLE",
                            note=runner_note, source=runner_src)
                       if test_ok else slot("", "UNAVAILABLE"))
    lint = ""
    if has("ruff"):
        lint = "ruff check ."
    elif py and run([*py.split(), "-m", "flake8", "--version"], cwd=root)[0] == 0:
        lint = f"{py} -m flake8"
    out["lint"] = (slot(lint, "AVAILABLE", source=source) if lint
                   else slot("", "UNAVAILABLE", note="未安装 ruff/flake8"))
    out["coverage"] = (slot(f"{py} -m pytest --cov --cov-report=term-missing", "AVAILABLE",
                            source=source)
                       if pytest_ok and run([*py.split(), "-c", "import pytest_cov"], cwd=root)[0] == 0
                       else slot("", "UNAVAILABLE", note="未安装 pytest-cov"))
    return out


def local_bin(root: Path, name: str) -> str:
    """优先项目内 node_modules/.bin：全局二进制与项目依赖版本可能对不上。"""
    p = root / "node_modules" / ".bin" / name
    if p.exists():
        return str(p)
    return shutil.which(name) or ""


def slots_web(root: Path) -> dict:
    out = {}
    pkg = root / "package.json"
    scripts, deps, is_esm = {}, {}, False
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            scripts = data.get("scripts") or {}
            deps = {**(data.get("devDependencies") or {}), **(data.get("dependencies") or {})}
            is_esm = data.get("type") == "module"
        except (ValueError, OSError):
            pass

    pm = "npm"
    if (root / "pnpm-lock.yaml").exists() and has("pnpm"):
        pm = "pnpm"
    elif (root / "yarn.lock").exists() and has("yarn"):
        pm = "yarn"

    if not has(pm):
        return {s: slot("", "UNAVAILABLE", note=f"未找到包管理器 {pm}") for s in SLOT_ORDER}

    # ESM 工程必须带 --experimental-vm-modules，否则 jest 一个用例都不执行就报
    # "Cannot use import statement outside a module"。这个参数不写进命令，契约就是错的。
    env_prefix = ""
    if is_esm:
        env_prefix = "NODE_OPTIONS=--experimental-vm-modules "

    runner = ""
    if "vitest" in deps and local_bin(root, "vitest"):
        runner = f"{env_prefix}{local_bin(root, 'vitest')} run --reporter=verbose"
    elif "jest" in deps and local_bin(root, "jest"):
        runner = f"{env_prefix}{local_bin(root, 'jest')} --verbose"
    elif "test" in scripts:
        runner = f"{pm} test"

    out["build"] = (slot(f"{pm} run build", "AVAILABLE", source="adapter:web-js",
                         note="脚本存在，未实测（构建耗时不可控）")
                    if "build" in scripts else slot("", "UNAVAILABLE", note="package.json 无 build 脚本"))

    smoke_ok, smoke_note = (True, "")
    if runner and SMOKE:
        smoke_ok, smoke_note, _n = smoke_test(runner, root, SMOKE_TIMEOUT)
    out["test"] = (slot(runner, "AVAILABLE", note=smoke_note, source="adapter:web-js")
                   if runner and smoke_ok
                   else slot(runner or "", "UNAVAILABLE",
                             note=smoke_note or "无测试脚本与已知 runner", source="adapter:web-js"))
    out["test-log"] = (slot(f"{runner} 2>&1 | tee baseline_tests.txt", "AVAILABLE",
                            note="jest/vitest 的 ✓/✗ 行，replay_gate 可解析", source="adapter:web-js")
                       if runner and smoke_ok else slot("", "UNAVAILABLE"))

    # lint 只认项目内真装了的 eslint/oxlint：npx 会在缺包时去联网抓一个，等于假装配好了
    lint = ""
    if "lint" in scripts:
        lint = f"{pm} run lint"
    elif local_bin(root, "eslint"):
        lint = f"{local_bin(root, 'eslint')} ."
    elif local_bin(root, "oxlint"):
        lint = f"{local_bin(root, 'oxlint')} ."
    out["lint"] = (slot(lint, "AVAILABLE", source="adapter:web-js",
                        note="未实测" if lint == f"{pm} run lint" else "")
                   if lint else slot("", "UNAVAILABLE", note="无 lint 脚本，且未安装 eslint/oxlint"))
    out["coverage"] = (slot(f"{runner} --coverage", "AVAILABLE", source="adapter:web-js",
                            note="未实测")
                       if runner and smoke_ok else slot("", "UNAVAILABLE"))
    return out


def slots_go(root: Path) -> dict:
    if not has("go"):
        return {s: slot("", "UNAVAILABLE", note="未安装 go") for s in SLOT_ORDER}
    return {
        "build": slot("go build ./...", "AVAILABLE", source="adapter:go"),
        "test": slot("go test ./... -v", "AVAILABLE", source="adapter:go"),
        "test-log": slot("go test ./... -v 2>&1 | tee baseline_tests.txt", "AVAILABLE",
                         note="--- PASS/FAIL 行，replay_gate 可解析", source="adapter:go"),
        "lint": (slot("golangci-lint run", "AVAILABLE", source="adapter:go") if has("golangci-lint")
                 else slot("go vet ./...", "AVAILABLE", note="降级为 vet（无 golangci-lint）", source="adapter:go")),
        "coverage": slot("go test ./... -coverprofile=coverage.out", "AVAILABLE", source="adapter:go"),
    }


def slots_rust(root: Path) -> dict:
    if not has("cargo"):
        return {s: slot("", "UNAVAILABLE", note="未安装 cargo") for s in SLOT_ORDER}
    return {
        "build": slot("cargo build", "AVAILABLE", source="adapter:rust"),
        "test": slot("cargo test", "AVAILABLE", source="adapter:rust"),
        "test-log": slot("cargo test 2>&1 | tee baseline_tests.txt", "AVAILABLE",
                         note="test ... ok/FAILED 行，replay_gate 可解析", source="adapter:rust"),
        "lint": slot("cargo clippy -- -D warnings", "AVAILABLE", source="adapter:rust"),
        "coverage": (slot("cargo tarpaulin --out Xml > coverage.xml", "AVAILABLE", source="adapter:rust")
                     if has("cargo-tarpaulin") or has("tarpaulin")
                     else slot("", "UNAVAILABLE", note="未安装 cargo-tarpaulin")),
    }


def slots_java(root: Path) -> dict:
    """Gradle / Maven 双构建。wrapper 优先（版本被仓库锁定，换机器结果一致）。"""
    gradle_files = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
    is_gradle = (root / "gradlew").exists() or any((root / f).exists() for f in gradle_files)
    is_maven = (root / "mvnw").exists() or (root / "pom.xml").exists()

    if is_gradle:
        if (root / "gradlew").exists():
            w = root / "gradlew"
            g = "./gradlew" if os.access(w, os.X_OK) else "sh gradlew"
            note = "" if os.access(w, os.X_OK) else "gradlew 无执行权限，改用 sh 调用（或 chmod +x）"
        elif has("gradle"):
            g, note = "gradle", "无 wrapper，用全局 gradle：版本可能与本仓库期望不一致"
        else:
            return {s: slot("", "UNAVAILABLE", note="有 build.gradle 但缺 gradlew、本机也无 gradle")
                    for s in SLOT_ORDER}
        out = {
            "build": slot(f"{g} build -x test", "AVAILABLE", note=note or "跳过测试的编译与打包",
                          source="adapter:java"),
            "test": slot(f"{g} test --continue", "AVAILABLE",
                         note="多模块须 --continue，否则首个失败会中断其余模块", source="adapter:java"),
            "test-log": slot(
                f"{g} test --continue; find . -path '*/build/test-results/test/*.xml' -exec cat {{}} + "
                f"> baseline_tests.txt",
                "AVAILABLE", note="聚合 JUnit XML，replay_gate 以 junit 格式解析", source="adapter:java"),
            "lint": slot(f"{g} check", "AVAILABLE",
                         note="含 test 与已启用的 checkstyle/spotbugs；只查静态规则用 checkstyleMain",
                         source="adapter:java"),
            "coverage": slot(f"{g} jacocoTestReport", "DEGRADED",
                             note="需在构建文件启用 jacoco 插件", source="adapter:java"),
        }
        return out

    if is_maven:
        if (root / "mvnw").exists():
            w = root / "mvnw"
            m = "./mvnw" if os.access(w, os.X_OK) else "sh mvnw"
            note = "" if os.access(w, os.X_OK) else "mvnw 无执行权限，改用 sh 调用（或 chmod +x）"
        elif has("mvn"):
            m, note = "mvn", "无 wrapper，用全局 mvn：版本可能与本仓库期望不一致"
        else:
            return {s: slot("", "UNAVAILABLE", note="有 pom.xml 但缺 mvnw、本机也无 mvn")
                    for s in SLOT_ORDER}
        return {
            "build": slot(f"{m} -q -DskipTests package", "AVAILABLE", note=note or "跳过测试打包",
                          source="adapter:java"),
            "test": slot(f"{m} -q test", "AVAILABLE", note="*IT 集成测试走 failsafe，不在本槽位",
                         source="adapter:java"),
            "test-log": slot(
                f"{m} -q test; find . -path '*/target/surefire-reports/*.xml' -exec cat {{}} + "
                f"> baseline_tests.txt",
                "AVAILABLE", note="聚合 JUnit XML，replay_gate 以 junit 格式解析", source="adapter:java"),
            "lint": slot(f"{m} -q checkstyle:check", "DEGRADED",
                         note="需配置 checkstyle 插件，否则任务不存在", source="adapter:java"),
            "coverage": slot(f"{m} -q jacoco:report", "DEGRADED",
                             note="需在 pom 启用 jacoco 插件", source="adapter:java"),
        }

    return {s: slot("", "UNAVAILABLE", note="未找到 build.gradle / pom.xml") for s in SLOT_ORDER}


def slots_android(root: Path) -> dict:
    gradlew = root / "gradlew"
    if not gradlew.exists():
        return {s: slot("", "UNAVAILABLE", note="缺 gradlew") for s in SLOT_ORDER}
    return {
        "build": slot("./gradlew assembleDebug", "AVAILABLE", source="adapter:android"),
        "test": slot("./gradlew test", "AVAILABLE", source="adapter:android"),
        "test-log": slot(
            "./gradlew test --continue; cat build/test-results/test/*.xml > baseline_tests.txt",
            "AVAILABLE", note="JUnit XML，replay_gate 以 junit 格式解析", source="adapter:android"),
        "lint": slot("./gradlew lint", "AVAILABLE", source="adapter:android"),
        "coverage": slot("./gradlew jacocoTestReport", "DEGRADED",
                         note="需在 build.gradle 启用 jacoco 插件", source="adapter:android"),
    }


SLOT_BUILDERS = {
    "ios": slots_ios,
    "python": slots_python,
    "web-js": slots_web,
    "go": slots_go,
    "rust": slots_rust,
    "android": slots_android,
    "java": slots_java,
}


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


def resolve_platform(root: Path, forced: str = None) -> tuple:
    """返回 (platform, adapter_ready, all_hits)。"""
    if forced:
        return forced, True, []
    try:
        from detect_platform import detect_platforms
        hits = detect_platforms(root)
    except Exception:  # 检测器损坏不应让探针一起死
        return None, False, []
    ready = [h for h in hits if h["ready"]]
    if ready:
        return ready[0]["platform"], True, hits
    if hits:
        return hits[0]["platform"], False, hits
    return None, False, []


def main() -> int:
    argv = sys.argv[1:]
    root = Path(".")
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 < len(argv):
            root = Path(argv[i + 1])
    forced = None
    if "--platform" in argv:
        i = argv.index("--platform")
        if i + 1 < len(argv):
            forced = argv[i + 1]
    as_json = "--json" in argv
    emit = "--emit-agents" in argv
    global SMOKE, SMOKE_TIMEOUT
    if "--no-smoke" in argv:
        SMOKE = False
    if "--timeout" in argv:
        i = argv.index("--timeout")
        if i + 1 < len(argv):
            try:
                SMOKE_TIMEOUT = max(5, int(argv[i + 1]))
            except ValueError:
                pass

    platform, ready, hits = resolve_platform(root, forced)

    if platform is None:
        # 退出码 2 = "没有可探测的工程"，与 1 = "探测到了但 test 槽位坏了" 分开。
        # 绿地项目在 CHARTER 阶段本来就一个源文件都没有，把这种情况判成失败，
        # 等于要求用户先写空壳再立项——CHARTER 应当放行并警告，
        # 真正的硬门槛放在 SURVEY（必须交得出 --test-log 基线）。
        msg = {
            "error": "无法识别平台，无法生成命令契约",
            "root": str(root),
            "next": ("空项目可以立项，但必须在 SURVEY 之前补上可自动执行的 test；"
                     "若这**不是**空项目，则按 references/platform-adapter.md 新增适配包，"
                     "不要猜一个最像的平台"),
        }
        if as_json:
            print(json.dumps(msg, ensure_ascii=False, indent=2))
        else:
            print(f"[WARN] {msg['error']}（{root}）")
            print(f"       {msg['next']}")
        return 2

    builder = SLOT_BUILDERS.get(platform)
    if builder is None:
        msg = {"error": f"平台 {platform} 无探测组", "root": str(root),
               "next": "在 toolchain-probe.py 的 SLOT_BUILDERS 注册该平台探测组"}
        if as_json:
            print(json.dumps(msg, ensure_ascii=False, indent=2))
        else:
            print(f"[ERROR] 平台 {platform} 无探测组：{msg['next']}")
        return 1

    slots = builder(root)
    caps = capabilities()
    adapter = f"references/adapters/{platform}.md"

    # 直接产出可粘贴进 AGENTS.md 的片段：少一次手工搬运，就少一次漏参数的机会
    if emit:
        print(f"<!-- trustee: platform={platform} adapter={adapter} "
              f"generated={__import__('datetime').date.today().isoformat()} -->")
        print("## 命令契约\n")
        for name in SLOT_ORDER:
            s = slots.get(name) or slot("", "UNAVAILABLE")
            if s["status"] == "UNAVAILABLE":
                print(f"- {name}：未配置（{s.get('note') or '本机不可用'}）")
            else:
                suffix = "  ← 含占位符，须补齐后去掉本行" if "<" in s["command"] else ""
                print(f"- {name}：`{s['command']}`{suffix}")
        missing = [n for n in SLOT_ORDER if (slots.get(n) or {}).get("status") == "UNAVAILABLE"]
        if missing:
            print(f"\n> 缺省槽位：{', '.join(missing)}。`test` 缺省时 VERIFY 无法自动执行；"
                  f"`lint`/`coverage` 缺省须在证据里登记为缺口，不得伪装通过。")
        return 0

    if as_json:
        print(json.dumps({
            "root": str(root), "platform": platform, "adapter": adapter,
            "adapter_ready": ready, "slots": slots, "capabilities": caps,
        }, ensure_ascii=False, indent=2))
        return 0

    mark = {"AVAILABLE": "OK ", "DEGRADED": "!! ", "UNAVAILABLE": "XX "}
    print(f"=== 验收命令契约（platform={platform}  adapter={adapter}）===")
    if not ready:
        print(f"[!! ] 适配包 {adapter} 不存在——命令来自内置探测组，无平台专项约束，慎用。")
    for name in SLOT_ORDER:
        s = slots.get(name) or slot("", "UNAVAILABLE")
        shown = s["command"] or "（无可用命令）"
        print(f"[{mark[s['status']]}] {name:<10}: {shown}")
        if s.get("note"):
            print(f"      注意: {s['note']}")

    missing_test = slots.get("test", {}).get("status") == "UNAVAILABLE"
    print()
    if missing_test:
        print("[BLOCKED] test 槽位不可用：VERIFY 无法自动执行，须先补齐测试工具链。")
    print("把上面五行原样写进项目 AGENTS.md 的「命令」段——VERIFY 阶段从这里取，不再问人。")

    print("\n--- 其他本机能力 ---")
    for r in caps:
        print(f"[{mark[r['status']]}] {r['capability']}: {r['detail']}")
        if r.get("command"):
            print(f"      命令: {r['command']}")
    print("\n提示：本契约是本机快照，换机器/换工具链版本须重跑。")
    # 退出码必须反映事实：打了 [BLOCKED] 还 exit 0，等于告诉调用方"一切正常"。
    # CHARTER 门禁正是靠这个退出码判断"能不能开始验收"。
    return 1 if missing_test else 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
