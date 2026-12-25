# SPEC — iOS 图片选择器（Swift Clean Architecture）

- 状态：G1-PENDING（变更重跑）
- 关联需求：RQ-01 ～ RQ-10
- 负责人：trustee agent

## 目标

按入口上限多选；两态集合与入口正确；显式确认才提交、结果只含标识；网格自适应；limited 入口生效；可取消；授权变化后刷新；确认后关闭；加载不请求授权。

## 链路分片（SL）

| ID | 链片 | 端/仓库 | 交付物 | 本轮状态 | 依据/代价 |
|---|---|---|---|---|---|
| SL-01 | 核心交付 | . | 需求全部可观察结果 | 本轮改动 | 本样例的改动都落在同一端内，不涉及跨端契约 |

## Contract Edge（CT）

- 无 Contract Edge：单端单链片，本需求没有跨片契约需要约定

## 端到端验收（E2E）

| ID | 用户可观察结果 | 涉及片/边 | 验证方式 | 覆盖 TF |
|---|---|---|---|---|
| E2E-01 | 用户完成 TF-01、TF-02 的全部可观察结果 | SL-01 | 端到端走查 + 自动化测试 | TF-01、TF-02 |

## 非目标（本次明确不做）

- 不实现上传、裁剪、网络请求，不处理视频与自定义相机
- 不做关闭动画与自定义转场

## 变更维度总览

维度与证据口径见 `.trustee/SPEC/traceability.md`；每条 AC 自带维度标签。

## 核心需求（User Story + Acceptance Criteria）

### RS-01 — authorized 下多选与入口上限
- 链片：SL-01

- 维度：D-DOMAIN；故事：按入口上限复用
- AC：When 权限 authorized 且上限 3，the system shall 展示全部图片并最多选 3 张
- 边界：超出拒绝、已选不变；未传上限用 9
- 证据：`test_authorized_all_assets` / `test_limit_from_entry`

### RS-02 — limited 下集合与两个入口
- 链片：SL-01

- 维度：D-INTERACTION；故事：只看可访问图片并管理范围
- AC：When 权限 limited，the system shall 展示可访问图片、顶部 banner、末尾修改 cell；四态有图/空/失败/转 authorized 为列表/空留入口/空记错/全列表无入口
- 交互：点 banner 跳设置，点修改 cell 进有限库管理
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 顶部 banner | 点击 | 跳转系统设置页 | 不可取消：系统页返回即回到选择器 | 跳转失败时停留并记录拒绝（BR-06） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 末尾修改 cell | 点击 | 进入有限库管理界面 | 不可取消：系统界面返回即回到选择器 | 无顶层视图时记拒绝且不崩溃（BR-15） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 图片格子 | 点击 | 切换选中态，不回调 | 再次点击取消该张选中 | 超出上限时拒绝，已选保持不变（BR-01） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 选择器弹窗 | 打开选择器 | 展示可访问图片与两个引导入口 | 点取消或下滑关闭，零回调 | 权限读取失败时给空列表并记错（BR-04） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`test_limited_visible_assets` / `test_limited_banner_and_cell` + 走查

### RS-03 — 选择结果只含标识
- 链片：SL-01

- 维度：D-DOMAIN；故事：拿到可消费标识
- AC：When 完成选择，the system shall 仅返回图片标识，不含数据或上传动作
- 边界：请求上传或裁剪时拒绝
- 证据：`test_result_contains_identifiers_only`

### RS-04 — 显式确认后才提交
- 链片：SL-01

- 维度：D-INTERACTION + X-INTERFACE；故事：先点选再确认，误点不交结果
- AC：When 点图只切选中态不回调；When 点确认一次性回调标识集合；四态未选/已选/成功/失败为禁用/允许/回调一次/记错
- 接口变更：`onConfirm` 更名且仅 Demo 调用，无外部消费者；字段兼容：无序列化变更；REG-04 保结果边界
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 图片格子 | 点击 | 切换选中态，不触发 `onConfirm` | 再次点击取消该张选中 | 超出上限时拒绝，已选不变（BR-01） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 确认按钮 | 点击 | 一次性回调标识集合 | 未选中时禁用，点击无动作 | 调用方未就绪时记错，不重复回调 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 已选计数 | 随选中更新 | 计数与确认按钮禁用态同步 | 不适用：只读展示，随弹窗关闭一起消失 | 不适用：无独立失败分支，由选中集合同源推导 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`testSelectionDoesNotSubmit` / `testConfirmRoutesIdentifiers`

