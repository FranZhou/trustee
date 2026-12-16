# 变更维度：视觉 / 交互 / 领域 / 数据 / 接口 的分类与分维度验收

## 为什么必须先分类

"改一下这个功能"是最危险的输入。四类改动的**验收条件、证据类型、回归风险完全不同**，混在一起验收等于用逻辑测试证明视觉还原——必然漏验收。对标来源：Spec Kit / Kiro 的需求分类条目（FR/NFR/CON）、业界变更影响分析实践（变更分类 × 影响维度矩阵）、任务分类治理（database change / interface change 等按"最强风险控制"归类）。

**判定时机：SPEC 阶段给每条 RS-xx 打维度标签；SURVEY 阶段验证标签与代码现状一致。**

## 五个维度

| 维度 | 信号 | 典型改动 | 验收条件形态 | 主证据类型 | 最大风险 |
|---|---|---|---|---|---|
| **D-VISUAL** 视觉呈现 | 设计稿/标注/视觉规格变更；不改行为 | 色值、间距、字体、圆角、布局、暗黑模式、多尺寸适配 | 对照设计稿标注逐项核对（走查清单）；可断言的部分落 snapshot | manual / review / snapshot（有限 auto） | 主观判断代替标注——必须逐项量化（px/pt/色值） |
| **D-DATA** 数据与持久化 | schema、存储、迁移、存量数据 | 表结构、字段增删、偏好与配置存储的 key（UserDefaults / SharedPreferences / localStorage / 环境变量）、数据库 schema、缓存格式、数据回填 | 迁移测试（旧数据可读、迁移幂等、失败可回滚）+ 存量兼容 AC | auto（迁移测试）+ review | 只测新数据不测存量——**旧版本数据升级路径必须测** |
| **D-DOMAIN** 领域逻辑 | 业务规则、计算、状态流转、接口语义 | 判重规则、金额计算、状态机、错误码、阈值 | EARS/GWT 逐条 + 失败样例；不变量可用属性测试 | auto（单元/属性测试） | 边界与失败路径遗漏——靠失败样例表兜底 |
| **D-INTERFACE** 程序化接口 | 命令行 / HTTP / 库 API 的对外行为与错误契约 | 参数解析与校验、退出码、stderr/错误体、状态码、返回结构、向后兼容的字段 | 每个错误输入一条 AC（退出码 + 错误内容断言），外加兼容性 AC（旧输入仍可读） | auto（进程级或请求级断言） | 把 CLI 当 UI 标 D-INTERACTION，然后被迫伪造走查证据——接口的正确性完全可由机器判定 |
| **D-INTERACTION** 交互行为 | 页面结构、交互流程、状态呈现 | 新页面、导航、加载/空/错误态、键盘、toast、动效 | 状态全覆盖 AC（加载/空/错误/成功四态）+ 可自动化部分落 UI 测试 | UI 测试（有限 auto）+ manual 走查 | 只测主路径不测异常态；快照测试脆弱——只锁关键状态 |

## 横切标签（不是第五维）

五个维度回答"动了什么对象"，横切标签回答"还附带什么风险"。标签不改维度，但会追加验收要求：

| 标签 | 何时打 | 追加的硬要求 |
|---|---|---|
| `X-INTERFACE` | 跨端/跨模块契约、序列化格式、breaking change | 兼容 AC（旧调用方不破）+ 触发影响半径 R2 + `REG-xx` |
| `X-NFR` | 性能、安全、无障碍、功耗、包体积 | 可量化阈值（数字 + 单位），否则按模糊词拦截 |

**为什么不做第五维**：维度是互斥的变更对象分类，NFR 可以与任意维度叠加（一次视觉改动也可能有性能预算）。做成维度会逼 AI 二选一，反而漏验收。

## 边界裁决（消除维度间歧义）

1. **动效**：有触发条件/状态依赖 → `D-INTERACTION`；纯外观规格（时长/曲线/透明度）→ `D-VISUAL`；两者都有 → 拆两条 AC，各自配证据。
2. **文案**：只改字不改版式 → `D-VISUAL`；文案随状态分支变化 → `D-INTERACTION`。
3. **接口契约**：维度按承载层判定（服务端语义 → `D-DOMAIN`，本地存储格式 → `D-DATA`，对外进程/网络约定的形态 → `D-INTERFACE`），并加 `X-INTERFACE`。
4. **性能优化**：改的是算法 → `D-DOMAIN`；改的是渲染/布局 → `D-VISUAL`（并加 `X-NFR`）；只调缓存策略 → `D-DATA`。
5. **拆不开的多维**：按最高风险维度验收，风险序 `D-DATA > D-INTERFACE > D-DOMAIN > D-INTERACTION > D-VISUAL`，并在 AC 里注明"多维合并，按 X 验收"。



## 分维度验收条件模板（写进 RS-xx 的 AC）

### D-VISUAL 的 AC 必须包含
```
- 维度：D-VISUAL
- AC：When 渲染 {组件}，the system shall 与设计稿 v{x} 标注一致：
      {色值 #XXXXXX / 间距 {n}pt / 字号 {n}pt / 圆角 {n}pt}
- 适配：When 处于 {暗黑模式 / 小屏 SE / 大字号辅助功能}，the system shall {具体行为}
- 走查：设计走查清单逐项签字（manual/review）；snapshot 锁定关键状态
```
**禁止**："还原设计稿" "视觉统一" 这类不可判定的写法。

