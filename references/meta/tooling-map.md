# 成熟工具采纳地图：哪些检查该用现成的，哪些必须自建

> 结论先给：**规则内容和判定机制用现成的，工件结构与槽位间契约必须自建。**
> 混着来会两头不讨好——自己重写 INCOSE 的模糊词表是浪费；指望现成工具判断"这条追溯层有没有沉够"是幻想，因为没人做过。

## 一、先区分三类东西

"现成的总比新写的好"这句话，对不同类型的组件答案不同：

| 类型 | 例子 | 该用现成的吗 | 理由 |
|---|---|---|---|
| **规则内容** | 模糊词表、INCOSE 42 条、Gherkin 语法、Clean Architecture 分层 | **是** | 这些是行业几十年沉淀的共识，我们重写只会更差、更漏 |
| **判定机制** | linter 引擎、解析器、SARIF/JSON 输出、CI 集成、pre-commit | **是** | 引擎的边界处理（跳过代码块、区分表格单元格）极其琐碎，自建必出现问题 |
| **工件结构与槽位间契约** | 五层追溯模型、降熵阶梯、`CON-xx`、`REG` Regression Invariant、层位错配判定 | **否** | 现成工具都假设"传统规格文档 + 人工评审"，没有面向"AI 逐层执行、逐层验收"的模型 |

第三类没人做，是因为它针对的是 **AI 生成文档特有的失败模式**：自我验证、幻觉复用、"功能正常"式假验收。传统需求工程默认作者是人，不会出现"AI 自己写验收又自己判通过"的问题。

所以本文件第一件事，是把现有脚本按这三类重新定位：哪些该让位、哪些该保留、哪些该调用别人。

## 二、逐阶段采纳表

采纳级别：**A** 采纳（直接用它，我们的让位）｜**W** 包裹（我们判定，调它取事实）｜**B** 借鉴（借规则/维度，自己实现）｜**S** 不采纳

| 阶段 | 现成方案 | 它解决什么 | 与我们的关系 | 级别 |
|---|---|---|---|---|
| CHARTER | 无 | — | `toolchain-probe.py` 已够；外部工具探测已并入 | — |
| SPEC (L1) | **Vale** + **INCOSE GfWR 42 条** | 模糊词、逃生条款、开放结尾、被动语态 | Vale 接管词表类检查；我们的脚本只管结构 | **A** |
| SPEC (L1) | **Spec Kit checklist** | "需求的单元测试"：按维度问需求质量 | 采纳形态为 `requirements-checklist.template.md` | **B** |
| SURVEY | 无 | — | 这是我们特有环节（AI 幻觉复用的高发区） | — |
| DESIGN (L2) | ArchUnit（Java）/ Structurizr（C4） | 架构约束与依赖方向 | Swift 无 ArchUnit 等价物；仅借鉴"依赖规则可执行化"思路 | **B** |
| L3 验收 | gherkin-refine / gherkin-lint | `.feature` 语法与风格 | 我们的 AC 在 Markdown 里，不在 `.feature` | **S** |
| L4 证据 | **Muter**（Swift 变异测试） | 证明测试真的能抓住错，而不是照着实现写 | 给 `auto` 证据加一层客观校验 | **W** |
| L4 证据 | SwiftLint / Periphery | 静态检查、死代码 | L4 辅助门禁，不构成验收判据 | **A** |
| 追溯 | **OpenFastTrace** | 严格双向追溯，含版本失效检测 | 新项目可整接；否则借它的检查维度 | **W** |
| 追溯 | Doorstop | YAML 条目 + link 校验 | 1.0 后停更；YAML 条目对 LLM 读写不友好 | **S** |
| LOOP/收敛 | 无 | — | `loopctl.py` + 三门禁自建合理 | — |

## 三、四个重点工具的详细评估

### 1. Vale —— 采纳，但只接管"词表类"

**它是什么**：MIT 协议的散文 linter，Go 单二进制。规则是 YAML 声明式，规则集叫 style（一个目录），`.vale.ini` 决定哪些规则作用于哪些文件。规则类型有 `existence`（禁用词）、`substitution`（替换建议）、`occurrence`（频次上限）、`repetition`、`spelling`、`consistency`、`capitalization`、`conditional`。

**为什么比我们手写的正则好**（这不是偏好，是四条具体能力）：

