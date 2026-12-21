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
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]

import lexicon                                     # noqa: E402
import check_l0                                    # noqa: E402
import check_spec                                  # noqa: E402
import check_granularity                           # noqa: E402
import check_backcheck                             # noqa: E402
import check_reality                               # noqa: E402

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
check("英文空断言被识别", check_spec.weak_assert_in("The API returns success") == "returns success")
check("带可观测结果的断言不误报",
      check_spec.weak_assert_in("Returns 200 and field value equals 3") == "")
check("英文触发面覆盖空/越权",
      check_spec.trigger_hit("空", "When the input is empty")
      and check_spec.trigger_hit("越权", "other user accesses the record"))
check("维度必答关键词支持英文",
      lexicon.any_term("The button shows a loading state", check_spec.DIMENSION_REQUIRED["D-INTERACTION"])
      and lexicon.any_term("migration keeps existing data", check_spec.DIMENSION_REQUIRED["D-DATA"]))
check("质量属性量化支持英文单位",
      bool(check_spec.QUANTIFIED.search("latency < 200ms")) and bool(check_spec.QUANTIFIED.search("within 2 seconds")))
# 4. L2/L3/L4 语义枚举英文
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

if fails:
    print(f"[FAIL] lang-bilingual: {len(fails)} 项不符合期望: {fails}")
    sys.exit(1)
print("[OK] lang-bilingual：中英切句/数字单位/语义提示/词边界全部符合期望")
