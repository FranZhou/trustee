# Web / JavaScript 适配包（adapter pack: web-js）

> 版本：0.1 | 状态：命令为常见配置，**未逐项实测**；首次使用须跑 `toolchain-probe.py` 校准。
> 平台无关的方法论见上级 `references/`。

## 1. 识别信号

`package.json`。同时存在多个包管理器锁文件时，以 lockfile 为准（`pnpm-lock.yaml` > `yarn.lock` > `package-lock.json`）。

## 2. 能力探测陷阱

| 陷阱 | 事实 | 对策 |
|---|---|---|
| 依赖未安装 | `npm test` 报 command not found | 先确认 `node_modules` 存在，否则先 install |
| 锁文件漂移 | `package.json` 与 lock 不一致，CI 与本地行为不同 | 用 `npm ci` / `pnpm i --frozen-lockfile` |
| 无 test 脚本 | `npm test` 是默认的 "no test specified" 占位 | 必须判断脚本内容，不能只看键存在 |
| runner 二义 | 同时装了 jest 与 vitest | 从 scripts 或配置文件名判定，判定不了就升级 |
| ESM/CJS 混用 | 单测通过但运行时报 `require is not defined` | 测试覆盖到入口文件，不只覆盖工具函数 |
| 异步断言未 await | 测试永远绿 | 禁裸 `expect` 在 promise 回调外；lint 规则 `no-floating-promises` |

## 3. 命令契约（五槽位）

```bash
# build
npm run build

# test（runner 由 package.json 判定）
npx jest --verbose          # 或 npx vitest run --reporter=verbose

# test-log —— replay_gate 可解析（✓/✗ 行）
npx jest --verbose 2>&1 | tee baseline_tests.txt

# lint
npm run lint                # 或 npx eslint .

# coverage
npx jest --coverage         # 或 npx vitest run --coverage
```

写契约时把 `npx` 换成项目实际包管理器（`pnpm exec` / `yarn`）。

## 4. 验收证据强度映射

| 验证手段 | 强度 | 说明 |
|---|---|---|
| 单元测试（jest / vitest） | auto | D-DOMAIN 主证据 |
| 组件测试（Testing Library） | auto | 断言可访问性角色与用户可见行为，不测 className |
| E2E（Playwright / Cypress） | auto（有限） | D-INTERACTION 主证据；须固定浏览器版本 |
| 视觉回归（截图对比） | auto（有限） | 只锁关键布局，像素级快照极易碎 |
| 手动走查（浏览器 / 多分辨率） | manual | D-VISUAL 主证据，需截图产物 |
| "我在本地跑过没问题" | self | 不计分 |

## 5. 隐性耦合清单

1. **CSS 类名与选择器字符串**：被测试、脚本、埋点按字符串引用，改样式名静默失效
2. **i18n key**：代码里的 `t('some.key')` 与翻译文件靠字符串约会
3. **路由路径字符串**：`navigate('/user/:id')` 与路由表分离
4. **环境变量**：`import.meta.env.X` / `process.env.X`，缺失时是 `undefined` 而不报错
5. **localStorage / sessionStorage key**：与历史数据格式绑定
6. **事件名与事件总线**：字符串事件跨模块，类型系统看不见
7. **构建别名**：`@/` 之类的 webpack/vite alias，测试与运行时配置不同步

## 6. AI 能力边界

- 无法判断真实浏览器渲染结果（布局、字体、滚动行为）——需要截图产物。
- 无头浏览器只能证明"能跑"，不能证明"看起来对"。
- 无法评估真实网络时序（必须 mock，并说明 mock 与真实的差异）。

## 7. SURVEY 勘察映射

- **D-VISUAL**：设计 token 定义位置、全局样式入口、组件库版本
- **D-INTERACTION**：路由表、状态管理 store 结构、既有加载/空/错误态组件
- **D-DATA**：API 层封装位置、序列化/反序列化边界、本地缓存 key 清单
- **D-DOMAIN**：纯函数与副作用的边界、既有测试的 mock 策略

## 8. 测试策略约定

- 测用户可见行为，不测实现细节（不查内部 state、不查 className）。
- 网络层用 MSW 之类在请求边界 mock，而不是 mock 自己的封装函数。
- 每个失败路径至少一条用例（超时、4xx、空数据）。
- 快照测试只用于稳定结构；频繁变动的 UI 用显式断言替代。
