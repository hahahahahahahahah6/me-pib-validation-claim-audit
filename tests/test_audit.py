import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from me_pib_validation_claim_audit.audit import (  # noqa: E402
    NEGATIVE_ID,
    POSITIVE_ID,
    audit_path,
    main,
)

ROOT = Path(__file__).resolve().parents[1]


def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class AuditTests(unittest.TestCase):
    def test_self_audit_clean(self):
        findings, scanned = audit_path(ROOT)
        self.assertEqual(findings, [])
        self.assertGreater(scanned["python"], 0)

    def test_positive_claim_without_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "This library validates Montenegro PIB numbers.\n")
            write(tmp, "app.py", "x = 1\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [POSITIVE_ID])
            self.assertEqual(findings[0]["severity"], "high")

    def test_negative_claim_with_production_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "It does not validate Montenegro PIB numbers.\n")
            write(tmp, "app.py",
                  "from stdnum.me import pib\n\ndef f(n):\n    return pib.validate(n)\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [NEGATIVE_ID])
            self.assertEqual(findings[0]["severity"], "high")

    def test_alias_import_evidence_and_test_only_medium(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "No Montenegro PIB validation is provided.\n")
            write(tmp, "tests/test_x.py",
                  "from stdnum.me.pib import is_valid as check_it\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [NEGATIVE_ID])
            self.assertEqual(findings[0]["severity"], "medium")

    def test_generic_function_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "Supports Montenegro PIB validation.\n")
            write(tmp, "app.py", "def validate_me_pib(n):\n    return True\n")
            findings, _ = audit_path(tmp)
            self.assertEqual(findings, [])

    def test_negative_modules_and_bare_subjects(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md",
                  "This validates PIB and tax number values.\n"
                  "It validates Montenegro PIB numbers.\n")
            write(tmp, "app.py",
                  "from stdnum.me.iban import validate as iban_validate\n"
                  "from stdnum.md.idno import validate as idno_validate\n"
                  "from stdnum.luhn import validate as luhn_validate\n"
                  "from stdnum.vatin import validate as vatin_validate\n"
                  "from stdnum.me.pib import compact, format, calc_check_digit\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [POSITIVE_ID])
            self.assertEqual(findings[0]["line"], 2)

    def test_fenced_block_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md",
                  "Example:\n\n```\nvalidates Montenegro PIB\n```\n")
            findings, _ = audit_path(tmp)
            self.assertEqual(findings, [])

    def test_cli_exit_json_ignore_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "Montenegro PIB validation is supported.\n")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", tmp, "--json", "--verbose"])
            self.assertEqual(code, 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["findings"][0]["id"], POSITIVE_ID)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["audit", tmp, "--ignore", POSITIVE_ID]), 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["audit", str(Path(tmp) / "missing")]), 2)
                self.assertEqual(main([]), 2)
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    main(["--version"])
            self.assertEqual(ctx.exception.code, 0)


class StdnumFactsTests(unittest.TestCase):
    def test_live_stdnum_me_pib_facts(self):
        try:
            from stdnum.me import pib
        except ImportError:
            self.skipTest("python-stdnum not installed")
        from stdnum.exceptions import (
            InvalidChecksum,
            InvalidFormat,
            InvalidLength,
        )
        self.assertEqual(pib.validate("02655284"), "02655284")
        self.assertEqual(pib.validate("00000000"), "00000000")
        self.assertEqual(pib.validate(" 0265 5284 "), "02655284")
        self.assertTrue(pib.is_valid("０２６５５２８４"))
        self.assertEqual(pib.compact("0265-5284"), "0265-5284")
        self.assertEqual(pib.format(" 0265 5284 "), "02655284")
        self.assertEqual(pib.format("abc"), "abc")
        self.assertEqual(pib.calc_check_digit(""), "0")
        self.assertEqual(pib.calc_check_digit("0265528"), "4")
        self.assertEqual(pib.calc_check_digit("0265528a"), "4")
        with self.assertRaises(ValueError):
            pib.calc_check_digit("a")
        with self.assertRaises(InvalidChecksum):
            pib.validate("02655283")
        with self.assertRaises(InvalidFormat):
            pib.validate("0265528a")
        for bad in ("", "12a", "ME02655284", "0265-5284", "0265528",
                    "026552840"):
            with self.assertRaises(InvalidLength, msg=bad):
                pib.validate(bad)
        for absent in ("checksum", "calc_check_digits", "info", "split",
                       "mask", "get_type", "convert", "to_vat"):
            self.assertFalse(hasattr(pib, absent), absent)


if __name__ == "__main__":
    unittest.main()
