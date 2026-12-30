import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from shadowgate import diff,wilson_upper,gate,load,demo
import json

class GateTests(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(diff({"a/b":{"~":1}},{"a/b":{"~":2}}),["/a~1b/~0"])
        self.assertEqual(diff({"id":1,"x":2},{"id":2,"x":2},{"/id"}),[])
        self.assertEqual(diff({"v":True},{"v":1}),["/v"])
    def test_wilson(self):
        self.assertGreater(wilson_upper(0,10),.02)
        self.assertLess(wilson_upper(0,500),.02)
    def test_demo(self):
        with TemporaryDirectory() as d:
            demo(d);d=Path(d)
            policy=json.loads((d/"policy.json").read_text())
            b=load(d/"baseline.jsonl")
            safe=load(d/"safe.jsonl")
            bad=load(d/"broken.jsonl")
            self.assertEqual(gate(b,safe,policy)["decision"],"PASS")
            r=gate(b,bad,policy)
            self.assertEqual(r["decision"],"BLOCK")
            self.assertEqual(r["mismatches"],46)
            self.assertEqual(r["path_counts"],{"/total_cents":46})
            key=next(iter(b))
            self.assertEqual(gate({key:b[key]},{key:safe[key]},policy)["decision"],"HOLD")
            del safe[key]
            self.assertEqual(gate(b,safe,policy)["decision"],"BLOCK")
    def test_duplicate_input(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"x";f.write_text('{"id":"a","id":"b"}')
            with self.assertRaises(ValueError):load(f)

class ReplayTests(unittest.TestCase):
    def test_actual_local_adapter(self):
        from replay import replay
        root=Path(__file__).resolve().parents[1]/"examples"
        policy=json.loads((root/"policy.json").read_text())
        r=replay(root/"requests.jsonl",root/"baseline_adapter.py",root/"candidate_adapter.py",policy)
        self.assertEqual(r["paired"],24)
        self.assertEqual(r["mismatches"],12)
        self.assertEqual(r["decision"],"BLOCK")
