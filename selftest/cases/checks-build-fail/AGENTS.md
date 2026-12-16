# AGENTS — 项目级命令契约

> 这个用例只钉一件事：**测试能过，不代表工程能编译**。
> build 被配成一条必然失败的命令，test 是能过的。旧版 gate 只跑 test，
> 于是「单测全绿、工程编译不过」可以一路到 G3；--run-checks 起来之后，
> 第一步就把 build 的失败拦下来。

## 命令契约

- build：`exit 3`
- test：`echo "ok 1 - test_merge"`
