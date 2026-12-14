# 续费报价接口

POST /renewal/quote — 入参 plan_id、seats；返回 quote_id、total、discount。
失败语义：plan_id 不存在返回 404；已过期套餐返回 409。
