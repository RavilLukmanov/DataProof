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
                              ("1234.5599999999999","1234.56"),
                              ("1.23e-16", "0.000000000000000123"), ("-1.23e-15", "-0.00000000000000123"),
                              ("1.23456789012345e-16", "0.000000000000000123456789012345"),
                              ("0e-30", "0"), ("123456789012345678","123456789012345678")]:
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

    def test_workbook_against_csv(self):
        book = Workbook()
        book.active.append(["id", "v"])
        book.active.append(["01", 1.23e-16])
        book.active.append(["02", 1.23e-15])
        output = io.BytesIO()
        book.save(output)
        left = parse(output.getvalue(), ".xlsx")
        for tail, changed in [("0", False), ("1", True)]:
            data = f"id,v\n01,0.000000000000000123{tail}\n02,0.00000000000000123\n"
            rows = compare(left, parse(data.encode(), ".csv"), ["id"], "0",
                           {"v": "0"}, [{"v": "dot"}]*2, {"v": "0"})
            self.assertEqual("Изменено" in [r[0] for r in rows], changed)
            self.assertEqual("Σ Δ" in [r[0] for r in rows], changed)

    def test_tiny_decimal_comparison_preserves_deltas(self):
        from readers import ExcelNumber
        from decimal import Decimal
        tiny = "0.000000000000000123456789012345"
        big = "999999999999999999999999"
        a = (["id", "v"], [{"id": "1", "v": ExcelNumber("1.23456789012345e-16")},
                            {"id": "2", "v": big}])
        b = parse(f"id,v\n1,{tiny}\n2,{big}\n".encode(), ".csv")
        options = dict(keys=["id"], tol="0", controls={"v": "0"},
                       modes=[{"v": "dot"}]*2, totals={"v": "0"})
        self.assertEqual([r[0] for r in compare(a, b, **options)], ["Строки", "Σ OK"])
        b[1][0]["v"] = "0"
        rows = compare(a, b, **options)
        self.assertEqual([r[0] for r in rows], ["Строки", "Σ Δ", "Изменено"])
        self.assertEqual([d for _, _, d in rows.deltas], [-Decimal(tiny), -Decimal(tiny)])
        self.assertEqual(safe_field("-" + tiny), "-" + tiny)
        self.assertEqual(tolerance(tiny), tiny)
        with self.assertRaises(ValueError):
            convert(tiny + "1", "dot")
        with self.assertRaises(InputError):
            tolerance(tiny + "1")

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
