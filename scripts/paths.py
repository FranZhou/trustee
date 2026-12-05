#!/usr/bin/env python3
"""trustee 工件路径解析：所有输出只有一个家 —— 项目根的 `.trustee/`。

为什么只有这一个模块能定义路径：
  - 布局改过一次就失联一次。v1 全堆项目根、v2 按层号分目录、v3 按阶段分目录，
    每代都有存量项目；读写路径若散在 19 个脚本里，改一次就要对 19 处，漏一处
    就是静默失联（门禁读不到 = 门禁放行）。因此这里是唯一权威。
  - 检索轴与写入轴不是一回事，因此两张表并存，但只有一张参与目录命名（见下）。

四张表，各司其职（不要互相推断）：
  STAGE_OF   工件 → 阶段目录。这是**目录命名的唯一依据**，回答"我现在这个阶段
             该读写哪个文件"。阶段名与 `loopctl.py` 的合法状态名逐字一致，
             所以 `enter DESIGN` 与 `.trustee/DESIGN/` 天然对得上，零映射成本。
  LAYER_OF   工件 → 五层归属。这是**写入时的属性**，承载 ID 前缀、追溯矩阵、
             `check_granularity.py` 的层位错配判定。它不参与目录命名，因为
             层与阶段是多对多：DESIGN 一个阶段产 L2+L3 两层工件；CHARTER 是
             横切契约；SURVEY 是与 L0 并列的第二只读锚。
             把层号硬塞成目录名，这三样就无处安放。
  GATE_OF    阶段 → 门禁脚本。用于 next/status 与 README 索引表，不再各处手抄。
  READER_OF  工件 → 读者（human / machine / ai）。用于回答"这份文档到底谁看"：
             没有这一列，AI 每轮都在写没人读的文件，而且没人发现。

**人没有自己的工件。** 给人看的东西是 `loopctl.py view` 渲染的 `.trustee/README.md`
——它是 state.json 的投影，删掉会自动重建。这一版之前有一份手工维护的
`human-cards.md`（H1/H2/H3 三张卡），内容与视图逐格重复，却没人刷新它：
跑通到 enter DONE 的夹具里它一次都没被生成过。手写的人读文档必然腐烂，所以
human 这一档只剩那份投影（见 artifact_rows 的首行），没有第二份要同步的文件。
"""

from __future__ import annotations

import os
from pathlib import Path

TRUSTEE_DIR = ".trustee"

# skill 自己的根目录（scripts/ 的上一级）。索引要扫 references/ 与 assets/，
# 所以必须先知道"自己装在哪"——安装到 ~/.claude/skills 之后 cwd 是用户的
# 项目目录，不能拿 cwd 当基准。
SKILL_ROOT = Path(__file__).resolve().parent.parent

# 状态文件收进 .trustee/ 之后，机器状态与工件同根，不再另开 .trustee/。
STATE_NAME = "state.json"

# 人唯一需要打开的文件。它不是工件（不进 STAGE_OF），因为它不承载事实——
# 它是 state.json 的投影，由 render_view 每次状态变更重写。
HUMAN_DOC = "README.md"

# 阶段顺序 = loopctl 状态机的推进顺序。每个阶段都产工件：返工不占一格，
# 它是对已有阶段的一次重新进入（`rework <目标>`），不产生新的目录或状态。
STAGES = ("CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY")

# ── 目录命名的唯一依据：工件 → 阶段目录 ────────────────────────────
STAGE_OF = {
    # CHARTER：横切契约与原文锚（L0 的工件落在这里，因为产出/维护它们的动作在 CHARTER）
    "intake.md": "CHARTER",
    "raw.md": "CHARTER",
    "charter.md": "CHARTER",
    "change-log.md": "CHARTER",
    "constraints.md": "CHARTER",
    # SPEC：L1 需求规格 + 追溯矩阵 + 自检清单
    "spec.md": "SPEC",
    "traceability.md": "SPEC",
    "requirements-checklist.md": "SPEC",
    # SURVEY：AS-IS 事实锚（不属于 L0–L4，故层号体系下它本无家可归）
    "reality-audit.md": "SURVEY",
    "baseline_tests.txt": "SURVEY",
    # 当前日志是"改动之后"的产物，属 VERIFY；1.9.0 曾把它也记在 SURVEY，
    # 于是同一个阶段目录里同时躺着基线与当前两份互斥的日志。
    "current_tests.txt": "VERIFY",
    # DESIGN：一个阶段产两层工件——L2 实施设计 + L3 验收契约
    "workorders.md": "DESIGN",
    "gwt.md": "DESIGN",
    # IMPLEMENT：不再有独立工件。代码与测试就在项目里，改动边界并入 evidence.md
    # 的「改动边界」一节——原来的 diff-audit.md 没有任何脚本读过它一行。
    # VERIFY：L4 证据侧
    "evidence.md": "VERIFY",
    "review.md": "VERIFY",
    "convergence.md": "VERIFY",
    # 交付前回看：拿原文核对交付物，不看 spec。它是 VERIFY 的产物，
    # 但写的是 L0 兑现与否，所以层归属记 L0 而不是 L4。
    "backcheck.md": "VERIFY",
}