1. **语法感知**：它先解析 Markdown 结构，跳过围栏代码块、行内代码、URL。我们 `check_spec.py` 的模糊词正则会误伤 `let vagueTerm = "..."` 这类代码行；要自己实现还得写一个 Markdown 解析器。
2. **scope 分级**：可以只在标题、正文、表格单元格里检查。我们的正则不分位置。
3. **声明式规则**：新增一条禁用词是加一行 YAML，不是改 Python 再测。规则集能按项目覆盖、能被非程序员维护。
4. **CI 生态现成**：`vale-action`、pre-commit hook、`--output=JSON`、只在 error 级返回非零退出码。这些接 CI 的活我们不用做。

**必须写明的限制（中文场景，已实测）**：这条是本次调研最重要的发现，不实测就会踩。

Vale 的 `existence` 规则**默认对 token 加词边界断言**。中文没有空格边界，所以 `尽量` 写在"尽量快速"里永远不命中——只有被标点或空白包围时才命中。首次实测 6 条中文模糊词只命中 2 条（`等等` 在行尾、`如有可能` 后接全角逗号），漏掉 4 条：

| 词 | 上下文 | 未加 `nonword` | 加 `nonword: true` |
|---|---|---|---|
| 尽量 | 应当**尽量**快速响应 | ✗ 漏 | ✓ 命中 |
| 待定 | 具体时限**待定** | ✗ 漏 | ✓ 命中 |
| 等等 | 多种格式，**等等** | ✓ 命中 | ✓ 命中 |
| 如有可能 | **如有可能**，提供 | ✓ 命中 | ✓ 命中 |
| 能够实现 | **能够实现**自动续费 | ✗ 漏 | ✓ 命中 |
| 流畅 | 用户端应当**流畅** | ✗ 漏 | ✓ 命中 |

解法：`existence` **和** `substitution` 规则都要加 **`nonword: true`**，关掉词边界断言，按纯正文字面匹配。

`substitution` 的实测更极端：没加 `nonword` 时对「进行校验」「用户端」**0 命中**，加上之后 2/2 命中。本仓库的 `assets/vale/styles/DomainSpec/*.yml` 已全部加上，并在文件里注明了原因——**去掉它会静默失效**：不报错、不警告，只是永不命中。这比直接报错危险得多，因为门禁会显示"通过"。

其余限制：`occurrence`（词频）、`spelling`、句长类规则**对中文无效**（依赖空格分词）。因此 Vale 在我们这套里的定位是**"中文禁用词与替换规则的可维护载体"**，不是"更强的分析器"。

另外，Vale 规则集本身以中文词条为主；`check_spec.py` 等脚本内置词表同时覆盖中英常见说法，并只做近似提示
（语言理解由模型负责，脚本不假设工件正文是中文）。换语言或写法时，提示类信号漏检可接受、误报不阻断；
不要为了消提示去改原文。

**语法感知能力（已实测，这是它真正比我们强的地方）**。同一份文件同时含正文、围栏代码块、行内代码、表格：

```
正文：系统应当尽量快。
```python
# 这里尽量不做二次校验
```
| CON-01 | 响应应当及时 | 待定 |
行内代码 `尽量` 也不该算正文。
```

| 工具 | 结果 |
|---|---|
| **Vale** | 命中正文的「尽量」、表格的「及时」「待定」；**正确跳过代码块与行内代码里的「尽量」**；定位到行列（`3:13`、`12:16`） |
| 我们 `check_spec.py` | 报「发现模糊词: 及时, 尽量」——**把代码块里的「尽量」也算进去了**，且不报行号，三个词混在一条消息里 |

这不是实现水平差异，是**有没有 Markdown 解析器**的差异。自己补一个解析器不划算，直接让 Vale 接管。

**分工**（这条很关键，别混淆）：

| 谁管 | 管什么 |
|---|---|
| **Vale** | 词表：模糊词、逃生条款、开放结尾、未决词、替换建议 |
| `check_spec.py` | 结构：需求 ID 齐备、维度标签、`CON` 双向一致性、验收映射、`[NEEDS CLARIFICATION]` 残留 |
| `check_units.py` | 结构：parent、规模、依赖、改动边界、AC 指针、维度×证据兼容、**新增符号表（调用方数 / 不做的代价）** |
| `check_granularity.py` | 位置：沉过头 / 没沉够 |

一个只查词，三个查结构，互补不重叠。**Vale 不能替代任何一个脚本**，因为"这条需求有没有挂 parent"不是散文问题。

