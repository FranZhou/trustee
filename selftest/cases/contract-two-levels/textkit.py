"""单文件工具库：没有 pyproject / setup.py / 包目录。"""


def wrap(text: str, width: int) -> list[str]:
    """按词折行，宽度不足时单词独占一行。"""
    if width <= 0:
        raise ValueError(f"width must be positive: {width}")
    out, line = [], ""
    for word in text.split():
        if not line:
            line = word
        elif len(line) + 1 + len(word) <= width:
            line += " " + word
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out
