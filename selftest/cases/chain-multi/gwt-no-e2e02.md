# GWT — 到期日多端展示（多仓多链路夹具）

## AC-01a — CT-01 生产侧：服务端写入的到期日为 D + 30 天，接口返回 expires_at 字段

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- Contract Edge：CT-01
- 验证侧：生产侧
- 端到端：E2E-01
- Given：会员到期日为 D，当前时间在 D 后第 3 天
- When：完成续费且支付校验通过
- Then：服务端写入的到期日为 D + 30 天，接口返回 expires_at 字段
- 证据钩子：`pytest -k test_extend_within_grace`
- 证据强度：auto

## AC-01b — CT-01 消费侧：页面显示的新到期日与接口返回一致

- parent：DS-02
- 对应需求：RS-02
- 类型：Happy Path
- 维度：D-INTERFACE
- Contract Edge：CT-01
- 验证侧：消费侧
- 端到端：E2E-01
- 起始状态：S-02
- Given：接口返回 expires_at 为新到期日
- When：用户回到 App 刷新页面
- Then：页面显示的新到期日与接口返回一致
- 证据钩子：`pytest -k test_show_expiry_contract`
- 证据强度：auto

## AC-02a — CT-02 生产侧：查询接口返回的到期日字段与续费后写入值一致

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- Contract Edge：CT-02
- 验证侧：生产侧
- 端到端：E2E-01
- Given：会员完成续费并写入新到期日
- When：客服后台按服务端查询接口读取字段
- Then：查询接口返回的到期日字段与续费后写入值一致
- 证据钩子：`pytest -k test_support_query_contract`
- 证据强度：auto

## AC-02b — CT-02 消费侧：页面展示的到期日与接口返回一致，不出现旧值

- parent：DS-01
- 对应需求：RS-01
- 类型：边界
- 维度：D-DOMAIN
- Contract Edge：CT-02
- 验证侧：消费侧
- 端到端：E2E-01
- Given：客服后台读到的到期日字段为新值
- When：客服打开会员详情页
- Then：页面展示的到期日与接口返回一致，不出现旧值
- 证据钩子：`pytest -k test_support_display_contract`
- 证据强度：auto

## 失败样例（必填，防测试只认正确路径）

| 场景 | 输入 | 期望失败方式 |
|---|---|---|
| 超出宽限期 | 到期后第 8 天续费 | 不走顺延分支，从当前时间起算 |
| 重复回调 | 同一 payment_id 二次到达 | 只延长一次，到期日不再变化 |