**安装问题（本机实证，2026-12-02）**：`brew install vale` 在受限沙箱环境下失败于解压阶段——`sandbox-exec: sandbox_apply: Operation not permitted`。这是 brew 的 bottle 解压再用一层 sandbox，与本机进程沙箱嵌套冲突，和 SwiftPM 需要 `--disable-sandbox` 是同一类问题。bottle 其实已下载完成，绕过方式：

```bash
# 方式一：手动解压 brew 已下载的 bottle
tar -xzf ~/Library/Caches/Homebrew/downloads/*--vale--*arm64*.bottle.tar.gz -C /tmp/vale-x
/tmp/vale-x/vale/*/bin/vale --version

# 方式二：官方 release 二进制（本机 release CDN 不可达，未验证）
curl -L -o vale.tar.gz https://github.com/errata-ai/vale/releases/download/v3.29.0/vale_3.29.0_macOS_arm64.tar.gz
```

实测版本 **3.29.0**。这一条本身也印证了 harness 纪律里的判断：**工具链有隐性边界，必须实测，不能按文档假设**。

### 2. INCOSE GfWR 42 条 —— 借鉴规则集

INCOSE《Guide to Writing Requirements》V4 定义 **14 个质量特性**（个体：C1 Necessary、C2 Appropriate、C3 Unambiguous、C4 Complete、C5 Singular、C6 Feasible、C7 Verifiable、C8 Correct、C9 Conforming；集合：C10-C14）与 **42 条书写规则**（R1 结构化陈述、R2 主动语态、R3 主谓匹配、R4 术语定义、R5 定冠词、R6 单位一致、R7 禁模糊词、R8 禁逃生条款、R9 禁开放结尾、R10 禁冗余不定式、R11 条件分句、R12-R14 语法拼写标点、R15 逻辑表达、R16 禁 "not"…）。

**我们对照后的覆盖率**（诚实盘点）：

| 规则 | 我们能自动检查吗 | 现状 |
|---|---|---|
| R7 禁模糊词 | 可（字面量表） | ✅ 已有，但词表比 INCOSE 短 |
| R8 禁逃生条款（"尽可能""如果有必要"） | 可 | ⚠️ 部分，混在模糊词里 |
| R9 禁开放结尾（"等等""包括但不限于"） | 可 | ❌ 缺 |
| R10 禁冗余不定式 | 可（中文变体） | ❌ 缺 |
| R16 禁 "not" | 可（但中文"不"误报率高，需人工） | ❌ 缺 |
| R5 定冠词、R6 单位 | 中文不适用 / 需专门解析 | — |
| R1 结构化陈述（EARS 模式） | 部分（句式匹配） | ✅ 已有 |
| R3 主谓匹配、R4 术语定义、C7 可验证 | 需语义判断 | 靠 checklist 人工/AI 判 |

**落地**：可自动的 5 条写进 `assets/vale/styles/DomainSpec/`；需语义判断的做成 `requirements-checklist.template.md` 的问句。**不追求 42 条全覆盖**——INCOSE 自己也说部分规则需人工评审。

### 3. OpenFastTrace —— 它比我们成熟，但接入成本高

OpenFastTrace（OFT）是 Java 写的需求追溯套件，2026-08 发布 4.7.0（新增 Gherkin 导入），仍在活跃维护。它做的事和我们 `rollup_coverage.py` 高度重叠，而且更完整：

| 能力 | OFT | 我们 | 差距 |
|---|---|---|---|
| 多格式导入 | Markdown / RST / ReqM2 / Gherkin / 源码注释标签 | Markdown 表格 | OFT 强 |
| 覆盖关系声明 | `Covers:` / `Needs:` / 扩散 `>>` | 追溯矩阵表格 + link 段 | OFT 强 |
| 深覆盖（递归） | `deep coverage` | 逐层 cov 相乘 | 等价 |
| 孤儿检测 | `orphaned`（链接指向不存在的需求） | ✅ 已实现（v0.9.0） | 等价 |
| **重复 ID** | `duplicate` | ❌ 缺 | OFT 强 |
| **版本失效** | `predated` / `outdated`（覆盖指向了不同 revision） | ❌ **缺** | **OFT 明显强** |
| **不需要的覆盖** | `unwanted`（覆盖了错误的 artifact 类型） | ❌ 缺 | OFT 强 |
| 环检测 | `link cycle` | ✅ 已实现 | 等价 |
| 传递缺陷 | `transitive defect` | ❌ 缺 | OFT 强 |
| 退出码 | 有 | 有 | 等价 |

