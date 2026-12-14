# EVIDENCE — {FEATURE_NAME}

- 关联规格：spec.md（G1 通过）
- 验证者：{独立 Reviewer / Verifier 标识}
- 验证环境：{OS / 运行时版本 / 设备或容器 / 模型版本}
- 基线日志：`baseline_tests.txt`（{N} 个 case，{SURVEY 阶段导出时间}）
- 当前日志：`current_tests.txt`
- 生成时间：{timestamp}

> 可复现命令一律从 `AGENTS.md` 的命令契约抄，不要在这里新写一条——两处会漂移。

## 逐条验收证据

| 需求 ID | 验收标准摘要 | 证据 | 结果 | 可复现命令（槽位） |
|---|---|---|---|---|
| RS-01 | {摘要} | {测试输出摘录 / 走查产物路径} | PASS / FAIL | `{test} + --filter ...` |
| RS-02 | {摘要} | {属性测试结果} | PASS / FAIL | `{test-log}` |

证据类型必须与验收维度匹配（`references/L1/change-dimensions.md`）：逻辑/数据类要 `auto`；视觉/交互类要 `manual` 或 `review` 的产物路径。写"已验证"而不给产物路径，等同于 `self`。

依赖还没到位、这一轮证明不了的，结果列写 `BLOCKED: 依赖 <端> 的 <契约> 未就绪`，并在「残余风险」里逐条登记（依赖什么、就绪后补验哪一条）。**不要写 `self`**：它权重为 0 也照样被拒，只会让这一轮空转。端名必须出在 `spec.md` 的交付边界端表里、且不是本端自己；整包不能只有 `BLOCKED`——一条都没验，那不是"部分未验证"，是没做。

## 改动边界

> 逐片填，每完成一片（DS-xx）就补一行——不是全做完再回忆。
> **工程文件与生成物必须单列**：pod install、IDE、代码生成器会整块重写它们，无关行
> 全落在那里，而评审只看源码。列了文件就要一句"为什么它必须进这次提交"，
> 「IDE 自动更新了」不算理由——那是它为什么变了，不是它为什么要提交。
> 「本片自检」写这一片的 build 与 test：逐片跑一次，才查得出是哪一片引入的编译问题。
> **这张表会和 `changed.txt` 对账**：IMPLEMENT 出口由 loopctl 用 git 现算改动清单，
> VERIFY 时逐个比对——改了没申报（夹带）、申报了没改（谎报）都会被拒。所以源码列要
> 覆盖到**所有**改动文件，测试文件也算；路径用反引号包住，否则脚本读不到。
>
> **清单生不出来时**（项目不在 git 工作区）：在这一节写一句
> `- 改动清单：不可用（{为什么}）`。这不是走过场——它把「本轮『夹带』这条判据不存在」
> 写成一个必须被人看见的事实；不写就是拒。

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `{path/to/source.swift}`（新增 / 改） | 无 | 无 | build PASS；test {12/12} |
| DS-02 | `{path/to/other.swift}`（改） | `{Podfile.lock}`（{新增 Alamofire 依赖，本次必须随提交}） | 无 | build PASS；test {12/12} |

- 越界：无（有则写文件与理由，并回写 L2）
- 夹带：无（顺手重构 / 调试代码 / 无关格式化）

## 失败样例验证

- 样例 1：{应被判失败的样例} → 实际结果：{按预期失败 / 未失败（问题）}
- 样例 2：...

## 必要检查（对应命令契约五个槽位）

> build 与 test 是两件事：**test 跑的是产物，build 跑的是能不能产出产物**。
> 单测全绿而工程编译不过，是这里最常见的漏网情形（增量缓存命中旧目标、
> 测试 target 不含出错模块）。所以 build 写 PASS 就必须有 `build.txt` + 来源戳，
> 由 `loopctl.py gate VERIFY pass --run-checks` 一起产出；没有可跑的 build 也要
> 写「未配置：<理由>」——沉默等于没人想过这件事。

- [ ] build：PASS（`{命令}`），证据 `build.txt` + `build.txt.meta.json`；相对 `build-baseline.txt` 新增告警 0 条（总数 {N} 条）
  - 没有编译步骤的项目写：未配置：{为什么没有可跑的 build，如「纯 Python 脚本，无编译」}
- [ ] test：{N} passed, 0 failed
- [ ] test-log：`baseline_tests.txt` 与 `current_tests.txt` 均已产出，闸门可解析
- [ ] lint：PASS（`{命令}`）或「不新增：0 条」，证据 `lint.txt` + `lint.txt.meta.json`（与 `lint-baseline.txt` 比新增）
  - 存量本来就有告警时写：不新增：{N} 条（基线 {M} 条），证据 `lint.txt` + 来源戳
  - 没有 lint 的项目写：未配置：{为什么没有，如「纯脚本仓库，只跑 unittest」}
- [ ] coverage：{数值} / 未配置：{理由}（缺省时完成度只用追溯反推）

## 回归裁决

- 命令：`replay_gate.py baseline_tests.txt current_tests.txt`（必要时 `--protected`）
- 结果：{通过，受保护行为 N 项无回归 / 否决，列出被弄坏的 case}
- 若有基线通过、当前被跳过的 case：{逐条列出并说明，跳过不算通过}

## 边界与红线

- [ ] 未触碰受保护边界（密钥 / 生产配置 / CI）
- [ ] diff 与 workorders.md 声明的改动边界一致

## 残余风险

- {未能验证的运行时项，及原因；平台能力缺失导致的缺口必须写在这里，不能留空}

## 门禁

- [ ] `check_evidence.py` 通过
- [ ] 每条验收有对应证据（或 `BLOCKED` 且已登记进「残余风险」），证据强度与维度匹配
- [ ] 无 P0/P1 未解决
- [ ] G3 放行：`loopctl.py gate VERIFY pass --artifact evidence.md --artifact review.md --artifact convergence.md --artifact backcheck.md`
