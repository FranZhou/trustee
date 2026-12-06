# CHANGELOG — trustee

记录动机 → 改动 → 验证证据。版本号遵循语义化版本，格式参照 Keep a Changelog。

## [1.11.0] — 2026-12-06

> 本版是 `next` 工作树上 1.11–1.15 五轮迭代的**合并发布**：同一批机制反复收敛，
> 按补丁编号堆叠会让读者以为它们是五件事。下面按主题重组，不保留中间版本号。

### 动机

四轮迭代解决的是同一个问题的四个切面：**让 loop 在没人看着的时候收敛到对的地方**。
一次真跑（iOS 图片选择器，`.trustee/` 30 个文件、交付 4 次才收敛）把缺口摊开了：

1. **没有一道门禁看原文。** `check_spec` 对的是 spec 自己的格式，`check_evidence` 对的是 spec 里的 AC，
   `rollup_coverage` 的分母来自 spec。它们共同的前提是「spec 已经把原文说全了」——而漏需求恰恰发生在这一步。
2. **补出来的条件分支与幻觉同形。** 原文给意图，边界/异常/失败靠分析补；AI 填的默认值事后没人能说清
   是推导还是想象。
3. **分母握在被漏掉的一方手里。** 即使加了回看，`check_backcheck` 的分母仍是 RQ 表——AI 切漏一句原文，
   那句话不在分母里，覆盖缺口恒等于 0。首版只兑现原文 3 条字面要求，7 条真实需求全是人交付后补的，
   门禁一路全绿。
4. **「没写」在文档里没有形状。** 需求质量清单 30 条全打勾、零证据；`D-INTERACTION` 的「四态」是
   关键词检查，写一句「四态有图/空/失败」就过。
5. **工件没有读者。** 20 份工件里 11 份没有任何读者，还有一份 agent 自己发明的
   `.trustee/_previous_run_v2/` 混着 12 个旧文件，人打开分不清哪些算数。
6. **只把字面需求做了一遍。** 原文说「部分授权时展示修改 cell」，就只做了「展示」——
   没想过它被点了要干什么。分析出该补的东西，既没进规格，也没问人，就这么交付出去了。
   这不是"想得不够细"，是**句子里本来就欠着一笔账**：给了元素出现条件、没给去向。
7. **结构只写在表里，没落到目录上。** 21 篇方法文档平铺在 `references/`，加一张表说它们
   分三组——读者看完表，回到目录还是分不清哪篇是哪组。索引能描述结构，不能替代结构。
8. **改完之后，没人拿真项目再跑一遍。** 上面七条都是"读代码+读夹具"推出来的。真拿图片选择器
   项目复验，又冒出三处：搬迁器漏搬 `.ai-workflow/<层>/`（报告成功、文件没动，还被归因成
   「沙箱不让删目录」）；上一轮产物没有固定归档位（agent 只能自己发明 `_previous_run_v2/`）；
   粒度的段切分只认 ID（最后一条需求的段吃到文件末尾，把旅程里的路径误报成 L1 泄漏）。
   **门禁的误报和漏报一样贵**——误报会训练人绕过门禁，那比没有门禁更糟。

### 需求保真：四道锚，从"事后看"左移到"落笔前"

- **原文条款账本**（`traceability.md#原文条款`）：`check_l0.py` 自己把 `raw.md` 切成句子（跳过标题、
  引用、表格、代码块），每句必须有一个去向——`RQ-xx` / `本轮不做` / `另一轮: <切片名>` / `非需求`，
  后三种要写依据。锚点按字符覆盖率核对（允许漏 6 字或 10%），只摘前半句会被抓出来。
  **分母从此在原文侧，不在 AI 刚写的那张 RQ 表里。** 顺手解决两件事：大需求拆切片（没进本轮的条款
  写「另一轮」）与外部来源（`kickoff --from` 只认本地快照，`--origin` 记 Confluence/Jira 出处；
  不抓网页——启动时联网会让这次运行不可复现）。
- **交互闭环表**：`D-INTERACTION` / `D-UI` 的 RS 必须带 `| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 |`，
  一行一个控件，空格即拒（写「不适用」也要给原因）。四态描述的是界面状态，不是控件的去向；
  控件级缺陷——点了没反应、点一下就提交、确认后不关闭、没有取消——全落在这五列里。
- **枝干清单（BR）**：`ID / 适用 RS / 对象 / 触发 / 期望行为 / 来源 / 锚点 / 可逆性 / 状态`。
  来源四值各有必填锚点：`derived` 要逐字原文片段，`observed` 要 `C-xx`，`assumed` 要「默认值 + 反向代价」，
  `escalated` 要写清问了什么。**判别按「来源 × 可逆性」，不按「AI 有多确信」**：有锚直接做；无锚可回滚
  由 AI 定默认值继续跑；只有无锚 × 不可逆（迁移、对外契约、删除、计费、法务口径）才停下等人。
  触发类按维度机械指定必答面（D-DATA→空+越权，D-DOMAIN/D-INTERFACE→失败，D-INTERACTION/D-VISUAL→空），
  「AI 想得全」变成「空格必须填」。
- **回看（`VERIFY/backcheck.md`）**：VERIFY 的第四份必交产物，材料只有 `raw.md` 与能跑的交付物，**不看 spec**。
  四判据都只判「有没有真的回去看」：RQ 集合与矩阵一致；原文锚点逐字出现（范围含 `change-log.md`，
  `amend` 追加的需求也是人给的）；「成立」与「有缺口」互斥、「部分/不成立」必须写回写去向；
  验证方式必须给可查指针。另加「假设核对」：spec 里 `status=assumed` 的枝干交付前必须逐条确认或推翻。
- **审查对着原文**：`review.md` 的审查输入必须出现 `raw.md`，并新增「需求侧发现」一节，只回答
  `spec 没写的需求：N 条`；0 条可以，但要说清怎么核对的。只对着契约审，能证明「实现符合契约」，
  证明不了「契约符合用户原话」。

### 用户旅程：字面之下的那一层

前四道锚（条款账本、枝干清单、交互闭环、回看）解决的都是「原文说了什么，有没有人管」。
它们合起来仍然漏掉一层：**这件事对用户意味着什么、这一趟怎么走完。**

两个真实缺口长在这一层上：点一下图片就把数据回调回去（旅程的**终点**被当成了起点）、
banner 上的按钮没人接响应（旅程里**没有那一步的终点**）。首版 spec 里每条 RQ 拿出来
看都成立——因为「哪一刻算选完」从来没被写成任何一条 RQ，而 RQ 集合就是分母。

- **`spec.md` 新增「用户旅程（J）」**：每个功能切片一节，四段缺一不可——起点（决定取消后
  回到哪）、中段、终点（决定哪一刻算完成、要不要二次确认）、中断（决定中途走了留下什么）。
  目标必须写用户终态，写成 `the system shall …` 就是 AC 的复述，`check_spec.py` 会拦。
- **元素生命周期（`check_element_lifecycle`）**：不依赖 AI 自觉，直接从**已写下的句子**里数欠账。
  全篇任何一处提到控件（cell / banner / 按钮 / 入口 / 列表项…），必须有去向——交互闭环表里
  的一行，或「不可交互：原因」。判在整份规格上而不是只扫 AC 字段：元素常出现在旅程和枝干里。
  容器类（弹窗 / 浮层 / toast）不要求点击处理——弹窗本身不被点，点的是里面的按钮，
  把容器算成控件会让「点取消，关闭弹窗」这种正确写法被判成漏写。
- **价值从句不复述**：用户故事的「以便…」若与「我想要…」高度重合（2-gram 占比 > 0.6），
  就是同义反复，报「这不是价值」。缺价值从句同样拒——写不出价值，通常说明这条需求是从
  原文抄来的，不是想明白的。
- **影响面：推导要有尽头**。J 节必须写三行——本次实现（这一趟自己）、改动位置（动到的入口/
  接口 **+ 调用方**，要 `文件:行` 或 `函数()`）、关联功能（谁依赖它，每项给一句结论）。
  三行缺一即拒；「改动位置」只写模块名拒（那等于"我大概改了那儿"）；「关联功能」只列名字
  不给结论拒。候选需求超过 8 条时让你拆 feature，而不是继续想——和枝干上限 30 条同一个理由。
  超出的东西不是丢掉，是写进条款账本的「另一轮: <切片名>」。
- **候选需求必须处置**：每条落到 `→ RS-03`（做）/ `→ 不做：代价`（想了但不做）/
  `→ 待确认：要人定什么`（问用户）。这三条路合起来才是「AI 没添加也没问人」的解法：
  要么加进规格，要么留下明确被否决的理由，要么变成一条等人回答的问题。合计 0 条也允许，
  但要写明「已按 空/边界/权限/失败/离场 五项核过」——默认沉默会被拦。
- **回看新增「旅程回放」**（`backcheck.md`）：逐条 RQ 过了不代表这一趟走得通。要求从 `raw.md`
  自己写一遍路（**不看 spec 的旅程**，否则是自己核自己），逐步给交付物落点。唯一的机器判据
  是一致性：写了「断在…」的，『回看结论』的「新增需求」不能是「无」——它拦不住假装走通，
  但能拦住最容易发生的那件事：**看见了断点，然后当作没看见**。

### 主路径：四段之外，还要能数

上一节解决的是「这一趟存在吗、从哪到哪」。它说不出**第几步做什么、这一步之后看到什么**
——四段是散文，散文没有「步」这个单位，既数不出来，也拦不住。

真项目上探到的缺口：`ios-image-picker`（已 DONE）的 J-01 中段写着「网格里逐张点选，
已选张数与上限实时可见；点满后其余格子不再响应；点已选格子取消该张」——三个动作。
但「点确认」只出现在**终点**那一句里，从来不是一个步骤。从「点选」到「确认」之间
（选中集合怎么组织、确认按钮什么时候才可点）在旅程里是空的，而这份 spec 当时过了 G1。

所以把 J 下沉成一张表，一行一步：

| # | 阶段 | 用户动作 | 期望可观测状态 | 去向 |
|---|---|---|---|---|

- **`check_flow` 的九条判据**：有表或显式写「无用户操作：{原因}」（只写四段散文、没有
  逐步路径的不行）；豁免不得用于交互/视觉需求；步数 3–7（<3 说明这趟不该独立成 J，
  >7 说明两趟被塞进了一条）；阶段只认 起/中/终/断 且四个都在（自造坐标没法与四段对齐；
  四段写了却没有那一步，说明那段是凭印象写的）；状态必须有一个可观测动词（「等结果」
  「处理完成」无法判断做没做对）；状态不许是感受（流畅/及时/友好）；每步去向 ∈ RS/BR
  （没有规格承接，实现时由谁定义就成了空话）；覆盖 ↔ 去向双向（引用了没登记 / 覆盖了
  却走不到，走不到的必须显式登记原因）；终点与「成功判据」必须有共同词（僵尸流程：
  每行都合规、合起来什么都没说）。
- **四条不做，比做更重要**：不做分支（异常进 BR，那里有来源和可逆性）；不做图（Mermaid
  无法被门禁读，图与文字不一致时没人会发现）；不新增文件（拆出去必然与 J 不同步，而两者
  必须逐行对齐）；不按 RS 组织（RS 是能力，没有时间维度——「延长 30 天」在主动续费、
  失败重试、推送冷启动三条旅程里各出现一次，前置状态和落点都不同，但「先做什么再做什么」
  只能由 J 承载）。
- **与交互闭环表分工**：主路径是序列（顺序与中间状态），交互闭环表是集合（有没有漏掉某个
  控件）。控件表可以每行都正确而顺序是错的（先刷新再等回调 → 竞态）；主路径可以顺序正确
  而某个控件没人接（点 banner 没反应）。两个缺口各堵一边。
- **豁免必须显式**：整趟确实没有用户动作（纯数据迁移、纯契约变更）写「无用户操作：{原因}」；
  覆盖里有交互或视觉维度的需求时这条豁免会被拒——那些需求不可能没有用户步骤。

验证：新增 10 条 check（9 份反向夹具 + 1 份真实项目回放 `selftest/cases/flow-real/`）。
回放用的是图片选择器原 spec 原样补两张表，J 里非交互的 RS-10 靠「不落在步骤里」显式登记
才通过。写夹具的过程推翻了三个想当然的假设：覆盖与去向不能要求相等（真实 J 会覆盖非交互
需求）；不能禁止一步含并列动作（J-02 的 banner 与修改 cell 是两个入口）；以及「每行合规」
拦不住僵尸流程——补的「终点 vs 成功判据」2-gram 重合才把它照出来。

### 审批：从"停下等人"改成"可回滚就继续跑"

