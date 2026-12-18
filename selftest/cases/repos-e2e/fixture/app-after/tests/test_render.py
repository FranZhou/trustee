import unittest

from render import format_span, render_schedule


class Seg:
    def __init__(self, start, end):
        self.start = start
        self.end = end


class TestRender(unittest.TestCase):
    def test_format_span(self):
        self.assertEqual(format_span(Seg(0, 9)), "0-9")

    def test_render_schedule(self):
        self.assertEqual(render_schedule([Seg(0, 3), Seg(5, 9)]), "0-3、5-9")

    def test_render_empty(self):
        self.assertEqual(render_schedule([]), "")

    def test_render_keeps_order(self):
        self.assertEqual(render_schedule([Seg(8, 9), Seg(0, 2)]), "8-9、0-2")

    def test_render_contract(self):
        class WireSpan:
            start = 0
            end = 9

        self.assertEqual(render_schedule([WireSpan()]), "0-9")