### RS-05 — 自适应网格展示
- 链片：SL-01

- 维度：D-VISUAL；故事：一屏多张快速挑选
- AC：When 宽度<500pt / ≥500pt，the system shall 每行 4/5 张，间距 8pt，缩略图 72pt 正方形；四态有图/空/加载中/失败为网格/空网格留入口/占位方块/占位方块记错
- 证据：`testGridColumnsForWidth` + 走查对照标注

### RS-06 — limited 入口动作真实生效
- 链片：SL-01

- 维度：D-INTERACTION；故事：点入口真打开系统界面
- AC：When 加载后点 banner 调设置端口、点修改 cell 调有限库端口；四态成功/失败/无顶层视图/回落 authorized 为打开/记错保持/记错不崩/移除入口
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 顶部 banner | 点击 | 调用打开设置端口 | 不可取消：系统设置返回即回到选择器 | 端口失败时记错并保持选择器可用（BR-06） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 末尾修改 cell | 点击 | 调用打开有限库端口 | 不可取消：系统界面返回即回到选择器 | 无顶层视图时记拒绝且不崩溃（BR-15） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 图片格子 | 点击 | 切换选中态 | 再次点击取消该张 | 入口失败不影响选图，选择器保持可用 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`testEntriesSurviveReload` / `testPickerActionHandlerRoutesActions` + 走查

### RS-07 — 弹窗提供取消动作
- 链片：SL-01

- 维度：D-INTERACTION + X-INTERFACE；故事：误入直接退出不交标识
- AC：When 点取消，the system shall 关闭弹窗且不触发 `onConfirm`；四态未选/已选/确认后/取消后为可取消零回调/可取消零回调/不重复提交/终态不可再确认
- 接口变更：动作处理器增可选 `onCancel`，旧构造方无需改动；字段兼容：无序列化变更；REG-07 保确认路径
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 取消按钮 | 点击 | 关闭弹窗且不触发 `onConfirm` | 即离场：关闭后不可再操作 | 确认之后不再响应，此时弹窗已关 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 弹窗遮罩 | 下滑或点击外部 | 关闭弹窗且零回调 | 即离场：与取消按钮同路径 | 已关闭时不再响应 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 选中计数 | 随选中更新 | 与确认按钮禁用态同步 | 不适用：只读展示，随弹窗关闭消失 | 不适用：无独立失败分支 | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`testCancelClosesWithoutCallback` / `testCancelAfterSelectionNoExport`

### RS-08 — 授权范围变化后刷新
- 链片：SL-01

- 维度：D-INTERACTION；故事：改可访问图片后即见新集合
- AC：When 图片访问范围变化，the system shall 重新加载并反映新集合；四态增多/减少/清空/无变化为显示新图/移除旧格/空网格留入口/不重复刷新
- 边界：失效标识剔除，缩略图按 id 失效
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 图片格子 | 图库变化通知 | 按新集合重绘，失效标识被剔除 | 被剔除的格子同时从选中态移除 | 权限读取失败时保留原集合并记错（BR-18） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 顶部 banner | 权限变为 authorized | 入口消失，转为全量列表 | 不适用：入口随权限状态消失，无点击可取消 | 读取失败时保留入口并记错（BR-18） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 末尾修改 cell | 权限变为 authorized | 与 banner 同时消失 | 不适用：随权限状态消失，无点击可取消 | 读取失败时保留并记错（BR-18） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`testLibraryChangeReloadsAssets` / `testReloadDropsStaleSelection` + 走查

### RS-09 — 确认提交后关闭弹窗
- 链片：SL-01

- 维度：D-INTERACTION + X-INTERFACE；故事：确认后回调用方不滞留
- AC：When 确认提交成功，the system shall 回调标识集合并令 `dismissRequested` 为真，视图据此关闭；四态未选/已选/确认后/关闭后为禁用不关/可确认/回调一次置信号/终态不再提交
- 接口变更：新增只读状态 `dismissRequested`，`onConfirm` 签名不变；字段兼容：无序列化变更；REG-10 保取消路径
- 交互闭环：

| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 |
|---|---|---|---|---|---|
| 确认按钮 | 点击 | 回调集合且置 `dismissRequested` 为真 | 未选中时禁用，点击无动作 | 已关闭后再点不发生（BR-20） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 选择器弹窗 | 收到 `dismissRequested` | 关闭并回到调用方界面 | 用户先手动取消：同样关闭且零回调 | 已是终态时不重复提交（BR-21） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |
| 关闭信号 | 置为真 | 视图据此关闭一次 | 不适用：信号是单向的，不做复位 | 不适用：重复置真不改变结果（BR-21） | 推导 — 由 RS-01 的交互描述推出该控件（夹具） |

- 证据：`testConfirmRequestsDismiss` / `testConfirmDismissSignalOnce` + 走查

### RS-10 — 加载不主动请求授权
- 链片：SL-01

- 维度：D-DOMAIN + X-INTERFACE；故事：进入不触发多余授权提示
- AC：When 加载，the system shall 只读取当前权限状态并分流，不调用 `requestAuthorization`；边界未定时保持空列表不弹框、读取失败记错给空集合
- 接口变更：原 AC-01a 因 RQ-10 失效由 AC-10a 取代；`permissionRequester` 保留但不调用、签名不变；字段兼容：无序列化变更；REG-09 保集合
- 证据：`testLoadDoesNotRequestPermission` / `testNotDeterminedStaysEmpty`

## Flow Views

| 视角 | 用不用 | 落点 / 不用原因 |
|---|---|---|
| User Journey Map（UJM） | 不用 | 核对过：夹具模拟的是流程结构校验，未改变旅程阶段、触点与入口，不画体验视图 |
| Task Flow（TF） | 用 | 见「## Task Flow」TF-01 |
| User Flow（UF） | 不用 | 核对过：夹具是单入口无权限/条件分支，合法路径就是 TF Happy Path |
| Screen Flow（SF） | 不用 | 核对过：夹具不涉及屏/浮层/状态的新增或跳转，无需 Screen Flow 节点表 |

## Task Flow

### TF-01 — authorized 下挑图并交付标识

- 覆盖：RS-01、RS-03、RS-04、RS-05、RS-07、RS-09、RS-10
- 来源：推导 — 由 RS-01、RS-03、RS-04、RS-05、RS-07、RS-09、RS-10 的 Acceptance Criteria 推出用户这一趟流程（夹具）
- 目标：用户从「想给业务方挑几张图」走到「调用方拿到了这几张图的标识」，中途反悔不留下任何结果
- 成功判据：调用方只收到标识集合且数量不超过入口上限；没点确认就退出时零回调；再次进入是全新选择态
- 流程：
  - 起点：用户在自己页面点「选图」入口，弹窗盖在当前界面之上，背景仍可见
  - 中段：网格里逐张点选，已选张数与上限实时可见；点满后其余格子不再响应；点已选格子取消该张
  - 终点：点确认，弹窗关闭，调用方拿到标识集合并刷新自己的界面
  - 中断：点取消或下滑关闭，弹窗消失且零回调；进程被杀后再进来是全新选择态
- Happy Path：
  | # | 阶段 | 用户动作 | 期望可观测状态 | 去向 |
  |---|---|---|---|---|
  | 1 | 起 | 点自己页面的「选图」入口 | 弹窗出现在当前界面之上，背景仍可见，网格按宽度显示 4 或 5 列 | RS-01、RS-05 |
  | 2 | 中 | 点一张未选中的图 | 该格出现选中标识，已选张数 +1 并显示在顶部 | RS-01 |
  | 3 | 中 | 点满上限后再点第 10 张 | 该格不再响应，已选张数仍为 9 | RS-01、BR-01 |
  | 4 | 中 | 点一张已选中的图 | 该格选中标识消失，已选张数 -1 | RS-01 |
  | 5 | 终 | 点确认 | 弹窗关闭，调用方收到的集合只含标识且数量不超过上限 | RS-03、RS-04、RS-09 |
  | 6 | 断 | 点取消或下滑关闭 | 弹窗消失，调用方收不到任何回调 | RS-07 |