- **`escalate` 必须表态**：`--reversible` 或 `--one-way`，没有默认路径。可逆项登记后**不进 BLOCKED**，
  按默认值继续跑，`state.pendings` 记 `{id, question, default, deadline, status}`，默认 24h，
  `--window 0` 只留痕。超时在任意子命令进来时结算，不依赖后台任务。
- **`veto <ID> --choose`**：推翻默认值，回到提出它的那一层，**该层及之后的门禁全部作废**；
  `confirm <ID>` 提前关窗；`enter DONE` 是窗口终点，未到期的可逆项在此一并结算并逐条打印。
- **失败预算两条独立计数**：同层 gate fail 3 次，或记 pass 被门禁拦下 5 次 → `BLOCKED`，
  两条路径各自清零。`status` 同时显示两者，避免"看起来一片正常、其实快到升级点"。
- **运行中追加的话先分意图**：需求变化 `amend`、约束变化 `constrain`、项目规范 `rule`、
  执行建议 `advice`。`amend --source stated|observed` 中 `observed` 必须带可复现证据指针，
  change-log 因此能分开「跑出来的事实」与「转述的需求」。

### 工件与读者：三轴索引，谁读、哪层、落在哪

- **`paths.py` 成唯一权威**：`STAGE_OF`（目录命名）、`LAYER_OF`（写入属性）、`GATE_OF`（门禁归属）、
  `READER_OF`（读者）。目录只按阶段命名，层降级为工件属性——DESIGN 一个阶段产 L2+L3，CHARTER 是横切，
  SURVEY 是与 L0 并列的第二只读锚，层号硬塞进目录名就无处安放。
- **读者三类**：`human` 只有 `.trustee/README.md`（`render_view()` 每次状态落盘现算重写，删掉自动重建）；
  `machine` 必须真有 `check_*` 读它；`ai` 必须被 `next` 点名。兑不了现的工件就是每轮白写的文件——
  按这条删了 `convergence-spec.md`、`diff-audit.md`（并入 `evidence.md` 的「改动边界」）、
  `human-cards.md`（与视图逐格重复且从未被生成过）。
- **索引按 读者 → 层 → 阶段**：`paths.artifact_rows()` 是唯一来源，同时写进 `ARTIFACT-MAP.md`
  与项目里的 `.trustee/README.md`。读者决定要不要打开，层决定回哪一层改，阶段只决定目录。
- **非本轮文件被点名**：`view` 单列一节、`status` 报数量。归档不是错，"归档了但没人知道它不是本轮"才是。
- **`next` 说出「先读」与「缺」**：每阶段落笔前该读哪几份由 `STAGE_READS` 给出，只列真实存在的；
  缺的那几份单独一行——只列存在的文件会让 AI 在空锚上开始写规格，而全程没有东西提醒过它。
- **布局 v3**：`.trustee/<阶段>/` 与状态名逐字一致；读取按 v3 → v2 层号 → v1 项目根回退，
  `migrate_layout.py` 按 `STAGE_OF` 逐件分流。
- **skill 自己的资料也有索引**（`references/DOC-MAP.md`）：表 A 按阶段给「读哪几篇方法 → 抄哪份
  模板 → 写哪几份工件 → 落在哪 → 谁裁决」，表 B 按「服务于什么」分三组——写工件（10 篇，只有
  这一组有层号）/ 跑流程（5 篇）/ 维护方法（4 篇）。这一列是必要的修正：原先 19 篇里 11 篇落在
  「全层 / 横切」，看着像分层失败，实际是分类维度选错了——它们服务的是机器与方法自身，不是某一层。
  目录仍只按阶段分（层是多对多，`layer-model.md` 管 L1–L3，层进目录名就会把同一篇拆成副本）。`check_release.py` 双向核对：表与 `paths.py` 不一致要拦，
  `references/` 下出现未登记文档也要拦——索引一旦落后，按索引加载的人永远读不到新文档。
- **`SKILL.md` 的加载表移除**：逐条列举 28 篇把入口撑成目录，而手抄清单本身就是漂移源；
  改为四条导航指向 `DOC-MAP.md`。索引完整性守卫从「SKILL.md 提到」放宽到「任一索引提到」，
  反向由「登记表 ↔ 真实目录」兜底——它比对的是目录，比名字匹配强。

### 目录按层分片：索引从"一张表"变成"一棵树"

上一版是把结构写进了 `DOC-MAP.md`，磁盘上却仍是 21 篇平铺 + 一张表说它们分三组。
表和目录对不上，等于把「分不清」从文档搬进了表格——读者看到「写工件 10 篇」，
回到 `references/` 还是找不到哪篇是写工件的。本版把结构落到文件系统：

```
references/  L0/ L1/ L2/ L3/ L4/   单层方法（目录名 = 工件层号）
             AS-IS/                 第二只读锚
             crosscut/ control/ meta/   跨层规则 / 跑流程 / 维护方法
assets/      L0/ L1/ L2/ L3/ L4/ AS-IS/    模板跟着工件的层走
scripts/     paths.py cli.py       只留被所有层 import 的两个模块
             L0/ L1/ L2/ L4/ AS-IS/ crosscut/ control/ dev/ meta/
```

- **判据一条**：这篇文档教人写某一层的产物吗？是 → 进那一层；不是 → 进三个桶之一。
  三个桶不是残渣，是层轴不适用时的正当归属：`layer-model.md` 管 L1–L3，塞进任何单层都错。
- **空目录不建**：`scripts/` 下没有 `L3/`——L3 的验收契约由 `check_units.py` 兼判，
  建个空目录只会让人以为这层有东西没写。
- **`SCRIPT_LAYER` 加进 `paths.py`**：脚本的层不再靠文件名猜（`check_backcheck` 判的是 L0、
  `rollup_coverage` 算的是 L1→L4）。这张表同时是目录的声明，`check_release` 核对"声明 ↔ 实际目录"。
- **跨层 import 不再依赖 cwd**：每个脚本开头把 `scripts/` 与各层目录一起放进 `sys.path`，
  于是"谁在哪一层"只影响阅读，不影响 `import check_spec`。调用方一律写裸名（`paths.script()`），
  搬迁不需要改 111 处调用点。
- **`DOC-MAP.md` 加表 C**：60 行，每个文档 / 脚本 / 模板一行，按层排——回答"这一层到底有哪些东西"。
  表 A 按阶段查、表 B 按触发查、表 C 按层查，三张表同源。
- **`check_release` 改读目录**：脚本数与模板数递归统计，裸名解析按层查找，死链检查认得
  `references/L1/…` 这种相对写法。新增两条守卫场景：脚本躺错层、文档躺错层，都必须红。

### 一个家：旧根搬干净，归档有固定位

真项目复验时，`.ai-workflow/` 搬完还在，报告却说「搬迁完成」。查下去是**漏搬**：
v1 的真实形状是 `.ai-workflow/<层号>/<工件>`，而搬迁器只认 `.ai-workflow/state.json`
和项目根平铺——层号目录里的 8 个文件一个没动。目录永远非空，收尾的 `rmdir` 自然不执行，
上一版把这件事归因成「沙箱不让删目录」并加了容错，等于给 bug 挂了块帘子。

- **`paths.LEGACY_ROOT_DIR`**：`.ai-workflow/` 升为常量，读取回退、布局判定、搬迁三处共用。
  `layout_report()` 现在认「工件住在哪个根」，不再只看路径长什么样。
- **搬迁器补两路**：`.ai-workflow/<层>/<工件>` 与项目根平铺都要认。收尾改成**先看还剩什么**：
  搬空了才删目录；还剩文件就逐条列出并 exit 3（`INCOMPLETE`），不再静默留一个空壳。
- **归档位 `.trustee/archive/<label>/`**：`.trustee/` 根下从此只有 `state.json`、`README.md`、
  层目录、`archive/`。上一轮的一整套产物有唯一去处，`loopctl.py archive <路径>` 负责搬；
  层目录或 `层/阶段/` 目录、`state.json`、越界路径、重名一律拒绝。`stray` 从「只点名」改成
  「点名 + 给命令」——没有固定去处时，agent 自己发明的 `_previous_run_v2/` 就是必然结果，
  而同一个 `spec.md` 两份、改错版本就是整轮返工。

### 产物布局改成「层 / 阶段」两级

资料按层分完了，产物却还是纯阶段目录——**skill 内部一套心智模型，跑出来的东西另一套**。
这一版把产物也按层排，并且是两级：

```
.trustee/<层>/<阶段>/<工件>     L0|L1|L2|L3|L4|AS-IS|crosscut
```

**为什么两级都要进路径。** 只按阶段（上一版）会丢掉"这份工件管哪一层"，而层正是出问题时
该回去改的地方；只按层（v2）会让 `L0/` 与 `AS-IS/` 各自混着两个阶段的产物，看目录说不出
"现在走到哪"。更关键的是**同一个阶段在不同层的产物本来就不一样**：

| 阶段 | 落进的层 | 各自产出 |
|---|---|---|
| CHARTER | L0、crosscut | 原文与变更账本 / 常驻契约与约束 |
| DESIGN | L2、L3 | 实施设计 / 验收契约 |
| VERIFY | L4、L0、AS-IS | 证据·审查·收敛 / 回看欠账 / 当前测试日志 |

`VERIFY` 从来不是"一个阶段一个产物"：它同时回答这次改动有没有证据、原文里欠的账补上没有、
代码现状有没有变坏。压进一个 `VERIFY/` 就得靠文件名猜，现在目录自己说清了。

- **落点由 `paths.target()` 算**：`STAGE_OF` 给阶段、`LAYER_OF` 给层、`DIR_OF_LAYER` 给目录名
  （横切的目录叫 `crosscut`，与 `references/crosscut/` 同一个词）。`LAYER_OF` 因此改成**单层**：
  `traceability.md` 从 L1 填到 L4，但建立与主要编辑在 SPEC，目录归 L1——跨层是它内容里的事。
- **阶段不再等于目录名**：`enter DESIGN` 落在 `L2/DESIGN/` 与 `L3/DESIGN/` 两处。「现在走到
  哪个阶段」只由 `state.json` 回答，目录只回答「这份东西属于哪一层、哪个阶段产的」。
- **`init` 不预建空目录**：`ensure_layout()` 改为按工件建父目录，没工件的层（如 IMPLEMENT）
  不会被建出来。空目录会让人以为"这一层有东西没写"。
- **`stray` 判定改为反查**：以前是手写 `len(parts)==1/2`，加一代布局就多一处漏判；现在合法
  路径集合由 `paths.target()` 生成，旧代际位置（v3 阶段目录 / v2 层号目录 / v1 根）一并豁免。
- **`archive` 拒绝判据补两级**：只认 `parts[0] in STATES` 会放过 `L0/` 与 `L2/DESIGN/`——
  `archive L0` 能一次搬走 CHARTER 的原文和 VERIFY 的回看，而这两份正是门禁要读的。
- **搬迁器认 v3 来源**：v3 `.trustee/DESIGN/` 里的两份工件现在要按层拆到 `L2/DESIGN/` 与
  `L3/DESIGN/`（上一版是把 L2/L3 并进同一个目录，方向相反）。搬完清掉空目录；某些环境
  拒绝删目录时逐条列出，不谎报「已清理」。
- **索引跟着变**：表 A 的「产出 → 落点」按目录分组写——一个阶段落几个层目录就写几段，
  `ARTIFACT-MAP` 的落点列同步。`check_release` 第 8 条此前会把 `.trustee/L0/...` 当成本仓库
  路径报 404，现在按前缀豁免（产物目录名与 `references/` 的层目录同名，必然撞）。

### 说明书就在 `.trustee/` 里：谁读、哪层、这份在讲什么

目录按两级排好之后，人打开 `.trustee/` 仍然要问三句：这份谁看、它管哪一层、不要行不行。
答案此前散在两处——`references/ARTIFACT-MAP.md`（在 skill 里，项目里解析不了这个路径）和
`SKILL.md` 正文。**项目里的这一页必须能独立回答**，否则它就是一张指路牌指向别人的书架。

- **第四节改成完整的说明书**：一行一份工件，写清**谁读**（人 / 机器 / AI）、**哪一层**、
  **哪个阶段产出**、**现在有没有**、**一句话它到底在讲什么**。说明文案统一收进
  `paths.PURPOSE_OF`——每份工件一句，判据是「读了这句能不能决定要不要打开它」。
- **还没产出的工件也占一行**（「现在」列空着）。不提前摆出来，后面每多一份文件都是一次意外；
  占位还让表保持稳定，落盘只是把空格填上，读的人不用回头重读一遍。表里连 `.trustee/` 根下的
  三份（`README.md` / `state.json` / `feedback.md`）也在，因为用户看到的第一个文件就是它们。
