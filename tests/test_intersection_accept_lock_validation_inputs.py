import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_intersection_accept_lock_validation_inputs.py"
SPEC = importlib.util.spec_from_file_location("accept_lock_validation_inputs", SCRIPT)
INPUTS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INPUTS)


class IntersectionAcceptLockValidationInputsTest(unittest.TestCase):
    def test_generates_two_conditions_and_ten_fresh_seeds(self):
        with tempfile.TemporaryDirectory() as directory:
            files = list(INPUTS.expected_files(Path(directory)))
        self.assertEqual(len(files), 20)
        self.assertEqual(
            [path.name for path, _ in files[:10]],
            [f"seed-{seed}.jsonl" for seed in range(33, 43)],
        )
        self.assertEqual(
            {path.parent.name for path, _ in files},
            {"eval3-500", "eval5-300"},
        )
        self.assertTrue(all('"generated_with_python":"3.15.1"' in text
                            for _, text in files))


if __name__ == "__main__":
    unittest.main()
