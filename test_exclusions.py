import io
import json
import unittest
from zipfile import ZipFile

from web import HOST, app, latest


class ManualExclusions(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.url = "http://" + HOST
        self.headers = {"Origin": self.url}
        self.addCleanup(latest.clear)

    def compare(self, **settings):
        data = {
            "before": (io.BytesIO(b"id,v,memo\n1,5,secretA\n"), "a.csv"),
            "after": (io.BytesIO(b"id,v,memo\n1,5,secretB\n"), "b.csv"),
            "key": "id", "0": "0", "1": "0", **settings,
        }
        result = self.client.post("/", base_url=self.url, headers=self.headers, data=data)
        if result.status_code == 200:
            self.headers["X-DataProof"] = next(iter(latest))
        return result.status_code

    def export(self, query):
        return self.client.post("/audit?" + query, base_url=self.url, headers=self.headers)

    def test_explicit_only_and_roundtrip(self):
        self.assertEqual(self.compare(), 200)
        self.assertEqual(self.export("share=json").json["Сверка"]["Изменено ячеек"], 1)
        self.assertEqual(self.compare(ignore="memo"), 200)
        summary = self.export("share=json")
        self.assertEqual(summary.json["Замечания"]["Исключённые поля"], 1)
        self.assertEqual(summary.json["Итог"], "Сверка неполная")
        self.assertNotIn("memo", summary.text)
        with ZipFile(io.BytesIO(self.export("zip=1").data)) as archive:
            profile = json.loads(archive.read("profile.json"))
            self.assertEqual(profile["ignore"], ["memo"])
            self.assertNotIn("memo", profile["formats"])
            self.assertNotIn(b"secret", archive.read("audit.csv"))
        self.assertEqual(self.compare(profile=json.dumps(profile), ignore="id"), 200)
        self.assertEqual(summary.data, self.export("share=json").data)

    def test_reject_conflicts_and_unknowns(self):
        for values in ({"ignore":"id"}, {"ignore":"missing"}, {"ignore":["v","v"]},
                       {"ignore":"v", "control":"v", "tol_v":"0"}):
            with self.subTest(values=values):
                self.assertEqual(self.compare(**values), 400)
                self.assertFalse(latest)

    def test_direct_profile_is_private_and_token_bound(self):
        self.assertEqual(self.compare(ignore="memo"), 200)
        response = self.export("profile=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("dataproof-profile.json", response.headers["Content-Disposition"])
        self.assertEqual(response.json["ignore"], ["memo"])
        self.assertNotIn(b"secret", response.data)
        self.assertNotIn(b"a.csv", response.data)
        with ZipFile(io.BytesIO(self.export("zip=1").data)) as archive:
            self.assertEqual(response.data, archive.read("profile.json"))
        for query in ("profile=1&share=json","profile=1&zip=1","profile=1&profile=1"):
            self.assertEqual(self.export(query).status_code,400)
        def download(headers):
            return self.client.post("/audit?profile=1", base_url=self.url, headers=headers)
        old = self.headers.copy()
        self.assertEqual(download({"Origin":self.url}).status_code,410)
        self.assertEqual(download(old | {"Origin":"https://example.invalid"}).status_code,403)
        self.assertEqual(self.compare(),200)
        self.assertEqual(download(old).status_code,410)
        self.client.post("/clear",base_url=self.url,headers=self.headers)
        self.assertEqual(self.export("profile=1").status_code,410)

    def test_currency_header_profile_download(self):
        def submit(profile=None):
            data = {"key": "Account ($)", "0": "0", "1": "0", "control": "Amount ($)",
                    "tol_Amount ($)": "0", "ignore": "Note: &"}
            if profile:
                data["profile"] = json.dumps(profile)
            for field in ("before", "after"):
                data[field] = (io.BytesIO(b"Account ($),Amount ($),Note: &\n1,5,secret\n"), "test.csv")
            result = self.client.post("/", base_url=self.url, headers=self.headers, data=data)
            self.assertEqual(result.status_code, 200)
            self.headers["X-DataProof"] = next(iter(latest))
        submit()
        downloaded = self.export("profile=1")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.json["keys"], ["Account ($)"])
        self.assertNotIn("secret", downloaded.text)
        summary = self.export("share=json").data
        submit(downloaded.json)
        self.assertEqual(self.export("share=json").data, summary)

    def test_profile_unavailable_for_nonportable_fields(self):
        data = {"key":"id","0":"0","1":"0"}
        for field in ("before","after"):
            data[field] = (io.BytesIO(b"id,a/b\n1,x\n"),"test.csv")
        response = self.client.post("/",base_url=self.url,headers=self.headers,data=data)
        self.assertEqual(response.status_code,200)
        self.assertNotIn("dataproof-profile.json",response.text)
        self.headers["X-DataProof"] = next(iter(latest))
        self.assertEqual(self.export("profile=1").status_code,422)