- **不再引用 `references/ARTIFACT-MAP.md`**：那是 skill 侧的索引，项目里没有这个路径。
  两份清单并存迟早走散，走散之后维护的是两份都不是真的。
- **视图里的空行统一收口**：拼装式的页面（有才出现的小节各带前导空行）会出现连续三个换行，
  逐处判断该不该加必然出错——改为拼完压一次，结尾补换行。

**「运行期只写 `.trustee/`」这句话以前是假的，两处都是。** 一处是 `rule --write` 会顺手往
项目根 `AGENTS.md` 追加「追加约束」段：同一个项目里两处记规矩（`state.json` 一份、
`AGENTS.md` 一份），重装 skill 时没人说得清哪段该留。现在 `rule` 只写 state，规矩由视图
列在「现在在哪」下面；`--write` 保留为空参数（老文档还写着它，报错会让照着做的 AI 白跑一轮）。

另一处是**命令契约**（build / test / test-log / lint / coverage 五槽位）。最初的想法是
整份搬进 `.trustee/`，但那样会把一个真实区别抹平：契约有两种生命周期。

- `PROJECT` 级：跨会话、跨工具长期成立的事实。别的 agent 起手也要 build/test，
  它不随本轮结束失效。**住在 `AGENTS.md`，项目自己维护，本 skill 只读不写。**
- `RUN` 级：本次开发自己的取值。临时加的 `--run-tests`、换过的 scheme、
  只在这台机器上成立的参数。**住在 `.trustee/crosscut/CHARTER/commands.md`，我们写。**

于是「零例外」约束的是**写入**，不是读取：我们任何时候都不往 `AGENTS.md` 写命令契约；
读取要看全两处。`runtests.py` 与 `toolchain-probe.py` 共用
`runtests.contract_command()` 一个解析器，两套口径必然漂。

**逐槽位合并，不是整份文件二选一。** `RUN` 往往只覆盖一两个槽位；整份覆盖会让
「这次只改 test」顺手抹掉 `PROJECT` 的 build/lint，而没人会注意到。探针的每行输出
都带来源标注（`〔PROJECT〕` / `〔RUN〕`）——下次有人把临时参数抄进 `AGENTS.md` 之前，
能先看见它本来就是临时的。

**覆盖必须登记，否则不放行。** `RUN` 与 `PROJECT` 对同一槽位给了不同命令，就是一次偏离，
要在 `commands.md` 的「与 PROJECT 的偏离」表里写清：项目级是什么、本轮是什么、为什么改、
影响面多大。没登记则 `toolchain-probe.py` 退出码 1，CHARTER 不放行。理由不是洁癖：
**能跑不等于能验收**——两处命令不一致又没说明，"这条用例当时用哪条命令跑出来的"
事后答不上来，VERIFY 的结论就和项目历史对不上。换过验收基准而没人知道，正是
「影响不可控」的定义。

- `--emit-agents` 改名 `--emit-contract`（旧名保留为别名——文档散在三个客户端里，
  改名的当天一定有人照旧文档敲一次）。新增 `--write`：把待填模板落到 `RUN` 该在的位置，
  已存在则不覆盖（那是人填过的）。模板自带偏离表，空表也要在——有位置才有人填。
- `assets/L0/AGENTS.template.md` 删掉。它整份都是「往项目根写一份文档」的邀请，
  而 `AGENTS.md` 该由项目自己维护。写法建议并入 `references/L0/agents-contract.md`
  （附一份可抄的骨架），`assets/` 只留真正的工件模板，`commands.template.md` 顶上。
- `AGENTS.md` 从此只剩一件事是我们碰的：`install.sh --with-agents` 写的
  `trustee:begin/end` 入口标记，`--uninstall` 原样撤销。它是**安装钩子**（不装就没有），
  不是本轮产物，不构成例外。

新增三条用例：`contract-project-level`（只有 `PROJECT` 也能跑，升级 skill 不让老项目
在 VERIFY 静默失效）、`contract-two-levels`（`build` 标 `〔PROJECT〕`、`test` 标 `〔RUN〕`，
偏离已登记则放行）、`contract-divergence-unregistered`（覆盖未登记 → exit 1）。
三条都做过反向验证：删掉逐槽位合并，`contract-two-levels` 立刻红在「缺少关键词 `〔项目〕`」；
把合并改成整份文件二选一，同一句红。`write-scope` 另加两条断言：`--write` 建出的模板
必须在 `.trustee/crosscut/CHARTER/`，且 `README.md` 的说明书里有它一行。

用例 `write-scope`：跑完 kickoff / rule / amend / constrain / advice / gate / status / next
之后做文件系统快照，断言 `.trustee/` 之外**零新增**、预置的 `AGENTS.md` **一字节未变**，
同时规矩确实出现在人看的那一页上。反向验证过：把 `Path("AGENTS.md").write_text(...)` 加回
`cmd_rule`，用例立刻红在「AGENTS.md 被改写了」。

顺带修掉三处会把人指错地方的旧说法：`ARTIFACT-MAP` 的代际表还把 v3 标成「当前代」、
`loop-controller.md` 仍写「工件路径按 `.trustee/<阶段>/` 组织」、两篇文档把「我读到了什么」
称作「第一节」（它其实是第二节，现在改成不带编号——编号会漂，标题不会）。

### 一致性体检：同一件事，几处不同的说法

按层分完目录后把 26 篇文档、12 份模板、两篇索引和 34 个脚本逐篇对了一遍账。
反复出现的缺陷只有一个形状：**同一个事实写在好几处，值各不相同，而没有裁决者**。

- **变更维度：脚本认五个，文档只写四个。** `check_spec` / `check_units` 从 1.8.0 起接受
  `D-INTERFACE`，而 `SKILL.md`、`spec.md`、`change-dimensions.md`、`naming-system.md`、
  `spec.template.md` 全部只列四个，风险序也少一项——**按文档写出来的规格，会被门禁按第五维拒**。
  五处统一为五个，风险序补全为 `D-DATA > D-INTERFACE > D-DOMAIN > D-INTERACTION > D-VISUAL`。
- **失败预算有三种说法。** `SKILL.md` 说「最多 5 次」、`loop-controller.md` 说「上限 3」，
  另有五篇流程文档各写「5 次」，而代码是两档：`gate fail` 连续 3 次，或记 pass 被拦 5 次。
  全仓统一成两档，其余各处只指向「失败预算」一节，不重复写数字。
- **ID 家族早只剩一套，引用还停在旧前缀。** `document-architecture.md`、`convergence.template.md`、
  `rework-routing.md`、`understanding-fidelity.md` 仍在用 `U-01` / `E-01`；`naming-system.md`
  的迁移表漏了 `T-xx`（`check_units` 实际双读 `DS|W|U|T`）。补出「全部 ID 家族」表：
  `CL / RQ / RS / CON / BR / J / C / R1–R6 / DS / AC / REG / EV / Q / P` 各一行，
  标注落点、谁写、哪个脚本判它——ID 前缀只有一处定义，才不会再有第四种写法。
- **`task` 与「设计单元」混用。** `implement.md` 7 处、`state-machine.md` 4 处，
  `design.md` / `execution-flows.md` / `layered-traceability.md` / `codebase-reality.md` 各若干。
  ID 层早已只有 `DS-`，正文统一为「设计单元」（`metrics.md` 里的「同一任务重复运行 3–5 次」
  指评测样本，保留）。
- **归桶表有三份副本。** `SKILL.md` 11 行、`rework-routing.md` 8 行、`execution-flows.md` 5 行，
  三份措辞各不相同——AI 到底按哪份？改为 `SKILL.md` 一份权威，另两处只给指针。
- **文档教人把产物写到 `/tmp`。** 与「全部输出只落 `.trustee/`」直接冲突；
  `baseline_tests.txt` 改落 `.trustee/SURVEY/`，`replay_gate` 示例一并改。
- **一个跑不通的命令。** `check_reality.py reality-audit.md gwt.md` 写在 SURVEY 阶段——
  那一刻 `gwt.md` 还不存在，这条命令永远不可能成功；`ARTIFACT_CHECKS` 里实际只传前者。
- **零碎但会误导人：** 需求清单文档写「30 条问句」实际 17 条；`one-shot.md` 说「两条都失效」
  而表里列了三条；`methodology-map.md` 说「平台特性进适配包」（适配包 1.10.0 已删）；
  表 C 写「60 行」实际 62 条。

**表 C：一个路径只能一行，而它有重复行。** `file_layer_table()` 按**登记次数**摊行——
一篇文档被两个阶段列为按需读就出现两遍，`one-shot.md` 甚至三遍。而表与生成器始终一致，
第 11 条的三表比对**永远发现不了**。生成器改成按路径去重 + 按桶排序，并新增唯一性守卫
（表与生成器一致时，重复行只能单独查）。重建后 62 条与磁盘 62 个文件 1:1，双向差集为空。

**命名两处回归机械规则。** `L0/contract.md` → `agents-contract.md`：原名与
`command-contract.md` 几乎不可区分，而标题早已不含「平台适配」（1.10.0 删的）；
`workorder.template.md` → `workorders.template.md`：规则是「工件名去掉 `.md`」，
原名靠别名特例兜住，本身就是命名不一致。

### `J-xx` 与教科书里的 user journey 不是一回事

`check_spec.py` 里的 `J-xx` 一直叫「用户旅程」，注释里也写着 `User Journey`，但两者范围不同，
而文档此前只说「四段缺一不可」，没说**为什么只有四段**。结果按教科书理解 user journey 的人
会把触点清单、情绪曲线、痛点与机会点全铺进来，然后被拦在「缺中断」上——它并不知道自己
错在范围，只会以为自己漏了一段。

写清边界：业内 user journey 指「一个人为达成目标，随时间跨触点、跨渠道经历的过程」，
构成要素是 persona + goal、stages、touchpoints、actions、emotions / pain points、
opportunities；可视化的那张图叫 **user journey map**，它与 **user flow** 的分界在于后者只覆盖
产品内的界面步骤。`J-xx` 只取其中**与验收相关**的一段：范围是一个功能切片，结构固定为
**起点 / 中段 / 终点 / 中断**，不要求写情绪与触点。

但这不代表 journey map 没用——它在**需求分析阶段值得铺一遍**。从上往下走一遍
「用户怎么走到这一步、每一步会发生什么」，经常问得出直接写 `J-xx` 时想不到的场景：
空状态、中途取消、权限变化、进程被杀后重进。所以模板里加了一张可选的
「阶段 × 触点/动作 → 可能发生的场景 → 收敛」表，**最后一列必须落到 `J-xx` / `RS-xx` /
`BR-xx`**。收敛不到任何一格的场景说明它不在本轮，进「考虑过但不做」并写明代价。

判据没变，变的是**别再让 AI 拿教科书去猜**：铺图有位置，收敛有去处，不收敛的会被
「候选需求三选一」接住——图铺得再全，也落不到门禁读的地方。

### 门禁自身：能被误报与漏报的方向都要堵

- **`check_review.py`**：每条发现带 `[P0-n]` 与 `文件:行`；P0/P1 必须在「处置」里逐条交代；
  `APPROVED` 与 P0 不能并存；`NEEDS CHANGES` 不能零发现；占位符残留直接拒。它进 VERIFY 必需产物。
  `find_section` 改为先精确后包含——`需求侧发现` 含「发现」，位置在前会把真正的『发现』顶掉。
- **`check_evidence.py` 要求「改动边界」**：说不出"改了哪些文件"的交付，等于没做范围自检。
- **`check_release.py` 从"人写的字"转向"读目录/读表"**：新增读者兑现核对（`machine` 有脚本读、
  `ai` 被 `next` 点名）、模板数守卫、裸文档名死链守卫（第 8 条只匹配带前缀的路径，这类死链一直看不见）、
  版本号三处一致、`selftest` 数字与用例集数一致。手改 `ARTIFACT-MAP.md` 会被逐行比对挡回。
- **砍掉两处自证**：三路盲审（成本是每轮三次全量阅读，收益被 backcheck + `rollup_coverage` 覆盖）、
  金丝雀召回率（注入者、审查者、统计者同一上下文，召回率可以随手写 3/3）。`check_convergence.py`
  从五项判据减到三项，审查结论只留 `review.md` 一处。

- **段切分按标题，不按 ID**：`check_granularity` 的块尾原来只认「下一个 ID」，最后一条
  需求一路吃到文件末尾，于是写在 `## 用户旅程` 里的 `改动位置：…swift` 被报成 L1 泄漏。
  边界改成「下一个 ID 或下一个一/二级标题，取更早者」——三级小标题不能当边界，
  `### DS-01` 段内的 `### 接口契约` 就是它自己的一部分。