**最值得抄的是 `predated` / `outdated`**：OFT 给每个条目带 revision（`rs~renewal~3`），覆盖指向旧 revision 时自动报"过时"。这解决的正是我们的软肋——**需求改了、旧证据仍挂在上面，看起来还是绿的**。我们目前靠人工在回写时标记失效，会漏。

**为什么不直接换掉**：
1. 工件格式要大改（`type~name~rev` + `Covers:` 列表），现有 `traceability.md` 与模板全部重写；
2. OFT 是 JVM 工具：非 JVM 技术栈（iOS / Go / Node / Rust 等）要为它引入 JVM 运行时与构建集成，成本不低；
3. 我们还需要 OFT 没有的层位检查（`check_granularity`）与自我验证防护（`verify_evidence` / `replay_gate`），换掉反而要拼两套。

**决策**：轻量/单人项目继续用 `rollup_coverage.py`；**多人协作、需要交付审计或进入受监管行业的项目，直接整接 OFT**，我们只保留层位与自我证明两道自建闸门。已在 `toolchain-probe.py` 加入探测，装了就在 `.trustee/CHARTER/commands.md` 里登记。

**立刻可做的借鉴**：把 `duplicate`、`unwanted`、`transitive defect` 三个检查维度补进 `rollup_coverage.py` 的报告段——不需要换引擎，加上检查项即可。三项均已落地，见第七节采纳清单。

### 4. Muter —— 补上"证据强度"的最大漏洞

我们给证据分了 `auto` / `review` / `self` 三档，`self` 不算数。但 `auto` 也有假：**如果测试是照着实现写的**（实现改成什么，断言跟着改成什么），测试永远绿，却什么也没证明。这正是我们批评的"实现快照式测试"。

Muter 是 Swift 的变异测试工具（MIT，支持 Xcode 工程与 SPM，CLI + JSON + HTML 输出，`--files-to-mutate` 增量模式，2026-10 仍活跃）。它往代码里注入缺陷（改关系运算符、删副作用、换逻辑连接、翻三目），再跑测试：**测试没抓住的变异体就是"存活变异体"，说明这段代码的测试是装饰**。

**怎么用才划算**（全量跑很慢，每个变异体都要完整跑一次测试）：

1. 只对 `D-DOMAIN` 且证据标 `auto` 的**关键 AC** 跑；
2. 用增量模式，只变异本次 diff 触及的文件：`muter --files-to-mutate $(git diff --name-only HEAD~1 | tr '\n' ',')`；
3. 存活变异体落在某条 AC 的实现路径上 → 该 AC 的 `auto` 证据**降级为 `review`**，`check_evidence.py` 的强度要求随之不满足，门禁自动拦住。

这才是"证据强度"从口号变成事实。代价是慢，所以放在 VERIFY 的关键路径上，不进每次提交。

**接入状态**：`verify_evidence.py --mutation-report <file>` 已实现，按"文件级"判定——只要某文件存在存活变异体，审计中涉及该文件的变更项就判"无回归不可信"，要求把对应 `auto` 证据降级为 `review` 并补断言。不做到行级是刻意的：行级映射需要把 AC 追踪到具体代码行，当前验收契约（L3）只承诺到"证据钩子"，强行做会引入新的假精度。

解析器不绑定 Muter 的 schema：各版本 JSON 结构不同（顶层按文件名分组 / 按绝对路径分组），所以只递归找 `mutants` 列表再向邻近字段取路径，JSON 解析失败时退化为文本扫描。**验证口径要如实说明**：JSON 与纯文本两种格式用按 Muter 公开输出结构构造的样例验证通过，本机未安装 Muter，未在真实工具输出上跑过。装了之后建议先用一次真实报告回归。


## 四、Spec Kit 的 checklist 值得单独学：它是"需求的单元测试"

Skill 里对 checklist 的定义很锋利：**"Checklists are UNIT TESTS FOR REQUIREMENTS WRITING"**——测的是需求写得好不好，不是实现对不对。它明确禁止三类条目：

- ❌ `Verify / Test / Confirm / Check` + 实现行为（"Verify landing page displays 3 cards"）
- ❌ "Displays correctly / works properly / functions as expected"
- ❌ 测试用例、QA 步骤、实现细节

要求写成：

