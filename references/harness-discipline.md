# Harness 纪律：让 loop 可信的工程约束

## 目的

前面所有文档解决的是"流程怎么走、工件怎么写"。本文件解决一个更根本的问题：**凭什么相信这套 loop 的结论**。

2026 年的工业共识可以浓缩成一句话：**Agent = Model + Harness，可靠性主要由 harness（模型外的运行框架）决定，不是模型本身**。同一个骨干模型，只换 harness，在 WeaveBench 上从 51.8% 提到 80.7%；上海 AI Lab 的 Self-Harness 固定模型只改 harness，在 Terminal-Bench-2.0 上最高提升 104%。这组数据对你意味着：**与其等模型变强，不如把本 skill 的门禁、证据、闸门做扎实**——这正是本文件要固化的东西。

## 一、本轮实证暴露的三个致命洞

这套 skill 迭代到第五版时，用真实工程（iOS/Swift，Xcode 27.2 + Swift 6.4.2）做了端到端验证，暴露出三个方法论推演看不到的洞。**注意：实证载体是 iOS，但结论与平台无关**——下文出现的具体命令属于适配包内容，方法论结论适用于任何平台。

### 洞 1：门禁只验文档格式，不验文档说的事实

构造了一份"格式完美"的勘察文档——复用一个根本不存在的文件 `IdempotencyGuard.swift:42`、声称调用方 1 处（实际 3 处）、基线写 128 passed（实际 3）、声称 internal（实际 public）。**原有的 `check_reality.py` 全部放行（exit=0）**。

这是自证式验证的翻版：AI 写一句"我搜过了，命中 3 处"，脚本检查这句话格式对不对，就放行了。等于让嫌疑人自己写不在场证明、再由只看字迹的 clerk 盖章。

**对策**：`verify_evidence.py` 把文档声称的事实回译到真实代码库核对——文件是否存在、行号是否有效、搜索命中数是否属实、可见性声明是否自洽、基线数字是否等于真实测试日志。实证中该脚本抓出全部 5 项造假，诚实文档静默放行。

**但"回译核对通过"只证明证据的引用没错，不证明测试有判别力。** 这是同一个洞的更深一层：测试照着实现写，断言跟着实现改，实现怎么变都绿。此时 `auto` 证据在形式上完全成立——命令跑了、PASS 了、日志有了——却什么都没验证。堵法是变异检测（`--mutation-report`）：把实现做等价变异后测试仍通过，说明断言没咬住行为，该文件的"无回归"结论不可信，相关 `auto` 证据降级 `review`。

这条的普适含义是：**证据强度不能自证，必须由独立的扰动来检验**。同理，需求侧的证据强度也不能自证——所以 `rollup_coverage.py` 把 AI 自报权重设为 0，并让上游未定稿时下游证据直接不计分（`transitive defect`）。

### 洞 2：工具链有隐性能力边界，AI 会想当然

