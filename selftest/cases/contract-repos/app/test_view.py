import unittest
from view import label

class T(unittest.TestCase):
    def test_label(self):
        self.assertEqual(label(3), "n=3")

if __name__ == "__main__":
    unittest.main()
