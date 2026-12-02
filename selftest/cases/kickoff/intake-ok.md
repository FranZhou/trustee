# INTAKE — 宽限期顺延

## 需求原文

路径：req.md

## 目标

付费用户在宽限期内续费后，能拿回完整的 30 天，而不是从当天重新计时。

## 不做清单

- 不动发票与退款流程
- 不改数据库 schema

## 验收口径

`swift test --filter RenewalTests` 全绿，且到期日 = 原到期日 + 30 天；同一 paymentId 重复回调不延长。

## 范围边界

Billing 模块（Sources/BillingCore）

## 约束

- 必须兼容已存在的历史订阅记录（老数据不迁移）
- 单次续费接口 p99 < 200ms

## 已知现状

Sources/BillingCore/Subscription.swift 的 extendExpiry 当前用 Date() + 30d

## 授权红线

删数据、改 schema、加依赖、发版
