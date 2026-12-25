#!/usr/bin/env python3
"""trustee 工件路径解析：所有输出只有一个家 —— 项目根的 `.trustee/`。

为什么只有这一个模块能定义路径：
  - 布局改过一次就失联一次。v1 全部堆在项目根、v2 按层号分目录、v3 按阶段分目录，
    v4 按「层 / 阶段」两级，每代都有存量项目；读写路径若散在 19 个脚本里，改一次
    就要对 19 处，漏一处就是静默失联（门禁读不到 = 门禁放行）。因此这里是唯一权威。
  - 检索轴与写入轴不是一回事，但**这一版起两者合一**：目录先分层、再分阶段
    （见下），所以"按阶段找"和"按层找"走的是同一个路径。

四张表，各司其职（不要互相推断）：
  STAGE_OF   工件 → 阶段。回答"我现在这个阶段该读写哪个文件"。
  LAYER_OF   工件 → 层。回答"出问题该回到哪一层改"，同时是目录的第一级。
             层与阶段是多对多：DESIGN 一个阶段产 L2+L3 两层工件；VERIFY 一个阶段
             产 L4 三份 + L0 的 backcheck + AS-IS 的 current_tests。两级目录正好
             把这个事实显式化——`L0/CHARTER/` 与 `L0/VERIFY/` 说明 L0 被读过两次。
  GATE_OF    阶段 → 门禁脚本。用于 next/status 与 README 索引表，不再各处手抄。
  READER_OF  工件 → 读者（human / machine / ai）。用于回答"这份文档到底谁看"：
             没有这一列，AI 每轮都在写无人阅读的文件，而且没人发现。

**目录 = `<层>/<阶段>`，两级缺一不可。** 只按阶段（v3）会丢掉"这份工件管哪一层"；
只按层（v2）会让 `L0/` 和 `AS-IS/` 各自混着两个阶段的产物，看目录说不出"现在走到哪"。


**人没有自己的工件。** 给人看的东西是 `loopctl.py view` 渲染的 `.trustee/README.md`
——它是 state.json 的投影，删掉会自动重建。这一版之前有一份手工维护的
`human-cards.md`（H1/H2/H3 三张卡），内容与视图逐格重复，却无人更新它：
跑通到 enter DONE 的夹具里它一次都没被生成过。手工维护的人读文档必然过时，所以
human 这一档只剩那份投影（见 artifact_rows 的首行），没有第二份要同步的文件。
"""

from __future__ import annotations

import os
import re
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

# 角色交接单目录（`.trustee/handoff/`）：角色之间的接口（四节固定），不是工件——
# 不进 STAGE_OF / 覆盖追溯矩阵。两种执行模式都必写，gate 核本阶段齐全
#（DONE 的 `DONE-acceptor.md` 由 `accept` 登记时核）。名字放这里是因为
# loopctl 与文档都要认它，各写一遍字面量就会各自漂。
HANDOFF_DIR = "handoff"

# 执行建议（`loopctl.py advice`）：落在 `.trustee/` 根下、不产自任何阶段、不参与门禁，
# 所以也不进 STAGE_OF。名字放这里是因为有三处要认它（写、列、文档引用豁免），
# 各写一遍字面量就会各自漂。
FEEDBACK_NAME = "feedback.md"

# 外部能力接入（其他 skill / MCP 的清单与取用记录）：CHARTER 的产出，
# 开工时清点当前会话可用的外部能力，之后全流程只读引用。住 `.trustee/crosscut/CHARTER/`。
SOURCES_NAME = "sources.md"

# 命令契约（五槽位 build / test / test-log / lint / coverage）：CHARTER 的产出，
# VERIFY 从这里取命令，所以它住 `.trustee/crosscut/CHARTER/commands.md`。
# 1.11 及以前写进项目根 `AGENTS.md`——代价是「运行期只写 .trustee/」这句话
# 必须带一个例外，而例外是会被复制的：先是一段命令契约，接着就会有人往里
# 加「追加约束」。零例外的做法只有一个：让它成为普通工件，走同一张表。
COMMANDS_NAME = "commands.md"

# 阶段顺序 = loopctl 状态机的推进顺序。每个阶段都产工件：返工不占一格，
# 它是对已有阶段的一次重新进入（`rework <目标>`），不产生新的目录或状态。
# DONE 也占一格：它不产实现工件，只在用户选择做「交付后的可选独立验收」时
# 落一份 acceptance.md（不做则显式 skip，不落文件）。
STAGES = ("CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY", "DONE")

# ── 目录第二级：工件 → 阶段 ──────────────────────────────────────
STAGE_OF = {
    # CHARTER：横切契约与原文锚（L0 的工件落在这里，因为产出/维护它们的动作在 CHARTER）
    "intake.md": "CHARTER",
    "raw.md": "CHARTER",
    "charter.md": "CHARTER",
    "change-log.md": "CHARTER",
    "constraints.md": "CHARTER",
    "commands.md": "CHARTER",
    "sources.md": "CHARTER",
    # SPEC：L1 需求规格 + 追溯矩阵 + 自检清单
    "impact.md": "CHARTER",
    "spec.md": "SPEC",
    "traceability.md": "SPEC",
    "requirements-checklist.md": "SPEC",
    # SURVEY：AS-IS 事实锚（不属于 L0–L4，故层号体系下它本无家可归）
    "reality-audit.md": "SURVEY",
    "survey-ledger.md": "SURVEY",
    "baseline_tests.txt": "SURVEY",
    # 当前日志是"改动之后"的产物，属 VERIFY；1.2.0 曾把它也记在 SURVEY，
    # 于是同一个阶段目录里同时躺着基线与当前两份互斥的日志。
    "current_tests.txt": "VERIFY",
    # build / lint 的执行日志与来源戳：与 current_tests.txt 同属「必要检查」的物证。
    # build 此前只活在 evidence.md 的一行 `build：PASS` 里，没有任何东西能证明
    # 工程真的编译过——测试绿不蕴含能产出产物。
    # lint 分两份：基线（动手前）与结果（交付时）。合成一份会让「新增几条」失去分母，
    # 而那正是 lint 唯一有意义的判据——总数里混着上一轮之前就存在的告警。
    "build.txt": "VERIFY",
    "build-baseline.txt": "SURVEY",
    "lint.txt": "VERIFY",
    "lint-baseline.txt": "SURVEY",
    # DESIGN：一个阶段产两层工件——L2 实施设计 + L3 验收契约
    "workorders.md": "DESIGN",
    "gwt.md": "DESIGN",
    # 改动清单：IMPLEMENT 出口由 loopctl 现算（git 仓 git diff，非 git 项目文件快照），落在 VERIFY 与证据同目录——
    # 读它的是 check_evidence（与 evidence 的边界表对账）。它存在的理由只有一个：
    # 边界表是作者自述，只能证明"他说改了这些"，证明不了"改的就这些"。
    # 原来那份 diff-audit.md 没有任何脚本读过；这次不是再加一份文档，是加一本对账的账。
    "changed.txt": "VERIFY",
    "review-input.md": "VERIFY",
    # VERIFY：L4 证据侧
    "evidence.md": "VERIFY",
    "review.md": "VERIFY",
    "convergence.md": "VERIFY",
    # 交付前回看：拿原文核对交付物，不看 spec。它是 VERIFY 的产物，
    # 但写的是 L0 兑现与否，所以层归属记 L0 而不是 L4。
    "backcheck.md": "VERIFY",
    # DONE 后的可选独立验收（不是第七道门禁）：用户选择做时，由未参与实现的
    # subagent 对最终交付再做一次验收并落这一份；不做则 accept --skip，不落文件。
    "acceptance.md": "DONE",
}