- **规格字数不惩罚表格**：交互闭环表一行一个判断，与枝干清单同性质。字数统计剔掉表格行，
  散文仍限 2000 字，表格由「一个 RS 一张表」自己兜住膨胀。不剔的话，「按门禁补齐交互表」
  与「规格 ≤ 2000 字」直接互斥，模型只能二选一。
- **相对链接（8a）**：第 8 条正则只认 `references/` 开头的写法，`../crosscut/x.md` 一条都匹配不到，
  于是 1.11.0 里 5 条断链静默活了一整版。新增按文档自身目录解析的守卫，并把它加进
  `neg-doc-broken-link` 用例（改前该用例只覆盖带前缀与裸名两种）。
- **第 8 条的扫描面从「文档」改成「会写路径的文件」**：`gates.yml` 里还写着
  `scripts/selftest.py` 与 `scripts/check_release.py`，分片后这两个路径不存在，
  CI 从 1.11.0 起每次都在第一步 `can't open file` —— 而本地全绿，没人会去看 Actions。
  `.md` + `.yml` + `.sh` 一起扫。
- **表 C 唯一性**：见上节。这条必须在表与生成器**一致**时才有意义，所以不能并进三表比对。
- **脚本里写死的仓库路径（9b）**：修第 9 项时才发现它自己早就空转了——`loopctl.py` 搬进
  `scripts/control/`、`loop-controller.md` 搬进 `references/control/`，两处写死的路径
  `exists()` 为假，于是「每个子命令都必须出现在命令表里」这项检查此后**一次都没跑过**，
  而 CI 全绿。改成按名字递归找，并新增 9b：脚本里 `root / "<dir>" / "<file>"` 形式的字面量
  必须存在（扫描前用 `tokenize` 剥掉注释，否则注释里举的反例会被当成真路径）。
  **「门禁看起来在跑」比门禁没写更贵**——没有检查的东西至少有人知道要补，空转的检查还会
  让人以为已经查过了。
- **`parse_unittest` 在 3.9/3.10 上把同一个类的用例塌成一个**：`unittest -v` 从 3.11 起括号里
  是完整限定名（含方法名），更早只到类；解析器直接拿括号里的串当 key，于是 `Ran 5 tests`
  被数成 1 个 case，**基线里删掉一个测试也看不出来**。py3.9 那个 CI job 从 1.10.0 起就红在
  这一条（本地 3.13 全绿，所以一直没人发现）。改成缺方法名时补上，并给 `gate-formats`
  补一对短格式夹具——九个解析器里它是唯一没有基线的那一个，而 `gate-formats` 的说明
  早就写着「九个都要有一对」。

### 破坏性（1.10.0 → 本版）

- `escalate` 不带 `--reversible` / `--one-way` 直接 exit 1；旧用法默认「停下等人」正是要改掉的默认。
- `evidence.md` 缺「改动边界」（或旧写法「边界与红线」）小节，VERIFY 门禁会拒。
- 已有项目的 G1 会因缺少「枝干清单（BR）」与「原文条款」两张表被拦。补表即可——
  那些枝干本来就在脑子里，只是没写下来；条款账本则把「哪句话没做」第一次变成可见项。
- `D-INTERACTION` / `D-UI` 的 RS 需要补「交互闭环」表。
- `review.md` 需要补「审查输入里的原文」与「需求侧发现」一节（0 条也要写理由）。
- `spec.md` 需要新增「用户旅程（J）」节：每个功能切片四段旅程 + 影响面三行 + 候选需求账本。
  已有项目的 G1 会因此被拦——这是预期：那一层本来就没写过。
- **每个 `J` 还要有「主路径（F）」表**：3–7 步，一行一步，四列（阶段 / 用户动作 / 期望可观测
  状态 / 去向）。已有项目的 G1 会因此被拦。纯非交互的需求写「无用户操作：{原因}」即可；
  覆盖里有交互或视觉维度需求的，这条豁免会被拒。这一步不做向下兼容：两套门禁跑不同标准，
  比统一被拦更难排查。
- 全篇提到控件（cell / banner / 按钮 / 入口…）而现在没有去处的，会报「展示了就必须说
  点了怎么办」。多数是补一行交互闭环，少数是补一句「不可交互：原因」。
- `backcheck.md` 需要新增「旅程回放」一节；写了「断在…」的，「新增需求」不能是「无」。
- 被删的 `human-cards.md` / `convergence-spec.md` / `diff-audit.md` 存量文件不再被读取，可自行删除。
- `migrate_layout.py` 现在**返回 3** 表示 `.ai-workflow/` 里还有搬不走的文件（不属于当前工件表），
  并逐条列出。以前这种情况返回 0、只留一个非空目录——「搬迁成功」与「目录删不掉」同时成立。
- 上一轮产物请用 `loopctl.py archive <路径>` 收进 `.trustee/archive/<label>/`。旧的
  `.trustee/_previous_run_v2/` 这类目录仍会被 `status` 报为 stray（不参与门禁），但不再有
  「放哪都行」的模糊地带。
- **`rule --write` 不再写项目根 `AGENTS.md`**：参数仍可传（不报错），规矩只落 `state.json`
  并出现在 `.trustee/README.md`。要跨轮保留的规范，自己写进项目 `AGENTS.md`——我们不代笔。
- **产物目录换成「层 / 阶段」两级**：已有项目的 `.trustee/DESIGN/`、`.trustee/SPEC/` 等旧位置
  仍能读（v4 → v3 → v2 → v1 回退），但要看到整齐的目录就跑一次
  `python3 scripts/control/migrate_layout.py --root <项目>`；不跑也能继续工作。
- **命令契约分两级**：`AGENTS.md` 的那份继续有效（`PROJECT`，本 skill 只读不写），
  本次开发的取值另写 `.trustee/crosscut/CHARTER/commands.md`（`RUN`）。只有 `AGENTS.md`
  契约的项目不用改任何东西，行为与以前一致。
- **`RUN` 覆盖 `PROJECT` 的槽位必须登记偏离**，否则 `toolchain-probe.py` 退出码 1、
  CHARTER 不放行。这是新增的准入条件：以前两处并存时，谁生效靠读代码猜。
- 两处文件改名：`references/L0/contract.md` → `agents-contract.md`、
  `assets/L2/workorder.template.md` → `workorders.template.md`。项目侧若有按旧路径的引用
  （`AGENTS.md`、自己的脚本），要跟着改——这两个名字此前一直是最容易被认错的两个。

### 验证

`selftest` **309 checks / 75 用例集 / 0 unexpected**；`check_release` exit 0；`py_compile` 全通过。
用例集较上一轮多六个：`gate-formats` 补了 unittest 3.9/3.10 短格式那一对；新增 `layout-v4`、
`write-scope`、`contract-project-level`、`contract-two-levels`、`contract-divergence-unregistered`。

**`layout-v4` 是这次布局改动的定盘星**：所有写入方都走 `paths.target()`，所以布局整个搬错位、
或者某一层的值写反，现有用例照样全绿——它们只是"跟着 paths 走"。这条用例不跟着，它把 17 份
工件的期望路径逐字写死，再断言三件事：同一个阶段跨层时落在不同目录（VERIFY 三层、DESIGN 两层、
CHARTER 两层）、v4 优先于 v3（存量项目不迁移也能跑）、`init` 之后除 `state.json` 与 `README.md`
不落任何目录。反向验证：把 `backcheck.md` 的层从 L0 改成 L4，用例立刻报
「期望 `.trustee/L0/VERIFY/backcheck.md`，实得 `.trustee/L4/VERIFY/backcheck.md`」。

三条新守卫都做了反向验证（改坏 → 报错 → 还原 → 放行），因为「新加的检查恒为绿」与
「没加检查」在输出上无法区分：相对链接（把 `design.md` 一条改回搬目录前的旧路径）、
表 C 唯一性（还原成按登记次数摊行的旧生成器）、脚本写死路径（在 `check_granularity.py`
里加一行指向 `references/triage.md`）。第 9 项恢复后同样反向验证过：抹掉命令表里的
`amend`，门禁立刻点名——证明这条此前确实一次都没跑。

新增用例：`neg-journey`（缺节 / 系统动作目标 / 缺中断 / 候选无处置 / 候选 0 条 / RS 孤儿 /
缺影响面 / 位置无指针 / 候选超上限 / 价值复述 / 缺价值从句，共 11 个场景，含一个正例）、
`neg-element-lifecycle`（展示控件无去向被拦 / 写了「不可交互」放行）、
`neg-clause-miss`（原文漏一句）、`neg-clause-verdict`（去向写「待定」）、
`neg-interaction`（无表 / 空格 / 填满三态对照）、`neg-review-raw`（审查没看原文）、
`neg-review-gap`（0 条没给理由 / 说 N 条却不列）、`neg-review`（P0 无处置、意见落不到行）、
`neg-branch-source`（一份规格踩五种枝干缺陷）、`loopctl-veto-window`（不表态被拒 / 可逆不阻塞 /
窗口 0 自动采纳 / veto 清空下游门禁）、`neg-doc-broken-link`、
`doc-index-guard`（干净副本放行 / 漏登被拦 / 手改表被拦 / 脚本躺错层 / 文档躺错层）、
`layout-v4`（17 份工件落点写死 / 阶段跨层分流 / v4 优先 v3 / init 不建空目录）、
`loopctl-enter-done`（第一份跑到 `enter DONE` 的完整夹具，顺带撞出「回看分母重复」）、
`archive-layout`（stray 可见 / 归档进固定位 / 阶段目录与状态文件被拒 / 重名被拒 / 根白名单）、
`spec-segment-size`（旅程里的源码路径不算 RS 泄漏 / 大表格不计字数 / 同内容改散文即超限）、
`migrate-v1` 重写（真实 `.ai-workflow/<层>/` 形状 + 未搬清单必须非零退出）。

消融验证 `l0-ablation` 从 3 项扩到 4 项：把条款覆盖率判据改成 `if False`，`bad_clause.md` 立刻放行——
证明这条检查是 load-bearing。

真项目回放（iOS 图片选择器，DONE 状态，非 git 仓库）：用最新门禁逐道体检，报出 4 处真实缺口并
全部补齐后归零——`check_spec` 缺「用户旅程」与 6 张交互闭环表；`check_l0` 缺「原文条款」账本
（10 条 CL 覆盖 raw 的 8 句）；`check_review` 缺「需求侧发现」且审查输入没列 `raw.md`；
`check_backcheck` 缺「旅程回放」（8 行，逐步给测试名）。补齐后 `check_spec` 撞出字数上限——
正是这条暴露了「交互表算散文」的规则缺陷。

产物收拢同样在该项目上实测：`_previous_run_v2/` 12 份旧工件 → `archive/previous_run_v2/`，
`.trustee/` 根下只剩 `state.json`、`README.md`、层目录、`archive/`，`stray` 归零。

布局两级的实测也回到这个项目（它当时停在 v3，五个阶段目录）：`migrate_layout.py` 搬了 19 项
（含两个 `.meta.json` 来源戳），搬完 `layout_report` 报 v4、`stray` 为 0、`chain` 完好
（54 条事件）、六份抽样工件的 `paths.resolve()` 全部命中新位置、`status` 仍是 `DONE`。
迁前把整个 `.trustee/` 备份到 `/tmp/picker-trustee-backup-*`——它不是 git 仓库，没有第二层保险。

迁移器修复前在真实 v1 形状上只搬了 `state.json`，8 个层内工件留在原地；修复后 9 个文件全部落到
`.trustee/<阶段>/`，`.ai-workflow/` 一并收掉——「删不掉」至此证明与沙箱权限无关。

## [1.10.0] — 2026-12-04

> 合并说明：本版是此前工作树里连续五轮迭代的收口。它们从未发布（远端停在 1.9.0），
> 逐轮涨版本号只让「哪一版是稳定的」变得没有答案，故按主题合并为一版重写。
> 下面每一节都保留当时的动机与实证，不保留补丁编号。

### 动机

拿 1.8.0 的实战反馈回放：一个真实项目要给人表加 `groupIds` 并按它收紧查询范围。
当年七条痛点，这一轮恢复了五条，剩下两条正是最痛的——**人不知道看什么**、**追加对话进不来**。

顺着这条线量下去，又抓到一批同类断点。它们的共同点不是「文件不存在」，而是
**声称的机制与实际存在的东西不一致**，而 `check_release` 只查路径存在性：

