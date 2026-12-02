# Android 适配包（adapter pack: android）

> 版本：0.1 | 状态：**命令未在本机实测**（编写环境无 Android SDK），首次使用须跑 `toolchain-probe.py` 校准。
> 平台无关的方法论见上级 `references/`。

## 1. 识别信号

`build.gradle` / `build.gradle.kts` / `settings.gradle` / `AndroidManifest.xml` 任一命中。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| `gradlew` 无执行权限 | 首次 clone 后直接跑报 Permission denied | `chmod +x gradlew` 后再跑 |
| 测试结果不在 stdout | `./gradlew test` 只打印进度，逐 case 结果在 XML 里 | test-log 必须聚合 `build/test-results/**/*.xml` |
| 单测 vs 仪器测试 | `test` 只跑 JVM 单测；`connectedAndroidTest` 需要设备 | 契约里区分两个槽位，不要混称"测试" |
| flavor / buildType 组合 | 只跑默认变体，其他变体可能编译失败 | 契约写死变体名，或显式 `--allVariants` |
| SDK 组件缺失 | 首次构建自动下载，超时或失败 | 先确认 `ANDROID_HOME` 与已装 platform 版本 |

## 3. 命令契约（五槽位）

```bash
# build
./gradlew assembleDebug

# test（JVM 单测；仪器测试需设备，另立槽位）
./gradlew test --continue

# test-log —— 聚合 JUnit XML，replay_gate 以 junit 格式解析
./gradlew test --continue; cat build/test-results/test*/*.xml > baseline_tests.txt

# lint
./gradlew lint

# coverage（需启用 jacoco 插件）
./gradlew jacocoTestReport
```

仪器测试（有设备时）：`./gradlew connectedDebugAndroidTest`，结果同样在 `build/outputs/androidTest-results/`。

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| JVM 单元测试（JUnit） | auto | D-DOMAIN 主证据 |
| Robolectric | auto（有限） | 模拟框架行为，与真机有差异，须注明 |
| 仪器测试（Espresso / Compose Test） | auto（有限） | D-INTERACTION 主证据，需设备或模拟器 |
| 迁移测试（Room migration test） | auto | D-DATA 必查，旧 schema 可读 |
| 截图走查（多分辨率 / 深色模式） | manual | D-VISUAL 主证据，需产物 |
| 手工点击验证 | manual | 需录屏或截图 |

## 5. 隐性耦合清单

1. **`AndroidManifest.xml` 声明**：新增 Activity/Service/权限必须改这里，改代码不报错但运行崩溃
2. **资源 ID 与 `R.` 引用**：布局/字符串资源改名会让引用失效
3. **ProGuard / R8 规则**：混淆后反射调用的类名被改，debug 通过 release 崩溃
4. **`BuildConfig` 字段**：由 gradle 注入，不同变体值不同
5. **deep link / intent filter**：字符串路由，与后端或外部应用约定
6. **Room schema 版本**：数据库版本号与迁移脚本必须同步，否则升级崩溃

## 6. AI 能力边界

- 无设备/模拟器时无法执行仪器测试——这一类证据只能登记为缺口，不能假装通过。
- 无法签名、无法发布；release 构建的混淆问题在本地通常发现不了。
- 无法判断真实渲染（字体、多语言溢出、深色模式对比度）——需截图产物。

## 7. SURVEY 勘察映射

- **D-VISUAL**：主题/颜色资源定义、Compose theme、既有组件样式
- **D-INTERACTION**：导航图、Activity/Fragment 结构、既有加载/空/错误态
- **D-DATA**：Room 实体与 DAO、schema 版本号、迁移脚本目录、SharedPreferences key
- **D-DOMAIN**：Repository 接口与实现、用例层位置

## 8. 测试策略约定

- 业务逻辑放 ViewModel/UseCase 并做 JVM 单测；不要在 UI 层写业务断言。
- Compose 用 `createComposeRule` 测语义树，不测像素。
- Room 变更必须配 migration test（`MigrationTestHelper`），旧数据可读是硬要求。
- 每个变体的关键路径至少构建一次，避免 release-only 崩溃。
