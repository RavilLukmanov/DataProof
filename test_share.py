import json
import unittest

from compare import compare
from readers import parse
from share import summarize


def run_pair(a, b, control=False):
    tables = [parse(data.encode(), ".csv") for data in (a, b)]
    controls = {"v":"0"} if control else {}
    modes = [{"v":"dot"}] * 2 if control else [{}, {}]
    return compare(*tables, ["id"], "0", controls, modes)


class SummaryTests(unittest.TestCase):
    def test_equal_and_unverified(self):
        clean = "id,v\n1,2"
        rows = run_pair(clean, clean, True)
        self.assertEqual(summarize(rows)["Итог"], "Совпадает в пределах настроек")
        self.assertIn("неполная", summarize(rows, 1)["Итог"])
        rows.append(("private-new-event", "", "", "", ""))
        self.assertIn("неполная", summarize(rows)["Итог"])
        self.assertNotIn("private-new-event", json.dumps(summarize(rows)))
        for sample in ["id,v", "id\n1", "id,v\n1,2\n1,2", "id,v\n,2"]:
            with self.subTest(sample=sample):
                self.assertIn("неполная", summarize(run_pair(sample, sample))["Итог"])

    def test_counts_are_per_row_and_cell(self):
        result = summarize(run_pair("id,a,b\n1,a,b\n2,x,y", "id,a,b\n1,c,d\n3,z,w"))
        self.assertEqual(result["Итог"], "Есть расхождения")
        self.assertEqual(list(result["Сверка"].values()), [2,2,1,1,2,1,1,2])

    def test_failure_and_incomplete_can_coexist(self):
        for other in ["id,v\n2,1", "id,v", "id,x\n1,2", "id,v\n1,nan"]:
            self.assertEqual(summarize(run_pair("id,v\n1,2", other))["Итог"],
                             "Есть расхождения. Сверка неполная")
        result = summarize(run_pair("id,v\n1,abc", "id,v\n1,abc", True))
        self.assertEqual(result["Проверки сумм"]["Не проверены"], 1)
        self.assertEqual(result["Итог"], "Сверка неполная")
        result = summarize(run_pair("id,v\n1,1", "id,v\n1,2", True))
        self.assertEqual(result["Проверки сумм"]["Не пройдены"], 1)
        self.assertEqual(result["Итог"], "Есть расхождения")


class ExportTests(unittest.TestCase):
    def setUp(self):
        from web import app, HOST, latest
        self.client = app.test_client()
        self.base = "http://" + HOST
        self.headers = {"Origin": self.base}
        self.cache = latest
        self.addCleanup(latest.clear)

    def post(self, url, data=None):
        return self.client.post(url, base_url=self.base, headers=self.headers, data=data)

    def snapshot(self, secret, old, new):
        from hashlib import sha256
        from io import BytesIO
        from zipfile import ZipFile

        key, field, note = ("id_"+secret, "balance_"+secret, "memo_"+secret)
        payload = f"</script><img src=x onerror={secret}>"
        data = {"key":key, "control":field, "tol_"+field:"0.00123", "sum_"+field:"0.00456",
                "fmt0_"+field:"dot", "fmt1_"+field:"dot", "0":"0", "1":"0"}
        banned = [secret, key, field, note, old, new, "0.00123", "0.00456", "87654.32",
                  "<script", "onerror", "HYPERLINK", "example.invalid", "data-access"]
        for side, value in (("before", old), ("after", new)):
            text = payload if side == "before" else "=HYPERLINK(example.invalid)"
            source = f"{key},{field},{note}\nKEY_{secret},{value},{text}".encode()
            name = f"private-{side}-{secret}.csv"
            data[side] = (BytesIO(source), name)
            banned.extend([name, sha256(source).hexdigest()])
        response = self.post("/", data)
        self.assertEqual(response.status_code, 200)
        token = next(iter(self.cache))
        self.headers["X-DataProof"] = token
        banned.append(token)
        outputs = []
        for fmt in ("json", "html"):
            url = "/audit?share=" + fmt
            exported = self.post(url)
            self.assertEqual(exported.status_code, 200)
            self.assertIn("no-store", exported.headers["Cache-Control"])
            self.assertIn("dataproof-summary."+fmt, exported.headers["Content-Disposition"])
            self.assertEqual(exported.data, self.post(url).data)
            for needle in banned:
                self.assertNotIn(needle.encode(), exported.data)
            outputs.append(exported.data)
        summary = json.loads(outputs[0])
        self.assertEqual(summary["Проверки сумм"]["Не пройдены"], 1)
        self.assertEqual(summary["Сверка"]["Изменено ячеек"], 2)
        self.assertNotIn(b"<form", outputs[1])
        self.assertNotIn(b"<a ", outputs[1])
        with ZipFile(BytesIO(self.post("/audit?zip=1").data)) as archive:
            evidence = archive.read("audit.csv")
            self.assertIn(old.encode(), evidence)
            self.assertIn(b"'=HYPERLINK", evidence)
        return outputs

    def test_invariant_under_private_data_replacement(self):
        one = self.snapshot("ZZprivateAA", "987654.32", "900000.00")
        two = self.snapshot("YYhiddenBB", "-123456.78", "333333.33")
        self.assertEqual(one, two)

    def test_fail_closed(self):
        self.assertEqual(self.post("/audit?share=html").status_code, 410)
        self.post("/", {"demo":"1"})
        self.headers["X-DataProof"] = next(iter(self.cache))
        for query in ("share=zip","share=html&zip=1","share=json&share=html"):
            self.assertEqual(self.post("/audit?"+query).status_code, 400)
        self.assertEqual(self.post("/", {"demo":"1","profile":"{}"}).status_code, 400)
        self.assertEqual(self.post("/audit?share=json").status_code, 410)
        self.post("/", {"demo":"1"})
        self.headers["X-DataProof"] = next(iter(self.cache))
        self.post("/clear")
        self.assertEqual(self.post("/audit?share=html").status_code, 410)


