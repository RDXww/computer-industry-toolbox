import unittest
from pathlib import Path

from toolbox.core import ToolError
from toolbox.tools import build_registry
from toolbox.tools.interpreter import expression


FIXTURES = Path(__file__).parent / "fixtures"


class InterpreterTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, **params):
        result = self.registry.run(f"interpreter.{tool}", params)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, expected_code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"interpreter.{tool}", params, lang)
            self.assertIs(result["ok"], False, result)
            self.assertEqual(result["error"]["code"], expected_code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_expression_assignments_arithmetic_and_functions(self):
        data = self.convert(
            "expression",
            program="x = 2\ny = 3\nmax(x, y) * (x + 1) + sqrt(16)",
        )
        self.assertEqual(data["result"], 13.0)
        self.assertEqual(data["variables"], {"x": 2, "y": 3})
        self.assertGreater(data["steps"], 0)

    def test_expression_builtins_and_constants(self):
        data = self.convert("expression", program="round(sin(pi / 2), 3) + abs(-4) + min(2, 7)")
        self.assertEqual(data["result"], 7.0)

    def test_expression_rejects_unknown_names_and_division_by_zero(self):
        self.assert_error("expression", "expression_unknown_name", program="missing + 1")
        self.assert_error("expression", "expression_division_zero", program="10 / (2 - 2)")
        self.assert_error("expression", "expression_assignment", program="pi = 3")

    def test_expression_step_limit(self):
        self.assert_error("expression", "interpreter_step_limit", program="1 + 2 + 3", step_limit=2)

    def test_round_invalid_ndigits_reports_field_bilingually(self):
        # 注册表路径：round(1.5, 1.5) 的第二参数是 float，命中 _round 非 int 分支。
        for lang in ("zh-CN", "en"):
            result = self.registry.run(
                "interpreter.expression", {"program": "round(1.5, 1.5)"}, lang
            )
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], "expression_function")
            message = result["error"]["message"]
            # C-M1 回归：缺 field 时模板会渲染字面量 “None”。
            self.assertNotIn("None", message)
            self.assertIn("round", message)
        # 表达式语言没有字符串字面量，round(1.5,"x") 会先在词法阶段报 invalid_expression；
        # 因此直接对 _round 分支以字符串 ndigits 锁定 field 传参（与 float 分支同一处 raise）。
        for bad_ndigits in (1.5, "x"):
            with self.subTest(ndigits=bad_ndigits):
                with self.assertRaises(ToolError) as context:
                    expression._round([1.5, bad_ndigits])
                self.assertEqual(context.exception.code, "expression_function")
                self.assertEqual(context.exception.field, "round")

    def test_brainfuck_hello_world(self):
        code = "++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++++++..+++.>>.<-.<.+++.------.--------.>>+.>++."
        data = self.convert("brainfuck", code=code)
        self.assertEqual(data["output"], "Hello World!\n")
        self.assertGreater(data["steps"], 0)

    def test_brainfuck_input_output_and_wrapping_cells(self):
        data = self.convert("brainfuck", code=",.", input="A")
        self.assertEqual(data["output"], "A")
        self.assertEqual(data["input_consumed"], 1)
        self.assertEqual(self.convert("brainfuck", code="-." )["output"], "\xff")

    def test_brainfuck_brackets_and_step_limit(self):
        self.assert_error("brainfuck", "brainfuck_brackets", code="[")
        self.assert_error("brainfuck", "interpreter_step_limit", code="+[+]", step_limit=20)

    def test_lisp_factorial(self):
        program = (FIXTURES / "factorial.lisp").read_text(encoding="utf-8")
        data = self.convert("lisp", program=program)
        self.assertEqual(data["result"], 720)
        self.assertGreater(data["steps"], 0)
        self.assertEqual(self.convert("lisp", program=program + "\n(factorial 0)")["result"], 1)

    def test_lisp_fib(self):
        program = (FIXTURES / "fib.lisp").read_text(encoding="utf-8")
        self.assertEqual(self.convert("lisp", program=program)["result"], 55)
        for index, expected in ((0, 0), (1, 1), (7, 13)):
            with self.subTest(index=index):
                data = self.convert("lisp", program=program + f"\n(fib {index})")
                self.assertEqual(data["result"], expected)

    def test_lisp_integer_arithmetic_and_lazy_if(self):
        cases = (
            ("(define value -7) (+ (* 2 3 4) (- value) (/ value 2) (% 7 3))", 28),
            ("(if (<= 4 4) 42 (/ 1 0))", 42),
            ("(if (> 2 3) missing -5)", -5),
        )
        for program, expected in cases:
            with self.subTest(program=program):
                result = self.convert("lisp", program=program)["result"]
                self.assertIs(type(result), int)
                self.assertEqual(result, expected)

    def test_lisp_lexical_closures_and_run_isolation(self):
        program = """
            (define (make-adder offset) (lambda (value) (+ offset value)))
            (define add-three (make-adder 3))
            ((lambda (offset) (add-three 4)) 100)
        """
        self.assertEqual(self.convert("lisp", program=program)["result"], 7)
        self.assert_error("lisp", "lisp_unknown_name", program="(add-three 4)")

    def test_lisp_syntax_and_call_errors(self):
        for program in ("(+ 1 2", "1)", "()", "(if 1 2)", "(lambda (arg arg) arg)", "(define 1 2)"):
            with self.subTest(program=program):
                self.assert_error("lisp", "invalid_lisp", program=program)
        self.assert_error("lisp", "lisp_arity", program="((lambda (arg) arg) 1 2)")
        self.assert_error("lisp", "lisp_arity", program="(= 1)")
        self.assert_error("lisp", "lisp_not_callable", program="(1 2)")
        self.assert_error("lisp", "lisp_expected_integer", program="(+ 1 (lambda () 2))")
        self.assert_error("lisp", "lisp_division_zero", program="(/ 10 0)")

    def test_lisp_tail_calls_and_step_limit(self):
        program = "(define (down count) (if count (down (- count 1)) 42)) (down 1500)"
        self.assertEqual(self.convert("lisp", program=program)["result"], 42)
        self.assert_error("lisp", "invalid_step_limit", program="1", step_limit=0)
        self.assert_error(
            "lisp", "interpreter_step_limit", program="(define (loop) (loop)) (loop)", step_limit=50,
        )

    def test_lisp_size_and_depth_limits(self):
        self.assert_error("lisp", "lisp_input_too_large", program="1" * 1_048_577)
        self.assert_error("lisp", "lisp_number_too_large", program="9" * 1001)
        self.assert_error("lisp", "lisp_number_too_large", program="(+ 1 " + "9" * 1000 + ")")
        self.assert_error("lisp", "lisp_depth_limit", program="(" * 257 + "1" + ")" * 257)
        self.assert_error("lisp", "lisp_depth_limit", program="(define (loop) (+ 1 (loop))) (loop)")

    def test_stack_vm_print_loop(self):
        program = (FIXTURES / "print_1_to_5.asm").read_text(encoding="utf-8")
        data = self.convert("stack_vm", program=program, step_limit=45)
        self.assertEqual(data["output"], "1\n2\n3\n4\n5\n")
        self.assertEqual(data["stack"], [])
        self.assertEqual(data["steps"], 45)
        instructions = data["instructions"]
        self.assertEqual(len(instructions), 12)
        self.assertEqual(instructions[6], {"line": 8, "opcode": "jz", "operand": 10})
        self.assertEqual(instructions[9], {"line": 11, "opcode": "jmp", "operand": 1})
        self.assert_error("stack_vm", "interpreter_step_limit", program=program, step_limit=44)

    def test_stack_vm_arithmetic_print_and_halt(self):
        program = "PUSH -3 ; first\r\n\r\npush +2\nsub\ndup\nprint\nhalt\npop"
        data = self.convert("stack_vm", program=program)
        self.assertEqual(data["stack"], [-5])
        self.assertEqual(data["output"], "-5\n")
        self.assertEqual(data["steps"], 6)
        self.assertEqual(data["instructions"][1], {"line": 3, "opcode": "push", "operand": 2})

    def test_stack_vm_assembly_errors_before_execution(self):
        cases = (
            ("; empty", "vm_empty_program"),
            ("pop\ninvalid", "vm_unknown_opcode"),
            ("push", "vm_invalid_operand"),
            ("push 1 2", "vm_invalid_operand"),
            ("pop 1", "vm_invalid_operand"),
            ("1bad: halt", "vm_invalid_label"),
            ("loop: dup\nloop: halt", "vm_duplicate_label"),
            ("halt\njmp missing", "vm_invalid_jump"),
            ("jz end\nend:", "vm_invalid_jump"),
        )
        for program, code in cases:
            with self.subTest(program=program):
                self.assert_error("stack_vm", code, program=program)

    def test_stack_vm_underflow_and_integer_overflow(self):
        for program in ("pop", "dup", "print", "here: jz here", "push 1\nadd", "push 1\nsub"):
            with self.subTest(program=program):
                self.assert_error("stack_vm", "vm_stack_underflow", program=program)
        for program in ("push 9223372036854775808", "push -9223372036854775808\npush 1\nsub"):
            with self.subTest(program=program):
                self.assert_error("stack_vm", "vm_integer_overflow", program=program)

    def test_stack_vm_execution_limits(self):
        self.assert_error("stack_vm", "invalid_step_limit", program="halt", step_limit=0)
        self.assert_error("stack_vm", "interpreter_step_limit", program="again: jmp again", step_limit=5)
        self.assert_error("stack_vm", "vm_input_too_large", program=" " * 1_048_577)
        self.assert_error("stack_vm", "vm_instruction_limit", program="halt\n" * 65_537)
        self.assert_error("stack_vm", "vm_stack_limit", program="loop: push 1\njmp loop", step_limit=150000)
        self.assert_error(
            "stack_vm", "vm_output_limit", program="loop: push -9223372036854775808\nprint\njmp loop",
            step_limit=150000,
        )

    def test_interpreter_metadata_is_bilingual_and_registered(self):
        tools = [tool for tool in self.registry.list_tools() if tool["group"] == "interpreter"]
        self.assertEqual(
            [tool["id"] for tool in tools],
            ["interpreter.expression", "interpreter.brainfuck", "interpreter.lisp", "interpreter.stack_vm"],
        )
        for tool in tools:
            english = self.registry.get(tool["id"], "en")
            self.assertEqual(tool["group_name"], "内置解释器")
            self.assertEqual(english["group_name"], "Built-in interpreters")
            self.assertNotEqual(tool["name"], english["name"])
            for chinese_param, english_param in zip(tool["params"], english["params"], strict=True):
                self.assertNotEqual(chinese_param["label"], english_param["label"])


if __name__ == "__main__":
    unittest.main()
