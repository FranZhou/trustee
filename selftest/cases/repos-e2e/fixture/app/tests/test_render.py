import unittest

from render import format_span


class Seg:
    def __init__(self, start, end):
        self.start = start
        self.end = end


class TestRender(unittest.TestCase):
    def test_format_span(self):
        self.assertEqual(format_span(Seg(0, 9)), "0-9")
