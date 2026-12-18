"""排班展示渲染：把单个区间格式化为展示文本。"""

__all__ = ["format_span"]


def format_span(span) -> str:
    """把一个区间格式化为展示文本（start-end）。"""
    return f"{span.start}-{span.end}"