```
state.json 是普通 JSON                  → SKILL.md 说「只有 loopctl 能改」，手写一份即可 enter DONE
测试日志是 AI 交来的文本                → loopctl 从不执行测试，复制基线成当前即放行
check_evidence 用 "test" in evidence    → latest 里就含 test，空证据包也能 gate VERIFY pass
gate pass 被拦不给 --run-tests 计数      → 连败上限永不触发，「三次强制升级」在实践中是死的
next 里手写「另一份也要记一次」          → 与 gate_hint 各存一份，改一处必漏一处
agents_hook 注入的锚点                  → 指向已改名的小节，指空了三个版本
ARTIFACT-MAP 自称「由 paths.py 生成」    → paths.py 只 print，从不写文件
```

### 改动

**一、批准权不再建立在两份可写明文上**

- **状态封印**：`history` 每条带 `prev` 哈希成链，可裁决字段（state/attempts/gates/
  baseline_log/current_log/l0/escalation/rules/deny/charter）另做摘要存 `seal`。`load()` 每次校验，
  手改即拒。`status` 是唯一不验链的命令——它要能说清"坏在哪"；`reset` 是唯一出口并把"链已坏"
  记进事件。**边界写清楚**：它防顺手改，不防"读源码后重算"——后者需要密钥，会让 CI 与迁移一起变复杂。
- **测试日志的来源戳**：新增 `runtests.py`，命令取自 `AGENTS.md` 的 `test-log` 槽位，
  输出自己捕获，旁边写 `<日志>.meta.json`（cmd / exit / HEAD / 时间 / 日志 sha256）。
  SURVEY / IMPLEMENT / VERIFY 记 pass 时日志必须有有效 sidecar（sha 对得上、那次 exit 0），
  否则拒绝。确已在 CI 跑过的，`--trust-log --note "来源"` 显式降级，`status` 长期显示
  「日志来源: 未经验证」——降级可以，静默不行。
- **`gate --run-tests`**：一条命令跑测试 + 写日志 + 盖戳，推荐路径从"交一份自述"改成"让它自己跑"。

**二、删除平台适配层**

7 个适配包（32KB）+ `detect_platform.py` 识别表 + `toolchain-probe.py` 七个探测组。三层代价：
①用户没提平台时会被套上一组默认命令，而那些命令来自别人的机器——错了不报错，只在 VERIFY
变成"怎么跑都不对"；②加一个平台要改四处，成本转移给下一个人，于是长期只有最初那个平台实测过；
③**识别对了 ≠ 命令能跑**，参数、scheme、设备名仍要人给，多一层"已识别"的假安全感反而让人以为
不必再问。

`toolchain-probe.py` 重写（566 → 330 行）：只读 `AGENTS.md` 五槽位并逐条真跑，没有契约时 exit 2
并打出带三个必答问题的空模板。命令的正确来源只有项目自己：用户说的，或 AI 现场试出来的。
附带 `runtests.py` 在 `test-log` 槽位缺失时退回 `test` 槽位——多数框架默认输出本就含逐条用例行。

**三、两道假门禁变真裁决；`TRIAGE` 删除**

- **`check_evidence.py` 曾是假门禁**。它用 `"test" in evidence.lower()` 判断「必要检查段存在」，
  `latest` 里就含 test；`build`/`边界`/`残余风险` 全文出现过一次就算齐。实测一份只有一行关键词的
  文档 exit 0——`gate VERIFY pass` 显示为绿，证据包里一个字都没有，比没有门禁更糟：`status` 说放行过了。
  同时 `verify.md` 承诺它会「检查测试日志是否被引用」，代码里从未实现。
  重写为按 `## ` 小节判、按表格列判：必需小节必须存在；占位符（`无`/`-`/`待补`/`{…}`）不算内容；
  证据行的「结果」只接受 PASS/PARTIAL/FAIL（与 `rollup_coverage.py` 词表对齐）；「证据」列空即拒；
  **点名的日志文件必须真实存在**。只有「失败样例」强制实质内容——「残余风险：无」是合法结论，
  在那里也强制实质等于逼 AI 编造风险。
- **「固定七步」是旧说法**：README、SKILL 与 `paths.STAGES` 已统一为六阶段。
- **`TRIAGE` 删除**：它不产工件、不设门禁、唯一出口是 `rework`，却要占 4 处特判。
  它想保证的事（"先归因再回退"）`rework --reason` 本来就能保证。判定表移到
  `stages/VERIFY/rework-routing.md`——表要留，"归因需要单独一个状态"这个假设不留。

**四、提示与真源同源**

- `--artifact` 改为可重复，`gate_hint()` 从 `GATE_REQUIRED_ARTIFACTS` 生成完整命令。
  此前 DESIGN/VERIFY 由两份产物共同担保，而提示只带第一份：
  `next → gate DESIGN pass --artifact workorders.md → [OK] → enter IMPLEMENT → [DENY] 还缺 gwt.md`。
  四步里两步是系统自己制造的；无人值守时这是每次经过 DESIGN/VERIFY 的固定返工，还会被读成"门禁不稳定"。
- 删掉 `next` 里手写的「另一份也要记一次」与硬编码的 `--test-log current_tests.txt`（与 `gate_hint`
  直接矛盾），以及内容与 `GATE_REQUIRED_ARTIFACTS` 重复的 `ARTIFACT_HINT`。
- `gate` 放行但本阶段仍缺产物时打 `[PENDING]` 并给补齐命令——不再在"门禁通过"后面接一句会被拒的 `enter`。

**五、人轨入口从快照改成视图**

`loopctl.render_view()` + `save()` 挂钩：`init` / `gate` / `enter` / `answer` / `rework` / `amend`
之后都会重写 `.trustee/README.md`。它在 kickoff 之后从来没有更新过，一直停在第一天。现在内容全部现算：
阶段、门禁结论、两种失败计数、未裁决产物、下一步命令（走 `gate_hint`）、「我读到了什么」取自
`state["charter"]`，工件清单只列**这个项目真实存在的**文件。kickoff 的 `build_report()` 随之删除——
同一张表有两个作者，改一处必漏一处。

视图的「下一步」分三态：门禁已过 → `enter X`；产物还没写 → 「先写 xx.md，然后 gate」；
写了没裁决 → 「补齐未裁决的产物」。此前一律写 `gate X pass`，门禁已过时这句纯属误导。

**六、失败预算真的会触发**

`next` 指挥的是 `gate pass --run-tests`，而只有 `gate fail` 才 `attempts += 1`。于是真实行为是：
改一点 → 被拦 → 再改 → 再被拦，**永远走不到 `gate fail`，三次上限永不触发**。全仓也没有一条用例
端到端跑过升级路径，所以没人发现。

- 新增 `record_deny()`：测试没过、日志无来源、裁决脚本不过三类拦截各记一次，计入 `state["deny"]`，
  `SEALED_FIELDS` 一并加入。阈值 `MAX_DENY = 5`，不沿用 3：改代码 → 测试 → 再改是 TDD 的正常节奏；
  5 次还没过基本可以断定在打转。第 2 次起打 `[STALL]` 并给 `rework` 命令——那是无人值守唯一
  能自己用上的纠偏提示。到 5 次走与 `gate fail` 相同的 `BLOCKED` 路径，升级信息压成单行。
- 用法错误（少 `--artifact`、阶段不支持 `--run-tests`）不计数：下一句就能改对，不该消耗预算。
- `gate pass` 成功 / `enter` / `rework` / `answer` / `reset` 都清零。预算是「连续」不是累计，
  跨修复累计会让长任务在第 6 次正常迭代时莫名转人工。SKILL.md 五处「跨返工累计不重置」同步改成
  「记同层连续未通过，pass 即清零」。
- `_escalation()` 从 `cmd_gate` 抽出，fail 与 deny 两条路径共用一份选项定义。
- `status` 增列 `denied: n/5`：不显示的话，快到升级点时界面看起来一切正常。

**七、护栏补上「证明没有」的能力**

- **锚点检查**：任何 `X.md「小节」` 引用必须能在 X.md 里找到同名标题（允许前缀匹配）。
  上线即抓出 `agents_hook.py` 指向不存在的「输入意图路由」。
- **生成物一致性**：`ARTIFACT-MAP.md` 的表块（`<!-- table:begin/end -->`）必须与
  `paths.index_table()` 逐行一致，并补上真正的生成器 `paths.py --write-artifact-map`。
- **`file_contains` / `file_not_contains`**：只看 stdout 的用例发现不了"写出来的文件已经不对"。
- **`not_contains`**：上一轮的漏洞正是只断言了 `gwt.md` 出现过，于是输出里多一行错命令也全绿。
  `loopctl-multi-artifact` 现在同时钉住「不给重复命令」「不给 `--test-log`」。

**八、D-DATA 从「出现关键词」改成「必须表态查询范围」**

旧口径是 AC 里出现 读/查询/读取/过滤 之一即放行，于是「查询接口返回 `groupIds`」这种措辞原样通过——
那正是当年漏掉过滤逻辑时的写法。现在要求写到查询范围一级，不受影响也要明写「不影响查询范围」；
沉默不再算回答。

**九、意图分流加了红线**

任何改变交付物范围的话，没跑 `amend` 就继续写代码 = 这个需求在系统里从未存在
（`change-log.md` 没有它、SPEC 没重跑、VERIFY 不为它备证），而所有门禁照样全绿。
同一句也进了 `agents_hook` 注入块——那是唯一跨会话常驻的钩子。

**十、SKILL.md 按「行为约束 vs 论证」重写**

29,972 → 19,591 字符（−35%）。里面混着两类东西：给人评估 skill 用的论证（为什么叫受托人、
与 SDD 的差别、三页"目的"）和给模型的行为约束。前者每次会话都付费、却从不改变行为；
更糟的是还留着已删掉的「工具适配层」——**过期的行为指引比没有更危险**：模型会照做。
判断标准只有一问：这句是给模型的约束，还是给人看的论证？前者留，后者去 README。

### 验证

```
selftest.py        234 checks / 53 用例集 / 0 unexpected
check_release.py   exit 0
py_compile         全通过（20 个脚本）
SKILL.md           29,972 → 19,591 字符
```

- 新增用例：`loopctl-multi-artifact`(13)、`loopctl-deny-budget`(11)、`loopctl-escalation`(10)、
  `human-view`(5)、`neg-l1-field-only`(1)、`neg-state-tamper`、`neg-fabricated-log`、`layout-v3-log`、
  `neg-hollow-evidence`、`contract-ok` / `contract-missing` / `contract-broken`、
  `gate-formats` 补 xctest / swift-testing / cargo / junit / jest / tap 各一对 base/reg。
- 反向验证（先红后绿，不是调期望）：`neg-state-tamper` 手改 state.json 后 `enter` exit 1 并指名
  "被改过"；`neg-fabricated-log` 无 sidecar 的日志 exit 1，`--trust-log` 无 `--note` 也被拒；
  `neg-hollow-evidence` 旧版 exit 0、新版 exit 1 并逐条指出缺哪四节；`loopctl-deny-budget` 五次拦截
  → 升级 → 恢复，钉住计数、STALL 时机与升级文案单行化；`loopctl-escalation` 走 fail 三次 → BLOCKED
  → 选择题 → `answer` 沉淀规则 → 回本层且预算归零，这条路径此前零覆盖。
- 端到端实测（仓库外新项目）：产物仅 `.trustee/` 下 CHARTER 三件 + README + state.json，项目根零散落；
  kickoff → gate → amend 全通；`runtests.py` 在真实 unittest 工程 exit 0、解析 2 个用例、写出 sidecar，
  篡改日志后 sha 不符被拒。
- 布局搬迁：v2 层号项目（`L0/L1/L2/L3` + `.ai-workflow/`）→ v3 六项全部正确，`L2`/`L3` 并入 `DESIGN/`，
  `state.json` 收进 `.trustee/`。
- `--help` 语义：10 个手写 argv 的脚本全部 exit 0 + 用法，无一返回门禁裁决。
- 锚点检查上线即命中一处真实失效引用（`agents_hook.py`），修完才归零。

## [1.9.0] — 2026-12-04

### 动机

方法论层不动，本轮全在处理**表达层**的四类债：① 一次运行的产物散在三处（`.trustee/`、
`.ai-workflow/`、项目根的 `intake.md`），其中 `.ai-workflow/` 的引用比 `.trustee/` 更广
（14 个文件 vs 9 个），而 `paths.py` 只管后者；② 目录同时用层号与阶段名两套命名，
`L3/` 一直没有归属；③ 非平台文档里到处是 iOS/Swift 痕迹，模板尤其严重——用户一复制
`reality-audit.template.md` 就被引向 Swift 写法；④ 三个可复现的真 bug。

诊断阶段确认了根因：`kickoff.py` 用 `loopctl.STATE_FILE = ...` 直接覆写模块常量，
而 `paths.py` 的 `STAGE_OF` 登记了 `intake.md` 却在写入时被绕过——**同一个文件有两个
合法的家**，这就是"乱"的成因，不是目录不够细。