ARTIFACT_NAMES = tuple(STAGE_OF)

# ── 写入轴：工件 → 层（目录的第一级，也是"回哪一层改"的答案） ──────
# 一个工件只能属于一个目录，所以这里是**单层**。`traceability.md` 从 L1 一路填到
# L4，但它的建立与主要编辑发生在 SPEC，目录就归 L1——跨层是它内容里的事
# （矩阵本身有 L0–L4 五行），不该让目录名同时表达两个层。
LAYER_OF = {
    "intake.md": "L0",
    "raw.md": "L0",
    "charter.md": "横切",
    "change-log.md": "L0",
    "constraints.md": "横切",
    "commands.md": "横切",
    "sources.md": "横切",
    "impact.md": "L0",
    "spec.md": "L1",
    "traceability.md": "L1",
    "requirements-checklist.md": "L1",
    "reality-audit.md": "AS-IS",
    "survey-ledger.md": "AS-IS",
    "baseline_tests.txt": "AS-IS",
    "current_tests.txt": "AS-IS",
    "build.txt": "L4",
    "build-baseline.txt": "AS-IS",
    "lint.txt": "L4",
    "lint-baseline.txt": "AS-IS",
    "changed.txt": "L4",
    "review-input.md": "L4",
    "workorders.md": "L2",
    "gwt.md": "L3",
    "evidence.md": "L4",
    "review.md": "L4",
    "convergence.md": "L4",
    "backcheck.md": "L0",
    "acceptance.md": "L4",
}

# 层 → 目录名。L0–L4 / AS-IS 与层同名；横切的目录叫 `crosscut`，与
# `references/crosscut/` 一致——两处用同一个词，读者不需要记第二套命名。
DIR_OF_LAYER = {
    "L0": "L0", "L1": "L1", "L2": "L2", "L3": "L3", "L4": "L4",
    "AS-IS": "AS-IS", "横切": "crosscut",
}

# ── 读者轴：工件 → 谁真的会读它 ──────────────────────────────────
# 为什么必须有这一列：工件一多，最容易长出来的是"看起来该交"的文档——脚本不读、
# 人也不看，AI 每轮照写。这一版之前正是如此：20 份工件里 11 份没有任何读者，其中
# convergence-spec.md 连模板都没有。读者不进表，"无人阅读"就只能靠感觉发现。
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
    "commands.md": "machine",          # runtests 取槽位命令；toolchain-probe 逐条实测
    "sources.md": "machine",           # check_sources 核对来源与落点
    "spec.md": "machine",              # check_spec / check_granularity
    "traceability.md": "machine",      # check_units / check_l0 / check_backcheck
    "requirements-checklist.md": "ai",  # SPEC 自检清单，写完备查一遍
    "impact.md": "machine",            # check_backcheck：需求变更后已有工件逐项处置
    "reality-audit.md": "machine",     # check_reality / check_survey
    "survey-ledger.md": "machine",     # check_survey
    "baseline_tests.txt": "machine",   # runtests 与当前日志逐条比对
    "current_tests.txt": "machine",
    "build.txt": "machine",
    "build-baseline.txt": "machine",
    "lint.txt": "machine",             # check_evidence 与基线比「新增几条」
    "lint-baseline.txt": "machine",    # 分母
    "changed.txt": "machine",
    "review-input.md": "machine",
    "workorders.md": "machine",        # check_units / check_granularity
    "gwt.md": "machine",               # check_units / check_granularity
    "evidence.md": "machine",          # check_evidence（含改动边界）
    "review.md": "machine",            # check_review：发现必须可定位，P0/P1 必须处置
    "convergence.md": "machine",       # check_convergence
    "backcheck.md": "machine",         # check_backcheck
    "acceptance.md": "machine",        # check_acceptance：DONE 后可选独立验收记录
}

# 三类读者，排序即人打开页面时的默认顺序：先看我该看哪份，再看脚本读什么，
# 最后才是 AI 落笔前读什么。human 只有一行（`.trustee/README.md`），它不落成
# 需要维护的工件——由 render_view 每次状态变更重写，所以它不是"又一份要同步的文档"。
READERS = ("human", "machine", "ai")

