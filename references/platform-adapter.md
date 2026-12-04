# 平台适配层：多端复用的架构

## 设计目标

本 skill 的方法论（五层模型、三重闭合、收敛判据）是**平台无关**的，但"验证怎么做"是平台相关的：构建命令、测试框架、隐性耦合、AI 能力边界全都不同。适配层把平台相关的一切收敛到**适配包（adapter pack）**，方法论永远不因换平台而改。

```
references/           ← 平台无关：五层模型/追溯/收敛/harness
references/adapters/  ← 平台相关：每个平台一个适配包（已实现 7 个）
  ios.md      ← 本机实测
  android.md  java.md  web-js.md  python.md  go.md  rust.md
              ← 未本机实测，包内显式标注"首次使用须用探针校准"
```

## 适配器契约（新增平台必须填齐的字段）

一个适配包必须回答以下全部问题，缺一项即不可用：

| 字段 | 说明 | 落点示例（下表以 `ios.md` 为样例，它是唯一经本机实测的包；其余包结构相同） |
|---|---|---|
| **识别信号** | 什么样的项目特征触发本适配包 | `*.xcodeproj` / `Package.swift` / `*.xcworkspace` / `*.swift` |
| **能力探测** | 本平台必须先探测什么（跑 `toolchain-probe.py`） | xcodebuild/DEVELOPER_DIR、SPM 沙箱、模拟器 runtime、rg 有无 |
| **构建命令** | 实测过的精确命令（带完整 flag） | `swift build --disable-sandbox`、`xcodebuild test -destination ...` |
| **测试命令与日志格式** | 闸门用的基线日志怎么生成、什么格式可解析 | `Test Case.*(passed\|failed)` 行 |
| **验收证据强度映射** | 该平台哪些验证可 auto、哪些只能 manual | 逻辑→auto；UI 走查/签名/真机→manual |
| **隐性耦合清单** | 符号搜索抓不到的耦合（平台特有的） | 协议 extension 遵循、@Published、NotificationCenter 字符串名、UserDefaults key、target membership |
| **AI 能力边界** | AI 在该平台做不到什么，防止假装验证过 | 无法跑 Xcode preview、无法签名、无法改 target membership |
| **SURVEY 勘察映射** | 四个变更维度分别勘察什么 | 见 `change-dimensions.md` 末尾的联动表 |

## 使用流程

1. **CHARTER 阶段**：对项目根目录跑 `python3 scripts/detect_platform.py <项目根>` → 输出识别的平台与应加载的适配包。
2. 加载对应适配包（如 `references/adapters/ios.md`），把其中的构建命令、能力边界写进项目 AGENTS.md。
3. **后续所有阶段的"证据类型/验证命令/隐性耦合"引用适配包，不引用平台无关文档。**
4. 多平台项目（如 iOS + watchOS）：识别信号全部命中时全部加载；冲突时以主 target 平台为准并在 CHARTER 里写明。

## 新增一个适配包的步骤

1. 复制 `adapters/ios.md` 的章节骨架（八项契约字段一栏不缺）。
2. 在**真实项目上实测**每条命令——适配包里禁止出现未实测的命令（这是 harness 纪律，见 `harness-discipline.md`）。
3. 跑 `toolchain-probe.py` 记录本机能力矩阵，把反直觉事实写进"能力探测"段。
4. 在 `detect_platform.py` 的 `ADAPTERS` 注册表里加识别信号。
5. 在本文件与 `CHANGELOG.md` 登记版本。

## 平台无关与平台相关的边界

**可以放进方法论（平台无关）**：五层模型、ID 体系、三重闭合公式、收敛判据、返工归桶、证据强度定义、提案权/批准权分离。

**必须放进适配包（平台相关）**：一切具体命令、一切具体框架名（XCTest/JUnit/Jest）、一切具体耦合形态、一切 AI 工具边界。

判断口诀：**换一个平台这句话还成立吗？成立→方法论；不成立→适配包。**