class GuidanceTests(unittest.TestCase):
    def guidance(self, rows):
        from flask import render_template
        from web import app
        with app.app_context():
            return render_template("share.html", brief=summarize(rows))

    def test_offsetting_changes_pass_without_leaking_evidence(self):
        rows = run_pair("id,v\nprivateA,125.23\nprivateB,475.92",
                        "id,v\nprivateA,127.23\nprivateB,473.92", True)
        self.assertEqual(rows.changed_rows, 2)
        self.assertEqual(next(row[0] for row in rows if row[0].startswith("Σ")), "Σ OK")
        html = self.guidance(rows)
        self.assertIn("Почему проверки сумм прошли", html)
        self.assertIn("компенсировать", html)
        for value in ("privateA","privateB","125.23","473.92","601.15"):
            self.assertNotIn(value, html)

    def test_aggregate_failure_without_cell_findings(self):
        a,b = [parse(data, ".csv") for data in (b"id,v\n1,1\n2,1",b"id,v\n1,1.01\n2,1.01")]
        rows = compare(a,b,["id"],"0",{"v":"0.01"},totals={"v":"0.01"})
        self.assertEqual(rows.changed_rows, 0)
        self.assertIn("могут накопиться", self.guidance(rows))

    def test_no_false_pass_message(self):
        for value, control in [("2", False), ("2", True), ("bad", True), ("1", True)]:
            html = self.guidance(run_pair("id,v\n1,1", "id,v\n1," + value, control))
            self.assertNotIn("Почему проверки сумм прошли", html)


class LocalGuidanceTests(unittest.TestCase):
    def test_only_local_and_only_when_needed(self):
        from web import app, HOST, latest
        self.addCleanup(latest.clear)
        client = app.test_client()
        origin = "http://" + HOST
        headers = {"Origin": origin}
        demo = client.post("/", base_url=origin, headers=headers, data={"demo":"1"})
        self.assertIn("Показать неоднозначные группы", demo.text)
        self.assertIn("Показать различия схемы", demo.text)
        self.assertNotIn("снимите «Исключить»", demo.text)
        headers["X-DataProof"] = next(iter(latest))
        for fmt in ("html", "json"):
            share = client.post("/audit?share="+fmt, base_url=origin, headers=headers)
            self.assertNotIn("next-steps", share.text)
            self.assertNotIn("Показать различия схемы", share.text)
            self.assertNotIn("/audit?", share.text)

    def test_corrective_actions(self):
        import io
        from web import app, HOST, latest
        self.addCleanup(latest.clear)
        client = app.test_client()
        origin = "http://" + HOST

        def result(data, **options):
            fields = {"key":"id","0":"0","1":"0",**options}
            for side in ("before","after"):
                fields[side] = (io.BytesIO(data),side+".csv")
            res = client.post("/", base_url=origin, headers={"Origin":origin}, data=fields)
            self.assertEqual(res.status_code,200)
            return res.text

        self.assertNotIn('id="next-steps"', result(b"id,v\n1,2"))
        self.assertIn("снимите «Исключить»", result(b"id,v\n1,2", ignore="v"))
        self.assertIn("выбранные листы", result(b"id,v"))
        self.assertIn("вне ключа", result(b"id\n1"))
        bad = result(b"id,v\n1,invalid", fmt0_v="dot", fmt1_v="dot", control="v", tol_v="0")
        self.assertIn("Показать ошибки формата", bad)
        self.assertIn("Показать недоступные суммы", bad)
