# trustee · 托付

**把整件事托付给 AI，前提是它能交账。**

![selftest](https://img.shields.io/badge/gates-31%20checks-brightgreen) ![deps](https://img.shields.io/badge/deps-python%20stdlib%20only-blue) ![platform](https://img.shields.io/badge/platform-6%20adapters-lightgrey)

`trustee` 是给 AI 编码代理用的**开发方法论 skill**：它规定"需求如何逐层下沉、每层凭什么算完成、谁来裁决"。

## 为什么叫 trustee

受托人（trustee）只有两个义务：**把事办成**，**向你交账**。

- **办成**：五层工件把需求打到 AI 不必自行发明的深度——发明量就是幻觉量。
- **交账**：门禁不验"你有没有做完"，只验"你的说法能不能被机器复核"。

它不教模型写代码，也不管你的文档长什么样；它规定的是**把整件事交出去时，双方各欠对方什么**。

## 它解决什么

三个结构性问题，都不是"模型不够聪明"造成的：

| 问题               | 表现                       | 根因               |
| ---------------- | ------------------------ | ---------------- |
| **需求在传递中衰减**     | 一句话需求 → spec → 代码，每一跳都在漏 | 没有一层为"下游不用再拍板"负责 |
| **写代码与验代码是同一角色** | AI 说"做完了"，一跑就错           | 自证式验证，没有外部锚点     |
| **返工混成一锅**       | 同一类问题反复出现                | 打补丁而不归桶，错误没有沉淀   |

## 与 SDD（Spec Kit / Kiro）的差别

SDD 的 spec/plan 停在"人能做决策"的粒度。AI 拿到之后仍要自己发明接口签名、边界条件、失败行为、测试断言、回归边界——**发明量就是幻觉量**。

|       | SDD                 | trustee                       |
| ----- | ------------------- | ----------------------------- |
| 工件粒度  | spec / plan / tasks | 五层，逐层消解一类不确定性                 |
| 状态    | 留在对话里，换会话即丢         | 外置到 `.ai-workflow/state.json` |
| 门禁    | 人点确认                | 脚本裁决，pass 才准推进                |
| 完成判定  | 任务勾完                | 三重闭合：需求 + 行为 + 现状             |
| 证据可信度 | 自报                  | 回译核对 + 变异存活 + 重放闸门            |

## 五层模型

```
L0 干系人需求 RQ   谁要什么、为什么          ← 只读锚（意图）
L1 需求规格   RS   解释需求 + 边界 + 约束     ← 可验证，不写方案
L2 实施设计   DS   怎么拆、接口、改动边界      ← 不留"待定"
L3 验收契约   AC   怎么证明做对了 + 失败样例   ← 不写"功能正常"
L4 实现证据   EV   代码 + 测试 + 可复核记录    ← 不能改判据迁就实现

另有第二只读锚：代码现状（AS-IS）。SURVEY 阶段勘察基线、影响半径、回归不变式 REG。
```

每层交出前必须能回答"下游还有几件事得自己拍板"，答案必须是**零**。

## 安装

零第三方依赖，只要 Python ≥ 3.8。脚本全部带 `from __future__ import annotations`，所以 3.8 的老机器也能跑；不存在"必须某个特定解释器"的绑定。

```bash
git clone https://github.com/FranZhou/trustee.git
cd trustee
./install.sh
```

安装脚本做四件事，顺序不能换：**探测解释器**（`python3.13` → … → `python`，取第一个 ≥ 3.8 的）→ **复制到临时目录** → **在临时目录跑一遍 selftest** → **通过后才原子替换目标**。自检不过就放弃安装，你原有的那份不会被改坏。

| 用途 | 命令 |
|---|---|
| 用户级（默认 `~/.workbuddy/skills/trustee`） | `./install.sh` |
| 团队共享，随仓库提交 | `./install.sh --project` |
| Claude Code | `./install.sh --claude` |
| 指定解释器 | `./install.sh --python /usr/local/bin/python3` |
| 顺带装 Vale（散文检查，可选） | `./install.sh --with-tools` |
| 卸载 | `./install.sh --uninstall` |

覆盖已有安装要加 `--force`，且目标必须含 `SKILL.md`——否则脚本拒绝执行。**带 `rm -rf` 的脚本不该有"猜一下也行"的余地。**

## 一句话启动

装好之后，你只需要说这一句：

> 把 `docs/requirements/renewal.md` 按 trustee 跑完，只动 Billing 模块，验收看 `swift test --filter RenewalTests`，别碰发票流程。

四个成分：**原文路径 + 范围 + 验收口径 + 禁区**。AI 读完原文会把 `assets/intake.template.md` 填到能跑的程度（这张表是给它填的，不是给你填的），然后：

```bash
python3 scripts/kickoff.py intake.md
```

- **缺必答项** → exit 1，**一个文件都不写**，只回你"缺什么、为什么必答、其余项默认是什么"
- **齐备** → 生成 `charter.md` + `.ai-workflow/state.json` + `kickoff-report.md`

`kickoff-report.md` 第一节是「我读到了什么」，扫十秒就能看出理解有没有错；第三节写明它会在什么时候打断你——只有四类：意图冲突、业务取舍、连败 3 次、越授权红线。

必答项只有四个，恰好是代码库里读不出来的：**需求原文、目标、不做清单、验收口径**。范围、约束、已知现状、授权红线都有保守默认值，由 SURVEY 勘察补。所以人答四题，AI 干剩下的——**一句话能成立不是门禁调松了，是人该答的题被压到四道**。

协议全文、断点续跑、三种跑不动的情况：`references/one-shot.md`。

## 手动启动

不想用一句话入口时，也可以直接接管状态机：

```bash
# 1. 在项目里初始化 loop 状态
python3 .trustee/scripts/loopctl.py init membership-renewal

# 2. 任何新会话的第一句：我该做什么
python3 .trustee/scripts/loopctl.py next

# 3. 按 next 的指引产出工件，跑门禁
python3 .trustee/scripts/check_spec.py spec.md
python3 .trustee/scripts/loopctl.py gate SPEC pass

# 4. 门禁过了才推进
python3 .trustee/scripts/loopctl.py enter SURVEY
```

产物落盘在项目内：

```
.ai-workflow/state.json     # 流程状态（只经 loopctl 改）
intake.md                   # 一句话启动的条件表（AI 填）
charter.md                  # CHARTER：目标/不做清单/授权红线/约束登记
kickoff-report.md           # 给人看：读到了什么、何时打断你
spec.md                     # L1
reality-audit.md            # SURVEY
workorders.md / gwt.md      # L2 / L3
traceability.md             # 五层追溯
evidence.md / review.md / convergence.md
```

## 验证

trustee 对自己的门禁也做回归测试——**一个永远放行的门禁，比没有门禁更危险**：

```bash
python3 scripts/selftest.py
```

```
CASE                    CHECK                                    WANT  RESULT
golden                  check_spec.py spec.md                    0     PASS(放行)
...
neg-l1-leak             check_granularity.py spec.md             1     PASS(拦截)
neg-predated            rollup_coverage.py traceability.md       1     PASS(拦截)
------------------------------------------------------------------
17 checks, 0 unexpected
```

`selftest/cases/golden/` 是一套填好的完整工件，可直接复制改造；`neg-*` 是每类拦截的反例。

发布前再跑一次身份自检：

```bash
python3 scripts/check_release.py
```

## 目录结构

```
SKILL.md                  # 技能入口（何时用、原则、状态机、脚本索引）
install.sh                # 安装程序（探测解释器 / 自检后原子替换）
references/               # 方法论正文，按需加载
  one-shot.md             # 一句话启动协议（先读这篇）
  naming-system.md        # 术语与职责的唯一权威
  granularity-ladder.md   # 为什么分层、沉到多细、28 项必答
  loop-controller.md      # 状态外置与断点续跑
  harness-discipline.md   # 凭什么相信门禁的结论
  ...
assets/                   # 可复制模板（含 intake）+ Vale 中文规则集
scripts/                  # 15 个脚本：门禁 + 状态机 + 启动器 + 自检（纯标准库）
selftest/                 # 门禁自身的回归矩阵
```

## 十条原则（摘要）

1. 规格是唯一事实来源，且必须可验证
2. 写的人与验的人分离
3. 返工归桶回流，不在对话里打补丁
4. 完成度可反推，分母用上层节点总数
5. 验证左移，人只在异常时做选择题
6. loop 不得用自己的输出当验证基准
7. 每层是上一层的解释与补充，新增必须回写
8. 完成必须三重闭合：需求 + 行为 + 现状
9. 文档声称的事实必须回译核对
10. 提案权与批准权分离

## 平台适配

方法论平台无关，构建命令与隐性耦合在适配包里。已实现六个：`ios` / `android` / `web-js` / `python` / `go` / `rust`（iOS 为本机实测，其余四包首次使用须用 `toolchain-probe.py` 校准）。

验收命令由探测得出、不由人告知：`detect_platform.py` 定平台 → `toolchain-probe.py` 输出 build / test / **test-log** / lint / coverage 五槽位可执行命令 → 直接写进项目 `AGENTS.md`。规范见 `references/command-contract.md`。审批闸门 `replay_gate.py` 支持八种测试日志格式，认不出时明确报错而非静默放行。

## 贡献

改动请遵守仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。CHANGELOG 记录动机 → 改动 → 验证证据。

## License

MIT