### 改动

- **产物单根**：全部输出只落 `.trustee/`（含 `state.json` 与 `intake.md`），项目根零散落。
  `paths.py` 成为唯一权威；`loopctl.py` 新增 `set_root()` 取代外部裸改常量。
- **布局 v3 + 双代回退**：目录改按**阶段**命名，与 `loopctl` 状态名逐字一致；读取按
  v3 阶段目录 → v2 层号目录 → v1 项目根回退（v2 已随 SKILL.md 发布过，不能假装不存在）。
  `migrate_layout.py` 重写为三代搬迁器，目标已存在一律跳过不覆盖。
- **层号降级为工件属性**：`paths.py` 拆出 `STAGE_OF` / `LAYER_OF` / `GATE_OF` 三张表，
  新增 `references/ARTIFACT-MAP.md`（由 `python3 scripts/paths.py` 生成，与代码同源）
  承载「阶段 × 层 × 门禁」。理由：DESIGN 一个阶段产 L2+L3，CHARTER 横切，SURVEY 是
  与 L0 并列的第二只读锚，TRIAGE 不产工件——层与阶段多对多，硬凑成一套必丢信息。
- **`.gitignore` 交还给项目**：启动器不写用户的 `.gitignore`，只提示「产物都在
  `.trustee/`，进不进版本库由你决定」。理由：把 spec / traceability 当团队资产的项目要提交，
  只想留本地的项目要忽略——两种都合理，而往别人项目的契约文件里加一行属于未被声明的
  副作用。曾实现过"幂等追加 + `--no-gitignore` 撤销"，评审后按此删除。
- **去平台固化**：模板与阶段文档的示例值改为占位格式 + 多平台并列（字段名、R1–R6 层名、
  表格结构一律不动，以免门禁解析失败）；`harness-discipline.md` 的 iOS 载体细节与本机能
  力矩阵移入 `e2e-validation-findings.md` 新增的「载体轮实证档案」，并标明它与 v1.8.0
  三工程轮是**两次不同实证**；正文只留换平台仍成立的结论加指针。尺度上有区分：
  `128 passed 实为 3`、`11 台可用设备`、`head 截断致误判` 这些数字与教训本身平台无关，
  留在正文；搬走的是 Swift 文件名、构建参数、Xcode 路径、设备型号与本机快照矩阵。
- **三个真 bug**：① `install.sh` 版本停在 1.7.0 而 CI 全绿——根因是 `check_release.py`
  对 install.sh 只校验 `SKILL_NAME` 未校验 `VERSION`，且注释写着"其余两处"（实为三处），
  现已补校验并纠正该注释；② 手写 argv 的门禁脚本把 `--help` 当输入文件去裁决
  （`check_granularity.py --help` 返回 exit 1 的"层位错配"、`toolchain-probe.py --help`
  真跑探针并把仓库识别成 android），新增 `scripts/cli.py` 统一短路，usage 取自脚本自身
  docstring；③ 卸载只验"有没有 SKILL.md"，`--target` 指错即可整目录 `rm -rf`，
  现改为校验 `_user_meta.json` 的 name，降级验 SKILL.md frontmatter 的 name。
- **向后兼容**：裸工件名（`kickoff.py intake.md`，SKILL.md/README 与存量项目都在这么写）
  交给 `paths.resolve()` 解析；旧布局项目读取不失联。仓库 `.gitignore` 给
  `!selftest/**/.trustee/` 开口，根治"用例夹具靠已追踪侥幸存活"。

### 验证证据

- `python3 scripts/selftest.py` → **154 checks, 0 unexpected**；`check_release.py` → exit 0；
  `install.sh --dry-run` 正常；20 个脚本 `py_compile` 通过，`sh -n install.sh` 通过。
- 端到端（仓库外新项目）：产物仅 `.trustee/CHARTER/{charter,raw,intake}.md` +
  `.trustee/README.md` + `.trustee/state.json`，项目根只剩 `docs/ src/ tests/`；
  `gate CHARTER` → `next` 正常推进；旧写法 `kickoff.py intake.md --dry-run` 仍可用。
- 布局搬迁实测：v2 层号项目（`L0/L1/L2/L3` + `.ai-workflow/`）→ v3 六项全部正确，
  `L2`/`L3` 并入 `DESIGN/`，`state.json` 收进 `.trustee/`。
- 反向验证（不靠"改期望变绿"）：故意把 `install.sh` 改回 1.7.0 → `check_release` exit 1
  并指名两处版本；恢复 → exit 0。构造含 SKILL.md 但 name 非 trustee 的目录（带与不带
  元数据两种）→ 卸载均拒绝且目录仍存在；真实安装的 trustee 卸载正常。
- `--help` 语义：10 个手写 argv 的脚本全部改为 exit 0 + 用法，无一返回门禁裁决。
- 回归过程中的真实破坏面：换布局首轮 **75 项偏差** → 定位到单一根因（`STATE_FILE` 定义
  早于 `import paths`）→ 修正后 1 项 → 该残留实为向后兼容缺陷而非用例错误，按兼容修法则全绿。

## [1.8.0] — 2026-12-02

### 动机

1.7.0 的绿灯来自一套自测夹具。用三个难度工程（单文件 Python / src 布局 Python /
Node ESM）从 kickoff 走到 DONE，再用一个 PDF 笔试题与一个 iOS Clean Architecture
项目复核，收集到 19 个问题。核心结论：**上一版只证明了「gate 会跑一次校验器」，
没证明「每道门禁都有裁决者」；L0→L1 是唯一没有机器裁决者的交接。**

### 改动

- **门禁补齐裁决者**：CHARTER 实测工具链探针；SURVEY 跑 `verify_evidence` 事实回译；
  IMPLEMENT/VERIFY 跑 `replay_gate --require-green`；VERIFY 再跑 `rollup_coverage`。
  DESIGN/VERIFY 的双产物必须逐份裁决，`enter` 逐份核对；`gate_hint` 取代过时提示。
- **探针真跑**：smoke test 实跑 test 槽位；`[BLOCKED]` 必 exit 1；空项目 exit 2；
  优先 `node_modules/.bin`；ESM 自动加 flag；无 pytest 回退 unittest（第 9 种解析器）。
- **平台与维度**：源码后缀兜底识别单文件工程；Java/Android 分离；新增 `D-INTERFACE`
  让 CLI/API 不再被 UI 维度词表绑架。
- **裁决口径**：删除硬编码 55%；区分「跑挂了」与「被删除/改名/未执行」；
  基线 N 口径写死为「可执行且已通过」；断言被改松列为已知盲点；
  `verify_evidence` 的 grep 口径与文档命令逐行一致。
- **人机接口**：选项带 action；`answer` 同吃字母与序号；rework 真回退；
  `next/status` 不再打印原始 dict。
- **L0→L1 保真闸门**：`kickoff` 写入 L0 原文 sha256；`check_l0.py` 在 SPEC 门禁裁决
  原文锚点、覆盖率、解释契约与数字/否定词漂移；`loopctl.py amend` 把对话中追加的需求
  写进 L0 变更记录并回到 SPEC；`check_spec` 对 D-DATA 强制查询/读取路径，
  未决项用 `[NEEDS CONFIRMATION]` 阻断升级；`check_reality` 对新增字段强制查询路径勘察。
- **文档布局与减负**：工件移入 `.trustee/L0`、`L1`、`SURVEY`、`L2`、`L3`、`L4`；
  `scripts/paths.py` 统一解析、旧根目录文件继续可用；`loopctl.py rule --write`
  把项目命令约束（如「用 Xcodebuild MCP，不用 xcodebuild CLI」）沉淀到 AGENTS.md；
  阶段参考见 `references/harness-survey.md`，只借机制不引平台。
- **启动与输入路由**：提供 `/trustee` slash、`按 trustee 跑` 自然语言、`kickoff --from`
  三种入口；skill 包自身保持标准结构，项目产物才进 `.trustee/`。追加输入按语义分成
  需求变化 / 约束变化 / 项目规范 / 执行建议，分别进 `amend` / `constrain` / `rule` /
  `advice`，禁止关键词硬匹配；拿不准就问人。
- **references 分组**：阶段专属文档移入 `references/stages/<阶段>/`（CHARTER / SURVEY / L1 / L2 / L4 / TRIAGE），跨阶段文档留根目录；SKILL 清单写明分组规则，避免同一份文档复制多份。
- **发布自检**：`check_release.py` 核对版本、徽章与自测计数；本轮抓到多次手写计数错误。

### 验证证据

- `selftest.py` → **154 checks, 0 unexpected**（1.7.0 为 89）；新增声明式用例、消融验证、
  追加需求/规则沉淀与 D-DATA 负向夹具。
- `check_release.py --root .` → exit 0；版本保持 1.8.0（本 worktree 只算一次改动）。
- 三个难度工程重跑：easy 12 / mid 14 / hard 15 passed，均 CHARTER→DONE。
- PDF 笔试题项目（animal-snapshot）：10 条 unittest 全绿，CLI 样例逐字一致。
- iOS Clean Architecture 图片选择器：8 条测试全绿，`xcodebuild` 构建成功；
  用 trustee 从 kickoff 走到 DONE，四层覆盖 100%。
- 完整问题清单见 `references/e2e-validation-findings.md`；harness 调研见
  `references/harness-survey.md`。

## [1.7.0] — 2026-12-02

### 动机：拿真工程跑一遍，门禁还是自证的

1.6.0 之后做了一次真实能力验收：装到本机客户端，建一个有真实测试的 Python 小工程，
从 `kickoff` 一路走到 `DONE`。过程中挖出三个问题，第一个又推翻了核心命题。

**`gate pass` 仍然只验"文件存在 + 指纹"，不跑裁决脚本。** 于是这份东西被顺利放行：

```
$ printf '垃圾内容，什么都不是\n' > spec.md
$ loopctl.py gate SPEC pass --artifact spec.md
[OK] SPEC 门禁通过
$ check_spec.py spec.md          # exit 1，四个必填项全缺
```

1.5.0 把"一句话记 pass"补上了指纹，但只证明了"这个文件版本被登记过"，
没证明"它通过过任何检查"。更糟的是**自己的回归套件在编码这个洞**：
`loopctl-flow` 用例里的 `spec.md` 只有三行占位文本，却被当作 SPEC 放行样本，
78 条绿灯齐亮。这属于"测试在保护 bug"。

第二个：Python 探针只查 PATH 上的裸 `pytest`。而 Python 项目最常见的布局是把依赖
装在 `.venv` 里——于是最常见的布局上探针报 `test 槽位不可用`，VERIFY 退回问人，
正好是本 skill 承诺不做的事。

第三个：隔离测试会把上一次失败留在用例目录里的 `.ai-workflow` 一起复制进去，
导致"干净机器通过、脏机器失败"。

### Fixed

- **`gate pass` 自己跑裁决脚本**：登记 6 类产物 → 校验器（`spec.md → check_spec + check_granularity`、
  `reality-audit.md → check_reality`、`workorders.md`/`gwt.md → check_units + check_granularity`、
  `evidence.md → check_evidence`、`convergence.md → check_convergence`）。
  任一 exit≠0 即拒绝，并把失败项原样打出；依赖的伴随文件缺失也拒绝；**未登记校验器的产物名一律拒绝**。
- **探针识别项目内解释器**：按 `.venv` → `venv` → `env` → `uv.lock` → `poetry.lock` → `pdm.lock` → 系统解释器
  的顺序探测，来源写进 `source`（如 `adapter:python/项目内虚拟环境`），"未安装 pytest"的提示会说明探测到了哪个解释器。
- **`selftest` 隔离排除 `.ai-workflow`**：否则脏目录的残留状态会被当成被测对象的初始条件。

### Changed

- `next` 对文档类产物不再让人先跑一遍校验器再"报告通过"——直接说 `gate` 会自己跑。
  两处指令互相矛盾时，AI 会挑省事的那条。
- `loopctl-flow` / `loopctl-stale` 两份夹具换成了**真能过自己门禁**的文档；
  此前用三行占位文本，等于用垃圾样本证明门禁有效。
- 新增 `neg-gate-garbage` 用例（4 checks）：拿通不过 `check_spec` 的 spec.md 记 pass 必须被拒。

### Evidence

- 真实工程端到端：`kickoff --from` → CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE 全通
- 金丝雀召回 3/3：在代码副本注入「相接判据 `<=` 改 `<`」「删掉排序」「被包含段覆盖外层终点」，
  分别被 `test_merge_touching` / `test_merge_unsorted_input` / `test_merge_nested` 抓到