ARTIFACT_NAMES = tuple(STAGE_OF)

# ── 写入轴：工件 → 五层归属（不参与目录命名，但必须可查） ──────────
LAYER_OF = {
    "intake.md": "L0",
    "raw.md": "L0",
    "charter.md": "横切",
    "change-log.md": "L0",
    "constraints.md": "横切",
    "spec.md": "L1",
    "traceability.md": "L1→L4",
    "requirements-checklist.md": "L1",
    "reality-audit.md": "AS-IS",
    "baseline_tests.txt": "AS-IS",
    "current_tests.txt": "AS-IS",
    "workorders.md": "L2",
    "gwt.md": "L3",
    "evidence.md": "L4",
    "review.md": "L4",
    "convergence.md": "L4",
    "backcheck.md": "L0",
}

# ── 读者轴：工件 → 谁真的会读它 ──────────────────────────────────
# 为什么必须有这一列：工件一多，最容易长出来的是"看起来该交"的文档——脚本不读、
# 人也不看，AI 每轮照写。这一版之前正是如此：20 份工件里 11 份没有任何读者，其中
# convergence-spec.md 连模板都没有。读者不进表，"没人读"就只能靠感觉发现。
#   machine  脚本读内容并据此拒绝。check_release 会核对确实有脚本提到它。
#   ai       下一轮 AI 落笔前要读。必须在 loopctl.STAGE_READS 里被 next 点名——
#            "AI 会记得翻文档"不是机制，next 的输出才是。
# human 只有一个成员：`.trustee/README.md`（由 render_view 现算的视图）。它不是工件，
# 所以不进 STAGE_OF——但它必须有读者标记，否则"人该看哪份"又回到靠猜。
READER_OF = {
    "intake.md": "machine",            # kickoff.py 解析条件表
    "raw.md": "machine",               # check_l0 / check_backcheck 逐字比对原文锚点
    "charter.md": "ai",                # SPEC 落笔前要读：目标、不做清单、验收口径
    "change-log.md": "machine",        # check_l0 核对新增需求是否走过 amend
    "constraints.md": "ai",            # SPEC 落笔前要读：授权红线与硬约束
    "spec.md": "machine",              # check_spec / check_granularity
    "traceability.md": "machine",      # check_units / check_l0 / check_backcheck
    "requirements-checklist.md": "ai",  # SPEC 自检清单，写完备查一遍
    "reality-audit.md": "machine",     # check_reality
    "baseline_tests.txt": "machine",   # runtests 与当前日志逐条比对
    "current_tests.txt": "machine",
    "workorders.md": "machine",        # check_units / check_granularity
    "gwt.md": "machine",               # check_units / check_granularity
    "evidence.md": "machine",          # check_evidence（含改动边界）
    "review.md": "machine",            # check_review：发现必须可定位，P0/P1 必须处置
    "convergence.md": "machine",       # check_convergence
    "backcheck.md": "machine",         # check_backcheck
}

# 三类读者，排序即人打开页面时的默认顺序：先看我该看哪份，再看脚本读什么，
# 最后才是 AI 落笔前读什么。human 只有一行（`.trustee/README.md`），它不落成
# 需要维护的工件——由 render_view 每次状态变更重写，所以它不是"又一份要同步的文档"。
READERS = ("human", "machine", "ai")

# 层在表里的先后。L1→L4 是追溯矩阵（横跨四层），紧挨 L1；AS-IS 是与 L0 并列的
# 第二只读锚，排在 L1 之后；横切（charter/constraints）最后。
LAYER_RANK = {"L0": 0, "L1": 1, "L1→L4": 1, "AS-IS": 2,
              "L2": 3, "L3": 4, "L4": 5, "横切": 6}

# ── 阶段 → 门禁（单一来源，供 next/status/README 索引复用） ─────────
GATE_OF = {
    "CHARTER": ["toolchain-probe.py"],
    "SPEC": ["check_spec.py", "check_granularity.py", "check_l0.py"],
    "SURVEY": ["check_reality.py", "verify_evidence.py"],
    "DESIGN": ["check_units.py", "check_granularity.py"],
    "IMPLEMENT": ["replay_gate.py"],
    "VERIFY": ["check_evidence.py", "check_review.py", "rollup_coverage.py",
               "check_convergence.py", "check_backcheck.py", "replay_gate.py"],
}

# ── 阶段 → 必须被裁决的工件（enter 的准入条件） ───────────────────
# 放在这里而不是 loopctl：索引表（index_table）要标出哪份是必交，
# 而 loopctl 反向依赖 paths，常量只能住在上游。
GATE_REQUIRED_ARTIFACTS = {
    "SPEC": ["spec.md"],
    "SURVEY": ["reality-audit.md"],
    "DESIGN": ["workorders.md", "gwt.md"],
    # VERIFY 由四份产物共同担保：证据、独立审查、收敛判定、交付前拿原文的回看。
    # 前三份都建立在「spec 已经把原文说全了」这个前提上；回看是唯一回到原文的检查。
    # 审查单独成一份，是因为另外三份都是作者自己写的——自己验自己，偏差同源。
    "VERIFY": ["evidence.md", "review.md", "convergence.md", "backcheck.md"],
}

