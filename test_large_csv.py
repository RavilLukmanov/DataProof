import hashlib
import io
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from zipfile import ZipFile

from cli import main
from large_csv import ordered_key, reconcile_csv, records
from profiles import load_profile, reconcile
from readers import InputError
from report import audit_zip


class StreamTests(unittest.TestCase):
    def test_order(self):
        keys = ["a", "b"]
        pairs = [("a", "!!"), ("a!", ""), ("Ё", "😸"), ("", "a"), ("a", "Я")]
        self.assertEqual(sorted(pairs), sorted(
            pairs, key=lambda pair: ordered_key(dict(zip(keys, pair)), keys)
        ))

    def test_rejected_records(self):
        for data in (b'id,v\n1,"two\nlines"', b"id,v\n1,x\n\n2,y",
                     b"id,v\n1,\0", b"id,v\n1,\xff", b"id,v\n1", b"x"*131073):
            with self.subTest(data=data[:12]), self.assertRaises(InputError):
                list(records(io.BytesIO(data), hashlib.sha256(), "utf-8-sig"))

    def test_unsupported_input(self):
        with self.assertRaises(InputError):
            reconcile_csv([Path("example.json")]*2, load_profile(Path("example.json").read_bytes()))


@unittest.skipUnless(find_spec("duckdb"), "optional duckdb missing")
class EngineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.paths = [root/"before.csv", root/"after.csv"]
        self.settings = root/"config.json"
        self.output = root/"audit.zip"
        self.profile = load_profile(Path("example.json").read_bytes())

    def assert_parity(self):
        files = [(path.read_bytes(), ".csv") for path in self.paths]
        expected = reconcile(files, self.profile)
        actual, hashes = reconcile_csv(self.paths, self.profile)
        self.assertEqual(expected, actual)
        self.assertEqual(expected.deltas, actual.deltas)
        self.assertEqual(audit_zip(files, self.profile, expected),
                         audit_zip(None, self.profile, actual, hashes=hashes))

    def test_scalar_batch_boundaries(self):
        self.profile.update(ignore=[], formats={"amount": ["dot", "dot"]})
        for i, path in enumerate(self.paths):
            tiny = "0.000000000000000123456789012345"
            rows = ["id;amount;note", ';0;"a;""b"""', r"\N;0;\n",
                    "😸;-" + tiny + ";=1+2"]
            rows.extend(f"{n};0;NULL" for n in range(2044))
            rows.extend(["x;1;a", "x;2;b", "y;" + (tiny if i else "0") + ";c", ";3;d"])
            path.write_text("\n".join(rows), encoding="utf-8")
        self.assert_parity()

    def test_mixed(self):
        self.profile.update(keys=["id","branch"], rename={"new":"amount"},
                            encoding=["cp1251","utf-8-sig"])
        header = "id;branch;amount;day;note;comment\r\n"
        common = ("1;а;12345678901234567890,01;29.02.2024;x;=1+1\n"
                  "2;б;-1,02;01.03.2024;x;unchanged\n"
                  "2;б;0;01.03.2024;x;duplicate\n"
                  "3;;0;01.03.2024;x;empty key\n"
                  "4;\\N;0;01.03.2024;x;null key\n"
                  "5;в;\\N;01.03.2024;x;'\n"
                  "6;г;;01.03.2024;x;branch\n")
        self.paths[0].write_bytes((header + common + "7;д;0;;x;removed\n").encode("cp1251"))
        after = common.replace("90,01","90,03").replace(";\\N;01",";0;01").replace(
            "6;г;;","6;г;0;").replace("=1+1", "\"'; DROP TABLE entries --\"")
        self.paths[1].write_bytes((header.replace("amount","new") + after +
                                  "8;ё;0;;x;added\n\n").encode("utf-8-sig"))
        self.assert_parity()

    def test_invalid_values_and_empty(self):
        for path in self.paths:
            path.write_bytes(b"id;amount;day;note\n")
        self.assert_parity()
        self.paths[0].write_bytes(b"id;amount;day;note;other\n1;1.2;bad;;a\n")
        self.assert_parity()

    def test_large_cli(self):
        self.settings.write_text(json.dumps(self.profile), encoding="utf-8")
        for path in self.paths:
            with path.open("w", encoding="utf-8", newline="") as f:
                f.write("id;amount;day;note\n")
                for i in range(50000):
                    f.write(f"{i};12,34;29.02.2024;synthetic\n")
        self.assert_parity()
        for path in self.paths:
            with path.open("a", encoding="utf-8", newline="") as f:
                for i in range(50000,60000):
                    f.write(f"{i};12,34;29.02.2024;synthetic\n")
        args = ["--engine","duckdb", *map(str, self.paths), str(self.settings), str(self.output)]
        self.assertEqual(main(args), 0)
        with ZipFile(self.output) as z:
            self.assertIn('"60000","60000"', z.read("audit.csv").decode())
        self.output.unlink()
        with self.paths[1].open("ab") as f:
            f.write(b"3;0;29.02.2024;duplicate\n")
        self.assertEqual(main(args), 1)
        with ZipFile(self.output) as z:
            self.assertIn("[5, 60002]", z.read("audit.csv").decode())