- 对抗扫描：空文件 / 纯空白 / 只有标题 / 纯散文 喂 7 道门禁，全部拦截（无一静默放行）
- `selftest` 89 checks 0 unexpected，连跑两次一致；`check_release` exit 0

## [1.6.0] — 2026-12-02

### 动机：默认安装位置替用户选了一个客户端

`install.sh` 里写着 `TARGET="${HOME}/.workbuddy/skills/trustee"`。这行把某个客户端的产品目录当成了通用默认值，而本 skill 的 SKILL.md 是 Anthropic Agent Skills 格式，Claude Code / Codex / WorkBuddy 都认——它不该属于其中任何一个。

更麻烦的是这类错误**看不出来**：文件都装齐了、自检也过了，只是没有客户端扫描那个目录。用户下次开新会话，skill 不会被加载，而"没被加载"本身不报错，只是悄悄退化成一次普通编码任务。

这条和 1.5.0 修掉的 `gate pass` 自证是同一类问题：**声明存在，机制缺失**。

### Changed

- **不再有客户端默认目录**。只说 `./install.sh` 时探测本机实际装了的客户端（`~/.claude` / `~/.codex` / `~/.workbuddy`）：
  唯一命中自动采用并打印原因；**零个或多个都停下来要你点名**，不给"猜一个"的路径。
  猜错的代价恰好是最难发现的那种，所以宁可在第一步多问一句。
- `--claude` / `--codex` / `--workbuddy` 三个显式选项；`--project` 改为作用域修饰符，需与客户端选项组合（此前它硬编码 `.workbuddy/`）。
- 卸载同样探测：只认"真的装着 SKILL.md"的那份，多处都装着则要求指定。
- 新增 `--where`：只打印解析出的技能根，不落盘。文档里的 `export TRUSTEE="$(./install.sh --where)"` 因此不用手抄一个会过期的字面量。
- 文档里的降级咒语从 `读 ~/.workbuddy/skills/trustee/SKILL.md` 改成 `读 <技能根>/SKILL.md` 并列出三种实际取值；
  `references/one-shot.md` 的 `TRUSTEE="${TRUSTEE:-$HOME/.workbuddy/...}"` 改为 `:?` 报错——宁可停住，也不静默落到一个可能没人扫描的目录。

### 验证

- 五种分支逐一实测：只有 `.claude` → 自动采用；两个都存在 → exit 1 且列出两条命令；一个都没有 → exit 1 并给三个选项；`--project` 缺客户端 → exit 1；`--target` → 跳过探测
- 卸载：两个客户端目录、只有一份装着 → 自动选中；重复卸载 → 明确报"没找到"并列探测过的路径
- 真实安装到临时目录：`78 checks, 0 unexpected`，153 个文件，exit 0
- `sh -n install.sh` 通过

## [1.5.0] — 2026-12-02

### 动机：状态机把「AI 的一句话」当成了许可证

一次对抗式自检（不是跑绿就收工，而是给每个门禁喂坏输入）暴露出四个真问题，全部集中在 `loopctl.py`。

**最严重的一个直接推翻了本 skill 的核心命题。** 文档里写「门禁只认脚本结果，不认自然语言（AI 自述"通过了"不改变状态）」，但 `loopctl.py gate SPEC pass` 从不检查 `spec.md` 是否存在、更不检查它是否通过 `check_spec.py`。也就是说：**AI 说"过了"就过了**。实测里，一份内容为「垃圾内容，什么都不是」的 spec.md 顺利拿到了 SPEC 放行。这等于在整套体系的中枢上开了一个自证后门——外面十四道门禁再严，只要这里能被一句话推开，全套就是装饰。

第二严重的是死锁：`escalate` 把状态改成 `BLOCKED` 之后才去读"原来在哪一层"，于是记下的是 `BLOCKED` 自己。人答完选择题，`answer` 把它还原成 `BLOCKED`——**回答没有让 loop 前进一步**，只能 `reset` 重来，历史全废。用一次就废掉的升级机制，等于没有升级机制。

另两个是出口错乱：`TRIAGE` 既不能 `enter` 也不能 `gate`，唯一出口是 `rework`，但 `next` 先让跑一个不存在的门禁，记 pass 后又让 `enter DONE`——而 `enter DONE` 必然被拒。指令与规则互相矛盾，AI 会在这里反复试。

### Added

- **`gate pass` 必须绑定产物**：SPEC / SURVEY / DESIGN / VERIFY 记 `pass` 时必须带 `--artifact <产物>`，文件必须存在，脚本记录 SHA-256 前 16 位。
- **放行失效检测（STALE）**：放行后产物被修改，`status` / `next` 明确标失效，`enter` 拒绝推进。这让「版本失效」从天真的口号变成机制——否则 `gate pass` 只证明"某一刻某次运行通过过"，改几个字就能让旧绿灯继续为新版本背书。
- **`agents_hook.py` 的 CLAUDE.md 兜底**：项目只维护 `CLAUDE.md` 时自动改写它。写进没人读的 `AGENTS.md` 会造成「注入了」与「命中不了」同时成立，这是最难查的一类失败。
- **三组回归用例**：`loopctl-flow`（21 条，覆盖全状态链与三个拦截点）、`loopctl-stale`（8 条，放行后改文档）、`agents-hook-claude`（4 条）。

### Changed

- **`TRIAGE` 明确为归因层**：不设门禁（`gate TRIAGE` 直接拒绝并给 `rework` 用法），`next` 只提示定向回退，不再输出会被自己拒绝的 `enter` 指令。
- **GATE_CMD 输出带 `--artifact`**：`next` 打印的"通过后"命令已经能直接复制执行，不再需要人补参数。
- **文档与模板同步**：README / SKILL / loop-controller / spec / evidence 模板里所有 `gate X pass` 示例补上 `--artifact`——示例写错，抄的人一定会错。

### Fixed

- **`escalate` → `answer` 死锁**：先记原状态再置 `BLOCKED`。
- **`--artifact` 接受不存在的文件**：改为拒绝。为不存在的产物放行是最隐蔽的伪造。
- **`references/contract.md` 与 `platform-adapter.md` 仍写「当前唯一已实现 ios」**：实际已有 7 个适配包，文档落后于代码。
- **README 三处计数过期**：checks 39 → 78、脚本 15 → 16、用例集 18 → 23。
- **`check_spec.py` 两个从未被引用的常量**（`DIMENSIONS` / `DIMENSION_ORDER`）删除。

### 验证

- `selftest.py` **45 → 78 checks，0 unexpected**；连续两次运行结果一致、用例目录无残留。
- 对抗性测试：五个文档门禁对空文件 / 空白 / 只有标题 / 纯散文四种输入全部拦截（无一静默放行）；`verify_evidence` 能抓出幻觉定位、命中数虚报、行号越界三类虚报。
- 手动复现四个缺陷→修复后逐一复测：一句话记 pass 被拒、不存在产物被拒、改文档后 `enter` 被拒、`answer` 回到 DESIGN、`TRIAGE` 只吐 `rework`。
- `check_release` exit 0；16 个脚本 3.8 语法通过；`sh -n install.sh` 通过。

## [1.4.0] — 2026-12-02

### 动机：入口假设了它已经生效

用户一句话点破：「启动这里感觉还是有问题，因为这个不一定能命中我这个 skill」。

确实如此，而且这是个结构性缺陷——之前整套「一句话启动」都建立在「skill 已被加载」之上，但从没设计加载本身。

加载不是命令，是检索：客户端把每个 skill 的 `name` + `description` 摆给模型，由模型判断这次任务要不要用它。而当时的 description 是 446 字的方法论论证——「五层工件」「门禁裁决」「发明量就是幻觉量」——**没有一句是用户会说出口的话**。用户说「按 docs/req.md 把续费功能做完」，撞不上这些词。

更糟的是没命中时**不会报错**：它悄悄变成一次普通编码任务，照样改代码，只是没有门禁、没有证据、没有交账。这和「门禁永远返回 0」是同一类失败——它看起来在工作。区别只是发生在加载之前，所以连日志都没有。

### Added

- **`scripts/agents_hook.py`**：把入口写进项目 `AGENTS.md`，绕开语义检索。三条约束都是必须的：幂等（重复注入替换而非叠加，否则跑三次就三段入口，人开始无视它）、可撤销（标记块包裹，只删自己写的部分）、可校验（块内记技能根绝对路径，技能被移动或卸载后 `check` 明确报错，而不是留一段指向空处的指引）。
- **`install.sh --with-agents [--agents-dir DIR]`**：装完顺手注入常驻入口；`--uninstall --with-agents` 一并撤销，原文件其余内容不动。
- **`check_release.py` 命中门禁**：description 必须含技能名，且命中 ≥3 个口语场景词。**这是防退化**——把一个只在发布时才可能出错的属性变成门禁，否则下次改文案又会写回纯论文式自述，而这个问题在运行时完全看不出来。
- **`selftest/cases/neg-desc-no-entry`**：只写方法论自述的 description 必须被拦，且「缺技能名」「缺场景词」两个问题要一次报全（分两次报会让人多跑一轮）。
- **`selftest/cases/agents-hook`**：注入 → 校验 → 重复注入（替换）→ 移除 → 校验失败，五步锁住幂等与可撤销。
- **SKILL.md「怎么被命中」**：三条入口路径按可靠性排序、加载即自报、不假装命中、降级咒语的写法。

### Changed

- **description 重写**：从「方法论自述」改成「用户会说的话」。开头直接是「用户要把一整件事交给 AI 做完时用它接管：按需求文档实现一个完整功能、一次交付别来回返工、要能证明真的做完了」，方法论压缩到中段，末尾留触发说法。420 字符，留出 80 字余量给以后加词。
- **「加载即自报」写进协议**：进入协议第一句必须说明当前阶段。不说这句，人无法区分「在跑协议」和「在普通聊天」——比跑错更麻烦，因为人会以为有门禁兜底。
- **README 首屏**：安装命令带 `--agents-dir`，并新增「一句话有个前提」一节，把三条路和降级咒语摆明。

### Fixed

- **`install.sh` 全角括号吞变量名**：`"…源码目录（$SRC_DIR），…"` 里全角 `）` 被部分 shell 当成标识符的一部分，报 `SRC_DIR: unbound variable`。改为 `${SRC_DIR}` 定界。
- **`--with-agents` 的目标目录默认值是个陷阱**：安装通常在克隆目录里跑，`$(pwd)` 是克隆目录而非用户项目，注入等于往没人读的地方写指引。加了源码目录守卫：目标等于 `SRC_DIR` 时直接拒绝并给出正确用法。

### 验证

- `selftest.py` **39 → 45 checks，0 unexpected**（负例 1 条 + 入口行为 5 条）。
- 端到端：`install.sh --target /tmp/tt/trustee --with-agents --agents-dir /tmp/tt/proj` → 注入成功且 `check` 通过；`--uninstall --with-agents` → 块被移除，`AGENTS.md` 原有规则完整保留。
- 守卫：在源码目录跑 `--with-agents` 被明确拒绝。
- `check_release` exit 0；`neg-desc-no-entry` 被拦且两个问题同时报出。
- 16 个脚本 `ast.parse(feature_version=(3,8))` 全通过；`sh -n install.sh` 通过。

## [1.3.0] — 2026-12-02

### 动机：入口指向一个不存在的路径

用户读 README 时问了两句：「README 的入口也不对」「一句话启动这里是不是没有优化」。两句都指到同一处：**文档描述的路径与安装后的实际布局不一致**。

安装后技能在 `~/.workbuddy/skills/trustee/`（`--project` 则在 `<项目>/.workbuddy/skills/trustee/`），项目根是另一个目录。但 README 写的是 `python3 scripts/kickoff.py`（假设 cwd 是仓库克隆目录），手动启动又写 `.trustee/scripts/loopctl.py`（安装脚本从不创建这个目录）。两种写法都不成立——新人第一步就会 `No such file or directory`。

同一处还有第二层损耗：所谓「一句话」实际要走「先手抄 62 行 intake 模板 → 再跑脚本」。标题写成 `## 需求` 而不是 `## 需求原文`，脚本就报「你还缺 4 个必答项」——**把格式错误伪装成内容缺失**，让人对着已经说过的需求重答一遍。

### Added