# ── 读法轴：阶段 → 方法文档（skill 自己的资料怎么读） ────────────────
# 与 STAGE_OF（写）成对：一个阶段读哪几篇、写哪几份，必须在同一行里闭合。
# 分成 must / maybe 两档，是因为"一次会话通常只读 2 篇"这条纪律要能被执行——
# 把 5 篇都写成必读，等于没有必读。
# 路径相对 references/，第一段就是层目录；不服务任何单一层的进 crosscut / control / meta
# 三个桶，见 CROSS_DOCS。
GUIDE_OF = {
    "CHARTER": {
        "must": ["control/one-shot.md", "L0/agents-contract.md"],
        "maybe": ["L0/command-contract.md"],
    },
    "SPEC": {
        "must": ["L1/spec.md", "L1/change-dimensions.md"],
        "maybe": ["crosscut/layer-model.md", "crosscut/granularity-ladder.md"],
    },
    "SURVEY": {
        "must": ["AS-IS/codebase-reality.md"],
        "maybe": ["crosscut/layered-traceability.md", "AS-IS/harness-discipline.md"],
    },
    "DESIGN": {
        "must": ["L2/design.md"],
        "maybe": ["crosscut/granularity-ladder.md", "crosscut/document-architecture.md"],
    },
    "IMPLEMENT": {
        "must": ["L3/implement.md"],
        "maybe": ["crosscut/execution-flows.md"],
    },
    "VERIFY": {
        "must": ["L4/verify.md"],
        "maybe": ["L4/rework-routing.md",
                  "L4/understanding-fidelity.md", "control/metrics.md"],
    },
}

# ── 跨阶段文档：路径（相对 references/） → (层, 什么时候读) ──────────
# 目录名就是这道分界线：**能落到单一层的进 L0–L4/，落不进去的必须有个诚实的名字**。
#
#   crosscut/  跨层规则。一篇 hand 管 L0–L4，塞进任何一层都是错的：`layer-model.md`
#              管 L1–L3 的边界，`granularity-ladder.md` 判全链下沉程度。
#   control/   跑流程。服务的是 loop 这台机器，不是某一层工件——硬给层号，才会
#              出现"一半文档无法分层"的假象。
#   meta/      维护方法。改 skill 的人才读。
#
# 这三组不是"分层失败的残渣"，是层轴不适用时的三个正当归属。判据只有一条：
# 这篇文档教人写**某一层**的产物吗？是 → 进那一层；不是 → 进上面三个桶之一。
CROSS_DOCS = {
    "crosscut/naming-system.md": ("全层", "命名、ID 前缀、owns / does-not-own 有分歧"),
    "crosscut/document-architecture.md": ("全层", "拿不准某内容给谁看、落在哪一层"),
    "crosscut/granularity-ladder.md": ("L0–L4", "觉得写完了，但下游还是没法执行"),
    "crosscut/layered-traceability.md": ("L0–L4", "要算完成度反推、质疑覆盖缺口"),
    "crosscut/layer-model.md": ("L1–L3", "争 L2 与 L3 的边界：结构 vs 验收"),
    "crosscut/execution-flows.md": ("L2–L4", "不知道五流程现在走到第几步"),
    "control/one-shot.md": ("—", "第一次用本 skill，只读这一篇"),
    "control/state-machine.md": ("—", "状态能不能推进/跳过、角色职责怎么分"),
    "control/loop-controller.md": ("—", "loopctl 子命令语义、状态怎么落盘"),
    "control/autonomous-loop.md": ("—", "无人值守的边界、什么时候必须找人"),
    "control/metrics.md": ("—", "要度量流程是不是真的变好了"),
    "meta/methodology-map.md": ("—", "每层对标谁、下一步往哪演进"),
    "meta/tooling-map.md": ("—", "某项检查该自建还是用现成工具"),
    "meta/harness-survey.md": ("—", "调研能借的 harness 轮子，别自己造"),
    "meta/e2e-validation-findings.md": ("—", "查两轮实证踩过的坑，避免重复"),
}

# 非层桶的读者含义：打开文件前先知道这一桶是给谁的。
DIR_GLOSS = {
    "crosscut": "跨层规则（写工件）",
    "control": "跑流程（这台机器）",
    "meta": "维护方法（改 skill 的人）",
}
DIR_ORDER = ("crosscut", "control", "meta")

# 两张索引自身不是"被触发才读"的方法文档，登记在册但不算覆盖层。
INDEX_DOCS = ("ARTIFACT-MAP.md", "DOC-MAP.md")