- ✅ "Are visual hierarchy requirements defined with measurable criteria?"
- ✅ "Is 'prominent display' quantified with specific sizing?"
- ✅ "Are error response formats specified for all failure scenarios?"

而且它强调一个语义：**`[x]` 表示"需求质量达标"，不表示"功能已实现"**。这个区分在我们这套里同样重要——我们的 SPEC 门禁（旧代号 G1）通过，也只代表"规格写清楚了"，不代表代码写了。

**为什么它对我们有额外价值**：脚本只能查"有没有写"，查不出"写得够不够具体"。checklist 补的正是这个空档，而且是**可交给 AI 逐条判、也可交给人抽查**的形态（比让人读 2000 字规格高效得多）。

落地为 `assets/SPEC/requirements-checklist.template.md`，并在 `check_granularity.py` 同源约束下检查条目形态（不能以 Verify/Test 开头）。

## 五、接入原则：探测 + 降级，不做硬依赖

```
toolchain-probe.py 探测 → 装了 → 门禁调用外部工具
                          → 没装 → 使用脚本内置规则，不阻塞
```

外部工具是**增强**，不是依赖。理由很实际：三个工具都没有本地实测命中率之前，把它设成必需项会让整个流水线在新机器上直接跑不起来——这正是我们批评过的"工具链隐性边界"。

`toolchain-probe.py` 已加入 `vale` / `muter` / `oft` / `swiftlint` 四项探测，结果写进 `commands.md` 与 `state.json`，AI 后续按实际可用性选择路径。

## 六、什么时候明确**不要**用现成的

三件事没有现成方案，因为它们针对的是 AI 生成文档特有的失败模式：

| 我们的机制 | 为什么现成工具做不到 |
|---|---|
| `check_granularity.py` 层位错配 | 传统工具假设"文档写给人看"，不判断"这条内容该不该在这条追溯层" |
| `verify_evidence.py` 回译核对 | 传统工具假设作者诚实；我们需要核对"文档声称的文件/行号/命中数是否真实存在" |
| `replay_gate.py` 提案权/批准权分离 | 传统工具假设改动经过人工 review；我们需要机械地防止"AI 自己改、自己判通过" |

这三件是本 skill 的真正价值所在，也是最不该外包的部分。

## 七、采纳清单（行动项）

| 动作 | 状态 |
|---|---|
| 生成 `assets/vale/` 配置与中文规则集（INCOSE R7/R8/R9/R10 可自动化部分） | ✅ 完成，**已实测**：6/6 命中，代码块正确跳过 |
| `toolchain-probe.py` 探测 vale/muter/oft/swiftlint | ✅ 完成 |
| `assets/SPEC/requirements-checklist.template.md`（Spec Kit 形态） | ✅ 完成 |
| `check_granularity.py` 校验清单条目形态（禁实现式问句、必须问句） | ✅ 完成并实测拦截 |
| `rollup_coverage.py` 补 `duplicate` 检查 | ✅ 完成（同 ID 同版本重复定义 → 阻断） |
| `rollup_coverage.py` 补 `unwanted`/`transitive defect` | ✅ 完成（表内 parent 与 workorders/gwt 块头 parent 不一致；上游未 reviewed 则下游证据不计分） |
| 证据 revision 机制（对齐 OFT 的 `predated`/`outdated`） | ✅ 完成：`RS-01@2` 语法已定；predated 不计覆盖、outdated 不计分 |
| Muter 接入 `verify_evidence.py`（存活变异体 → 证据降级） | ✅ 完成：`--mutation-report`，兼容 JSON/纯文本两种报告 |
| Vale 接进 `check_spec.py`（装了则先跑词表，没装则用以内置规则代替） | ✅ 完成：VALE_BIN/PATH/`.tools/vale` 三级查找，不可用时静默退回 |

**剩余未采纳项**（评估后判定不值得，理由留档）：

- `OFT` 全量接入：它的追溯模型与我们五层不兼容，且需要 JDK 常驻。我们已复刻它最有价值的四项判定（duplicate/unwanted/predated+outdated/transitive），剩余收益不足以抵偿迁移成本。
- `OFT` 的 `unwanted` 完整语义（覆盖到错误<b>类型</b>的条目）：我们只做到"parent 与 workorders/gwt 块头 parent 不一致"，更细的类型匹配需要给每条链接声明目标类型，当前层模型的 ID 前缀已隐含类型，收益有限。

