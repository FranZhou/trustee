import unittest
from view import render

class ViewTest(unittest.TestCase):
    def test_render(self):
        self.assertEqual(render(1), "1")
