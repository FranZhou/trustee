# DONE 操作卡：交付后的可选独立验收（必读）

> 交付在 `gate VERIFY pass` 收口那一刻已经完成。这一步**不阻塞交付**：启动时用户已选过
> 「DONE 后要不要让未参与实现的独立 subagent 再做一次工作验收」（`policy.acceptance` = `yes` / `no`）。
> 它不是第七道门禁，不改交付结论——它把「要不要复验」变成一条有记录的显式选择。
> 独立验收者的角色卡见 `references/roles/acceptor.md`（必读/禁读、工具权限与输出契约以卡为准）。

## 什么时候用

- **启动时选了 `yes`**：交付后由独立 subagent 按下面三步做，做完 `loopctl.py accept --artifact …` 登记。
- **启动时选了 `no`（或未选）**：收口时直接记为跳过（`slots["acceptance.md"].result=skipped`），不用再做什么；
  想补做仍可随时按下面三步做并 `accept --artifact`。运行中改主意：`loopctl.py mode --acceptance yes|no`。
- **单 agent 模式（`mode=single`）同样适用**：主 agent 全程一个人跑完，这份验收由另起的
  subagent 承担，它才是这一步唯一的独立上下文；它如实声明 `独立 — 载体：…`（与 `mode` 无关）。
- **验收者不能是**：参与实现、写 `evidence.md` / `review.md` / `backcheck.md` 的那几个上下文。
  它只读用户口径、原文与交付物，自己新跑命令；不看实现者推理，不照抄 `evidence.md` 的自评。

## 三步

1. 起一个独立 subagent，按 `assets/VERIFY/acceptance.template.md` 写 `.trustee/DONE/acceptance.md`：
   - `## 验收依据`：对照 `charter.md` 的验收口径（`ACC-xx`）与 `spec.md` / `gwt.md` 的 `AC-xx`、`raw.md`；
   - `## 逐条验收`：表 `| 验收项 | 来源 | 验收方式 | 结果 | 证据 |`，结果只认 `PASS` / `FAIL` / `未验证`；
   - `## 独立执行`：本次自己新跑的命令与结果（没跑写 `- 未执行：<理由>`，此时不能下「通过」）；
   - `## 发现`：`- 无 — <理由>` 或逐条 `- [P0|P1|P2|P3] 位置 — 现象 — 影响（处置建议）`；发现与未验证项是下一轮演进的候选（`loopctl.py evolve "<方向>" --from .trustee/DONE/acceptance.md:<锚点>`）；
   - `## 结论`：`- 结论：通过 | 有保留 | 不通过` + `- 理由：…`。
2. 预检：`python3 scripts/VERIFY/check_acceptance.py .trustee/DONE/acceptance.md`
   （通过静默；被拒逐条列出）。记录头部写 `- 独立性：独立 — 载体：<subagent 标识>`。
3. 登记：`loopctl.py accept --artifact .trustee/DONE/acceptance.md`
   - `通过` / `有保留`：记进 state（`acceptance`，带 artifact 与 sha，封印保护）；
     `有保留` 时交付说明必须如实写出未验证项与保留理由；
   - `不通过`：照样登记（这是真发现），随后按发现开回退重跑：
     `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '验收不通过的根因与归桶'`
     —— 返工会作废 VERIFY 及下游放行，也会清掉这条旧验收记录，重跑后重新验收或跳过。

不做就显式跳过：`loopctl.py accept --skip --note "用户选择跳过"`（不落 `acceptance.md`；启动时已选 `no` 的通常在收口时就已自动记为跳过）。

## 裁决什么、不裁决什么

`check_acceptance.py` 只判记录能不能登记，不判验得准不准：

- 核对独立性声明格式（缺失 / 非法阻断；降级放行并提醒）；
- 五个小节齐全，占位符未填；
- 逐条验收表表头完整、至少一行、结果合法、证据非占位；
- 独立执行写了反引号命令，或显式写「未执行」；
- 发现条目格式合法（`- 无 — 理由` 或 `- [P0..P3] …`）；
- 结论与表 / 发现自洽：通过不能带 FAIL / 未验证 / P0 / P1；有保留必须给出保留项；
  不通过必须指出 FAIL 行或 P0。

## 与主流程的关系

- 不改变状态机主线：`CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE`。
- 验收记录登记后又被改动会被标「失效」（`status` / `view` / `next` 都看得到 `sha` 比对）。
- 需要重新交付时：按归桶 `rework <SPEC|SURVEY|DESIGN|IMPLEMENT>` 即可从 DONE 回到回退回合；返工后原验收记录作废。
- 验收记录是**交付后**的复核，不替代 VERIFY 的四份产物（`evidence.md` / `review.md` /
  `convergence.md` / `backcheck.md`）——那才是交付前的门禁。
