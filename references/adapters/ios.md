# iOS 适配包（adapter pack: ios）

> 版本：0.1（2026-12-02，基于本机 Xcode 27.2 / Swift 6.4.2 实测）
> 平台无关的方法论见上级 references/；本文件只放 iOS 相关的一切。

## 1. 识别信号

任一命中即加载本适配包：`*.xcodeproj` / `*.xcworkspace` / `Package.swift` + `.swift` 源码 / `*.swift` 文件。

## 2. 能力探测（CHARTER 阶段必须先跑）

用 `python3 scripts/toolchain-probe.py` 实测，已知反直觉事实（全部真实踩过）：

| 陷阱 | 事实 | 对策 |
|---|---|---|
| SPM 默认沙箱 | 受限环境报 `sandbox_apply: Operation not permitted` | `swift build --disable-sandbox` |
| XCTest 解析 | 只装 CommandLineTools 时 `unable to resolve module dependency: 'XCTest'` | `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` |
| xcode-select | 默认指向 CLT，xcodebuild 不可用 | 同上，用 DEVELOPER_DIR 而非改系统设置 |
| rg | 可能未安装；勘察证据里写 rg 命令会直接失败 | 先 `which rg`；无则用 grep |
| 模拟器 | 不能用 `head` 截断判断（曾误判不可用，实际 11 台） | `xcrun simctl list devices available` 看完整输出 |
| Xcode preview | AI 无法运行 | UI 变更需人工在 Xcode 确认（登记为 manual） |

## 3. 命令契约（五槽位）

槽位定义见 `../command-contract.md`；下面每条都必须实测过才允许写进 AGENTS.md。

```bash
# build —— SwiftPM 包（AI 可独立完成）
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift build --disable-sandbox

# test
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --disable-sandbox

# test-log —— replay_gate 可解析（XCTest 逐 case 行）
... swift test --disable-sandbox 2>&1 | grep -E "Test Case.*(passed|failed|skipped)" | tee baseline_tests.txt

# Xcode 工程（需确认 scheme / 设备名，无法自动推断 → DEGRADED）
xcodebuild -list -project MyApp.xcodeproj
xcodebuild test -project MyApp.xcodeproj -scheme MyApp \
  -destination 'platform=iOS Simulator,name=iPhone 17,OS=27.0'

# lint
swiftlint lint --quiet

# coverage
xcrun xccov view --report <result.xcresult>   # 需先以 -resultBundlePath 跑测试

# 模拟器操作
xcrun simctl list devices available
xcrun simctl boot "<设备名>"
```

`DEGRADED` 的两条（xcodebuild 的 scheme、覆盖率报告路径）必须在 CHARTER 阶段补齐并写回 AGENTS.md，否则之后每次跑都失败。

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| 单元/属性测试（XCTest / Swift Testing） | auto | D-DOMAIN 主证据 |
| 迁移/存量数据测试 | auto | D-DATA 主证据，REG 只认 auto/review |
| Snapshot 测试（关键状态锁定） | auto（有限） | 快照易碎，只锁关键状态，不锁全部像素 |
| XCUITest / UI 测试 | auto（有限） | D-INTERACTION 可自动化的部分 |
| 设计走查（对照标注逐项） | manual / review | D-VISUAL 主证据，AI 无法看渲染结果 |
| 交互走查（四态/键盘/无障碍） | manual | D-INTERACTION 不可自动化的部分 |
| Xcode Preview 确认、签名、真机 | manual | AI 做不到，必须登记给人 |

**UI 走查的判定（iOS 专项，平台无关判据在 `../verify.md`）**：UI 变更必须有模拟器走查记录或截图；AI 声称"我在 preview 里看过"一律不认——它无法运行 Xcode preview。产物要求：截图或录屏里看得出验收项对应的那个状态；涉及持久化的流程要有"关掉 App 重开数据还在"这类跨进程可观测证据。

## 5. 隐性耦合清单（SURVEY 必查，符号搜索抓不到）

1. 协议遵循藏在 extension（grep `: Protocol` 找不全，要搜 `extension X: Protocol`）
2. `@Published` / SwiftUI binding 链——改字段类型，编译不报错但运行时绑定断
3. NotificationCenter 字符串通知名（跨文件字符串耦合）
4. UserDefaults / CoreData schema key（跨文件字符串耦合 + 存量数据）
5. target membership——AI 无法把新文件加进 target
6. ObjC 桥接 / @objc selector（字符串选择器）
7. Info.plist 权限声明（新增系统能力要人工加 key）
8. 现有测试的隐式依赖（shared fixture、启动顺序）

## 6. AI 能力边界（写进 AGENTS.md，防止假装验证过）

- 无法运行 Xcode preview——D-VISUAL/D-INTERACTION 的视觉结论 AI 不能自证。
- 无法签名、无法真机部署。
- 无法修改 `.xcodeproj` 的 target membership——新文件需人工加 target。
- Agent 应聚焦：逻辑代码、SPM 包、单元测试、文件级 Swift 改动。

## 7. SURVEY 勘察映射（按变更维度）

见 `../change-dimensions.md` 末尾联动表；iOS 专项补充：

- **D-VISUAL**：DesignSystem 包组件、颜色/字体 token 定义位置（`Assets.xcassets` / 常量文件）。
- **D-DATA**：UserDefaults key 清单、CoreData/GRDB 模型版本号、有无迁移工具链（如 GRDB migration / CoreData lightweight migration）。
- **D-DOMAIN**：Service Protocol 定义与 mock 注入点（影响半径 R1/R2 依赖此）。
- **D-INTERACTION**：导航容器（NavigationStack/TabView）、既有页面模板（加载/空/错误态的现有模式）。

## 8. 测试策略约定（写进契约的范式）

- 新代码用 Swift Testing（`@Test` / `#expect`）；ViewInspector 做视图断言；每个 view 至少一个 `#Preview`。
- Service 定义 Protocol，测试注入 mock；ViewModel init 接收 protocol。
- 测试 `@Observable` service 直接测；UI-bound 状态测试类加 `@MainActor`。
- SwiftUI property wrapper 语义是高频 bug 源：`@StateObject` 自己创建持有；`@ObservedObject` 父创建子传入；`@EnvironmentObject` 根注入。
- Swift 6 并发：`@MainActor` 标 ViewModel；跨 actor 需 `Sendable`；共享可变状态用 actor。

## 9. AGENTS.md 片段（照抄进项目契约，替换花括号）

```markdown
## 命令契约
- 平台：{iOS 17+, Swift 6.0, SwiftUI}
- build：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift build --disable-sandbox`
- test：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --disable-sandbox`
- test-log：`... swift test --disable-sandbox 2>&1 | grep -E "Test Case.*(passed|failed|skipped)" | tee baseline_tests.txt`
- lint：`swiftlint lint --quiet`
- coverage：`xcrun xccov view --report <result.xcresult>`

## 平台禁令与边界
- 禁止在 `.xcodeproj` target membership 外引用新文件（需人工加入 target）
- AI 无法运行 Xcode preview：UI 变更的视觉结论必须人工在 Xcode 确认并留截图
- AI 无法签名/真机部署；模拟器操作用 `xcrun simctl`
```
