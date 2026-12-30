import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from web import HOST, app, latest


class SampleWorkflow(unittest.TestCase):
    def test_downloads_reproduce_demo_through_cli(self):
        client = app.test_client()
        self.addCleanup(latest.clear)
        url = "http://" + HOST
        headers = {"Origin": url}
        demo = client.post("/", base_url=url, headers=headers, data={"demo":"1"})
        self.assertEqual(demo.status_code, 200)
        self.assertIn("Почему проверки сумм прошли", demo.text)
        self.assertIn("строка — только один раз", demo.text)
        self.assertIn("Добавленные и удалённые строки", demo.text)
        headers["X-DataProof"] = next(iter(latest))
        filtered = client.post("/audit?kind=Изменено", base_url=url, headers=headers)
        self.assertIn('aria-controls="evidence-table"', filtered.text)
        self.assertIn('aria-labelledby="evidence-title"', filtered.text)
        self.assertIn("Изменено · Записей 2 · Страница 1 из 1", filtered.text)
        shared = client.post("/audit?share=html", base_url=url, headers=headers)
        for marker in ("jump-evidence", "evidence-table", "back-explanation", "<button", headers["X-DataProof"]):
            self.assertNotIn(marker, shared.text)
        self.assertEqual(client.get("/sample/audit.csv", base_url=url).status_code, 404)
        with tempfile.TemporaryDirectory() as root:
            names = ["before.csv", "after.csv", "demo.json"]
            for name in names:
                response = client.get("/sample/" + name, base_url=url)
                self.assertEqual(response.status_code, 200)
                self.assertIn(name, response.headers["Content-Disposition"])
                (Path(root)/name).write_bytes(response.data)
            cli = Path(__file__).resolve().with_name("cli.py")
            run = subprocess.run([sys.executable, str(cli), "--format", "summary-json",
                                  *names, "summary.json"], cwd=root, capture_output=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            web = client.post("/audit?share=json", base_url=url, headers=headers)
            self.assertEqual((Path(root)/"summary.json").read_bytes(), web.data)
            self.assertEqual(json.loads((Path(root)/"demo.json").read_bytes()),
                             client.post("/audit?profile=1", base_url=url, headers=headers).json)
        self.assertEqual(web.json["Итог"], "Есть расхождения. Сверка неполная")
        self.assertEqual(web.json["Сверка"], {
            "Строк до":5, "Строк после":4, "Сопоставлено пар":2, "Изменено строк":1,
            "Изменено ячеек":2, "Удалено строк":1, "Добавлено строк":1,
            "Общих полей кроме ключа":2,
        })
        self.assertEqual(web.json["Замечания"]["Неоднозначные группы"], 1)
        self.assertEqual(web.json["Проверки сумм"]["Пройдены"], 1)
        self.assertIn(("Изменено", '["1", "B"]', "code", r"\N", "X"), next(iter(latest.values()))[0])
