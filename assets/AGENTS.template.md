# AGENTS.md — {PROJECT_NAME}

> 常驻契约。只写无法从代码推断的事实；能从代码读出的内容一律不写。
> 人工维护，随架构决策和反复返工更新。控制在 60 行左右。
> **平台相关段落来自适配包**：先跑 `detect_platform.py` 识别平台，再按适配包
> （如 `references/adapters/ios.md`）的实测命令/证据映射/AI 边界填写本文件。
> 下面以 iOS 为例，其他平台替换为对应适配包内容。

## 技术栈与命令（靠前放，带完整参数，且必须在本机实测过）

- 平台：{iOS 17+, Swift 6.0, SwiftUI}
- 构建系统：{Xcode project / Tuist / SPM}
- 构建：`xcodebuild -project {PATH} -scheme {SCHEME} -sdk iphonesimulator -configuration Debug build`
- 测试：`xcodebuild test -project {PATH} -scheme {SCHEME} -destination 'platform=iOS Simulator,name=iPhone 16,OS=18.0'`
- 包测试：`DEVELOPER_DIR={Xcode路径} swift test --disable-sandbox`（受限环境实测要求，见适配包）
- 格式化：{swiftformat --strict}，提交前必跑

## 项目结构地图

- `Packages/` — SPM 模块：Models / Network / DesignSystem / 按 feature 分包
- `Sources/Features/{Feature}/` — 功能模块
- `Sources/Core/` — 共用组件，不可依赖 Features
- `Tests/Unit/` · `Tests/UI/`
- 域清单：{当前唯一域是 X}；新建域属于结构变更，需任务明确要求

## 必须遵守的约定（Do）

- 新代码用 async/await，不用 Combine；用 `.task` 而非 `.onAppear`
- `@State` 只放局部 UI 状态，不放业务数据
- Service 定义 Protocol，测试注入 mock；ViewModel 的 init 接收 protocol
- 跨模块依赖显式声明在 Package.swift

## 禁止做的事（Don't）

- 禁止 `@ObservedObject` 持有 View 自己创建的实例（会被重建）——用 `@StateObject`
- 禁止 force unwrap、业务代码里裸 `try!`
- 禁止直接改 `Generated/` 下的生成文件
- 禁止把密钥写进源码，统一走环境变量
- 禁止在 `.xcodeproj` target membership 外引用新文件（需人工加入）

## 刻意的架构决策（看起来像错误，实则有意为之）

- {例：订单处理器故意用单体事务，为保证跨表原子性，勿拆分}
- {例：某字段刻意反范式化冗余，为读取性能}

## Gotchas（AI 反复犯错的点，从这里长出来）

- {每次 AI 犯错后在此加一条，写明正确做法}
- 无法运行 Xcode preview，UI 变更需人工在 Xcode 确认
- 无法签名/真机部署；模拟器操作用 `xcrun simctl`

## 安全边界（不可逾越）

- 不改生产配置、密钥目录、CI 工作流文件

## 决策授权

- 本契约已覆盖的决策：直接执行并交付，不要停下来问确认
- 契约未覆盖的新决策：上报人，不自行拍板

## 按需文档（渐进式披露）

- 架构与决策记录 → `agent_docs/ARCHITECTURE.md`
- 数据库 Schema → `agent_docs/DATABASE.md`
- 网络层约定 → `agent_docs/NETWORK.md`
- 部署流程 → `agent_docs/DEPLOYMENT.md`
