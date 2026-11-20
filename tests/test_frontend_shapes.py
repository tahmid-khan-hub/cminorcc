import sys
import unittest
sys.path.insert(0, ".")
from cminor.frontend import run_frontend
from cminor.ast_nodes import IfStmt

def main_items(src):
    r = run_frontend(src, "<test>")
    assert r.ok, r.diags.items[0].format()
    return r.program.functions[0].body.items

class ShapeTests(unittest.TestCase):
    def test_else_binds_to_nearest_if(self):
        items = main_items(
            "int main(void) {\n int x = 0;\n"
            " if (1) if (0) x = 1; else x = 2;\n return x - 2;\n}\n")
        outer = items[1]
        self.assertIsInstance(outer, IfStmt)
        self.assertIsNone(outer.otherwise) # outer has no else
        self.assertIsInstance(outer.then, IfStmt)
        self.assertIsNotNone(outer.then.otherwise) # inner owns the else

    def test_braces_move_the_else_to_the_outer_if(self):
        items = main_items(
            "int main(void) {\n int x = 0;\n"
            " if (1) { if (0) x = 1; } else x = 2;\n return x - 2;\n}\n")
        outer = items[1]
        self.assertIsNotNone(outer.otherwise) # outer owns the else
        inner = outer.then.items[0]
        self.assertIsNone(inner.otherwise)

if __name__ == "__main__":
    unittest.main()