# 工件 → 模板（相对 skill 根）。第一段是层目录，所以模板不必再回答"我属于哪一层"。
# 独立一张表而不是按名字拼，是因为层目录不能从工件名推：`traceability.md` 的层是
# "L1→L4"，落点是 L1；`workorders.md` 是复数，文件名与模板名不同。猜错的代价是
# 门禁去一个不存在的位置找模板，然后静默放行。
TEMPLATE_OF = {
    "intake.md": "assets/L0/intake.template.md",
    "spec.md": "assets/L1/spec.template.md",
    "traceability.md": "assets/L1/traceability.template.md",
    "requirements-checklist.md": "assets/L1/requirements-checklist.template.md",
    "workorders.md": "assets/L2/workorders.template.md",
    "gwt.md": "assets/L3/gwt.template.md",
    "evidence.md": "assets/L4/evidence.template.md",
    "review.md": "assets/L4/review.template.md",
    "convergence.md": "assets/L4/convergence.template.md",
    "backcheck.md": "assets/L4/backcheck.template.md",
    "reality-audit.md": "assets/AS-IS/reality-audit.template.md",
}

# ── 脚本的层归属：只服务单一层门禁的进层目录，其余进四个桶 ─────────────
# 为什么不按文件名推：`check_backcheck.py` 判的是 L0 兑现，不是 L4 证据；`rollup_coverage`
# 算的是 L1→L4 全链。名字里的动词（check / rollup / replay）跟层没有对应关系。
# 这张表同时是目录的声明：`check_release.py` 会核对每个脚本真躺在自己声明的目录里，
# 搬了文件忘了改表，或改了表忘了搬文件，都会红。
SCRIPT_LAYER = {
    # L0：契约与原文保真
    "check_l0.py": "L0",
    "toolchain-probe.py": "L0",
    "check_backcheck.py": "L0",
    # L1–L4：每层一道门
    "check_spec.py": "L1",
    "check_units.py": "L2",
    "check_evidence.py": "L4",
    "check_review.py": "L4",
    "check_convergence.py": "L4",
    "rollup_coverage.py": "L4",
    "replay_gate.py": "L4",
    # AS-IS：第二只读锚
    "check_reality.py": "AS-IS",
    "verify_evidence.py": "AS-IS",
    # 跨层：判的是层间关系，不属于任何单层
    "check_granularity.py": "crosscut",
    # 流程控制：状态机与启动
    "kickoff.py": "control",
    "loopctl.py": "control",
    "migrate_layout.py": "control",
    "agents_hook.py": "control",
    # 开发：跑自检与测试
    "selftest.py": "dev",
    "runtests.py": "dev",
    # 元：检查 skill 自身
    "check_release.py": "meta",
}

# 被所有层共用的两个模块，留在 scripts/ 根：它们不判任何东西，只提供路径与 --help。
SCRIPT_SHARED = ("paths.py", "cli.py")

# 有模板、但不对应单一工件的：AGENTS.md 的命令契约不落 `.trustee/`，
# 它是项目根的一份常驻契约，模板因此没有工件可挂。
TEMPLATE_STANDALONE = ("assets/L0/AGENTS.template.md",)

# 查找顺序：先根，再按层目录。脚本按裸名互相调用（loopctl 找 gate、selftest 找门禁），
# 有了这张表，搬迁不需要改调用方。
SCRIPT_DIRS = ("",) + ("control", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                       "crosscut", "dev", "meta")

# v2 布局的层号目录（已随 SKILL.md 发布过，必须继续可读、可迁移）
_LEGACY_LAYER_DIRS = ("L0", "L1", "SURVEY", "L2", "L3", "L4")

# 1.6–1.9 的根：工件与状态一起住在 `.ai-workflow/`，且同样按层号分目录。
# 这一段曾经只按「单独一个 state.json」处理，于是 `.ai-workflow/L0/charter.md`
# 这类文件全被漏搬——目录永远非空，收尾的 rmdir 从来不执行，而报告说「搬迁完成」。
LEGACY_ROOT_DIR = ".ai-workflow"

# 归档位：上一轮跑完留下的一整套产物放这里，而不是让 agent 自己发明
# `_previous_run_v2/` 之类的新目录名。`.trustee/` 根下因此只有四种东西：
# state.json、README.md、六个阶段目录、archive/。
ARCHIVE_DIR = "archive"


def stage_for(name: str) -> str | None:
    """工件属于哪个阶段（目录命名的依据）。"""
    return STAGE_OF.get(Path(name).name)


def layer_for(name: str) -> str | None:
    """工件属于哪一层（写入属性：ID 前缀、追溯、粒度门禁的依据）。"""
    return LAYER_OF.get(Path(name).name)


def reader_for(name: str) -> str | None:
    """工件的主要读者是谁（machine / ai / human）。"""
    return READER_OF.get(Path(name).name)


def stage_dir(stage: str, root: Path | None = None) -> Path:
    return (root or Path.cwd()) / TRUSTEE_DIR / stage


def state_file(root: Path | None = None) -> Path:
    """机器状态。与工件同根，不再有第二个 .trustee/。"""
    return (root or Path.cwd()) / TRUSTEE_DIR / STATE_NAME


def target(name: str, root: Path | None = None) -> Path:
    """当前布局下该工件应该写到哪里（写入永远只写这一个路径）。"""
    root = root or Path.cwd()
    stage = stage_for(name)
    if stage:
        return root / TRUSTEE_DIR / stage / Path(name).name
    return root / TRUSTEE_DIR / Path(name).name


