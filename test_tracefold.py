import json
import random
import subprocess
import sys
import unittest
from pathlib import Path
from tracefold import analyze, covered

HERE = Path(__file__).parent
DATA = (HERE / "checkout.jsonl").read_text().splitlines()


class TraceTests(unittest.TestCase):
    def test_parallel(self):
        spans = analyze(reversed(DATA))["checkout"]
        self.assertEqual([s["self_us"] for s in spans], [55000, 50000, 20000])
        self.assertEqual(spans[-1]["child_overlap_us"], 25000)

    def test_union_against_discrete_reference(self):
        rng = random.Random(97)
        for _ in range(500):
            pairs = [sorted(rng.sample(range(50), 2)) for _ in range(rng.randrange(20))]
            self.assertEqual(covered(pairs), len({x for a,b in pairs for x in range(a,b)}))

    def test_clipping(self):
        spans = analyze([DATA[0], DATA[1].replace("100000", "45000")])
        self.assertEqual(spans["checkout"][-1]["self_us"], 10000)

    def test_reused_ids(self):
        other = [line.replace("checkout", "other") for line in DATA]
        self.assertEqual(len(analyze(DATA + other)), 2)

    def test_invalid_graphs(self):
        for lines in ([DATA[0]], DATA + DATA, [DATA[1], DATA[0].replace('"api"', '"stock"')]):
            with self.assertRaises(ValueError):
                analyze(lines)

    def test_deep_tree(self):
        rows = [json.dumps(dict(trace="t", id=str(i), name="n", service="s",
                                parent=str(i-1) if i else None, start_us=0, end_us=1))
                for i in range(2000)]
        self.assertEqual(analyze(rows)["t"][0]["id"], "1999")

    def test_cli(self):
        for budget, code in [(55000, 0), (54999, 1), (-1, 2)]:
            result = subprocess.run([sys.executable, HERE/"tracefold.py", "-",
                                     "--max-self-us", str(budget)],
                                    input="\n".join(DATA), text=True, capture_output=True)
            self.assertEqual(result.returncode, code)
            if code != 2:
                self.assertEqual(json.loads(result.stdout), analyze(DATA))
