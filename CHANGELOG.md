# CHANGELOG — trustee

记录动机 → 改动 → 验证证据。版本号遵循语义化版本，格式参照 Keep a Changelog。

## [1.0.0] — 2026-12-02

首个公开版本。

### 它是什么

一套给 AI 编码代理用的开发方法论 skill。**把整件事托付给 AI 的前提，是它能交账**——受托人只有两个义务：把事办成、向你交账。本仓库只做这两件事。

- **办成**：五层工件（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV）逐层消灭一类不确定性。AI 拿到"人能做决策"的粒度时会自己发明接口签名、边界条件、失败行为、测试断言——**发明量就是幻觉量**，所以地基必须打到它不必发明的深度。
- **交账**：AI 说"做完了"是一句陈述，不是证据。门禁不验"你有没有做完"，只验"你的说法能不能被机器回译、重放、反证"。

### 关键设计

- **五层工件 + 双向追溯**：每层是上一层的解释与补充；下层必须挂 parent ID 并标 `[解释]` / `[补充]` / `[新增]`，新增必须先回写上层。下行保证不遗漏，上行从证据逐层反推完成度。四类不确定性（意图 / 结构 / 判据 / 实现）**顺序不可交换**。
- **SURVEY 现状勘察**：代码现状是第二只读锚（事实锚），L0 是意图锚（只读）。带 `文件:行号` 与可复现的搜索命令盘点，把差距分为复用 / 新增 / 调整，导出 `REG-xx` 回归不变式。**没有现状勘察不许写设计单元**，否则"改动边界"是猜的。
- **状态外置的 loop**：`scripts/loopctl.py` + `.ai-workflow/state.json`。门禁 pass 才准推进，同层三次失败强制升级，换会话不丢进度——loop 一旦依赖对话上下文，新会话就等于重来。
- **证据不信自述**：`verify_evidence.py` 把文档声称的事实（"复用 X.swift:42"、"调用方 3 处"、"基线 128 passed"）回译到真实代码库与测试日志逐条核对；`replay_gate.py` 分离提案权与批准权；`toolchain-probe.py` 实测本机能力而非臆测。
- **门禁自身可被验证**：`scripts/selftest.py` + `selftest/cases/`，正向用例必须放行、负向用例必须拦截。**一个永远返回 0 的门禁比没有门禁更危险——它让人更放心，实际什么都没查。**

### 包含

- `SKILL.md`（入口，frontmatter 含 `name` / `description`）+ 16 篇 `references/` + 16 个 `assets/` 模板 + 14 个脚本（纯标准库，零第三方依赖）
- `install.sh`：探测解释器（`python3.13` → … → `python`，≥ 3.8）→ 复制到临时目录 → **在临时目录跑 selftest** → 通过后才原子替换目标。自检不过就放弃安装，已有安装一个字节都不动；目标非空且不含 `SKILL.md` 时**即使加 `--force` 也拒绝**（带 `rm -rf` 的脚本不该有"猜一下也行"的余地）。支持 `--project` / `--claude` / `--target` / `--python` / `--with-tools` / `--uninstall` / `--dry-run`，并生成 `_user_meta.json` 安装元数据。
- `.github/workflows/gates.yml`：Python 3.9（ubuntu-22.04）与 3.13 双版本跑全部门禁 + 安装脚本 dry-run。

### 兼容性

- Python ≥ 3.8。全部脚本带 `from __future__ import annotations`，注解不在运行时求值。
- 平台无关；iOS/Swift 的构建命令与隐性耦合另有适配包（`references/adapters/ios.md`）。

### 验证

- `python3 scripts/selftest.py` → **20 checks, 0 unexpected**
- `python3 scripts/check_release.py` → exit 0
- `./install.sh` 在 macOS 实跑：92 个文件落盘，安装过程内的自检通过；重复安装、指向非技能目录 + `--force`、指定不存在的解释器三种情况均 exit 1 且未改动原目录；`--uninstall` 正常，对非技能目录拒绝删除
- 全部脚本 `ast.parse(feature_version=(3, 8))` 通过
- CI：`ubuntu-22.04` 上 Python 3.9、`ubuntu-latest` 上 Python 3.13，两个矩阵项均绿
