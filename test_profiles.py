from contextlib import redirect_stderr
import io
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from cli import main
from profiles import load_profile, reconcile
from readers import InputError
from report import audit_zip


class Profiles(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(Path("example.json").read_bytes())
        self.profile["rename"] = {"price":"amount"}
        self.files = [(b"id;amount;day;note\n1;10,00;01.01.2024;old", ".csv"),
                      (b"id;price;day;note\n1;8,50;01.01.2024;new", ".csv")]

    def test_delimiter(self):
        expected = reconcile(self.files, self.profile)
        self.profile["delimiter"] = ["semicolon", "auto"]
        self.assertEqual(reconcile(self.files, load_profile(json.dumps(self.profile).encode())), expected)
        for invalid in (["comma"], [{}, "auto"], ["auto", "|"], None):
            self.profile["delimiter"] = invalid
            with self.assertRaises(InputError):
                load_profile(json.dumps(self.profile).encode())

    def test_roundtrip(self):
        rows = reconcile(self.files,self.profile)
        raw = audit_zip(self.files,self.profile,rows)
        with ZipFile(io.BytesIO(raw)) as archive:
            restored = load_profile(archive.read("profile.json"))
            evidence = archive.read("audit.csv").decode()
            self.assertIn("Топ Δ",evidence)
            self.assertIn("-1.50",evidence)
            self.assertNotIn("old",evidence)
        self.assertEqual(restored,self.profile)
        self.assertEqual(raw,audit_zip(self.files,restored,reconcile(self.files,restored)))

    def test_currency_and_label_headers(self):
        p = self.profile | {"keys": ["Account ($)"], "formats": {"Amount & tax": ["dot", "dot"]},
                            "cell": {"Amount & tax": "0"}, "sum": {"Amount & tax": "0"},
                            "ignore": ["Note: $"], "rename": {"Total ($)": "Amount & tax"}}
        files = [(b"Account ($),Amount & tax,Note: $\n1,2,old", ".csv"),
                 (b"Account ($),Total ($),Note: $\n1,3,new", ".csv")]
        rows = reconcile(files, load_profile(json.dumps(p)))
        self.assertIn("Изменено", [r[0] for r in rows])
        with ZipFile(io.BytesIO(audit_zip(files, p, rows))) as archive:
            restored = load_profile(archive.read("profile.json"))
        self.assertEqual(restored, p)
        self.assertEqual(reconcile(files, restored), rows)

    def test_untrusted_profiles(self):
        for patch in [{"version":True},{"keys":["../path"]},{"keys":["C:private.csv"]},{"keys":[{}]},
                      {"secret":"bad"},{"encoding":["utf-7","cp1251"]},
                      {"cell":{"amount":"NaN"}},{"formats":{"amount":["dot","dmy"]}},
                      {"rename":{"price":"id","cost":"id"}}]:
            with self.assertRaises(InputError):
                load_profile(json.dumps(self.profile | patch))
        with self.assertRaises(InputError):
            load_profile('{"version":1,"version":1}')
        with self.assertRaises(InputError):
            reconcile(self.files,self.profile | {"rename":{"price":"id"}})

    def test_cli(self):
        with tempfile.TemporaryDirectory() as root:
            paths = [Path(root)/n for n in ("a.csv","b.csv","p.json","out.zip")]
            for path,(data,_) in zip(paths,self.files):
                path.write_bytes(data)
            paths[2].write_text(json.dumps(self.profile))
            argv = list(map(str,paths))
            self.assertEqual(main(argv),1)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(argv),2)
            paths[1].write_bytes(self.files[1][0].replace(b"8,50",b"10,00"))
            self.assertEqual(main(argv[:3]+[str(Path(root)/"equal.zip")]),0)
