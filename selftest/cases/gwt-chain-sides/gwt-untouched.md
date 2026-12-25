# GWT — 续费链路按侧验证（夹具）

## AC-01a — 生产侧：服务端写入新的到期日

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

## AC-01b — 消费侧：客户端展示接口返回的新到期日

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-INTERFACE
- Contract Edge：CT-01
- 验证侧：消费侧
- Given：接口返回 expires_at 为新到期日
- When：用户回到 App 刷新页面
- Then：页面显示的新到期日与接口返回一致
- 证据钩子：`pytest -k test_show_expiry_contract`
- 证据强度：auto

## AC-02a — 未被本轮触及的 Contract Edge 也来挂 AC

- parent：DS-01
- 对应需求：RS-02
- 类型：Happy Path
- 维度：D-INTERFACE
- Contract Edge：CT-02
- 验证侧：生产侧
- Given：客服后台读取到期日
- When：后台刷新查询
- Then：显示与接口一致的到期日
- 证据钩子：`pytest -k test_cs_expiry`
- 证据强度：auto

## 失败样例（必填，防测试只认正确路径）

| 场景 | 输入 | 期望失败方式 |
|---|---|---|
| 超出宽限期 | 到期后第 8 天续费 | 不走顺延分支，从当前时间起算 |