- `swift build` 在当前环境默认沙箱下报 `sandbox_apply: Operation not permitted`，必须加 `--disable-sandbox`；
- 只用 CommandLineTools 时 `swift test` 报 `unable to resolve module dependency: 'XCTest'`，必须 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`；
- 更讽刺的一个：第一次用 `xcrun simctl list devices available | head -30` 看，输出里有一行 `-- Unavailable: iOS-27-0`，据此判断"模拟器不可用"——**这是错的**。完整输出里其实有 11 台 iPhone/iPad 可用。`head` 截断 + AI 急于下结论，差点把"UI 走查不可得"写进契约。同时 `rg` 在本机不可用，但 `grep` 可用——之前的勘察证据全写 `rg` 命令，实际一条都跑不了。

AI 若不先探测就说"测试通过/模拟器不可用"，很可能基于的是错误信息或想当然。**对策**：CHARTER 阶段先跑能力探针（`toolchain-probe.py`），把"本机哪些验证能做、哪些不能"写成事实，而不是假设。这条洞本身就是最好的证据：**连写这套 skill 的 AI 都会臆错，何况一个没有探针的 loop**。

### 洞 3：回写闭环缺独立的批准权

你的 loop 是"AI 发现偏差 → 回写 L1/L2 → 继续 loop → 直到 AI review 没问题"。这里 AI 既是提案者又是批准者。UIC + Capital One 的数据给出的警告极其具体：**383 个自我修复提案里 211 个（55%）修好了触发失败、却弄坏了原本正常的功能**。没有独立闸门，这些回归会沉淀成长期记忆，污染此后所有任务。

**对策**：`replay_gate.py` 实现提案权/批准权分离——AI 改完代码，用回写前后的两份真实测试日志逐 case 对比，任何原本 PASS 的行为变 FAIL 或消失，一律否决。实证中故意破坏 `saveRenewalDate` 后，闸门准确抓出 `testCacheRoundTrip: 基线 PASS → 当前 FAIL` 并否决；恢复后放行。

## 二、五条 Harness 纪律

### 纪律 1：提案权与批准权必须分离

```
AI（提案者）：发现问题 → 起草修复/回写 → 提交候选
闸门（批准者）：重放验证 → 独立裁决 → 转正或驳回
```

- 候选规则/修复在评估期拿"临时执行权"——不真跑就不知道效果，所以评估期真的跑；
- 跑完不达标就收回，达标才转"持久权限"（写回 CHARTER / traceability / 长期记忆）；
- AI 绝不能自己决定哪条规则转正。

这条纪律对应 `replay_gate.py`。**任何 AI 自述"我修好了"都不算批准，只有重放结果算。**

### 纪律 2：评结果，不评路径

Agent 走的路径可能看起来低效或绕远，但最终答案正确。**惩罚路径等于惩罚一个有效解。**

- 不因"AI 用了 grep 而不是 LSP"扣分，只看它声称的事实是否成立；
- 不因"AI 多跑了两轮 loop"扣分，只看最终产物是否收敛；
- 但要评 trajectory 的三个例外：跳过必要核实、越权调用（改了 L0）、成本异常（10 倍工具调用）。这三类是"结果对但过程错"，必须记入 traceability。

### 纪律 3：可靠性用 pass^k，不用单次通过

一次跑通不代表稳定。同一 case 连续 k 次全对的概率（`pass^k`）才是可靠性。

- 金丝雀缺陷召回、`check_*` 门禁、重放闸门，关键判据都应当**重复采样**（建议 k=3）；
- 本 skill 的脚本是确定性的（同样输入同样输出），不需要 k 次；但 AI 生成的部分（三视角理解、A/B/C 审查）需要；
- 实证中的教训：某个安全 case 跑一次全过，跑 5 次失败 2 次——只看一次会漏掉必然发生的事故。

### 纪律 4：状态外置到文件，不信任上下文窗口

上下文窗口是注意力预算，不是存储。token 越多，准确率与召回退化（官方称为 context rot）；缓存的 token 照样占窗口。

- `.ai-workflow/state.json`、`traceability.md`、`convergence.md` 是**耐用状态**，必须落盘；对话上下文只是临时工作区；
- 任务清单/progress file 扛住压缩——压缩后从文件恢复，不从记忆恢复；
- **不要把 `end_turn` 等同于任务完成**：只含文本的回合可能只是进度汇报，必须按门禁条件判定完成，并限制自动续跑次数（本 skill 用"每层最多 3 次 + 三振出局"）。

### 纪律 5：上下文按指针供给，不按载荷堆砌

- SKILL.md 是入口索引，不是百科全书——详细内容放 references，按需加载；
- 工具返回短而相关的答案（搜索脚本静默即通过，失败才输出）；
- **新鲜度是一等特性**：过时的上下文不会安静待着，它会主动误导。每次回写后必须刷新受影响的文档，不要让旧版本留在上下文里。

## 三、工具能力矩阵（本机实证，2026-12-02）

| 能力 | 命令 | 本机状态 | 证据强度 |
|---|---|---|---|
| Swift 版本 | `swift --version` | Swift 6.4.2 / Xcode 27.2 可用 | — |
| SPM 构建 | `swift build --disable-sandbox` | 必须加 `--disable-sandbox`，否则 sandbox_apply 失败 | auto |
| XCTest | `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --disable-sandbox` | 必须指向 Xcode，CLT 下 XCTest 无法解析 | auto |
| iOS 模拟器 | `xcrun simctl list devices available` | **可用 11 台**（iPhone 18 Pro / iPhone 17 / iPad Pro 等） | auto，UI 走查可做 |
| 符号引用 | LSP find-references / `grep -rn "\.renew("` | 可用，但只覆盖符号，覆盖不到字符串耦合 | auto（有限） |
| 字符串耦合 | `grep -rn "billing.didRenew" Sources/` | 可用，实证发现通知名跨 2 文件、UserDefaults key 跨 2 处 | auto |
| 隐式遵循者 | `grep -rn ": PaymentHandling\|extension.*PaymentHandling"` | 可用，实证发现第三个遵循藏在 extension 里 | auto |
| `rg` 搜索工具 | `which rg` | **不可用** — 勘察证据里写 rg 命令实际跑不了 | 改用 grep |

**关键推论**：能力矩阵必须先探实测再写，不能凭印象。本机模拟器可用，UI 走查类 GWT 可以保留；但 `rg` 不可用意味着"勘察证据写 `rg` 命令"在本机直接失败——`verify_evidence.py` 重跑搜索时按符号子串匹配兜底，但写文档的人应老实用 `grep`。这是 CHARTER 阶段就该对齐的工具事实。

## 四、把这些纪律接入流程

| 纪律 | 落在哪个阶段 | 执行者 | 脚本/工件 |
|---|---|---|---|
| 提案/批准分离 | 回写后、重新 loop 前 | 闸门（非 AI） | `replay_gate.py` |
| 评结果不评路径 | 全流程 | 主 Agent | `verify_evidence.py`（只看事实） |
| pass^k | 理解比对、A/B/C 审查 | Perspective/Reviewer 角色 | `convergence.md` 记录重复采样 |
| 状态外置 | 全流程 | 主 Agent | `.ai-workflow/state.json`（只经 `loopctl.py` 改） |
| 指针供给 | 读文档时 | 所有角色 | SKILL.md 索引 + 按需 read references |

## 五、诚实的边界

- 这套机制能证明"文档说的事实成立、受保护行为没被弄坏、审查结果可复现"；**证明不了"干系人需求就是你心里想的那件事"**——那仍需 L0 只读 + 分叉消解不了时找你。
- `verify_evidence.py` 的命中数判定用数量级阈值（3 倍），因为"调用方 3 处"的口径本身有歧义（含不含测试、含不含定义）。它专抓"声称 0 实际大量""声称大量实际 0""差异超 3 倍"的造假，不追求精确计数——精确口径应由 GWT 的证据钩子绑定。
- 工具能力矩阵是本机快照，换机器/换 Xcode 版本必须重跑探针，不能照抄。
- 重放闸门只保护"写进基线日志的 case"。没被测试覆盖的老行为依然会漏——这仍是人类专家审阅用例清单的价值所在。
