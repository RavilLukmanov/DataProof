import io
import unittest
from zipfile import ZipFile

from openpyxl import Workbook

from compare import compare, tolerance
from formats import convert
from readers import InputError, parse
from report import safe_field


class Audit(unittest.TestCase):
    def test_numeric_export(self):
        for value in ["-1500.00", "-0.05", "123456.007"]:
            self.assertEqual(safe_field(value), value)
        for bad in ["-1+2", "-1E3", "-2@X", "+1", "=2*3", "\u200b@X", " \t-3", "-1\n=1"]:
            self.assertEqual(safe_field(bad), "'" + bad)

    def test_csv(self):
        raw = "id;v\r\n1;ёж\r\n;\r\n\r\n"
        expected = [{"id":"1","v":"ёж"}, {"id":"","v":""}]
        for encoding in ("utf-8-sig", "cp1251"):
            self.assertEqual(parse(raw.encode(encoding), ".csv", encoding=encoding)[1], expected)
        with self.assertRaisesRegex(InputError, "Windows-1251"):
            parse(raw.encode("cp1251"), ".csv")
        for bad in [b"id,v\n1,2\n\n3,4", b"id,v\n1,2\n3\n\n"]:
            with self.assertRaises(InputError):
                parse(bad, ".csv")
        self.assertEqual(parse(b'id\n""\n\n', ".csv")[1], [{"id":""}])

    def test_excel_literals(self):
        book = Workbook()
        book.active.append(["v"])
        book.active.append([42])
        original = io.BytesIO()
        book.save(original)
        for raw, expected in [("0.30000000000000004","0.3"), ("1.5e-7","0.00000015"),
                              ("1234.5599999999999","1234.56"), ("123456789012345678","123456789012345678")]:
            output = io.BytesIO()
            with ZipFile(original) as src, ZipFile(output, "w") as target:
                for name in src.namelist():
                    data = src.read(name)
                    if name.endswith("sheet1.xml"):
                        data = data.replace(b"<v>42</v>", f"<v>{raw}</v>".encode())
                    target.writestr(name, data)
            value = parse(output.getvalue(), ".xlsx")[1][0]["v"]
            self.assertEqual(convert(value, "text"), raw)
            self.assertEqual(convert(value, "dot"), expected)
        self.assertEqual(convert("1234.5599999999999", "dot"), "1234.5599999999999")

    def test_limits(self):
        a = parse(b"k,v\n1,1\n2,1", ".csv")
        b = parse(b"k,v\n1,1.01\n2,1.01", ".csv")
        rows = compare(a,b,["k"],"0",{"v":"0,01"},totals={"v":"0.02"})
        self.assertEqual([r[0] for r in rows], ["Строки","Σ OK"])
        rows = compare(a,b,["k"],"0",{"v":"0"},totals={"v":"0.02"})
        self.assertEqual(sum(r[0]=="Изменено" for r in rows), 2)
        for bad in ["1,000","-1","0,2.1","NaN","1e6","0,1,2"]:
            with self.assertRaises(InputError):
                tolerance(bad)