def _legacy_candidates(p: Path, root: Path) -> list[Path]:
    """回退候选：v2 层号目录 → v1 项目根 → v1 的 `.ai-workflow/`。顺序即优先级。"""
    out: list[Path] = []
    for d in _LEGACY_LAYER_DIRS:
        out.append(root / TRUSTEE_DIR / d / p.name)
    out.append(root / p)          # v1：全部堆在项目根
    legacy = root / LEGACY_ROOT_DIR
    out.append(legacy / p.name)   # v1：状态与根级工件
    for d in _LEGACY_LAYER_DIRS:  # v1：`.ai-workflow/L0/charter.md` 这一代
        out.append(legacy / d / p.name)
    return out


def resolve(name: str | Path, root: Path | None = None) -> Path:
    """读取入口：v3 阶段布局优先，回退 v2 层号布局，再回退 v1 项目根。

    写入方一律用 target()；只有读取方用 resolve()，因此"新布局优先"是确定的，
    不会因为在旧位置改了一份就静默改变 loop 的输入。
    """
    root = root or Path.cwd()
    p = Path(name)
    if p.is_absolute():
        return p
    new = target(p.name, root)
    if new.exists():
        return new
    for cand in _legacy_candidates(p, root):
        if cand.exists():
            return cand
    # 都不存在：按新布局报出路径，让门禁错误指向"应该写在哪"
    return new


def display(name: str, root: Path | None = None) -> str:
    """给用户看的路径：优先实际存在的那个。"""
    root = root or Path.cwd()
    p = resolve(name, root)
    try:
        return str(p.relative_to(root))
    except ValueError:
        return str(p)


def trustee_file(name: str, root: Path | None = None) -> Path:
    """不属于任何阶段的 `.trustee/` 顶层文件（如 README.md、feedback.md）。"""
    root = root or Path.cwd()
    return root / TRUSTEE_DIR / name


def layout_report(root: Path | None = None) -> dict:
    """自检用：当前项目实际躺在哪一代布局上。

    三代的分界不是「路径长什么样」，而是**工件住哪个根**：
    v3 `.trustee/<阶段>/`、v2 `.trustee/<层号>/`、v1 项目根或 `.ai-workflow/<层号>/`。
    """
    root = root or Path.cwd()

    def has(base: Path, dirs) -> bool:
        return any((base / d / n).exists() for d in dirs for n in ARTIFACT_NAMES)

    legacy = root / LEGACY_ROOT_DIR
    v3 = has(root / TRUSTEE_DIR, STAGES)
    v2 = has(root / TRUSTEE_DIR, _LEGACY_LAYER_DIRS)
    v1 = (any((root / n).exists() for n in ARTIFACT_NAMES)
          or any((legacy / n).exists() for n in ARTIFACT_NAMES)
          or has(legacy, _LEGACY_LAYER_DIRS))
    gen = "v3" if v3 else ("v2" if v2 else ("v1" if v1 else "empty"))
    return {"generation": gen, "v3": v3, "v2": v2, "v1": v1}


def ensure_layout(root: Path | None = None) -> None:
    """建出会装东西的阶段目录。

    空目录在 git 里根本不成立，却会让人以为"这一层有东西没写"；
    它还会让 `layout_report()` 把空项目误判成某个代际。
    """
    root = root or Path.cwd()
    stages = {s for s in STAGE_OF.values()}
    for stage in STAGES:
        if stage in stages:
            (root / TRUSTEE_DIR / stage).mkdir(parents=True, exist_ok=True)


def artifact_rows(existing_only: bool = False, root: Path | None = None) -> list[dict]:
    """三轴定位的唯一样本：读者 → 层 → 阶段。

    为什么是这三轴而不是"按目录"：目录只回答"文件在哪"，回答不了人真正会问的两个
    问题——「这份我要不要看」和「它管哪一层」。读者决定要不要打开，层决定出了问题
    该回到哪一层改，阶段只决定它落在哪个目录。所以索引以读者为主序，层为次序，
    阶段降为属性（与目录名同字，不额外增加映射成本）。

    目录名承载阶段、`LAYER_OF` 承载层、`READER_OF` 承载读者，三者互不推断——
    这正是本模块开头说的"四张表各司其职"。本函数只做投影，不新增事实。
    """
    rows: list[dict] = [{
        "reader": "human", "layer": "横切", "stage": "全阶段",
        "name": HUMAN_DOC, "where": f"{TRUSTEE_DIR}/",
        "gates": "—", "required": False,
    }]
    for name, stage in STAGE_OF.items():
        if existing_only and not resolve(name, root).exists():
            continue
        rows.append({
            "reader": READER_OF.get(name, "ai"),
            "layer": LAYER_OF.get(name, "—"),
            "stage": stage,
            "name": name,
            "where": f"{TRUSTEE_DIR}/{stage}/",
            "gates": " + ".join(f"`{g}`" for g in GATE_OF.get(stage, [])) or "—",
            "required": name in GATE_REQUIRED_ARTIFACTS.get(stage, []),
        })
    rows.sort(key=lambda r: (READERS.index(r["reader"]),
                             LAYER_RANK.get(r["layer"], 99),
                             STAGES.index(r["stage"]) if r["stage"] in STAGES else -1,
                             r["name"]))
    return rows


