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

from pathlib import Path

TRUSTEE_DIR = ".trustee"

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

# v2 布局的层号目录（已随 SKILL.md 发布过，必须继续可读、可迁移）
_LEGACY_LAYER_DIRS = ("L0", "L1", "SURVEY", "L2", "L3", "L4")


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
    """回退候选：v2 层号目录 → v1 项目根。顺序即优先级。"""
    out: list[Path] = []
    for d in _LEGACY_LAYER_DIRS:
        out.append(root / TRUSTEE_DIR / d / p.name)
    out.append(root / p)          # v1：全部堆在项目根
    out.append(root / ".ai-workflow" / p.name)  # v1/v2 的状态文件旧位置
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
    """自检用：当前项目实际躺在哪一代布局上。"""
    root = root or Path.cwd()
    v3 = any((root / TRUSTEE_DIR / s / n).exists() for s in STAGES for n in ARTIFACT_NAMES)
    v2 = any((root / TRUSTEE_DIR / d / n).exists() for d in _LEGACY_LAYER_DIRS for n in ARTIFACT_NAMES)
    v1 = any((root / n).exists() for n in ARTIFACT_NAMES)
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


TABLE_BEGIN = "<!-- table:begin"
TABLE_END = "<!-- table:end -->"


def write_artifact_map(doc: Path | None = None) -> tuple[bool, str]:
    """把总表写回 references/ARTIFACT-MAP.md 的标记块里。

    1.10.0 之前这份文档的开头写着「由 paths.py 直接生成，改了下一次会被覆盖」，
    而 paths.py 只往 stdout 打印——**没有任何代码写过这个文件**。文件当时是对的
    （靠人手工同步），但它靠的是人记得同步，那正是会漂的东西。
    """
    doc = doc or Path(__file__).resolve().parent.parent / "references" / "ARTIFACT-MAP.md"
    if not doc.exists():
        return False, f"找不到 {doc}"
    text = doc.read_text(encoding="utf-8")
    if TABLE_BEGIN not in text or TABLE_END not in text:
        return False, f"{doc.name} 缺少 table:begin/end 标记，无法定位替换范围"
    head = text[:text.index(TABLE_BEGIN)]
    tail = text[text.index(TABLE_END):]
    doc.write_text(head + TABLE_BEGIN + " 由 paths.py --write-artifact-map 生成 -->\n"
                   + index_table() + "\n\n" + tail, encoding="utf-8")
    return True, str(doc)


def artifact_map_table(doc: Path | None = None) -> str:
    """读出文档里现存的表块，供自检逐行比对。"""
    doc = doc or Path(__file__).resolve().parent.parent / "references" / "ARTIFACT-MAP.md"
    text = doc.read_text(encoding="utf-8")
    body = text.split(TABLE_BEGIN, 1)[1].split("-->", 1)[1]
    return body.split(TABLE_END, 1)[0].strip()


if __name__ == "__main__":
    import sys
    if "--write-artifact-map" in sys.argv:
        ok, where = write_artifact_map()
        print(f"{'[OK] 已写入' if ok else '[ERROR]'} {where}")
        sys.exit(0 if ok else 1)
    print(index_table())
