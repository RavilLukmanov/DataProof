import io
import json
import unittest

from compare import compare
from key_quality import measure
from readers import parse, InputError
from web import app, HOST


def table(text):
    return parse(text.encode(), ".csv")


class KeyQualityTests(unittest.TestCase):
    def test_composite_and_one_sided_repetition(self):
        left = table("id,r\n01,A\n1,A\n1,B\n1,B\n,\\N\n ,X\n\\N,A\n,\\N")
        right = table("id,r\n1,A\n1,B\n01,B\n1, A\n,\\N")
        result = measure(left, right, ["id", "r"])
        self.assertEqual(result["sides"][0], {
            "rows": 8, "missing": 4, "blank": 3, "null": 3,
            "duplicate_groups": 1, "duplicate_rows": 2, "unique": 2,
        })
        self.assertEqual(result["sides"][1]["unique"], 4)
        self.assertEqual((result["matched"], result["overlap"], result["ambiguous"]), (1, 2, 4))
        evidence = compare(left, right, ["id", "r"], "0")
        self.assertEqual(result["matched"], evidence.matched)
        self.assertEqual(result["ambiguous"], sum(r[0]=="Неоднозначно" for r in evidence))

    def test_empty_mismatched_and_literal(self):
        empty = table("id")
        self.assertEqual(measure(empty, empty, ["id"])["sides"][0]["rows"], 0)
        a, b = table("id\n01\nA\nx \n0"), table("id\n1\na\nx\n0")
        self.assertEqual(measure(a, b, ["id"])["matched"], 1)
        for candidate in ([], ["id","id"], ["unknown"]):
            with self.assertRaises(InputError):
                measure(a, b, candidate)
        with self.assertRaises(InputError):
            measure(a, table("other\n01"), ["id"])

    def test_large(self):
        a = table("id,g\n" + "".join(f"{i//2},{i%2}\n" for i in range(50000)))
        self.assertEqual(measure(a,a,["id"])["sides"][0]["duplicate_groups"],25000)
        self.assertEqual(measure(a,a,["id","g"])["matched"],50000)

    def test_profile_renames_and_private_response(self):
        client = app.test_client()
        url = "http://" + HOST
        profile = dict(version=1, keys=["code"], sheet=[0,0], encoding=["cp1251","utf-8-sig"],
                       rename={"alias":"code"}, ignore=[], formats={}, cell={}, sum={})
        def send(config):
            return client.post("/key-quality", base_url=url, headers={"Origin":url}, data={
                "before":(io.BytesIO("code\nсекрет001".encode("cp1251")),"before.csv"),
                "after":(io.BytesIO("alias\nсекрет001".encode()),"after.csv"),
                "profile":json.dumps(config), "key":"unrelated",
            })
        response = send(profile)
        self.assertEqual(response.json["matched"],1)
        self.assertEqual(response.headers["Cache-Control"],"no-store")
        for marker in ("секрет","001","alias","code","before.csv"):
            self.assertNotIn(marker,response.text)
        self.assertEqual(send(profile | {"rename":{}}).status_code,400)
