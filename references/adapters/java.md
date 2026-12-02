# Java 适配包（adapter pack: java）

> 版本：0.1 | 状态：**命令未在本机实测**（编写环境只有 JRE 占位、无 Maven/Gradle），首次使用须跑 `toolchain-probe.py` 校准。
> 平台无关的方法论见上级 `references/`。
>
> 本包覆盖 JVM 服务端与桌面 Java（Gradle / Maven 双构建）。Android 工程虽然也是 Gradle，但走 `adapters/android.md`——两者的构建期插件、测试设备与隐性耦合完全不同。

## 1. 识别信号

`pom.xml` / `build.gradle` / `build.gradle.kts` / `gradlew` / `mvnw` 任一命中，**且**根目录没有 `AndroidManifest.xml`。

判定顺序：Android 优先。一个工程同时有 `build.gradle` 和 `AndroidManifest.xml` 时，它是 Android 项目；把 Java 包套上去会漏掉变体、资源与仪器测试这些决定性约束。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| wrapper 无执行权限 | 首次 clone / 从 Windows 拷来后 `./gradlew` 报 Permission denied | `chmod +x gradlew mvnw`，或统一用 `sh gradlew` |
| 测试结果不在 stdout | `./gradlew test` 只打印进度条；`mvn test` 的汇总行没有逐 case 名 | test-log 必须聚合 JUnit XML（见第 3 节） |
| 多模块只跑根 | `./gradlew test` 不一定覆盖子模块；某模块失败即中断后续 | 加 `--continue`，必要时 `-p <module>` 单跑 |
| surefire 与 failsafe 分开 | Maven 的 `*Test` 走 surefire（`target/surefire-reports`），`*IT` 走 failsafe（`target/failsafe-reports`） | 集成测试要单独一个槽位，不能混称"测试" |
| JDK 版本不一致 | `JAVA_HOME` 与 Gradle toolchain 声明的版本可以不同；编译通过但运行 `UnsupportedClassVersionError` | 探测时同时记录 `java -version` 与构建文件里的 `sourceCompatibility` |
| 注解处理器只在 CLI 生效 | Lombok / MapStruct 生成代码在 IDE 里"看得见"，CI 上可能没配 `annotationProcessor` | 用 CLI 构建验证，不信 IDE 的红色波浪线 |
| 首次构建联网 | 依赖未缓存时构建失败，报错看起来像代码问题 | 先跑一次 `--offline` 判断是依赖问题还是代码问题 |

## 3. 命令契约（五槽位）

优先用仓库自带的 wrapper（版本被锁死，换机器结果一致）；没有 wrapper 才退回全局安装的构建工具。

```bash
# ---------- Gradle ----------
# build
./gradlew build -x test

# test
./gradlew test --continue

# test-log —— 聚合 JUnit XML，replay_gate 以 junit 格式解析
./gradlew test --continue; \
  find build/test-results/test -name '*.xml' -exec cat {} + > baseline_tests.txt

# lint（按项目实际启用的插件择一）
./gradlew check                      # checkstyle + spotbugs + 其他已配置检查
./gradlew checkstyleMain             # 只配了 checkstyle 时

# coverage（需 jacoco 插件）
./gradlew jacocoTestReport           # 报告在 build/reports/jacoco/

# ---------- Maven ----------
# build
mvn -q -DskipTests package

# test
mvn -q test

# test-log
mvn -q test; \
  find target/surefire-reports -name '*.xml' -exec cat {} + > baseline_tests.txt

# lint
mvn -q checkstyle:check

# coverage（需 jacoco 插件）
mvn -q jacoco:report                 # 报告在 target/site/jacoco/
```

