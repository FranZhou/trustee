#!/usr/bin/env python3
"""语言无关性回归：脚本不假设正文是中文，也不因英文写法误杀或漏掉结构裁决。

语言理解由模型负责；这里只锁住脚本侧的近似行为：
  - 中英句子都能切句（句点不吃小数点/缩写，英文长句不被整段吞掉）；
  - 数字与单位按语义归一（30 seconds ≡ 30 秒），否定/情态词中英一致；
  - 必然拦截的关键词判据接受英文等价写法（空断言、触发面、未决词、意图/活跃性）；
  - 拉丁词按词边界匹配，命令参数/标识符里的词不冒充正文关键词。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts" / d) if d else str(ROOT / "scripts")
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import lexicon                                     # noqa: E402
import check_l0                                    # noqa: E402
import check_spec                                  # noqa: E402
import check_granularity                           # noqa: E402
import check_backcheck                             # noqa: E402
import check_reality                               # noqa: E402
import check_review                                # noqa: E402
import check_units                                 # noqa: E402
import check_sources                               # noqa: E402
import check_evidence                              # noqa: E402
import verify_evidence                             # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool) -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name}")
    if not cond:
        fails.append(name)


# 1. 中英切句
sents = check_l0.split_clauses(
    "The cart must persist across restarts. The total must not change!\n"
    "See e.g. docs for v1.2 details; then retry?")
check("英文句点/叹号/问号切句且不吃小数与缩写",
      len(sents) >= 4 and any("persist across restarts" in s for s in sents)
      and any("must not change" in s for s in sents)
      and not any("v1.2 details" in s and s.startswith("See e.g") is False for s in sents))
# 2. 数字与单位归一 + 否定/情态
check("数字+单位跨语言归一（30 days = 30 天 = 30 days）",
      check_l0.facts("within 30 days") == check_l0.facts("30 天") == {"30day"})
check("百分比/毫秒归一", check_l0.facts("latency 200 ms, 5% off") >= {"200ms", "5%"})
check("英文否定词与肯定词",
      check_l0.has_neg("Data must not be lost") and check_l0.has_pos("Users may retry"))
check("英文情态/量词漂移给出提示",
      bool(check_l0.fidelity_drift("All items must be saved", "保存")))
# 3. fail-closed 关键词判据：英文写法
check("可核对锚点：文件:行号/反引号/ID/测试名/计数",
      lexicon.has_anchor("`grep -rn x src` 命中 2 处")
      and lexicon.has_anchor("见 src/app.py:12")
      and lexicon.has_anchor("test_renewal_basic 覆盖")
      and lexicon.has_anchor("依据：ADR-0003")
      and not lexicon.has_anchor("读源码确认过，没问题"))
check("英文空断言被识别", check_spec.weak_assert_in("The API returns success") == "returns success")
check("带可观测结果的断言不误报",
      check_spec.weak_assert_in("Returns 200 and field value equals 3") == "")
check("英文触发面覆盖空/越权",
      check_spec.trigger_hit("空", "When the input is empty")
      and check_spec.trigger_hit("越权", "other user accesses the record"))
check("显式字段判定：查询范围/迁移按字段取值，不扫词表",
      check_spec.explicit_field("- 查询范围：不影响查询范围", "查询范围") == "不影响查询范围"
      and check_spec.explicit_field("- 迁移：回填旧数据，失败可回滚", "迁移").startswith("回填"))
check("质量属性量化支持英文单位",
      bool(check_spec.QUANTIFIED.search("latency < 200ms")) and bool(check_spec.QUANTIFIED.search("within 2 seconds")))
# 4. 追溯层 L2/L3/L4 语义枚举英文
check("未决词/模糊判据支持英文",
      bool(check_granularity.hit(check_granularity.UNDECIDED, "will be decided later"))
      and bool(check_granularity.hit(check_granularity.VAGUE_JUDGEMENT, "works as expected")))
check("backcheck verdict 英文归一",
      check_backcheck.norm_verdict("holds") == "成立"
      and check_backcheck.norm_verdict("partial") == "部分"
      and check_backcheck.norm_verdict("fails") == "不成立")
check("reality 意图/活跃性英文别名",
      check_reality.INTENT_ALIASES["有意"][0] == "intentional"
      and any(check_reality.lexicon.term_in("feature flag: enabled", a)
              for a in check_reality.LIVENESS_ALIASES["开关"]))
# 5. 拉丁词边界：标识符/参数里的词不冒充关键词
check("词边界：entry 不匹配 snake_case 测试名",
      not lexicon.term_in("test_limit_from_entry", "entry"))
check("词边界：must 不匹配 mustard",
      not lexicon.term_in("mustard", "must") and lexicon.term_in("it must work", "must"))
check("词边界：can 不匹配 can't（否定/肯定不混淆）",
      not lexicon.term_in("can't retry", "can")
      and check_l0.has_neg("can't retry") and not check_l0.has_pos("can't retry"))
check("英文常见词形：复数/-ing/-e→-ing 近似匹配，命令名不扩写",
      lexicon.term_in("When errors occur", "error")
      and check_spec.trigger_hit("失败", "When validation errors occur")
      and lexicon.term_in("retrying the request", "retry")
      and lexicon.term_in("migrating legacy data", "migrate")
      and lexicon.term_in("retries are bounded", "retry")
      and not lexicon.term_in("finding: symbol exists", "find", inflect=False))
check("must not 不误报为缺「必须」",
      check_l0.fidelity_drift("Data must not be lost", "数据不得丢失") == []
      and "情态『不得』" in check_l0.fidelity_drift("Data must not be lost", "数据必须保留"))
check("backcheck verdict 归一按词头：not sure/none 不被当成 no",
      check_backcheck.norm_verdict("not sure") == "not sure"
      and check_backcheck.norm_verdict("no") == "不成立"
      and check_backcheck.norm_verdict("yes (verified)") == "成立"
      and check_backcheck.norm_verdict("partial: one gap") == "部分")
check("verify_evidence：命中数不重复、英文 matches 不被当成路径",
      verify_evidence.claimed_counts("命中 2 处") == [2]
      and verify_evidence.claimed_counts("found 3 matches") == [3]
      and verify_evidence.first_pattern('rg -n "foo" src — 3 matches')[1] == ["src"])
check("P0 不可逆改由显式字段声明：parse_findings 读取不可逆步骤",
      check_review.parse_findings([
          "### [P0-1] duplicate charge on replay",
          "- 文件：docs/x.py:10",
          "- 级别依据：high",
          "- 不可逆步骤：double charge already settled, cannot be rolled back",
      ])[0]["irreversible"].startswith("double charge"))
check("section 别名大小写不敏感（### New Symbols）",
      check_units.subsection("### New Symbols\n| a |", check_units.SYMBOL_SECTION) is not None)
check("evidence 的 build/lint 槽位接受英文未配置/不新增与 no change",
      check_evidence.has_reason("not configured: no build step in repo",
                                r"未配置|not configured|not applicable")
      and bool(check_evidence.NOT_CONFIGURED_RE.search("Not configured: no lint tool"))
      and bool(check_evidence.NO_NEW_RE.search("no new findings: 0"))
      and "no changes" in check_evidence.NO_CHANGE)
import tempfile                                      # noqa: E402
with tempfile.TemporaryDirectory() as _td:
    _root = Path(_td)
    (_root / "spec.md").write_text("# SPEC\n\n来源 SRC-01。\n", encoding="utf-8")
    _src = (_root / "sources.md")
    _src.write_text(
        "# SOURCES\n\n## 可用外部能力\n\n"
        "| ID | 类型 | 名称 / 工具 | 能提供什么 | 可用性 | 取用边界 |\n"
        "|---|---|---|---|---|---|\n"
        "| SRC-01 | MCP | doc search | field and error code definitions | available | read-only |\n\n"
        "## 取用记录\n\n"
        "| ID | 来源 | 取到的信息 | 落点 | 采用/拒绝 | 理由 |\n"
        "|---|---|---|---|---|---|\n"
        "| U-01 | SRC-01 | expires_at field definition | spec.md | adopt | matches source |\n\n"
        "## 冲突与裁决\n\n"
        "- no conflict: field name matches requirements document\n",
        encoding="utf-8")
    _probs = check_sources.check(_src.read_text(encoding="utf-8"), _root)
check("sources 英文可用性/采用/枚举与无冲突声明被接受", _probs == [])

if fails:
    print(f"[FAIL] lang-bilingual: {len(fails)} 项不符合期望: {fails}")
    sys.exit(1)
print("[OK] lang-bilingual：中英切句/数字单位/语义提示/词边界全部符合期望")
