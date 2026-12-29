import json
import sys
import unittest

from toolbox.tools import build_registry


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, text, **params):
        result = self.registry.run(f"format.{tool}", {"text": text, **params})
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, text, code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"format.{tool}", {"text": text, **params}, lang)
            self.assertIs(result["ok"], False, result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)
        return messages

    def test_json_unescaped_chinese_and_empty_containers(self):
        source = r'{"城市":"\u5317\u4eac", "空": [ {}, [] ]}'
        pretty = '{\n  "城市": "北京",\n  "空": [\n    {},\n    []\n  ]\n}'
        self.assertEqual(self.convert("json", source), pretty)
        self.assertEqual(self.convert("json", pretty, mode="minify"), '{"城市":"北京","空":[{},[]]}')
        self.assertEqual(self.convert("json", pretty, mode="validate"), {"valid": True})

    def test_json_preserves_strings_duplicate_keys_and_numbers(self):
        source = r'{"键":"a  b,{\"\n[]}","键":-0,"小数":1.2300e+90,"整数":' + "7" * 5000 + "}"
        pretty = self.convert("json", source)
        self.assertEqual(self.convert("json", pretty, mode="minify"), source)
        for scalar in ("true", "false", "null", '"中文"', "-3.5"):
            self.assertEqual(self.convert("json", " \t" + scalar + "\r\n"), scalar)

    def test_json_deep_nesting_all_modes(self):
        limit = sys.getrecursionlimit()
        source = '{"层":[' * 750 + '"中文"' + ']}' * 750
        pretty = self.convert("json", source)
        self.assertIn('\n' + '  ' * 1500 + '"中文"\n', pretty)
        self.assertEqual(self.convert("json", pretty, mode="minify"), source)
        self.assertEqual(self.convert("json", source, mode="validate"), {"valid": True})
        self.assert_error("json", source[:-1], "invalid_json", mode="validate")
        self.assertEqual(sys.getrecursionlimit(), limit)

    def test_json_rejects_malformed_structures_in_all_modes(self):
        for source in (
            " \t", "{}[]", "[}", "[,1]", "[1,]", "[1 2]", "[01]", "1.", "false true",
            '{"x":}', '{"x":1,}', '{"x" 1}', '{1:2}', '{"x":1 "y":2}', '"a\nb"', r'"\q"',
        ):
            for mode in ("format", "minify", "validate"):
                with self.subTest(source=source, mode=mode):
                    self.assert_error("json", source, "invalid_json", mode=mode)
        messages = self.assert_error("json", '[1,\n  ]', "invalid_json", mode="validate")
        for message in messages:
            self.assertIn("2:3", message)

    def test_json_nonstandard_constants(self):
        for token in ("NaN", "Infinity", "-Infinity"):
            self.assert_error("json", f"[{token}]", "invalid_json_constant", mode="validate")
            self.assert_error("csv_json", '[{"a":' + token + "}]", "invalid_json_constant", mode="json_to_csv")

    def test_json_unicode_pairs_and_unpaired_surrogates(self):
        self.assertEqual(self.convert("json", r'"\ud83d\ude00"'), '"😀"')
        self.assert_error("json", r'"\ud800"', "invalid_unicode_text", mode="validate")
        self.assert_error("csv_json", r'[{"a":"\udc00"}]', "invalid_unicode_text", mode="json_to_csv")

    def test_xml_structure_namespaces_and_idempotence(self):
        source = '<?xml version="1.0"?><root xmlns:p="urn:test"><!--注释--><p:item>中&amp;文</p:item><b/></root>'
        expected = (
            '<?xml version="1.0"?>\n<root xmlns:p="urn:test">\n'
            '  <!--注释-->\n  <p:item>中&amp;文</p:item>\n  <b/>\n</root>'
        )
        self.assertEqual(self.convert("xml", source), expected)
        self.assertEqual(self.convert("xml", expected), expected)

    def test_xml_default_namespace_reset(self):
        source = '<a xmlns="urn:t"><b xmlns=""/></a>'
        self.assertEqual(self.convert("xml", source), '<a xmlns="urn:t">\n  <b xmlns=""/>\n</a>')

    def test_xml_preserves_mixed_content_and_significant_space(self):
        for source in (
            '<p>你好 <b>小王</b>！</p>', '<p xml:space="preserve"> <b/> <i/> </p>',
            '<p>  </p>', '<p><![CDATA[<正文>]]><br/></p>', '<p a="a&#10;b">&#13;</p>',
        ):
            with self.subTest(source=source):
                self.assertEqual(self.convert("xml", source), source)

    def test_xml_invalid_and_doctype(self):
        self.assert_error("xml", "<root><a></root>", "invalid_xml")
        self.assert_error("xml", '<!DOCTYPE root [<!ENTITY msg "text">]><root>&msg;</root>', "xml_doctype")

    def test_csv_quoted_comma_round_trip(self):
        source = '编号,地址\r\n001,"上海,浦东"\r\n'
        encoded = self.convert("csv_json", source)
        self.assertIn("上海,浦东", encoded)
        self.assertEqual(json.loads(encoded), [{"编号": "001", "地址": "上海,浦东"}])
        self.assertEqual(self.convert("csv_json", encoded, mode="json_to_csv"), source)

    def test_csv_quoted_newline_round_trip(self):
        for newline in ("\n", "\r\n", "\r"):
            with self.subTest(newline=newline):
                source = f'id,note\r\n1,"第一行{newline}第二行"\r\n2,末行\r\n'
                encoded = self.convert("csv_json", source, mode="csv_to_json")
                self.assertEqual(json.loads(encoded), [
                    {"id": "1", "note": "第一行" + newline + "第二行"},
                    {"id": "2", "note": "末行"},
                ])
                self.assertEqual(self.convert("csv_json", encoded, mode="json_to_csv"), source)

    def test_csv_escaped_quotes_empty_cells_and_bom(self):
        source = '"a,b",note,other\r\n1,"他说""你好,\n世界""",\r\n'
        encoded = self.convert("csv_json", "\ufeff" + source)
        self.assertEqual(json.loads(encoded), [{"a,b": "1", "note": '他说"你好,\n世界"', "other": ""}])
        self.assertEqual(self.convert("csv_json", encoded, mode="json_to_csv"), source)
        self.assertEqual(self.convert("csv_json", "id,name\n"), "[]")

    def test_csv_invalid_header_row_and_quoting(self):
        for header in ("a,a", "a,", "\r\n"):
            self.assert_error("csv_json", header, "invalid_csv_header")
        for row in ("a,b\n1", "a,b\n1,2,3"):
            self.assert_error("csv_json", row, "csv_column_count")
        self.assert_error("csv_json", 'a,b\n1,"未闭合\n', "invalid_csv")

    def test_json_to_csv_column_order_and_scalar_cells(self):
        source = '[{"b":1.2500,"a":true},{"c":null,"b":false,"d":"中文"}]'
        self.assertEqual(self.convert("csv_json", source, mode="json_to_csv"),
                         "b,a,c,d\r\n1.2500,true,,\r\nfalse,,,中文\r\n")
        self.assertEqual(self.convert("csv_json", "[]", mode="json_to_csv"), "")

    def test_json_to_csv_rejects_invalid_tables(self):
        for source in ('{}', '[1]', '[{}]', '[{"":1}]', '[{"x":[]}]', '[{"x":{}}]', '[{"x":1,"x":2}]'):
            with self.subTest(source=source):
                self.assert_error("csv_json", source, "invalid_json_table", mode="json_to_csv")
        self.assert_error("csv_json", '[{"x":1}', "invalid_json", mode="json_to_csv")

    def test_bilingual_metadata_and_binding(self):
        for tool in ("format.json", "format.xml", "format.csv_json"):
            zh = self.registry.get(tool)
            en = self.registry.get(tool, "en")
            self.assertEqual(zh["group_name"], "数据格式")
            self.assertEqual(en["group_name"], "Data formats")
            self.assertNotEqual(zh["name"], en["name"])
            for left, right in zip(zh["params"], en["params"], strict=True):
                self.assertNotEqual(left["label"], right["label"])
                for choice in left["choices"]:
                    self.assertNotEqual(left["choice_labels"][choice], right["choice_labels"][choice])
        self.assert_error("json", "{}", "invalid_enum", mode="bad")
        self.assert_error("xml", "", "required")