- 不落在步骤里：RS-10（加载时后台读权限，用户侧没有可见动作）
- 本次实现：多选与上限、网格布局、显式确认、取消、确认后关闭、加载不请求授权
- 改动位置：`Sources/ImagePickerCore/Presentation/ImagePickerViewModel.swift:1`、`Sources/ImagePickerCore/Presentation/ImagePickerView.swift:1`、`SelectionState.toggle()`、`ImagePickerViewModel.confirm()`
- 关联功能：Demo 的选图入口需改接 `onConfirm`（影响）；上传与裁剪不实现（不受影响）；权限读取沿用 `PhotoPermission` 端口（沿用）
- 原文没说、必须有的：
  - 点满上限后剩余格子要给不可选反馈，否则用户不知道是卡住还是没点上 → RS-01
  - 确认后弹窗必须关闭，否则用户以为没提交 → RS-09
  - 取消不得交出任何标识 → RS-07
- 考虑过但不做：
  - 长按预览大图 → 不做：代价是新增预览层与手势识别，原文已把裁剪与转场列为非目标
  - 选中顺序可拖拽调整 → 待确认：调用方是否需要有序结果，原文只说返回标识集合

### TF-02 — limited 下管理可访问范围并挑图

- 覆盖：RS-02、RS-06、RS-08
- 来源：推导 — 由 RS-02、RS-06、RS-08 的 Acceptance Criteria 推出用户这一趟流程（夹具）
- 目标：用户在只授权部分图片时，能看清可用集合、能去系统里扩大范围，回来就看到新图
- 成功判据：limited 下 banner 与修改 cell 都在；点它们真能打开系统界面；从系统界面返回后集合已更新且失效选中被剔除
- 流程：
  - 起点：用户此前只允许了几张图，点「选图」进入，顶部提示只展示可访问图片
  - 中段：点 banner 去设置、或点末尾修改 cell 去有限库，在系统界面增减可访问图片
  - 终点：返回选择器，网格按新集合重绘，之前选中的失效图片自动移除
  - 中断：在系统界面直接返回不做修改，集合保持不变、选中态保留
- Happy Path：
  无用户操作：这一趟只是打开系统界面，没有用户动作
- 本次实现：limited 两个入口、动作路由、图库变化后重载
- 改动位置：`Sources/ImagePickerCore/Presentation/ImagePickerViewModel.swift:1`、`Sources/ImagePickerCore/Presentation/ImagePickerView.swift:1`、`ActionHandler.openSettings()`、`ActionHandler.openLimitedLibrary()`
- 关联功能：authorized 分支沿用全量列表（沿用）；空集合仍保留入口（不受影响）；上传不实现（不受影响）
- 原文没说、必须有的：
  - 从系统界面返回时必须重新加载，否则用户改完看不到变化 → RS-08
  - 加载重建 ViewModel 后入口动作不能丢，否则点击无反应 → RS-06
  - 失效的已选图片要从选中态剔除，否则确认时交出不可访问的标识 → RS-08
- 考虑过但不做：
  - 在选择器内直接管理可访问图片（不跳系统界面） → 不做：自建管理会与系统有限库状态打架，代价是引入状态同步难题

## 枝干清单（BR）

