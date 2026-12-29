import unittest
import zipfile
from io import BytesIO
from formats import convert, NULL
from app import compare, parse


class Formats(unittest.TestCase):
    def test_formats(self):
        for mode,value in zip(["ru","eu","us","comma","dot"],["1\u202f234,56","1.234,56","1,234.56","1234,56","1234.56"]):
            self.assertEqual(convert(value,mode),"1234.56")
        for mode,value in [("ru","1 23,45"),("comma","1.23"),("iso","2023-02-29"),("dmy","01/02/2024")]:
            with self.assertRaises(ValueError):
                convert(value,mode)
        self.assertEqual(convert("02/29/2024","mdy"),convert("29.02.2024","dmy"))

    def test_invalid_control(self):
        a=parse(b"id;v\n1;1,23",".csv")
        rows=compare(a,a,["id"],"0",{"v":"0"},[{"v":"dot"},{"v":"comma"}])
        self.assertTrue({"Σ недоступна","Ошибка формата","Не сравнено"}<={r[0] for r in rows})

    def test_null(self):
        a=parse(b"id;v\n1;\\N\n2;\n\\N;0",".csv")
        b=parse(b"id;v\n1;\n2;0\n\\N;0",".csv")
        rows=compare(a,b,["id"],"0",{},[{},{}])
        self.assertEqual([r[3:] for r in rows if r[0]=="Изменено"],[(NULL,"⟨пусто⟩"),("⟨пусто⟩","0")])
        self.assertEqual(rows[-1][0],"Неоднозначно")

    def test_no_guess(self):
        a=parse(b"id;v\n1;1.000",".csv")
        b=parse(b"id;v\n1;1",".csv")
        self.assertEqual(compare(a,b,["id"],"0",{},[{},{}])[-1][0],"Изменено")
        self.assertEqual(len(compare(a,b,["id"],"0",{},[{"v":"dot"}]*2)),1)

    def test_limits(self):
        with self.assertRaises(ValueError):
            parse(b"id\n"+b"1\n"*50001,".csv")
        for name,size in [("xl/externalLinks/a.xml",100),("xl/test",13*1024**2),("xl/test",300000)]:
            f=BytesIO()
            with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(name,b"x"*size)
            with self.assertRaisesRegex(ValueError,"Проверьте|Слишком"):
                parse(f.getvalue(),".xlsx")
