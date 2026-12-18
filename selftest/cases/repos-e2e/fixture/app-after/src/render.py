"""排班展示渲染：把有序区间列表渲染成展示文本。"""

__all__ = ["format_span", "render_schedule"]


def format_span(span) -> str:
    """把一个区间格式化为展示文本（start-end）。"""
    return f"{span.start}-{span.end}"


def render_schedule(intervals) -> str:
    """把按开始时间升序的区间列表渲染成一行展示文本。

    空列表返回空字符串，不抛异常；不重新排序、不合并区间。
    """
    return "、".join(format_span(span) for span in intervals)