| ID | 适用 RS | 对象 | 触发 | 期望行为 | 来源 | 锚点 | 可逆性 | 状态 |
|---|---|---|---|---|---|---|---|---|
| BR-01 | RS-01 | 选择数量 | 超出上限（第 10 张，上限 9） | 第 10 张不可选，已选条数保持 9 | derived | 原文：选择数量最大 9 | reversible | confirmed |
| BR-02 | RS-01 | 入口上限参数 | 未传入 | 上限等于 9，不写死为 3 或其他值 | derived | 原文：数量由入口决定 | reversible | confirmed |
| BR-03 | RS-01 | 图片集合 | 空列表 | 选择数为 0，不产生任何标识 | derived | 原文：可以看到所有图片 | reversible | confirmed |
| BR-09 | RS-01 | 图片读取 | 失败 | 结果为空并记录拒绝，不进入选择态 | derived | 原文：可以看到所有图片 | reversible | confirmed |
| BR-04 | RS-02 | limited 专属入口 | 权限读取失败 | 不展示 banner 与修改 cell，记录错误 | derived | 原文：只出现在 limited 状态 | reversible | confirmed |
| BR-05 | RS-02 / RS-06 | 可访问图片集合 | 空值 | 列表为空，banner 与修改 cell 仍出现 | derived | 原文：可以看到有访问权限的图片 | reversible | confirmed |
| BR-06 | RS-02 / RS-06 | banner 跳转 | 失败 | 停留在选择器并记录拒绝，不切换页面 | derived | 原文：点击后跳转系统设置 | reversible | confirmed |
| BR-07 | RS-03 | 选择结果 | 调用方请求上传被拒绝 | 结果只含标识，不执行上传 | derived | 原文：不实现上传、裁剪或网络请求 | reversible | confirmed |
| BR-08 | RS-03 | 最大选择数 | 上限边界为 1 | 只能选 1 张，第 2 张被拒绝 | derived | 原文：最大选择数不是写死的常量 | reversible | confirmed |
| BR-10 | RS-04 | 确认按钮 | 选中为空值 | 按钮禁用，点击不产生回调 | observed | 现状：C-07 | reversible | confirmed |
| BR-11 | RS-04 | 确认动作 | 重复点击确认 | 只提交一次，标识集合与首次一致 | observed | 现状：C-07 | reversible | confirmed |
| BR-12 | RS-05 | 网格列数 | 宽度边界 499pt / 500pt | 分别为 4 列 / 5 列，越界即钳制 | observed | 现状：C-08 | reversible | confirmed |
| BR-13 | RS-05 | 网格内容 | 图片集合为空值 | 空网格且不产生图片 cell，limited 入口保留 | observed | 现状：C-08 | reversible | confirmed |
| BR-14 | RS-06 | 入口动作 | 加载完成后重建视图状态 | 两个入口仍触发各自端口，不变成空操作 | observed | 现状：C-09 | reversible | confirmed |
| BR-15 | RS-06 | 有限库管理 | 无顶层视图控制器 | 记录拒绝且不崩溃，选择器保持可用 | observed | 现状：C-09 | reversible | confirmed |
| BR-16 | RS-07 | 取消动作 | 已选后重复点击取消 | 关闭弹窗、零回调，标识不交出 | observed | 现状：C-10 | reversible | confirmed |
| BR-17 | RS-07 | 取消终态 | 空值或确认后再取消 | 不重复提交，取消不改变结果 | observed | 现状：C-10 | reversible | confirmed |
| BR-18 | RS-08 | 授权变化 | 权限失败或集合为空 | 不刷新空集合，保留入口并记录拒绝 | observed | 现状：C-11 | reversible | confirmed |
| BR-19 | RS-08 | 失效标识 | 再次加载后图片不再可访问 | 从选中态剔除，结果不含失效标识 | observed | 现状：C-11 | reversible | confirmed |
| BR-20 | RS-09 | 关闭信号 | 选中为空值时点确认 | 按钮禁用、不提交、不置关闭信号，弹窗保持 | observed | 现状：C-12 | reversible | confirmed |
| BR-21 | RS-09 | 关闭信号 | 重复点击确认 | 只回调一次、关闭信号只置一次，终态不再变 | observed | 现状：C-12 | reversible | confirmed |
| BR-22 | RS-10 | 权限读取 | 失败 | 返回空集合并记录拒绝，不调用授权请求端口 | observed | 现状：C-13 | reversible | confirmed |
| BR-23 | RS-10 | 权限状态 | 未授权（notDetermined） | 保持空列表、不弹系统授权框，不触发请求端口 | observed | 现状：C-13 | reversible | confirmed |

## Open Questions

无。

## 验收映射表

各需求的维度、证据钩子与状态以 `.trustee/SPEC/traceability.md` 的五层矩阵为准；上方每条 AC 自带证据钩子，不在此重复。

## 歧义狩猎记录

| 模糊词/缺口 | 处理结果 |
|---|---|
| 上限口径 | 入口值，默认 9，超出拒绝 |
| limited 入口 | 仅 limited 出现，失败态不出现 |
| 结果范围 | 只含标识，不含数据或动作 |
| 列数与确认 | 4/5 列、500pt 分界；点选只改状态，确认才提交 |
| 取消语义 | 关闭弹窗、零回调、终态不可再确认 |
| 刷新时机 | 图库变化通知触发，失效标识剔除 |
| 确认后关闭 | 确认回调与关闭信号同源，空选不置信号 |
| 授权提示 | 加载只读状态，未定也不请求 |

## 门禁

- [x] 三道脚本门禁通过；每条需求有 ID/维度/AC/证据，枝干锚点齐全
- [x] 各维度强制 AC 齐全、无残留澄清标记、规格 ≤ 2000 字
- [x] G1 放行：`loopctl.py gate SPEC pass --artifact spec.md`
