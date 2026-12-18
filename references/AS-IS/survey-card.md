# SURVEY 操作卡（必读）

> 这是 SURVEY 阶段的**操作卡**：照它写出能过门禁的 `reality-audit.md` 与逐仓基线日志。
> 理由、平台形态示例、四个失败模式与完整判据见按需文档 `references/AS-IS/codebase-reality.md`。

## 产出两件

| 文件 | 落点（模板） | 谁裁决 |
|---|---|---|
| `reality-audit.md` | `.trustee/AS-IS/SURVEY/reality-audit.md`（`assets/AS-IS/reality-audit.template.md`） | `check_reality.py`（格式）+ `verify_evidence.py`（事实回译） |
| 基线日志（逐仓） | `baseline_tests.txt`（多仓 `baseline_tests.<仓>.txt`） | `runtests.py` 生成，带来源戳 |

记门禁：`loopctl.py gate SURVEY pass --artifact .trustee/AS-IS/SURVEY/reality-audit.md --run-checks`（`--run-checks` 逐仓跑 build/lint/test 并写基线日志与来源戳；拿不准先 `--dry-run`）。

## 五步法

1. **基线快照**（改动之前，先做）——`## 基线快照` 节必填：

   ```
   - 分支 / commit：<hash>     ← 无版本管理项目写：基线快照（自动建 snap-… 文件快照）
   - 全量测试命令：{来自命令契约的命令，不得写「跑测试」}
   - 基线日志：baseline_tests.txt（N 个 case）    ← 多仓：baseline_tests.server.txt（N 个 case）、baseline_tests.app.txt（M 个 case）
   - 基线结果：N passed, 0 failed（多仓写各仓之和）
   - 基线构建：PASS / FAIL
   - 环境指纹：运行时/包管理器版本、关键工具、锁文件是否在基线内
   - 非功能基线（有 X-NFR 时）：当前指标值 + 测量命令 + 负载/数据规模
   - 已知 flaky 用例：{清单，无则写「无」}
   ```
   N 的口径只有一个：日志里**可执行且已通过**的用例条数（skipped / xfailed / todo 不计）。

2. **现状盘点**（只读，带证据）——每次判断留「搜索命令 + 命中位置 `文件:行号` + 判定」；
   八类符号耦合 + 五类跨进程耦合逐类搜过（不写清单不许下结论；搜不到也要写依据）。
   大仓（几万文件）优先用 `sources.md` 里已登记的 codegraph / LSP 等上下文能力缩小范围；快照只做基线对账，不是理解源码的手段。

3. **差距矩阵**——每个差距点归为**且仅归为** `复用` / `新增` / `调整`，用稳定 ID `C-xx` 逐个记录；
   **先证伪「复用」再判「新增」**：新增项没有搜索记录 = 未勘察，拒。

4. **影响半径**（只对 `调整` 强制）——逐层写 R1 直接调用方 / R2 协议·继承 / R3 状态·事件 /
   R4 数据 / R5 构建·接口 / R6 测试；每层写「无」也要给依据（如「grep 0 命中」），不能留空；
   有命中就必须落 REG 或引用已有测试。

5. **回归边界** → `gwt.md` 的 `REG-xx`（由 DESIGN 产出，这里登记名字与指向）。

## reality-audit.md —— 每个变更项一块 `## C-01 — {名}`

```
- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RQ-01 {需求侧的一句话}
- 现状侧：{文件:行号} {符号} — 现在能做什么、不能做什么
- 勘察证据：`{搜索命令}` 命中 N 处；LSP find-references `{符号}` 命中 M 处（保留命中清单）
- 变更分类：复用 / 新增 / 调整
- 判定依据：{为什么是这一类}
```

按分类必填（其余写「不适用（…项）」）：

| 分类 | 必填 | 判据 |
|---|---|---|
| `复用` | `- 复用位置：文件:行号` + 语义吻合理由 | 只写「复用 XX 模块」无位置 → 幻觉复用 |
| `新增` | `- 搜索记录：{搜过什么、结果为空或不符}`；涉及字段/数据模型/迁移/查询/过滤/权限范围时还要 `- 查询路径：…` | 无搜索记录 → 静默重复；「不存在」要靠搜索证明 |
| `调整` | `### 影响半径` 六层逐层依据 + `- 回归契约：REG-xx`（或既有测试引用） + `- 回归验证` | 空「无」或写「无依据 →」拒 |

`reality-audit.md` 还要有 `## 回归不变式清单`（列出 REG-xx 与对应 C-xx）与 `## 改动后核对` 节。

## 事实回译（`verify_evidence.py` 会逐项核对，写假数必被拦）

`gate SURVEY` 把文档声称的**文件存在性、行号、命中数、可见性、基线数字**回译到真实代码库：
- 写的 `文件:行号` 必须存在；写「命中 N 处」必须真的 N 处（命令、目录取自已确认的契约，不现编）；
- 基线数字必须与基线日志一致；
- 复核绑定基线快照（`--at` 自动传 `survey_base`：git 仓是 commit，无 git 项目是 `snap-…`）——写的是**改动前**的事实，别拿改后的代码去数。

## 多仓与无 git 项目

- 多仓：每个端仓各一条基线日志、各记一个基线（git 仓 commit / 非 git 项目 `snap-…`）；`--run-checks` 逐仓跑并写 `baseline_tests.<仓>.txt`；`reality-audit.md` 里逐个列出，基线结果写各仓之和；只交一个仓的日志记不了 pass。
- 无版本管理工具（hg / jj / svn / 普通目录）：分支/commit 写「基线快照」；`enter SURVEY` / `enter IMPLEMENT` 自动建 `snap-<12位>` 文件快照（`.trustee/.snapshots/`）；暂存区与上游祖先检查自动跳过；其余照常。

## 常见被拒 → 修法

| 报错 / 缺口 | 修法 |
|---|---|
| 缺「基线快照」节 / 字段空 | 按上面字段填全；命令从 `commands.md` 抄 |
| `C-xx` 缺 parent / 现状侧 / 勘察证据 / 变更分类 / 判定依据 | 逐条补齐；现状侧写 `文件:行号 + 符号` |
| `新增` 缺搜索记录 / 涉及字段缺查询路径 | 补搜索命令与结果；补查询路径（不确定写 `[NEEDS CONFIRMATION: …]` 升级） |
| `调整` 缺影响半径 / 某层空「无」 | 六层逐层写；「无」也要写依据短语 |
| `调整` 缺回归契约 | 在 `gwt.md` 建 `REG-xx` 并写回 `- 回归契约：REG-xx` |
| `verify_evidence` 报「勘察失实」 | 按核到的实际值改文档或补真实搜索证据（不要改期望） |
| 基线日志缺 / 0 个 case / 无来源戳 | 用 `--run-checks` 真跑；先补一条可跑的基线测试 |

## 按需再读（触发才读）

- `references/AS-IS/codebase-reality.md`：八类耦合与五类跨进程耦合的完整清单、R1–R6 各平台形态、特征测试、四个失败模式；
- `references/crosscut/layered-traceability.md`：要算完成度反推、质疑覆盖缺口时；
- `references/AS-IS/harness-discipline.md`：怀疑勘察证据本身不可信时。
