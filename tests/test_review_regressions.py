from shadowgate import load, gate
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

class ReviewRegression(unittest.TestCase):
    def test_overflow_json(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/"capture.jsonl"
            path.write_text('{"id":"x","route":"/x","status":200,"latency_ms":1,"body":1e999}')
            with self.assertRaises(ValueError):
                load(path)

    def test_invalid_pointer_escape(self):
        with self.assertRaises(ValueError):
            gate({}, {}, {"ignore_paths":["/a~2"]})

    def test_boolean_policy(self):
        with self.assertRaises(ValueError):
            gate({}, {}, {"max_p95_delta_ms":True})
