#!/bin/sh
# 把基线日志搬进 v3 阶段目录，模拟"按新布局放文件"的项目。
# 1.9.1 之前 check_reality 与 gate 都只在文档旁边/项目根找裸文件名，
# 于是布局正确的项目会被判成"基线不存在"，人再补一份重复日志把问题掩盖掉。
set -e
mkdir -p .trustee/SURVEY
mv baseline_tests.txt .trustee/SURVEY/
mv baseline_tests.txt.meta.json .trustee/SURVEY/
