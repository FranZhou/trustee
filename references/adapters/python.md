# Python 适配包（adapter pack: python）

> 版本：0.1 | 状态：**命令未在本机实测**（编写环境无 pytest/go 等工具链），
> 首次使用必须先跑 `toolchain-probe.py` 校准，把实测结果写回项目 AGENTS.md。
> 平台无关的方法论见上级 `references/`；本文件只放 Python 相关的一切。

## 1. 识别信号

`pyproject.toml` / `requirements.txt` / `setup.py` / `Pipfile` 任一命中。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| 解释器分裂 | `python` 与 `python3` 可能是不同环境 | 契约里写死探测到的绝对解释器或 `python3` |
| 虚拟环境未激活 | 装了 pytest 但 import 不到 | 先确认 `python3 -m pytest --version`，用 `-m` 而非裸 `pytest` |
| 异步测试静默跳过 | 缺 `pytest-asyncio` 时 async 用例被当同步收集，报"未运行"或直接跳过 | 契约里加 `asyncio_mode=auto`，并确认 async 用例数 > 0 |
| 测试收集路径 | 从错误目录跑会收集 0 个用例却 exit 5 | 在项目根跑；exit code 5（无用例）必须当失败看 |
| 覆盖率插件 | 无 `pytest-cov` 时 `--cov` 直接报错 | 探测后再决定是否给 coverage 槽位 |

## 3. 命令契约（五槽位）

```bash
# build —— 语法级校验，不是类型检查
python3 -m compileall -q .

# test
python3 -m pytest -v

# test-log —— replay_gate 可解析（pytest -v 的 PASSED/FAILED 行）
python3 -m pytest -v 2>&1 | tee baseline_tests.txt

# lint
ruff check .          # 无 ruff 时退 flake8；都没有则登记缺口

# coverage（需 pytest-cov）
python3 -m pytest --cov --cov-report=term-missing
```

Django 项目：`python3 manage.py test -v 2`。

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| 单元测试 / 属性测试（hypothesis） | auto | D-DOMAIN / D-DATA 主证据 |
| 类型检查（mypy / pyright） | auto | 只证明类型自洽，不证明行为 |
| 迁移测试（alembic / Django migrations） | auto | D-DATA 必查：旧数据可读、幂等、可回滚 |
| CLI 集成测试 | auto | 端到端行为 |
| Notebook / 手工脚本输出 | self | 不可复现，不计分 |

## 5. 隐性耦合清单（符号搜索抓不到）

1. **动态导入**：`importlib.import_module("pkg." + name)`、插件注册表——搜不到调用方
2. **字符串反射**：`getattr(obj, "method_name")`、配置里的类路径字符串
3. **ORM 隐式契约**：字段名被序列化、模板、外部 SQL 依赖，改名不报错但运行时炸
4. **迁移顺序**：Django/alembic 的 down_revision 链，插入中间迁移会让后续失效
5. **全局单例与模块级状态**：import 时执行的副作用
6. **monkeypatch 依赖**：测试补丁打在某模块的符号上，改导入方式后补丁静默失效（测试仍绿）

## 6. AI 能力边界

- 无法判断真实性能与内存占用（需要 profiling）。
- 无法验证依赖真实外部服务的行为（必须 mock，并说明 mock 与真实的差异）。
- 无法判断"测试是否真的执行了"——收集 0 用例的 exit code 与成功不同，必须显式检查。

## 7. SURVEY 勘察映射

- **D-DATA**：ORM 模型定义、迁移目录、存量数据样例、唯一约束
- **D-DOMAIN**：service 层入口、现有测试的 fixture 边界
- **D-INTERFACE**：公开 API 的 pydantic schema / 函数签名（改名即破坏契约）
- **D-VISUAL / D-INTERACTION**：仅当项目含前端模板；否则不适用

## 8. 测试策略约定

- 表驱动 + `pytest.mark.parametrize`，一个行为多条输入。
- 失败样例必须显式断言"应失败"（`pytest.raises`），否则只测了正确路径。
- 用 `tmp_path` 而非硬编码临时目录；用 `monkeypatch` 而非改全局。
- 涉及并发的代码必须有 `-p no:randomly` 或固定顺序，避免偶发绿。