### D-DATA 的 AC 必须包含
```
- 维度：D-DATA
- AC：When 旧版本 v{n-1} 的 {存量数据结构} 存在，the system shall 升级后可读且字段值不变
- 迁移：When 迁移执行，the system shall 幂等（重复执行结果一致）且失败时回滚到迁移前状态
- 回填：When 历史记录缺失新字段，the system shall {默认值/回填规则}
- 查询范围：When 新字段参与筛选，the system shall {谁能查到谁}；确认不受影响就明写「不影响查询范围」
- REG：存量数据可读性回归不变式（auto/review 证据，self 不计）
```

### D-DOMAIN 的 AC 必须包含
```
- 维度：D-DOMAIN
- AC：When {触发}，the system shall {可观测结果}（EARS/GWT 逐条）
- 失败：If {异常/超时/重复/并发}，then the system shall {失败行为}
- 不变量：任一操作序列后 {不变量} 成立（可选，属性测试）
- 证据：单元/属性测试（auto）
```

### D-INTERFACE 的 AC 必须包含

```
- 维度：D-INTERFACE
- AC：When 传入 <非法输入>，the system shall 以非零退出码失败，并在 stderr 给出可读原因
- 边界：If <旧格式输入>，then 行为与改动前一致（向后兼容）
- 证据：进程级断言（退出码 + stderr 匹配）+ 兼容性用例
```

**D-INTERFACE 与 D-INTERACTION 的分界**：人会"看"的是 D-INTERACTION（需要走查 / snapshot），
机器能"断言"的是 D-INTERFACE（退出码 / 状态码 / 返回体）。同一件事不要既标 UI 又标接口——
标错方向的代价是证据要么伪造，要么永远缺。

### D-INTERACTION 的 AC 必须包含
```
- 维度：D-INTERACTION
- 四态：When {加载中/空数据/失败/成功}，the system shall 分别呈现 {具体状态描述}
- 交互：When {用户操作}，the system shall {导航/反馈行为}
- 证据：UI 测试锁定关键状态 + 人工走查记录（manual）；纯视觉细节归 D-VISUAL
```

## 组合与拆条规则

1. **一条 RS 可含多维，但每维必须有自己的 AC 与证据**——写 `维度：D-DOMAIN + D-DATA` 时，D-DATA 的迁移 AC 一条都不能少。
2. **多维信号强 → 拆条**（对标 devflow 的 Change Type 拆条规则）：拆不了的按**最高风险维度**验收（风险序：D-DATA > D-INTERFACE > D-DOMAIN > D-INTERACTION > D-VISUAL）。数据迁移支持新功能，仍按 D-DATA 的全套验收。
3. **碰了存量但标"新增"是维度阶段最危险的伪装**——对标 SDD 实践中"改旧行为却标 new 会让回归风险消失在评审视野"。SURVEY 的 C-xx 变更分类必须与维度标签互相印证：标 D-DATA 却在 reality-audit 里没有任何存量数据勘察 → 拦截。
4. **维度决定证据类型，证据类型决定强度要求**：D-VISUAL/D-INTERACTION 的主证据是 manual/review，纯 auto 不足以证明视觉还原；D-DATA 的 REG 只接受 auto/review。

## 机器可检查的部分

- `check_spec.py`（机械近似，不是判据本身）：每条 RS-xx 必须有维度标签；含 D-DATA 的条目必须回答迁移 / 存量兼容并表态**查询范围**（脚本用词表与「查询范围」类关键词近似检查；只写「字段能存能读」不算——加 `groupIds` 那次就是这么漏掉过滤逻辑的）；含 D-VISUAL/D-INTERACTION 的条目 AC 不得只写 auto 证据；`X-NFR` 必须有数字+单位，`X-INTERFACE` 必须有兼容 AC 或 `REG-xx`；正文出现性能/无障碍信号却无量化阈值同样拦截。**报错时先判断该维度的问题是否真的答了；只是词表没认出时按方法论补清楚表述或调整检查器，不要为过检堆关键词。**
- `check_units.py`：验收契约的维度标签必须是五个合法值之一；D-VISUAL/D-INTERACTION 的 GWT 证据钩子必须含 走查/snapshot/截图/UI 测试类；D-DATA 的 GWT 必须有存量/迁移样例。
- `rollup_coverage.py`：维度维度目前不做加权聚合——它是验收质量的约束，不是完成度分母。

## 与 SURVEY 的联动

| 维度 | SURVEY 必须勘察的现状 |
|---|---|
| D-VISUAL | 现有设计系统组件/DesignSystem 包、可复用的样式定义 |
| D-DATA | 存量数据 schema 版本、迁移工具链、旧版本数据样本 |
| D-DOMAIN | 既有调用方与错误语义（衔接六层影响半径 R1/R2） |
| D-INTERACTION | 现有页面结构、导航容器、既有交互模式 |

维度标签与 reality-audit 的 C-xx 勘察证据不符时（例如标了 D-DATA 却没有存量数据勘察），`check_reality.py` / `verify_evidence.py` 的既有检查会拦截——不要绕过，补勘察。
