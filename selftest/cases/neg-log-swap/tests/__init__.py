"""夹具本地路径引导。

src/ 布局的包在没有安装的情况下不可导入；真实项目里这一步由
`pip install -e .` 或 pytest 的 pythonpath 配置完成。本夹具不引入打包依赖，
用三行 sys.path 顶替，避免为了一次状态机验证去装构建工具链。
"""
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