def index_table() -> str:
    """渲染「读者 × 层 × 阶段 × 工件 × 位置 × 门禁」总表。

    存在的理由：层号不再出现在目录名里，但层的归属必须一眼可查——否则"按阶段
    找文档"的收益要以"查不到这份文档属于哪一层"为代价。本函数是唯一出处：
    `--write-artifact-map` 把它写进 references/ARTIFACT-MAP.md 的标记块，
    `check_release.py` 再逐行比对，手改会被门禁挡回。

    「读者」列同理：没有这一列，"这份文档到底谁看"只能靠人猜，而猜错的代价是
    AI 每轮白写一份没人读的文件。
    """
    lines = ["| 读者 | 层 | 阶段 | 工件 | 位置 | 门禁 |", "|---|---|---|---|---|---|"]
    for r in artifact_rows():
        lines.append(f"| {r['reader']} | {r['layer']} | {r['stage']} | `{r['name']}` "
                     f"| `{r['where']}` | {r['gates']} |")
    by_stage = {s: [n for n, st in STAGE_OF.items() if st == s] for s in STAGES}
    empty = [s for s in STAGES if not by_stage[s]]
    for stage in empty:
        # IMPLEMENT 不产独立工件（代码就在项目里，改动边界并入 evidence.md）。
        # 缺行会让人以为这张表漏了它，所以留一行占位。
        gates = " + ".join(f"`{g}`" for g in GATE_OF.get(stage, [])) or "—"
        lines.append(f"| — | — | {stage} | （无独立工件：代码在项目里） | — | {gates} |")
    return "\n".join(lines)


# ── skill 自己的资料：层 → 阶段 → 文档 ──────────────────────────────
# 与工件那三张表同构，但方向相反：那边回答"这个阶段写出什么"，这边回答
# "这个阶段读什么"。两边用同一个阶段名做连接键，所以一行就是完整闭环。


def template_of(name: str) -> str | None:
    """工件 → 可复制模板（相对 skill 根，第一段是层目录）。"""
    rel = TEMPLATE_OF.get(name)
    return rel if rel and (SKILL_ROOT / rel).exists() else None


def script(name: str) -> Path | None:
    """按裸名找脚本。调用方一律用名字，不用路径——脚本躺在哪一层目录里，
    是索引的事，不该让每个调用点跟着搬。"""
    for d in SCRIPT_DIRS:
        p = SKILL_ROOT / "scripts" / d / name if d else SKILL_ROOT / "scripts" / name
        if p.exists():
            return p
    return None


def doc_layer(rel: str) -> str:
    """文档路径（相对 references/）的第一段就是它的层目录。"""
    return rel.split("/")[0]


def layer_dir_mismatch() -> list[str]:
    """声明与实际目录不一致的文件。

    这是"目录就是结构"这句话的兑现方式：表里写 L1 而文件躺在 crosscut/，
    或脚本被搬了却没改表，都必须红。没有这条守卫，目录与索引过两版就会各说各话。
    """
    ref = SKILL_ROOT / "references"
    probs: list[str] = []
    declared = set(CROSS_DOCS)
    for g in GUIDE_OF.values():
        declared |= set(g.get("must", [])) | set(g.get("maybe", []))
    for rel in sorted(declared):
        if not (ref / rel).exists():
            probs.append(f"references/{rel} 在索引里但文件不存在")
    for p in sorted(ref.rglob("*.md")):
        rel = p.relative_to(ref).as_posix()
        if rel not in INDEX_DOCS and rel not in declared:
            probs.append(f"references/{rel} 没有登记（CROSS_DOCS / GUIDE_OF）")
    for name, layer in SCRIPT_LAYER.items():
        p = script(name)
        if p is None:
            probs.append(f"scripts/{name} 在 SCRIPT_LAYER 里但找不到文件")
        elif p.parent.name != layer:
            probs.append(f"scripts/{name} 声明 {layer}，实际在 {p.parent.name}/")
    for p in (SKILL_ROOT / "scripts").glob("*.py"):
        if p.name not in SCRIPT_SHARED:
            probs.append(f"scripts/{p.name} 留在根目录——根只放共用的 "
                         f"{'、'.join(SCRIPT_SHARED)}，其余按层进子目录")
    for name, rel in TEMPLATE_OF.items():
        if not (SKILL_ROOT / rel).exists():
            probs.append(f"{name} 的模板 {rel} 不存在")
    listed = set(TEMPLATE_OF.values()) | set(TEMPLATE_STANDALONE)
    for p in (SKILL_ROOT / "assets").rglob("*.template.md"):
        rel = p.relative_to(SKILL_ROOT).as_posix()
        if rel not in listed:
            probs.append(f"{rel} 没有对应的工件，也没登记为独立模板")
    return probs