# ── 说明书：每份工件到底在讲什么 ──────────────────────────────────
# 用户在 `.trustee/` 里看到十几份文件，最常问的不是"谁读"而是"这份是干嘛的、
# 不要行不行"。答案只能有一份，所以放这里：`loopctl.py view` 把它渲染进
# `.trustee/README.md` 的第四节——人打开目录时看的正是那一页。
# 一句话就够，写长了无人阅读；判据是"读了这句能不能决定要不要打开它"。
PURPOSE_OF = {
    "raw.md": "需求原文的快照（保留原文结构，便于人工复核）。只读锚：条款账本按句子核对它，任何人不改写它",
    "intake.md": "一句话启动的条件表（目标 / 不做 / 验收 / 已知现状），kickoff 的输入",
    "change-log.md": "对话里追加或改动过的需求与约束，每条都带来源与依据；未登记在此的改动视为未发生",
    "charter.md": "这次运行的边界：目标、验收口径、不做清单、已知现状、授权红线",
    "constraints.md": "不可协商的约束（权限、合规、数据规则），每条带 C-xx；SPEC 必须转成 CON 挂到 RS，审查逐条表态",
    "commands.md": "本次开发的 build / test / lint 取值。与项目级（AGENTS.md）不一致的槽位必须登记偏离，否则 CHARTER 不放行",
    "sources.md": "外部能力接入：可用的 skill / MCP / 工具清单（含 loopctl source 增量登记的用户补充与原话）+ 取用记录（落点、采用/拒绝与理由）+ 冲突裁决",
    "spec.md": "需求怎么被理解 + 这一趟怎么走完（Flow Views UJM/TF/UF/SF 按改动选用、TF 必用；含从哪几种合法起点出发） + 设计约束。写「必须做成什么」，不写「怎么实现」",
    "traceability.md": "五层追溯矩阵 RQ → RS → DS → AC → EV，回答「这条需求最后被谁兑现了」",
    "requirements-checklist.md": "需求的单元测试：33 条问句逐条自查；逐项勾选不代表功能完成",
    "impact.md": "需求追加后的影响清单：哪些已有工件可能已经不成立，逐项写处置——amend 只保证原文与追溯链，不保证仓库里的文档跟着改",
    "reality-audit.md": "代码现状的快照与差距矩阵（C-xx）：动手前先说清哪里已经不一样",
    "survey-ledger.md": "现状勘察的候选账本：检索记录与落盘原始输出、候选命中逐条处置、行为证据锚点、独立挑战",
    "baseline_tests.txt": "动手前的基线测试日志（带执行来源戳），用于证明旧行为没被破坏",
    "current_tests.txt": "交付时的测试日志（带来源戳），与基线逐条比对",
    "build.txt": "本轮 build 的输出与来源戳：测试绿不代表工程能编译，这一份才是能编出产物的证据",
    "build-baseline.txt": "动手前的 build 基线（带来源戳）：编译器告警是未来的错误，没有它「本轮新增 0 条」就没有分母",
    "lint.txt": "本轮 lint 的输出与来源戳：与基线比的是新增了几条告警，不是总数",
    "lint-baseline.txt": "动手前的 lint 基线（带来源戳）：没有它，「新增 0 条」就没有分母",
    "changed.txt": "IMPLEMENT 出口现算的改动文件清单（git 仓 git diff / 非 git 项目文件快照，带来源戳）：与 evidence 的边界表对账，差集即夹带或虚报",
    "review-input.md": "审查外部输入：测试缺口 / 返工热点 / 声明符号的实际出现次数，脚本现算，供 review 逐条处置",
    "workorders.md": "实施设计：模块、接口、状态机、设计单元 DS、实施顺序",
    "gwt.md": "验收契约：每个设计单元的可观测行为与失败样例，验收照它执行",
    "evidence.md": "实现证据：改了哪些文件、build 与 test 各跑出什么、哪条 AC 由哪条 EV 证明",
    "review.md": "独立上下文的审查结论，每条发现落到 文件:行，P0/P1 必须交代处置",
    "convergence.md": "三视角比对与收敛签字：规格 / 实现 / 证据三方是否对齐",
    "backcheck.md": "交付前回看需求原文与 Task Flow，把未完成项登记为 L0 欠账",
    "acceptance.md": "交付后的可选独立验收：未参与实现的 subagent 对照用户验收口径逐条复核并给出结论（通过 / 有保留 / 不通过）",
    # 不在五层工件表里（它不参与任何门禁），但确实落在 `.trustee/` 根下，
    # 所以要有一句说明——否则用户看到它只能猜。
    "feedback.md": "执行建议：改 loop 本身，不改交付物（append-only）。不进门禁，是写给维护者的",
}


def purpose_for(name: str) -> str | None:
    """一句话说明这份工件在讲什么（`.trustee/README.md` 的说明书用它）。"""
    return PURPOSE_OF.get(Path(name).name)

# 层在表里的先后，也就是 `.trustee/<层>/` 的排列顺序。AS-IS 是与 L0 并列的
# 第二只读锚，排在 L1 之后；横切（charter/constraints）最后，目录叫 crosscut。
LAYER_RANK = {"L0": 0, "L1": 1, "AS-IS": 2,
              "L2": 3, "L3": 4, "L4": 5, "横切": 6}

# ── 阶段 → 门禁（单一来源，供 next/status/README 索引复用） ─────────
GATE_OF = {
    "CHARTER": ["toolchain-probe.py", "check_sources.py"],
    "SPEC": ["check_spec.py", "check_granularity.py", "check_l0.py"],
    "SURVEY": ["check_reality.py", "check_survey.py", "verify_evidence.py"],
    "DESIGN": ["check_units.py", "check_granularity.py"],
    "IMPLEMENT": ["replay_gate.py"],
    "VERIFY": ["check_evidence.py", "check_review.py", "rollup_coverage.py",
               "check_convergence.py", "check_backcheck.py", "check_survey.py",
               "replay_gate.py", "verify_evidence.py"],
    # DONE 之后的可选独立验收（不是第七道门禁；由 `loopctl.py accept` 触发，
    # 不阻塞交付，也不写 gates）。登记在这里是为了让索引表与命令检查能看见它。
    "DONE": ["check_acceptance.py"],
}

