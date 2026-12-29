import unittest
from app import app, parse, compare, export, io, openpyxl, base64, LIMIT


class Tests(unittest.TestCase):
    def test_duplicates(self):
        a=parse(b"k,v\n1,A\n1,B\n ,C",".csv")
        self.assertEqual([x[0] for x in compare(a,a,["k"],"0")],["Строки","Неоднозначно","Неоднозначно"])

    def test_precision(self):
        a,b=[parse(b"k,v\n01,"+v,".csv") for v in (b"10",b"10.01")]
        self.assertEqual(compare(a,b,["k"],"0.01")[-1][0],"Σ OK")
        self.assertEqual(compare(a,b,["k"],"0")[-1][-2:],("10","10.01"))
        for t in ("-1","NaN",""):
            with self.assertRaises(ValueError):
                compare(a,b,["k"],t)

    def test_parser(self):
        for d in (b"a,a",b"a,b\n1",b"x"*(LIMIT+1),b"",b'a\n"oops'):
            with self.assertRaises(ValueError):
                parse(d,".csv")

    def test_export(self):
        self.assertIn("'  =1",base64.b64decode(export([["  =1"]])).decode())

    def test_demo(self):
        res=app.test_client().post("/",data={"demo":"1"},base_url="http://127.0.0.1:18768",headers={"Origin":"http://127.0.0.1:18768"})
        for s in ("Тип","Схема","Добавлено","Удалено","Неоднозначно","Изменено","Σ OK"):
            self.assertIn(s,res.text)

    def test_excel(self):
        w=openpyxl.Workbook()
        w.active.append(["id","v"])
        w.active.append([1,"=1+1"])
        f=io.BytesIO()
        w.save(f)
        with self.assertRaises(ValueError):
            parse(f.getvalue(),".xlsx")

    def test_controls(self):
        a,b=[parse(d,".csv") for d in (b"k,x,y\nA,12345678901234567890.01,1",b"k,x,y\nA,12345678901234567890.02,1.01")]
        rows=compare(a,b,["k"],"0",{"x":"0.01","y":"0.001"})
        self.assertEqual([r[2] for r in rows if r[0]=="Изменено"],["y"])
        self.assertEqual([r[0] for r in rows],["Строки","Σ OK","Σ Δ","Изменено"])
        for controls in ({"x":"-1"},{"k":"0"},{"z":"0"}):
            with self.assertRaises(ValueError):
                compare(a,b,["k"],"0",controls)

    def test_blank_zero_absent(self):
        a=parse(b"k,v\n1,\n2,0",".csv")
        b=parse(b"k,v\n1,0\n3,",".csv")
        rows=compare(a,b,["k"],"0",{})
        self.assertEqual(rows[1][-2:],("⟨пусто⟩","0"))
        self.assertEqual([r[0] for r in rows[2:]],["Удалено","Добавлено"])

    def test_formats(self):
        from app import classify
        self.assertEqual(classify("2024-02-29"),"дата")
        for value in ("2023-02-29","01/02/2024","1,234","31.12.2025"):
            self.assertIn("?",classify(value))
        a=parse(b"id;v\n1;1,23",".csv")
        with self.assertRaises(ValueError):
            compare(a,a,["id"],"0",{"v":"1"})

    def test_composite(self):
        a=parse(b"k,r,v\n1,A,1\n1,B,2\n1,B,3",".csv")
        b=parse(b"k,r,v\n1,A,2\n1,B,4\n1,B,5",".csv")
        rows=compare(a,b,["k","r"],"0",{})
        self.assertEqual([r[0] for r in rows],["Строки","Изменено","Неоднозначно"])
        self.assertEqual(rows[-1][-2:],("[3, 4]","[3, 4]"))
