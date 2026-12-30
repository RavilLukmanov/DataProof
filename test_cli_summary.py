import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from cli import main
from profiles import reconcile
from report import audit_zip
from web import HOST, app, latest


class SummaryCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(latest.clear)
        self.root = Path(tmp.name)
        self.before, self.after, self.profile = [
            self.root / name for name in ("private-a.csv", "private-b.csv", "private.json")
        ]
        self.settings = dict(version=1, keys=["secretKey"], formats={}, cell={}, sum={},
                             ignore=[], rename={}, encoding=["utf-8-sig"]*2, sheet=[0,0])
        self.files("secretKey,secretField\nprivateID,987654.32\n")

    def files(self, text):
        for path in (self.before, self.after):
            path.write_bytes(text.encode())
        self.profile.write_bytes(json.dumps(self.settings).encode())

    def args(self, name):
        return list(map(str, (self.before, self.after, self.profile, self.root/name)))

    def parity(self, engine):
        self.after.write_bytes(b"secretKey,secretField\nprivateID,123456.78\n")
        url = "http://" + HOST
        client = app.test_client()
        headers = {"Origin":url}
        data = {"0":"0", "1":"0", "profile":self.profile.read_text(),
                "before":(io.BytesIO(self.before.read_bytes()), self.before.name),
                "after":(io.BytesIO(self.after.read_bytes()), self.after.name)}
        self.assertEqual(client.post("/",base_url=url,headers=headers,data=data).status_code,200)
        headers["X-DataProof"] = next(iter(latest))
        response = client.post("/audit?share=json",base_url=url,headers=headers)
        self.assertEqual(response.status_code,200)
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("cli.py")), "--engine", engine,
             "--format", "summary-json", *self.args("summary.json")], capture_output=True)
        self.assertEqual(result.returncode,1,result.stderr)
        raw = (self.root/"summary.json").read_bytes()
        self.assertEqual(raw,response.data)
        for marker in (b"private",b"secret",b"987654",b"123456",b"PK\x03\x04"):
            self.assertNotIn(marker,raw)
        self.assertEqual(len(list(self.root.iterdir())),4)

    def test_reference_web_parity(self):
        self.parity("reference")

    @unittest.skipUnless(find_spec("duckdb"), "optional duckdb missing")
    def test_duckdb_web_parity(self):
        self.parity("duckdb")

    @patch("cli.audit_zip", side_effect=AssertionError("private export invoked"))
    def test_status_and_failures(self, _):
        for i,(text,ignored,expected) in enumerate([
            ("secretKey,v\n1,x",[],0),
            ("secretKey,v",[],1),
            ("secretKey\n1",[],1),
            ("secretKey,v\n1,x\n1,x",[],1),
            ("secretKey,v,note\n1,x,y",["note"],1),
        ]):
            self.settings["ignore"] = ignored
            self.files(text)
            name = f"summary{i}.json"
            args = ["--format","summary-json",*self.args(name)]
            self.assertEqual(main(args),expected)
            self.assertEqual("неполная" in json.loads((self.root/name).read_bytes())["Итог"],bool(expected))
        with redirect_stderr(io.StringIO()):
            (self.root/name).write_bytes(b"keep")
            self.assertEqual(main(args),2)
            self.assertEqual((self.root/name).read_bytes(),b"keep")
            self.profile.write_bytes(b"{}")
            self.assertEqual(main(["--format","summary-json",*self.args("invalid.json")]),2)
            self.assertFalse((self.root/"invalid.json").exists())

    def test_legacy_empty_still_exits_zero_and_writes_exact_zip(self):
        self.files("secretKey,v")
        files = [(p.read_bytes(),".csv") for p in (self.before,self.after)]
        expected = audit_zip(files,self.settings,reconcile(files,self.settings))
        for name, flags in [("legacy.zip",[]),("explicit.zip",["--format","audit-zip"])]:
            self.assertEqual(main(flags+self.args(name)),0)
            self.assertEqual((self.root/name).read_bytes(),expected)
