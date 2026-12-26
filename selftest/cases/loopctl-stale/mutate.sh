#!/bin/sh
# 模拟"放行之后又改了文档"这一步；selftest 无法在两次 check 之间改文件，只能借脚本
printf "追加的改动\n" >> .trustee/SPEC/spec.md