- **`references/adapters/java.md`**：第七个适配包。覆盖 Gradle / Maven 双构建、JUnit XML 作 test-log、jacoco/checkstyle 槽位、以及 Java 特有的隐性耦合（AOP 自调用、注解与反射字符串契约、编译期常量内联、Flyway 版本、依赖仲裁、repackage 改类名）。**命令未在本机实测**，包内已显式标注。
- **`detect_platform.py` 支持 `unless` 断言**：Android 改以 `AndroidManifest.xml`（含 `app/src/main/` 嵌套）为准，纯 Java Gradle 工程不再被误判成 Android。
- **`kickoff.py --from <需求原文>`**：最短入口。条件表由脚本生成，支持 `--goal / --not-do / --accept / --scope / --constraint / --current / --redline`；缺项时直接告诉你要加哪个参数，已存在的 `intake.md` 不静默覆盖。
- **条件表标题别名与格式误诊拦截**：`需求原文|原文|需求文档…` 等八组别名；一个段落都没认出来时明确报「这是格式问题」，不再谎称缺必答项。
- **自检用例隔离（`"isolate": true`）**：会写文件的用例先复制到临时目录再跑。此前第二次运行会把上一次的产物当成本次结果，`kickoff-from` 因此暴露了这个长期存在的假绿。
- **`selftest/cases/platform-java/` 与 `platform-java-android/`**：锁住「Java 识别为 java」与「Android 优先于 Java」，防止适配包套错。

### Changed

- **README 重写**：首屏改成「30 秒上手」三步；所有命令改用 `$TRUSTEE` 指技能根；新增「每个阶段产什么、用哪个模板、谁裁决」对照表；验证段换成真实输出（39 checks）。
- **脚本输出真实路径**：`loopctl.py` 与 `kickoff.py` 打印的门禁命令不再写 `python3 scripts/x.py`，而是解析出的绝对路径——两者本来就是两回事。
- **模板去掉人签字**：`spec` / `evidence` 的「G1/G2/G3 人签字」改为「门禁 pass + H1/H2/H3 卡片无人异议」，与原则 5（人只在异常时介入）一致；`SKILL.md` 补上门禁代号定义，模板里的 G1/G2/G3 不再是悬空术语。
- **`spec.template.md` 旧前缀 `R-` → `RS-`**：新模板一律输出新前缀，与 `naming-system.md` 的兼容策略对齐。
- **`workorder.template.md` 增加「实施顺序（会话切片）」**：吸收原 `tasks.template` 的并行分组，明确「一次会话只做一个单元」。

### Removed

- **`assets/design.template.md`**：与 `workorder.template.md` 的改动边界/接口契约/状态流转完全重复，且无人引用。两份文档写同一件事，必然对不上。
- **`assets/tasks.template.md`**：`T-` 在 `naming-system.md` 里本就是 `DS-` 的旧别名；字段又与 `gwt.md` / `workorder.md` 重复。删除后模板 14 → 12。

### 验证

- `selftest.py` **31 → 39 checks，0 unexpected**；连续运行两次结果一致，用例目录无残留。
- `detect_platform` 五个构造工程：纯 Gradle → java、Maven → java、根 Manifest → android、嵌套 Manifest → android、pom + Manifest → android。
- `kickoff.py --from`：只给原文 → exit 1 且只报三项并给参数提示；四要素齐备 → exit 0 并生成三件产物；重复运行 → exit 2 拒绝覆盖。
- `check_release` exit 0；15 个脚本 `ast.parse(feature_version=(3,8))` 全通过。

## [1.2.0] — 2026-12-02

### 动机：验收被 iOS 实证样本绑死了

用户两句质疑，把一处结构性缺陷问了出来：**"验收还需要用户提示用什么命令吗？验收不也在 loop 里吗？"** 和 **"验收方式为什么说用 swift？这不符合设计初衷和服务对象。"**

设计意图里验收是 loop 第③步、由 AI review 通过后自动触发，不需要人喊；服务对象是任意项目的开发者，不是 iOS 团队。但实现层有三处把**实证载体当成了默认平台**：

1. `replay_gate.py` 只解析 XCTest 与 Swift Testing 两种格式。换到 Python/Go/Web 项目，它报"未解析到任何 test case"并 exit 2 —— **批准权闸门从"裁决者"退化成"永久路障"**，整个 loop 卡死在 VERIFY。
2. `toolchain-probe.py` 整个就是 iOS 探针（swift/xcodebuild/simctl/muter/swiftlint）。其他项目跑出来几乎全是 `UNAVAILABLE`，AI 拿不到可执行命令，只能回过头问人"你们测试怎么跑"——这才是"验收要用户提示"的真正来源。
3. `verify.md` / `evidence.template.md` / `AGENTS.template.md` 把 iOS 专项（模拟器走查、Xcode preview、xcodebuild 示例）写进了平台无关文档与默认模板。

还有一处更糟的**假承诺**：`detect_platform.py` 注册了 6 个平台，但 `references/adapters/` 只有 `ios.md`——其余 5 个路径指向不存在的文件。检测输出了一个打开就是 404 的路径，比"不支持"更危险，因为它看起来可用。

### Added

- **`references/command-contract.md`**：验收命令的唯一来源规范。定义五个槽位（build / test / **test-log** / lint / coverage），固定取值顺序（项目 `AGENTS.md` → 适配包 → 探针实测 → 才升级），并明确：**测试命令是代码库事实，不是人的意图**，所以它不属于"必答四项"，也不该在 VERIFY 阶段问人。`test-log` 是唯一不可缺省的槽位——没有逐 case 日志，回归裁决就没有输入。
- **四个新适配包**：`python.md` / `web-js.md` / `go.md` / `rust.md`（外加 `android.md`，共 6 个）。每个含八项契约：识别信号、探测陷阱、五槽位命令、证据强度映射、隐性耦合清单、AI 能力边界、SURVEY 映射、测试策略。**除 iOS 外均显式标注"命令未在本机实测，首次使用须用探针校准"**——未实测的命令不能伪装成实测过。
- **`selftest/cases/gate-formats/`**：五条用例覆盖 pytest / go / 自定义正则 / 通过路径 / 无法解析路径。
- **`selftest/cases/neg-no-baseline/`** 与 **`neg-baseline-mismatch/`**：基线日志缺失必须拦截；声称 12 个 case 但日志只有 3 个必须拦截。

### Changed

- **`replay_gate.py` 平台无关化**：改为解析器注册表，支持 `xctest` / `swift-testing` / `pytest` / `go` / `cargo` / `junit` / `jest` / `tap` 八种，`--format` 指定、`--pattern` 自定义正则兜底。（该版本的历史记录按当时事实保留；1.8.0 起新增第九种 `unittest` 解析器。）
  - 认不出格式 → 明确 exit 2 并列出可用格式，**绝不静默放行**（放行等于把 55% 回归放进来）。
  - 两份日志 case 名**零交集** → 也 exit 2：此时"全部消失"是格式不匹配的假象，不是回归。
  - 基线 PASS、当前被 **skip** → 否决：跳过等于不再验证。
- **`toolchain-probe.py` 重写**：从"能力矩阵"改为"命令契约"。按平台分组探测，直接输出五槽位的可复制命令，状态分 AVAILABLE / DEGRADED / UNAVAILABLE；DEGRADED 必须带上必需参数（漏一个 flag 就会让之后每次都失败，却看起来像环境问题）。节点不存在时明确报"无探测组"，不猜。
- **`detect_platform.py` 诚实化**：只报告**真实存在**的适配包，缺包时输出 `status=MISSING` 并给新增指引，且 exit 1；新增 `--json` 供其他脚本复用（`toolchain-probe` 直接 import 它的 `detect_platforms`，避免两处各写一套检测逻辑）。
- **SURVEY 门禁强制基线日志**：`reality-audit.md` 新增「基线日志：文件名（N 个 case）」字段；`check_reality.py` 校验文件存在、能被解析出逐 case 行、且 **case 数与声称数字一致**。只写"128 passed"这种汇总行不再放行——汇总只能证明总数，证明不了"原本通过的那条还在"。项目确实无测试时须写 `无（理由）`，把回归证明降级为 manual 并登记缺口。
- **`verify_evidence.py` 的基线解析与 `replay_gate` 统一**：优先逐 case 计数，退化为汇总行。两处各写一套解析器会出现"基线核对说 128、闸门说 0"的自相矛盾。
- **文档去 iOS 化**：`verify.md` 的 iOS 专项移入 `adapters/ios.md`；`codebase-reality.md` 的隐式耦合表改为平台无关的八类（iOS 八项保留在适配包）；`contract.md` 的 Swift 示例改为通用表述；`evidence.template.md` / `AGENTS.template.md` / `reality-audit.template.md` / `traceability.template.md` 的 xcodebuild、swift test 示例改为占位命令。`AGENTS.template.md` 的命令段改为由探针输出直接粘贴，并加了"验收命令不在需上报之列"的授权条目。

### 验证

- `selftest.py` **24 → 31 checks，0 unexpected**（新增 gate-formats 5 条 + 两个基线负例；24 为 1.1.0 合并后的基线）。
- `replay_gate` 八格式逐一实测：xctest / swift-testing / pytest / go / cargo / junit / jest / tap 的回归均被准确定位到 case 名；跳过、零交集、无法解析三条路径各自 exit 1/2。
- `toolchain-probe` 在构造的 python / node / go / rust / 空目录五种项目上输出正确的槽位与状态（本机缺 go/rust/pytest 时如实报 UNAVAILABLE，不臆造）。
- `detect_platform` 五个平台全部 `status=ready`；空目录 exit 1 并给新增指引。
- `check_release` exit 0；14 个脚本 `ast.parse(feature_version=(3,8))` 全通过。

## [1.1.0] — 2026-12-02

### 动机：能力已经齐了，但没人知道从哪开始

1.0.0 已经有状态机、14 个门禁、自检矩阵。但第一次用它的人面对的是 300 行 SKILL.md 和一条不知道从哪填的流水线：**要先准备什么、写完怎么算过了、卡住了怎么办**，全靠自己摸索。

这不是能力缺口，是**入口缺口**。原形态下每个人（包括 AI 自己）每次启动都要重新猜一遍流程，猜错的代价在 DESIGN 阶段才显现。所以 1.1.0 只做一件事：**让入口只有一个，且这个入口能自证**。

### Added

- **`scripts/kickoff.py`**：一句话启动。解析条件表 → 判定必答项 → 齐备则生成 `charter.md` + `.ai-workflow/state.json` + `kickoff-report.md`。
  - **缺项时 exit 1 且不写任何文件**，只输出"缺什么 / 为什么必答 / 其余项的默认值"。启动时把该问的问完，因为中途打断的代价是启动时的十倍。
  - `kickoff-report.md` 第一节是「我读到了什么」（十秒能发现理解错没错），第三节是「什么时候打断你」（只有四类）。
- **`assets/intake.template.md`**：八字段条件表。**这张表默认由 AI 填，不由人填**——否则"一句话"就退化成"先填一张表"，只是把麻烦挪了个位置。
- **`references/one-shot.md`**：入口协议。一句话的四个成分、AI 的固定七步、必答项为什么只有四个、换会话怎么用 `status` 接上、**三种跑不动的情况**（需求没想清 / 无可执行基线 / 跨团队契约变更）。
- **`selftest/cases/kickoff/`**：四条用例——缺项必须拒（且不落盘）、齐备必须生成、生成后 `loopctl` 必须能读、重复运行必须 SKIP。总用例数 20 → **24**。

### 设计取舍：为什么必答项只有四个

必答项恰好等于**代码库里读不出来的东西**：需求原文（意图）、目标（边界）、不做清单（范围）、验收口径（判据）。其余四项全部有保守默认值，因为 SURVEY 勘察能推出来。

这就是"一句话"能成立的原因——**不是把门禁调松，而是把人该答的题压缩到代码说不出来的那四件**。人答四题，AI 干剩下的。反过来说，如果哪天为了"更自动"把必答项砍到三个，那砍掉的那一项就会变成 AI 自己发明的东西，而发明量就是幻觉量。

### 修复

- `kickoff.py` 会把 `- {约束}` 这种占位符条目当成真实约束，生成 `CON-01「{约束}」`——看起来像人话、实际什么都没说，且会让 SPEC 阶段的双向校验失效。改为过滤占位符条目；`-` 前缀不再污染表格单元格。
- 约束文本含 `|` 会破坏 CON 表格列数，导致整行被解析器丢弃（与 1.0.0 修过的 `rollup` 静默丢行同一类问题）。已转义。
- `SKILL.md` 对 `check_release.py` 的描述过期（还写着"旧名零残留"，实际早已改为名字跨文件一致）。文档与脚本漂移本身就是这个仓库要防的失败模式。

### 验证

- `python3 scripts/selftest.py` → **24 checks, 0 unexpected**
- `python3 scripts/check_release.py` → exit 0
- `kickoff.py` 双向实测：缺 3 项时 exit 1 且目录内文件数不变；齐备时生成三件套，`loopctl.py status` 显示 `CHARTER / 0 次失败`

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