def stage_layers(stage: str) -> str:
    """这个阶段产出的工件覆盖哪几层（集合）。

    注意它不回答"这个阶段属于哪一层"——那个问题没有答案：DESIGN 一个阶段
    同时产 L2 与 L3。能回答的是"在这层发现的问题该回哪个阶段改"。
    """
    layers = {LAYER_OF.get(n, "—") for n, s in STAGE_OF.items() if s == stage}
    layers.discard("—")
    # 被复合层包含的单层不再单列：SPEC 有 L1 和 L1→L4，写成「L1、L1→L4」
    # 会让人以为它们是两层。保留复合层，因为它信息更多。
    kept = {x for x in layers if not any(x != y and x in y for y in layers)}
    return "、".join(sorted(kept, key=lambda x: LAYER_RANK.get(x, 99))) or "—"


def stage_read_table() -> str:
    """表 A：一个阶段一行——读什么、写什么、抄哪份模板、谁裁决。"""
    lines = ["| 层 | 阶段 | 开工必读（`references/`） | 按需（触发才读） "
             "| 产出 → 落点 | 模板 | 门禁 |",
             "|---|---|---|---|---|---|---|"]
    sep = "<br>"
    for stage in STAGES:
        guide = GUIDE_OF.get(stage, {})
        arts = [n for n, s in STAGE_OF.items() if s == stage]
        must = sep.join(f"`{d}`" for d in guide.get("must", [])) or "—"
        maybe = sep.join(f"`{d}`" for d in guide.get("maybe", [])) or "—"
        if arts:
            prod = f"`{TRUSTEE_DIR}/{stage}/`" + sep + sep.join(f"`{a}`" for a in arts)
        else:
            # IMPLEMENT 不建目录也不落工件：代码与测试就在项目里，改动边界写进
            # VERIFY 的 evidence.md。写成 `.trustee/IMPLEMENT/` 会让人去找一个
            # 永远不存在的目录（ensure_layout 也不建它）。
            prod = "项目里的代码与测试（不落 `.trustee/`）"
        tpl = sep.join(f"`{t}`" for t in (template_of(a) for a in arts) if t) or "—"
        gates = " + ".join(f"`{g}`" for g in GATE_OF.get(stage, [])) or "—"
        lines.append(f"| {stage_layers(stage)} | **{stage}** | {must} | {maybe} "
                     f"| {prod} | {tpl} | {gates} |")
    return "\n".join(lines)


def _doc_rank(rel: str) -> tuple[int, float]:
    """表 B 的排序键：先按桶（跨层规则 → 跑流程 → 维护方法），桶内再按层；
    control / meta 的层是「—」，排序退化到 0，于是保持登记顺序。"""
    layer = CROSS_DOCS[rel][0]
    di = DIR_ORDER.index(rel.split("/")[0]) if rel.split("/")[0] in DIR_ORDER else 99
    if layer == "—":
        return di, 0.0
    if layer == "全层":
        return di, -1.0
    return di, float(LAYER_RANK.get(layer.split("–")[0], 99))


def cross_doc_table() -> str:
    """表 B：不绑阶段的文档——先答"它落在哪个桶"，再答"什么时候读"。

    桶名就是目录名，所以这张表和 `ls references/` 对得上；层列只在这篇文档确实
    服务某一层时才有值。"""
    counts = {d: sum(1 for rel in CROSS_DOCS if rel.startswith(d + "/")) for d in DIR_ORDER}
    head = " · ".join(f"**`{d}/`** {DIR_GLOSS[d]} {counts[d]} 篇"
                      for d in DIR_ORDER if counts[d])
    lines = [head, "",
             "| 文档（`references/`） | 层 | 什么时候读 |", "|---|---|---|"]
    for rel in sorted(CROSS_DOCS, key=_doc_rank):
        layer, when = CROSS_DOCS[rel]
        lines.append(f"| `{rel}` | {layer} | {when} |")
    return "\n".join(lines)


def file_layer_table() -> str:
    """表 C：每个文档、每个脚本、每份模板属于哪一层、躺在哪。

    这张表回答的是"每个文档每个脚本属于哪一层的"。表 A 按阶段查读什么，
    表 B 按触发查读不读，表 C 按层查"这一层到底有哪些东西"。

    两处曾经错过，都值得记一笔：
    - **一个文件一行，不是一次登记一行。** 同一篇文档可以被多个阶段列为按需读
      （`granularity-ladder` 在 SPEC 与 DESIGN 都出现），按登记次数摊行会让它在表里
      出现三遍，而这张表是用来"查这一层有哪些东西"的——重复行等于把索引变成流水账。
    - **三个桶连着排，不按文件名散排。** 落到桶里的东西层号都一样（都不属于单一层），
      排序只剩文件名，于是 crosscut 和 meta 的行交替出现；读者想数"crosscut 有哪几篇"
      得跳着看。
    """
    seen: dict[str, tuple[str, str, str, str]] = {}

    def add(layer: str, kind: str, name: str, where: str) -> None:
        seen.setdefault(where, (layer, kind, name, where))

    for g in GUIDE_OF.values():
        for d in list(g.get("must", [])) + list(g.get("maybe", [])):
            add(doc_layer(d), "文档", os.path.basename(d), f"references/{d}")
    for rel in CROSS_DOCS:
        add(doc_layer(rel), "文档", os.path.basename(rel), f"references/{rel}")
    for name in INDEX_DOCS:
        add("—", "索引", name, f"references/{name}")
    for name, layer in SCRIPT_LAYER.items():
        add(layer, "脚本", name, f"scripts/{layer}/{name}")
    for name in SCRIPT_SHARED:
        add("—", "脚本", name, f"scripts/{name}")
    for rel in TEMPLATE_OF.values():
        add(rel.split("/")[1], "模板", os.path.basename(rel), rel)
    for rel in TEMPLATE_STANDALONE:
        add(rel.split("/")[1], "模板", os.path.basename(rel), rel)

    # 桶也有先后：references 的三个桶按 DIR_ORDER，`dev/` 只装脚本，排最后。
    buckets = {b: i for i, b in enumerate((*DIR_ORDER, "dev"))}
    rows = list(seen.values())
    rows.sort(key=lambda r: (LAYER_RANK.get(r[0], 90 if r[0] == "—" else 99),
                             buckets.get(r[0], 0),
                             {"文档": 0, "脚本": 1, "模板": 2, "索引": 3}[r[1]], r[2]))
    lines = ["| 层 | 种类 | 文件 | 位置 |", "|---|---|---|---|"]
    for layer, kind, name, where in rows:
        lines.append(f"| {layer} | {kind} | `{name}` | `{where}` |")
    return "\n".join(lines)


