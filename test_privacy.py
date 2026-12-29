import unittest
from app import app, latest, HOST, compare, parse

URL="http://"+HOST


class Pilot(unittest.TestCase):
    def setUp(self):
        self.client=app.test_client()

    def test_boundaries(self):
        for headers in ({},{"Origin":"null"},{"Origin":URL,"Sec-Fetch-Site":"same-site"},
                        {"Origin":"https://example.invalid"}):
            self.assertEqual(self.client.post("/",base_url=URL,headers=headers).status_code,403)
        for host in ("http://example.invalid","http://127.0.0.1:1234"):
            self.assertIn(self.client.get("/",base_url=host).status_code,(400,403))
        self.assertEqual(self.client.post("/audit",base_url=URL,headers={"Origin":URL}).status_code,410)

    def test_replace(self):
        for i in range(2):
            response=self.client.post("/",data={"demo":"1"},base_url=URL,headers={"Origin":URL})
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            if not i:
                first=next(iter(latest))
        self.assertEqual(self.client.post("/audit?zip=1",base_url=URL,headers={"Origin":URL,"X-DataProof":first}).status_code,410)

    def test_limits(self):
        with self.assertRaises(ValueError):
            parse(b"x"*(2*1024**2+1),".xlsx")
        before=(["id","v"],[{"id":str(i),"v":"a"*1024} for i in range(6300)])
        after=(["id","v"],[{"id":str(i),"v":"b"*1024} for i in range(6300)])
        with self.assertRaisesRegex(ValueError,"лимит отчёта"):
            compare(before,after,["id"],"0",{},[{},{}])

    def test_clear(self):
        headers={"Origin":URL}
        self.client.post("/",base_url=URL,headers=headers,data={"demo":"1"})
        headers["X-DataProof"]=next(iter(latest))
        self.assertEqual(self.client.post("/audit",base_url=URL,headers=headers).status_code,200)
        self.assertEqual(self.client.post("/clear",base_url=URL,headers=headers).status_code,204)
        self.assertFalse(latest)
        self.assertEqual(self.client.post("/audit?zip=1",base_url=URL,headers=headers).status_code,410)

    def test_spreadsheet(self):
        from app import safe_field
        for v in ["\ufeff=1","\u200b+1","\t@x"," -2","＝2"]:
            self.assertEqual(safe_field(v),"'"+v)
        self.assertEqual(safe_field("00123"),"00123")
