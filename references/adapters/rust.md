# Rust 适配包（adapter pack: rust）

> 版本：0.1 | 状态：**命令未在本机实测**，首次使用须跑 `toolchain-probe.py` 校准。
> 平台无关的方法论见上级 `references/`。

## 1. 识别信号

`Cargo.toml`。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| 默认遇到首个失败就停 | `cargo test` 不加 `--no-fail-fast` 会跳过后续用例 | 基线导出必须 `--no-fail-fast`，否则"消失"的用例是假象 |
| feature 组合未覆盖 | 默认 feature 下通过，全 feature 下编译失败 | 契约里注明 `--all-features` 是否必须 |
| doc test 单独一组 | `cargo test` 默认包含 doc test，输出格式与单测不同 | 分别解析或统一用 `--lib --tests` |
| workspace 多 crate | 根目录跑测试覆盖全部 crate，耗时且日志混杂 | 明确 `-p <crate>` 范围 |
| 编译失败 ≠ 测试失败 | 编译错误时没有任何 case 行，闸门会判"全部消失" | 先跑 build 槽位，编译失败直接阻断 |

## 3. 命令契约（五槽位）

```bash
# build
cargo build --all-features

# test（--no-fail-fast 保证跑全）
cargo test --all-features --no-fail-fast

# test-log —— replay_gate 可解析（test ... ok/FAILED 行）
cargo test --all-features --no-fail-fast 2>&1 | tee baseline_tests.txt

# lint
cargo clippy --all-features -- -D warnings

# coverage（需 cargo-tarpaulin）
cargo tarpaulin --out Xml > coverage.xml
```

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| 单元测试（`#[test]`） | auto | D-DOMAIN 主证据 |
| 集成测试（`tests/`） | auto | 只走公开 API，证据质量高于单测 |
| doc test | auto（弱） | 证明示例可编译运行，不证明业务正确 |
| `cargo clippy -D warnings` | auto | 静态检查，不等于行为正确 |
| 手工 `println!` 输出 | self | 不可复现 |

## 5. 隐性耦合清单

1. **trait 实现**：trait 方法签名变更会让所有实现失效，只在编译期暴露
2. **feature gate**：`#[cfg(feature = "...")]` 的代码在默认 feature 下不参与编译
3. **serde 字段名**：`#[serde(rename = "...")]` 是字符串契约
4. **宏展开**：derive 宏生成的代码不体现在源码里，影响面靠编译错误发现
5. **`unsafe` 块**：正确性无法由测试穷举，只能靠代码审查
6. **错误类型转换**：`From`/`Into` 链隐式改变错误语义

## 6. AI 能力边界

- 借用/生命周期问题必须靠编译验证，AI 的"应该能编译"不可信。
- 无法评估 `unsafe` 的正确性，只能标记为需人工审查（P0 级）。
- 无法判断 feature 组合的全集是否都编译通过，除非实际跑 `--all-features`。

## 7. SURVEY 勘察映射

- **D-DOMAIN**：trait 定义与所有 impl 点、核心业务模块
- **D-DATA**：数据库/序列化层、迁移工具、serde 结构体
- **D-INTERFACE**：`pub` 导出面、crate 边界的公开 API
- **D-VISUAL / D-INTERACTION**：不适用（除非 WASM 前端项目）

## 8. 测试策略约定

- 集成测试放 `tests/`，只依赖公开 API——它能抓出"单测通过但模块接口坏了"。
- 失败路径用 `assert!(result.is_err())` 并匹配具体错误变体，不要只判 `is_err`。
- 涉及并发的代码考虑 `loom` 或显式同步断言。
- derive 出来的 `PartialEq` 不要用于业务断言（它比较全部字段，字段增减即断测试）。