def unregistered_docs() -> dict[str, list[str]]:
    """索引与目录不一致的地方（残留的旧入口，保留给调用方）。

    现在两边都靠 `layer_dir_mismatch()` 一句话核对：它扫的是真实目录。
    """
    probs = layer_dir_mismatch()
    return {"root": probs, "stages": []}


# ── 标记块读写：一张表一个块，写入即重新生成 ────────────────────────
TABLE_BEGIN = "<!-- table:begin"
TABLE_END = "<!-- table:end -->"


def _markers(name: str = "") -> tuple[str, str]:
    """ARTIFACT-MAP 只有一张表，沿用不带后缀的 `table:`；DOC-MAP 有两张，
    必须分开标记，否则第二次写入会把第一张覆盖掉。"""
    key = f"table:{name}" if name else "table"
    return f"<!-- {key}:begin", f"<!-- {key}:end -->"


def _read_block(doc: Path, name: str = "") -> str:
    begin, end = _markers(name)
    text = doc.read_text(encoding="utf-8")
    body = text.split(begin, 1)[1].split("-->", 1)[1]
    return body.split(end, 1)[0].strip()


def _write_block(doc: Path, name: str, generator: str, table: str) -> tuple[bool, str]:
    begin, end = _markers(name)
    if not doc.exists():
        return False, f"找不到 {doc}"
    text = doc.read_text(encoding="utf-8")
    if begin not in text or end not in text:
        return False, f"{doc.name} 缺少 {begin} / {end} 标记，无法定位替换范围"
    head = text[:text.index(begin)]
    tail = text[text.index(end):]
    doc.write_text(head + f"{begin} 由 paths.py {generator} 生成 -->\n"
                   + table + "\n\n" + tail, encoding="utf-8")
    return True, str(doc)


def write_artifact_map(doc: Path | None = None) -> tuple[bool, str]:
    """把工件总表写回 references/ARTIFACT-MAP.md。

    1.10.0 之前这份文档的开头写着「由 paths.py 直接生成，改了下一次会被覆盖」，
    而 paths.py 只往 stdout 打印——**没有任何代码写过这个文件**。文件当时是对的
    （靠人手工同步），但它靠的是人记得同步，那正是会漂的东西。
    """
    doc = doc or SKILL_ROOT / "references" / "ARTIFACT-MAP.md"
    return _write_block(doc, "", "--write-artifact-map", index_table())


def artifact_map_table(doc: Path | None = None) -> str:
    """读出工件总表现存内容，供自检逐行比对。"""
    return _read_block(doc or SKILL_ROOT / "references" / "ARTIFACT-MAP.md")


def write_doc_map(doc: Path | None = None) -> tuple[bool, str]:
    """把「层 → 阶段 → 文档」两张表写回 references/DOC-MAP.md。"""
    doc = doc or SKILL_ROOT / "references" / "DOC-MAP.md"
    ok_a, where = _write_block(doc, "a", "--write-doc-map", stage_read_table())
    if not ok_a:
        return False, where
    ok_b, where = _write_block(doc, "b", "--write-doc-map", cross_doc_table())
    if not ok_b:
        return False, where
    return _write_block(doc, "c", "--write-doc-map", file_layer_table())


def doc_map_tables(doc: Path | None = None) -> tuple[str, str, str]:
    """读出 DOC-MAP 三张表现存内容，供自检比对（顺序：A、B、C）。"""
    doc = doc or SKILL_ROOT / "references" / "DOC-MAP.md"
    return _read_block(doc, "a"), _read_block(doc, "b"), _read_block(doc, "c")


if __name__ == "__main__":
    import sys
    writers = {
        "--write-artifact-map": write_artifact_map,
        "--write-doc-map": write_doc_map,
    }
    for flag, fn in writers.items():
        if flag in sys.argv:
            ok, where = fn()
            print(f"{'[OK] 已写入' if ok else '[ERROR]'} {where}")
            sys.exit(0 if ok else 1)
    print(index_table())