**test-log 为什么必须走 XML**：Gradle 的默认控制台输出没有稳定的逐 case 行，用 grep 抓到的往往是空文件——空日志会让 `replay_gate.py` 判"零交集"并 exit 2，整条 loop 卡在 VERIFY。JUnit XML 是两种构建工具都产出的稳定格式，`<testcase>` + `<failure>` 能被 `--format junit` 直接解析。

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| JUnit 5 / JUnit 4 单元测试 | auto | D-DOMAIN 主证据 |
| 参数化测试 / 属性测试（jqwik） | auto | 边界与不变量优先用它，比逐条举例更难糊弄 |
| 集成测试（surefire/failsafe + Testcontainers） | auto（有限） | 依赖容器或外部服务，须注明版本 |
| 迁移测试（Flyway/Liquibase + 旧库快照） | auto | D-DATA 必查：旧数据可读、可回滚 |
| 契约测试（Spring Cloud Contract / Pact） | auto（有限） | 跨服务接口变更的主证据 |
| 端到端（Selenium/Playwright） | auto（有限） | 环境脆弱，失败先怀疑环境再怀疑代码 |
| 日志/指标断言 | manual | 需贴真实片段，不接受"我看日志没问题" |

## 5. 隐性耦合清单

Java 的耦合大量藏在**注解、反射和构建期代码生成**里，`grep` 调用方根本找不到：

1. **Spring 组件扫描**：新增 `@Service`/`@Component` 不在扫描包内 → 编译通过、启动缺 bean
2. **AOP 自调用**：同类内部调用 `@Transactional`/`@Cacheable` 方法不走代理，事务与缓存静默失效
3. **代理类型**：JDK 动态代理只代理接口；对 `final` 类做 CGLIB 代理会启动失败
4. **反射与注解**：`@Value("${key}")`、`@ConfigurationProperties` 前缀、Jackson 的 `@JsonProperty`、JPA 的 `@Column` —— 都是字符串契约，改名不报错
5. **序列化兼容**：Jackson 字段名/枚举 ordinal 变化破坏线上报文；`Serializable` 未定 `serialVersionUID` 时旧数据读不回来
6. **JPA 与 schema**：实体字段改类型、懒加载越界（`LazyInitializationException`）、`@Version` 乐观锁漏加
7. **数据库迁移**：Flyway/Liquibase 版本号与脚本必须单调递增，改已执行过的脚本不会重跑
8. **编译期常量内联**：`public static final String` 被编译进调用方字节码，只改常量不重编调用方 → 仍是旧值
9. **依赖仲裁**：传递依赖版本冲突由最近优先规则决定，升级一个库可能静默降级另一个
10. **资源与编码**：`src/main/resources` 的路径、`messages_zh_CN.properties` 的编码、打包后 classpath 变化
11. **打包重写**：Spring Boot 的 `repackage`、shade 插件的 relocations 会改类名，本地 `java -cp` 与 jar 行为不同

## 6. AI 能力边界

- 无法判断运行期行为：bean 装配、事务传播、连接池耗尽——必须有启动日志或集成测试作证。
- 无法验证真实数据库行为（除非用 Testcontainers）；对 MySQL/PostgreSQL 方言差异的假设一律标 manual。
- 无法评估 JVM 调优、GC、内存泄漏；性能类结论只能给测量方法，不能给数值。
- 修改 `pom.xml` / `build.gradle` 属于结构变更：可能引入新的传递依赖，必须走 DESIGN 并说明影响半径。

## 7. SURVEY 勘察映射

- **D-VISUAL**：模板引擎目录（Thymeleaf/JSP）、静态资源、前端构建产物引用
- **D-INTERACTION**：Controller/Router 定义、请求/响应 DTO、错误码与异常处理器
- **D-DATA**：实体与 Repository、`db/migration` 或 `changelog`、连接池配置、缓存 key
- **D-DOMAIN**：Service 层、领域模型、状态机、定时任务与消息消费者

勘察命令示例（用 `rg`，命中数与文件:行号要写进 reality-audit）：

```bash
rg -n "@Transactional|@Cacheable" src/main/java
rg -n "@Entity|@Table|@Column" src/main/java
rg -n "flyway| liquibase|schema" src/main/resources pom.xml build.gradle
```

## 8. 测试策略约定

- 业务规则放 Service/领域层并做纯单元测试；Controller 只测参数绑定与状态码。
- 时间、随机数、外部 HTTP 一律注入（`Clock`、`RandomGenerator`、接口），否则测试不可重放。
- 数据库相关改动必须配迁移测试：旧 schema 数据在新版本可读。
- 集成测试与被测外部依赖用 Testcontainers 锁定镜像版本，不用本机已装的服务。
- 断言写在领域语义上（金额、状态、错误类型），不写实现细节（调用次数、私有方法）。