# ── 阶段 → 状态级裁决（没有独立工件，只在 gate / enter 时刻执行） ──────
# 表 A 的「门禁」列原先只列 GATE_OF，于是 IMPLEMENT 那一行只有 replay_gate：
# 照索引做的人不会知道还要申报改动、还要管住暂存区。索引低估门禁，
# 等于把「有检查」写成「没检查」——这比写错一个脚本名更难发现。
# CHARTER / SPEC 的 check_l0_anchor 同理：它是 run_state_checks 里的内联指纹核对，
# 不是独立脚本，漏登记就会让索引看起来「原文锚没人验」。
STATE_GATE_EXTRA = {
    "CHARTER": ["check_l0_anchor（原文指纹）"],
    "SPEC": ["check_l0_anchor（原文指纹）"],
    "IMPLEMENT": ["设计申报对账", "暂存区检查（git 仓）", "git 红线（git 仓）", "生成 review-input.md"],
}

# ── 阶段 → 必须被裁决的工件（enter 的准入条件） ───────────────────
# 放在这里而不是 loopctl：索引表（index_table）要标出哪份是必交，
# 而 loopctl 反向依赖 paths，常量只能住在上游。
GATE_REQUIRED_ARTIFACTS = {
    "SPEC": ["spec.md"],
    "SURVEY": ["reality-audit.md", "survey-ledger.md"],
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
# 四个桶（crosscut / control / roles / meta），见 CROSS_DOCS。
# 每阶段必读控制在「操作卡」量级：must 只放产出够过门的操作卡（+ 全层共用的方法论），
# 完整方法文档（为什么、反例、边界）全部降到 maybe——触发才读，而不是开工先读。
GUIDE_OF = {
    "CHARTER": {
        "must": ["crosscut/methodology.md", "L0/agents-contract.md"],
        "maybe": ["control/one-shot.md", "L0/command-contract.md"],
    },
    "SPEC": {
        "must": ["crosscut/methodology.md", "L1/spec-card.md"],
        "maybe": ["L1/spec.md", "L1/change-dimensions.md",
                  "crosscut/layer-model.md", "crosscut/granularity-ladder.md"],
    },
    "SURVEY": {
        "must": ["crosscut/methodology.md", "AS-IS/survey-card.md"],
        "maybe": ["AS-IS/codebase-reality.md", "crosscut/layered-traceability.md",
                  "AS-IS/harness-discipline.md"],
    },
    "DESIGN": {
        "must": ["crosscut/methodology.md", "L2/design-card.md"],
        "maybe": ["L2/design.md", "crosscut/granularity-ladder.md",
                  "crosscut/document-architecture.md"],
    },
    "IMPLEMENT": {
        "must": ["crosscut/methodology.md", "L3/implement.md"],
        "maybe": ["crosscut/execution-flows.md", "L3/debug-fix.md"],
    },
    "VERIFY": {
        "must": ["crosscut/methodology.md", "L4/verify-card.md"],
        "maybe": ["L4/verify.md", "L4/rework-routing.md",
                  "L4/understanding-fidelity.md", "control/metrics.md"],
    },
    "DONE": {
        "must": ["L4/acceptance-card.md"],
        "maybe": ["control/state-machine.md"],
    },
}

# ── 跨阶段文档：路径（相对 references/） → (层, 什么时候读) ──────────
# 目录名就是这道分界线：**能落到单一层的进 L0–L4/，落不进去的必须有个诚实的名字**。
#
#   crosscut/  跨层规则。一篇文档同时适用于 L0–L4，归入任何单一层都不正确：`layer-model.md`
#              管 L1–L3 的边界，`granularity-ladder.md` 判全链下沉程度。
#   control/   跑流程。服务的是流程本身，不是某一层工件——强行标注层号，才会
#              出现"一半文档无法分层"的假象。
#   meta/      维护方法。改 skill 的人才读。
#
# 这四组不是"分层失败的剩余项"，而是层轴不适用时的四个正当归属（roles/ 是 subagent 角色卡）。
# 判据只有一条：
# 这篇文档教人写**某一层**的产物吗？是 → 进那一层；不是 → 进上面四个桶之一。
CROSS_DOCS = {
    "crosscut/methodology.md": ("全层", "开工前先对齐方法论：如何推导、如何判断完成、何时自主决策与何时停下"),
    "crosscut/naming-system.md": ("全层", "命名、ID 前缀、owns / does-not-own 有分歧"),
    "crosscut/document-architecture.md": ("全层", "不确定某内容给谁看、落在哪一层"),
    "crosscut/granularity-ladder.md": ("L0–L4", "怀疑已经写完，但下游仍无法执行"),
    "crosscut/layered-traceability.md": ("L0–L4", "要算完成度反推、质疑覆盖缺口"),
    "crosscut/layer-model.md": ("L1–L3", "争 L2 与 L3 的边界：结构 vs 验收"),
    "crosscut/execution-flows.md": ("L2–L4", "需要确认五流程当前所处步骤"),
    "control/one-shot.md": ("—", "首次使用本 skill，只需读这一篇"),
    "control/state-machine.md": ("—", "状态能否推进或跳过、角色职责如何划分"),
    "control/loop-controller.md": ("—", "loopctl 子命令语义、状态怎么落盘"),
    "control/autonomous-loop.md": ("—", "无人值守的边界、什么时候必须找人"),
    "control/metrics.md": ("—", "需要度量流程是否确实改善"),
    "roles/perspective-writer.md": ("—", "SPEC：某视角 Writer 开工前读（multi 派单 / single 自查）"),
    "roles/spec-writer.md": ("—", "SPEC：Spec Writer 开工前读（综合三视角、写 L1）"),
    "roles/surveyor.md": ("—", "SURVEY：Surveyor 开工前读（只读盘点代码现状）"),
    "roles/challenger.md": ("—", "SURVEY：独立挑战者开工前读（反证主勘察）"),
    "roles/designer.md": ("—", "DESIGN：Designer 开工前读（设计单元与验收契约）"),
    "roles/coder.md": ("—", "IMPLEMENT：Coder 开工前读（单设计单元实现）"),
    "roles/reviewer.md": ("—", "VERIFY：Reviewer 开工前读（独立审查）"),
    "roles/verifier.md": ("—", "VERIFY：Verifier 开工前读（逐条验收、组装证据）"),
    "roles/backchecker.md": ("—", "VERIFY：回看者开工前读（拿原文回看交付物）"),
    "roles/acceptor.md": ("—", "DONE：独立验收者开工前读（交付后的可选验收）"),
    "meta/methodology-map.md": ("—", "每层对标谁、下一步往哪演进"),
    "meta/tooling-map.md": ("—", "某项检查该自建还是用现成工具"),
    "meta/harness-survey.md": ("—", "调研可复用的 harness 组件，避免重复实现"),
    "meta/e2e-validation-findings.md": ("—", "查阅两轮实证中的失败案例，避免重复"),
}

# ── 角色卡：subagent 角色 → (阶段, 卡片路径相对 references/) ──────────
# 与 loopctl.MODE_ROLES 的阶段角色一一对应（主 Agent 是派单方，不给自己派单）。
# 卡里固定字段（`- 角色：` / `- 阶段：`）与固定小节由 check_release.py 核对：
# 少一张卡、少一节、角色名与 MODE_ROLES 漂了都会红——派单方按卡加载，卡缺了角色就不专业。
ROLE_CARDS = {
    "Perspective Writer": ("SPEC", "roles/perspective-writer.md"),
    "Spec Writer": ("SPEC", "roles/spec-writer.md"),
    "Surveyor": ("SURVEY", "roles/surveyor.md"),
    "独立挑战者": ("SURVEY", "roles/challenger.md"),
    "Designer": ("DESIGN", "roles/designer.md"),
    "Coder": ("IMPLEMENT", "roles/coder.md"),
    "Reviewer": ("VERIFY", "roles/reviewer.md"),
    "Verifier": ("VERIFY", "roles/verifier.md"),
    "回看者": ("VERIFY", "roles/backchecker.md"),
    "独立验收者": ("DONE", "roles/acceptor.md"),
}
# 每张卡必须具备的小节（二级标题，允许带副题；check_release 按前缀核对）。
ROLE_CARD_SECTIONS = ("唯一职责", "三条最容易犯的错", "必读输入", "禁读输入",
                      "工具权限", "作业程序", "输出契约", "完成判据与上报出口")


def role_card_paths(stage: str) -> list[str]:
    """某阶段由 subagent 承担的角色卡（相对 skill 根，供 next / 派单引用）。"""
    return [f"references/{rel}" for name, (st, rel) in ROLE_CARDS.items() if st == stage]


# 非层桶的读者含义：打开文件前先知道这一桶是给谁的。
DIR_GLOSS = {
    "crosscut": "跨层规则（写工件）",
    "control": "流程控制（状态机与门禁）",
    "roles": "角色卡（subagent 派单）",
    "meta": "维护方法（改 skill 的人）",
}
DIR_ORDER = ("crosscut", "control", "roles", "meta")

# 两张索引自身不是"被触发才读"的方法文档，登记在册但不算覆盖层。
INDEX_DOCS = ("ARTIFACT-MAP.md", "DOC-MAP.md")

# 工件 → 模板（相对 skill 根）。第一段是层目录，所以模板不必再回答"我属于哪一层"。
# 独立一张表而不是按名字拼，是因为层目录不能从工件名推：`traceability.md` 的层是
# 是跨层矩阵，目录归它建立时所在的 L1；`workorders.md` 是复数，文件名与模板名不同。猜错的代价是
# 门禁去一个不存在的位置找模板，然后静默放行。
TEMPLATE_OF = {
    "intake.md": "assets/L0/intake.template.md",
    "commands.md": "assets/L0/commands.template.md",
    "sources.md": "assets/L0/sources.template.md",
    "spec.md": "assets/L1/spec.template.md",
    "traceability.md": "assets/L1/traceability.template.md",
    "requirements-checklist.md": "assets/L1/requirements-checklist.template.md",
    "workorders.md": "assets/L2/workorders.template.md",
    "gwt.md": "assets/L3/gwt.template.md",
    "evidence.md": "assets/L4/evidence.template.md",
    "review.md": "assets/L4/review.template.md",
    "convergence.md": "assets/L4/convergence.template.md",
    "backcheck.md": "assets/L4/backcheck.template.md",
    "acceptance.md": "assets/L4/acceptance.template.md",
    "reality-audit.md": "assets/AS-IS/reality-audit.template.md",
    "survey-ledger.md": "assets/AS-IS/survey-ledger.template.md",
}

# ── 脚本的层归属：只服务单一层门禁的进层目录，其余进四个桶 ─────────────
# 为什么不按文件名推：`check_backcheck.py` 判的是 L0 兑现，不是 L4 证据；`rollup_coverage`
# 算的是 L0–L4 全链。名字里的动词（check / rollup / replay）跟层没有对应关系。
# 这张表同时是目录的声明：`check_release.py` 会核对每个脚本真躺在自己声明的目录里，
# 搬了文件忘了改表，或改了表忘了搬文件，都会红。
SCRIPT_LAYER = {
    # L0：契约与原文保真
    "check_l0.py": "L0",
    "check_sources.py": "L0",
    "toolchain-probe.py": "L0",
    "check_backcheck.py": "L0",
    # L1–L4：每层一道门
    "check_spec.py": "L1",
    "check_units.py": "L2",
    "check_evidence.py": "L4",
    "check_review.py": "L4",
    "check_convergence.py": "L4",
    "check_acceptance.py": "L4",
    "rollup_coverage.py": "L4",
    "replay_gate.py": "L4",
    # AS-IS：第二只读锚
    "check_reality.py": "AS-IS",
    "check_survey.py": "AS-IS",
    "verify_evidence.py": "AS-IS",
    # 跨层：判的是层间关系，不属于任何单层
    "check_granularity.py": "crosscut",
    "lexicon.py": "crosscut",
    # 流程控制：状态机与启动
    "kickoff.py": "control",
    "loopctl.py": "control",
    "agents_hook.py": "control",
    # 开发：跑自检与测试
    "selftest.py": "dev",
    "runtests.py": "dev",
    # 元：检查 skill 自身
    "check_release.py": "meta",
    "check_doc_commands.py": "meta",
}

# 被所有层共用的两个模块，留在 scripts/ 根：它们不判任何东西，只提供路径与 --help。
SCRIPT_SHARED = ("paths.py", "cli.py")

# 每个工件都有一份模板；`assets/` 里出现没有工件挂靠的模板，说明有人想往项目里
# 写一份"不是工件"的文档——那正是零例外要挡掉的东西。
TEMPLATE_STANDALONE: tuple[str, ...] = ()

# 查找顺序：先根，再按层目录。脚本按裸名互相调用（loopctl 找 gate、selftest 找门禁），
# 有了这张表，脚本换层目录不需要改调用方。
SCRIPT_DIRS = ("",) + ("control", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                       "crosscut", "dev", "meta")

# v2 布局的层号目录（已随 SKILL.md 发布过，必须继续可读）
LEGACY_LAYER_DIRS = ("L0", "L1", "SURVEY", "L2", "L3", "L4")

# 1.6–1.9 的根：工件与状态一起住在 `.ai-workflow/`，且同样按层号分目录。
# 这一段曾经只按「单独一个 state.json」处理，于是 `.ai-workflow/L0/charter.md`
# 这类文件读不到——旧项目一进 SPRINT 就报「工件缺失」，而文件就在磁盘上。
LEGACY_ROOT_DIR = ".ai-workflow"

# 归档位：上一轮跑完留下的一整套产物放这里，而不是让 agent 自己发明
# `_previous_run_v2/` 之类的新目录名。`.trustee/` 根下因此只有五项：
# state.json、README.md、feedback.md、层目录、archive/。
ARCHIVE_DIR = "archive"


def stage_for(name: str) -> str | None:
    """工件属于哪个阶段（目录的第二级）。"""
    return STAGE_OF.get(Path(name).name)


def layer_for(name: str) -> str | None:
    """工件属于哪一层（目录的第一级，同时是「回哪一层改」的答案）。"""
    return LAYER_OF.get(Path(name).name)


def pair_of(name: str) -> tuple[str, str] | None:
    """工件的目录坐标：`(层目录, 阶段)`。两级都缺一不可，所以一起给。"""
    layer, stage = layer_for(name), stage_for(name)
    if not layer or not stage:
        return None
    return DIR_OF_LAYER.get(layer, layer), stage


def root_of(path: str | Path) -> Path:
    """从一个**已经存在**的工件路径回到它所属的项目根。

    为什么这个推导只能有一份：工件的落点是 `.trustee/<层>/<阶段>/`，而它引用的
    东西（`docs/req.md`、同轮日志、`AGENTS.md` 的命令契约）都相对项目根。脚本按
    自己拿到的那份文件反推根，是一类反复出现的错：

      - 数层数（`parent.parent.parent`）：布局换一代，数出来的就是 `.trustee/` 而不是
        根，于是所有 `docs/...` 锚点一律报「不存在」；
      - 认「同目录」（`审查日志就在 review.md 旁边`）：v4 把 `current_tests.txt` 放进
        `AS-IS/VERIFY/`、把 `review.md` 放进 `L4/VERIFY/`，两个文件根本不同目录——
        检查读不到日志，**静默降级成不判**，比报错更难发现。

    所以切法统一成「在 `.trustee` 之前截断」，谁需要根就来问这里。传进来的路径
    必须是已经 resolve 过真实位置的工件；不在 `.trustee/` 下（v1 的根级工件、
    临时目录里的夹具）就取它所在目录，这与 v1 布局本来就一致。
    """
    p = Path(path).resolve()
    for marker in (TRUSTEE_DIR, LEGACY_ROOT_DIR):
        if marker in p.parts:
            cut = p.parts.index(marker)
            return Path(*p.parts[:cut]) if cut else Path(p.anchor or ".")
    return p.parent


def dirs_of_stage(stage: str, root: Path | None = None) -> list[Path]:
    """一个阶段会在哪些目录里产出东西。

    VERIFY 会返回三个（`L4/VERIFY`、`L0/VERIFY`、`AS-IS/VERIFY`），DESIGN 两个——
    这正是「层与阶段多对多」的可见形态，也是这一版把两级都写进路径的理由。
    """
    root = root or Path.cwd()
    seen: list[str] = []
    for name, st in STAGE_OF.items():
        if st != stage:
            continue
        layer = LAYER_OF.get(name)
        d = DIR_OF_LAYER.get(layer, layer)
        if d and d not in seen:
            seen.append(d)
    # 按层序排，不按 STAGE_OF 的登记顺序：否则同一份表换个登记次序，输出就变了，
    # 而"这个阶段落在哪几个层"是要给人看、也要被用例断言的。
    seen.sort(key=lambda d: LAYER_RANK.get(
        next((l for l, x in DIR_OF_LAYER.items() if x == d), ""), 99))
    return [root / TRUSTEE_DIR / d / stage for d in seen]


def state_file(root: Path | None = None) -> Path:
    """机器状态**写入位**。与工件同根，不再有第二个 .trustee/。"""
    return (root or Path.cwd()) / TRUSTEE_DIR / STATE_NAME


def state_read_file(root: Path | None = None) -> Path:
    """机器状态**读取位**：v4 优先，旧代 `.ai-workflow/state.json` 可读。

    写入永远只落 `state_file()`，所以老项目第一次 `save()` 就在 v4 建出新基线，
    旧文件留在原地不再被读——不需要先搬，也不会两份同时被写。

    读与写必须分成两个名字：只用一个的话，写入会跟着读到哪写到哪，旧代项目
    永远升不到 v4；而只认写入位的话，v1/v2 项目连 `status` 都起不来。
    """
    return resolve(STATE_NAME, root)


def target(name: str, root: Path | None = None) -> Path:
    """当前布局下该工件应该写到哪里（写入永远只写这一个路径）。

    `.trustee/<层>/<阶段>/<工件>`。根级工件（如 `.trustee/README.md`）没有
    层与阶段，保持原样。
    """
    root = root or Path.cwd()
    pair = pair_of(name)
    if pair:
        return root / TRUSTEE_DIR / pair[0] / pair[1] / Path(name).name
    return root / TRUSTEE_DIR / Path(name).name


def _legacy_candidates(p: Path, root: Path) -> list[Path]:
    """回退候选，顺序即优先级：v3 阶段目录 → v2 层号目录 → v1 项目根 → v1 .ai-workflow。

    v3 也必须留着：v4 之前的项目 `.trustee/DESIGN/workorders.md` 不会自己变成
    `L2/DESIGN/workorders.md`，而这些文件不会再有人搬（搬迁工具已移除）。
    读取方先认新布局、再逐代回退，所以旧项目不用先迁移也能继续跑，只是新旧两份
    同名工件会同时留在磁盘上，读取取新的那份。
    """
    out: list[Path] = []
    for d in STAGES:                       # v3：`.trustee/<阶段>/x`
        out.append(root / TRUSTEE_DIR / d / p.name)
    for d in LEGACY_LAYER_DIRS:           # v2：`.trustee/<层号>/x`
        out.append(root / TRUSTEE_DIR / d / p.name)
    out.append(root / p)                   # v1：全部堆在项目根
    legacy = root / LEGACY_ROOT_DIR
    out.append(legacy / p.name)            # v1：状态与根级工件
    for d in LEGACY_LAYER_DIRS:           # v1：`.ai-workflow/L0/charter.md` 这一代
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


def ensure_layout(root: Path | None = None) -> None:
    """建出会装东西的目录。

    v4 起一个阶段对应多个 `层/阶段/` 目录，所以这里按**工件**建，而不是按阶段名：
    遍历 STAGE_OF 里的每个工件，给它算出 `target()` 的父目录。空目录在 git 里
    根本不成立，却会让人以为"这一层有东西没写"；它还会让「这个项目属于哪一代布局」
    判错。所以只建目录、不建空目录。
    """
    root = root or Path.cwd()
    for name in STAGE_OF:
        target(name, root).parent.mkdir(parents=True, exist_ok=True)


def artifact_rows(existing_only: bool = False, root: Path | None = None) -> list[dict]:
    """三轴定位的唯一样本：读者 → 层 → 阶段。

    为什么是这三轴而不是"按目录"：目录只回答"文件在哪"，回答不了人真正会问的两个
    问题——「这份我要不要看」和「它管哪一层」。读者决定要不要打开，层决定出了问题
    该回到哪一层改，阶段只决定它落在哪个目录。所以索引以读者为主序，层为次序。

    这一版起目录就是 `<层>/<阶段>`，因此「按层找」与「按阶段找」走同一个路径：
    同一个阶段出现在多个层（VERIFY 在 L4/L0/AS-IS），每层的产物不同，两级都写进
    路径后这个事实才可见，而不是位于索引表的一句注解里。
    """
    rows: list[dict] = [{
        "reader": "human", "layer": "横切", "stage": "全阶段",
        "name": HUMAN_DOC, "where": f"{TRUSTEE_DIR}/",
        "gates": "—", "required": False,
    }]
    for name, stage in STAGE_OF.items():
        if existing_only and not resolve(name, root).exists():
            continue
        pair = pair_of(name) or ("", "")
        gates = list(GATE_OF.get(stage, [])) + list(STATE_GATE_EXTRA.get(stage, []))
        rows.append({
            "reader": READER_OF.get(name, "ai"),
            "layer": LAYER_OF.get(name, "—"),
            "stage": stage,
            "name": name,
            "where": f"{TRUSTEE_DIR}/{pair[0]}/{pair[1]}/",
            "gates": " + ".join(f"`{g}`" for g in gates) or "—",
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
    AI 每轮都会产出一份无人阅读的文件。
    """
    # 列名是「阶段门禁」不是「门禁」：这一列是 GATE_OF[阶段] 与
    # STATE_GATE_EXTRA[阶段] 的并集，一份产物通常只由其中一个裁决。写成「门禁」
    # 会让读者以为 backcheck.md 要过 VERIFY 的全部六道。
    lines = ["| 读者 | 层 | 阶段 | 工件 | 位置 | 阶段门禁 |", "|---|---|---|---|---|---|"]
    for r in artifact_rows():
        lines.append(f"| {r['reader']} | {r['layer']} | {r['stage']} | `{r['name']}` "
                     f"| `{r['where']}` | {r['gates']} |")
    by_stage = {s: [n for n, st in STAGE_OF.items() if st == s] for s in STAGES}
    empty = [s for s in STAGES if not by_stage[s]]
    for stage in empty:
        # IMPLEMENT 不产独立工件（代码就在项目里，改动边界并入 evidence.md）。
        # 缺行会让人以为这张表漏了它，所以留一行占位。
        names = list(GATE_OF.get(stage, [])) + list(STATE_GATE_EXTRA.get(stage, []))
        gates = " + ".join(f"`{g}`" for g in names) or "—"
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
    # 目录白名单：层目录是固定的（L0–L4 + AS-IS），桶名必须显式进 DIR_GLOSS——
    # 随手建一个"其他"桶会让文档从表的计数与排序里消失，而文件还躺在目录里。
    allowed_dirs = {"L0", "L1", "L2", "L3", "L4", "AS-IS"} | set(DIR_GLOSS)
    if ref.is_dir():
        for d in sorted((p for p in ref.iterdir() if p.is_dir()), key=lambda p: p.name):
            if d.name not in allowed_dirs:
                probs.append(
                    f"references/{d.name}/ 不在层目录与登记桶（DIR_GLOSS）里 — "
                    "新桶要显式加进 DIR_GLOSS 与 DIR_ORDER，否则它不在索引里")
    for bucket in sorted(set(DIR_GLOSS) - set(DIR_ORDER)):
        probs.append(
            f"DIR_GLOSS 里的桶 {bucket} 不在 DIR_ORDER 中 — 表 B 的计数与排序会漏掉它")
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
    layers = {LAYER_OF.get(n) for n, s in STAGE_OF.items() if s == stage}
    layers.discard(None)
    # LAYER_OF 是单层（目录的第二级必须是唯一值），所以这里不再需要"复合层去重"。
    # VERIFY 会返回「L0、AS-IS、L4」，正好说明它一个阶段跨三层。
    return "、".join(sorted(layers, key=lambda x: LAYER_RANK.get(x, 99))) or "—"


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
            # 一个阶段可能落进多个 `层/阶段/` 目录（VERIFY 三个、DESIGN 两个），
            # 所以按目录分组写：`L4/VERIFY/` 里是 evidence/review/convergence，
            # `L0/VERIFY/` 里只有 backcheck——同一个阶段在不同层的产物不一样，
            # 这正是两级目录要表达的东西，压成一行会把它掩盖。
            by_dir: dict[str, list[str]] = {}
            for a in arts:
                d = "/".join(pair_of(a) or (TRUSTEE_DIR, stage))
                by_dir.setdefault(d, []).append(a)
            parts = []
            for d in sorted(by_dir, key=lambda x: LAYER_RANK.get(
                    LAYER_OF.get(by_dir[x][0], ""), 99)):
                parts.append(f"`{TRUSTEE_DIR}/{d}/`" + sep +
                             sep.join(f"`{a}`" for a in by_dir[d]))
            prod = sep.join(parts)
        else:
            # IMPLEMENT 不建目录也不落工件：代码与测试就在项目里，改动边界写进
            # VERIFY 的 evidence.md。写成 `.trustee/IMPLEMENT/` 会让人去找一个
            # 永远不存在的目录（ensure_layout 也不建它）。
            prod = "项目里的代码与测试（不落 `.trustee/`）"
        tpl = sep.join(f"`{t}`" for t in (template_of(a) for a in arts) if t) or "—"
        names = list(GATE_OF.get(stage, [])) + list(STATE_GATE_EXTRA.get(stage, []))
        gates = " + ".join(f"`{g}`" for g in names) or "—"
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

    1.3.0 之前这份文档的开头写着「由 paths.py 直接生成，改了下一次会被覆盖」，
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


# ── 需求工作区与端仓 ────────────────────────────────────────────────
# 一个需求一份 .trustee（放在需求工作区根），端仓是它下面的子目录：
#   renewal/                 ← 需求根（.trustee 所在处）
#   ├── .trustee/
#   ├── server/              ← 端仓
#   └── app/
# 单仓项目里需求根就是仓库根，端仓写成 "." —— 同一套规则，不是另一种模式。
# 端仓清单不另存一份：SPEC「链路分片（SL）」表里「本轮改动」片的端/仓库列
# 就是本轮交付仓的唯一事实源；这里只提供解析与派生的共用函数。

REPO_AT_RE = re.compile(r"^(?P<label>[^@]+?)\s*@\s*(?P<path>\S+)\s*$")


def norm_repo(value: str | None) -> str:
    """端仓路径归一：去反引号/空白、前导 ./ 与尾斜杠；空或 . 都表示需求根。"""
    v = (value or "").strip().strip("`").strip()
    while v.startswith("./"):
        v = v[2:]
    v = v.rstrip("/")
    return v or "."


def parse_repo_cell(value: str) -> tuple[str, str | None]:
    """解析 SL 的「端/仓库」格 → (标签, 仓库路径或 None)。

    三种写法：
      服务端 @ server/   → ("服务端", "server")
      server/ 或 .       → ("server/", "server") / (".", ".")
      服务端             → ("服务端", None)   概念端：没有本工作区里的承载目录
    """
    v = (value or "").strip().strip("`").strip()
    m = REPO_AT_RE.match(v)
    if m:
        return m.group("label").strip(), norm_repo(m.group("path"))
    if v == "." or "/" in v:
        return v, norm_repo(v)
    return v, None


def repo_dir(root: Path, repo: str) -> Path:
    r = norm_repo(repo)
    return root if r == "." else root / r


def repo_key(repo: str) -> str:
    """端仓短键：`.` → 空串（单仓文件名不变）；`services/api` → `services.api`。"""
    r = norm_repo(repo)
    return "" if r == "." else r.replace("/", ".")


def repo_artifact_name(name: str, repo: str) -> str:
    """按仓存的日志/清单文件名：单仓 "." 用原名；多仓在扩展名前插入仓键。

    build.txt → build.server.txt；baseline_tests.txt → baseline_tests.server.txt
    """
    key = repo_key(repo)
    if not key:
        return name
    stem, dot, ext = name.rpartition(".")
    return f"{stem}.{key}.{ext}" if dot else f"{name}.{key}"


def repo_target(name: str, repo: str = ".", root: Path | None = None) -> Path:
    """按仓落点的日志/工件路径：name 是登记过的工件名（build.txt 等）。

    单仓 "." 落原名；多仓在扩展名前加仓键，仍在同一个阶段目录里。
    """
    p = target(name, root)
    if norm_repo(repo) == ".":
        return p
    return p.with_name(repo_artifact_name(p.name, repo))


def repo_problem(root: Path, repo: str) -> str:
    """端仓路径能不能用；能用返回空串。"""
    r = norm_repo(repo)
    if r == ".":
        return "" if root.is_dir() else f"需求根目录不存在: {root}"
    p = Path(r)
    if p.is_absolute():
        return f"端仓「{r}」不能是绝对路径 — 写相对需求根的路径（如 server/）"
    if ".." in p.parts:
        return f"端仓「{r}」不能用 .. 跳出需求工作区 — 端仓要放在需求根下"
    target = (root / p).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return f"端仓「{r}」解析后落在需求工作区之外"
    if not target.is_dir():
        return f"端仓目录「{r}」不存在 — 端仓要作为子目录放在需求工作区里"
    return ""


def delivery_repos(root: Path | None = None) -> list[str]:
    """本轮交付仓：SPEC 链路分片里「本轮改动」片的端仓，去重排序。

    没有 spec（如 CHARTER）或旧格式读不出时退回 ["."]——单仓是默认退化情形。
    """
    root = root or Path.cwd()
    spec = resolve("spec.md", root)
    if not spec.exists():
        return ["."]
    try:
        import check_spec
        model = check_spec.chain_model(spec.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return ["."]
    repos = sorted({norm_repo(v.get("repo")) for v in (model.get("slices") or {}).values()
                    if v.get("status") == "本轮改动" and v.get("repo")})
    return repos or ["."]


if __name__ == "__main__":
    import sys
    from cli import guard_help  # --help 不打印整张索引表（见 cli.py）
    guard_help(__doc__, usage=(
        "用法: python3 scripts/paths.py [--write-doc-map | --write-artifact-map]\n"
        "  不带参数：打印工件索引表（阶段 → 工件 → 门禁脚本）。\n"
        "  --write-doc-map / --write-artifact-map：重生成 references/ 下对应的索引表，"
        "生成后由 check_release.py 核对。"
    ))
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
