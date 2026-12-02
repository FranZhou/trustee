# Go 适配包（adapter pack: go）

> 版本：0.1 | 状态：**命令未在本机实测**，首次使用须跑 `toolchain-probe.py` 校准。
> 平台无关的方法论见上级 `references/`。

## 1. 识别信号

`go.mod`。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| 测试缓存导致假绿 | `go test` 命中缓存时不真正执行，改代码后可能仍返回 PASS | 关键验证一律 `-count=1`；基线必须关缓存 |
| 并发错误默认抓不到 | 不带 `-race` 时数据竞争不报错 | D-DOMAIN 涉及并发时必须 `-race` |
| 子测试名含斜杠 | `TestSub/case1` 直接当 case 名，对比时容易错配 | 保留完整路径，不要截断最后一段 |
| 包级 `init()` 顺序 | 初始化副作用在 import 时执行，测试隔离失效 | 显式依赖注入，避免 init 里做 I/O |
| 接口隐式实现 | 改方法签名后，实现方"不再满足接口"只在赋用处报错 | 影响半径必须搜接口变量的赋值点，不只搜类型名 |

## 3. 命令契约（五槽位）

```bash
# build
go build ./...

# test（关缓存；并发相关加 -race）
go test ./... -v -count=1

# test-log —— replay_gate 可解析（--- PASS/FAIL 行）
go test ./... -v -count=1 2>&1 | tee baseline_tests.txt

# lint
golangci-lint run        # 无则降级 go vet ./...

# coverage
go test ./... -coverprofile=coverage.out -count=1
```

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| 单元测试（表驱动 + t.Run） | auto | D-DOMAIN 主证据 |
| `-race` 下的测试 | auto（更强） | 并发行为唯一可信证据 |
| 集成测试（真实 DB / 容器） | auto | D-DATA 主证据；须固定镜像版本 |
| benchmark | self | 只说明性能，不说明正确性 |
| 手工 curl 输出粘贴 | self | 不可复现 |

## 5. 隐性耦合清单

1. **struct tag**：`json:"x"` / `db:"x"` 是字符串契约，字段改名不报错但序列化破坏
2. **接口隐式满足**：没有 `implements` 声明，只能靠工具或编译验证
3. **包级全局变量与 `init()`**：跨包初始化顺序不可控
4. **`embed` 路径**：编译期嵌入文件，路径改了编译才报
5. **context 传递**：中途换成 `context.Background()` 会切断取消传播，测试通常发现不了
6. **goroutine 泄漏**：无 `-race` + 无泄漏检测时完全隐形

## 6. AI 能力边界

- 无法判断并发正确性——必须靠 `-race` 与显式同步测试，不能靠推理。
- 无法评估 goroutine 泄漏，除非有明确的泄漏检测器。
- 无法验证真实外部服务行为。

## 7. SURVEY 勘察映射

- **D-DOMAIN**：接口定义与所有实现点、业务规则的集中位置
- **D-DATA**：存储层接口、迁移工具（goose/atlas）、struct tag 清单
- **D-INTERFACE**：导出的 API handler、请求/响应 struct、路由注册处
- **D-VISUAL / D-INTERACTION**：不适用（除非项目含前端构建产物）

## 8. 测试策略约定

- 表驱动 + 子测试，用例名描述行为而非输入值。
- 失败路径必须有用例（错误返回、超时、context 取消）。
- 并发代码：`-race` + 明确断言"无泄漏 / 无数据竞争"。
- 不要在测试里 `time.Sleep` 等异步完成——用 channel 或 `require.Eventually`。
