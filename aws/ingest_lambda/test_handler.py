"""Tests for the S3 ingest Lambda. No AWS call and no network: S3 and the POST are replaced.

    python -m unittest discover -s aws/ingest_lambda -v
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import handler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_check_file import check_csv  # noqa: E402

CHECK_FILE = check_csv()  # the same text as data/s3_check.csv, which git ignores
HEADER = ",".join(handler.ROW_FIELDS)
GOOD = "R99,AS-1,A Title,SR-1,Aster,Failed,E-1101,2026-11-02,[partner] Job failed.,HOME"


def csv_of(*lines):
    return "\n".join([HEADER, *lines]) + "\n"


class CheckRows(unittest.TestCase):
    def test_the_check_file_is_5_good_1_bad_1_duplicate(self):
        result = handler.check_rows(CHECK_FILE)
        self.assertEqual([r["row_id"] for r in result["good"]], ["S01", "S02", "S03", "S04", "S05"])
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(len(result["bad"]), 1)
        self.assertEqual(result["bad"][0]["row_id"], "S06")
        self.assertIn("not a real date", result["bad"][0]["reason"])

    def test_gate_columns_are_dropped_so_a_file_cannot_set_a_decision(self):
        result = handler.check_rows(CHECK_FILE)
        self.assertIn("triage_status", result["ignored_columns"])
        self.assertEqual(set(result["good"][0]), set(handler.ROW_FIELDS))

    def test_a_note_across_two_lines_stays_one_row(self):
        result = handler.check_rows(CHECK_FILE)
        s02 = next(r for r in result["good"] if r["row_id"] == "S02")
        self.assertIn("\n[content team]", s02["notes"])

    def test_a_missing_required_column_rejects_the_whole_file(self):
        with self.assertRaises(handler.FileRejected):
            handler.check_rows("row_id,asset_id\nR1,AS-1\n")

    def test_an_unclosed_quote_rejects_the_file_instead_of_swallowing_rows(self):
        broken = GOOD.replace("[partner] Job failed.", '"[partner] Job failed.')
        for text in (csv_of(broken, GOOD.replace("R99", "R98")),
                     csv_of(broken, GOOD.replace("R99", "R98").replace("[partner] Job failed.", '"a, b"'))):
            with self.assertRaisesRegex(handler.FileRejected, "not a readable CSV"):
                handler.check_rows(text)

    def test_an_oversized_cell_rejects_the_file_instead_of_crashing(self):
        with self.assertRaisesRegex(handler.FileRejected, "not a readable CSV"):
            handler.check_rows(csv_of(GOOD.replace("[partner] Job failed.", "x" * 200_000)))

    def test_a_repeated_column_rejects_the_file(self):
        with self.assertRaisesRegex(handler.FileRejected, "repeats notes"):
            handler.check_rows(HEADER + ",notes\n" + GOOD + ",another note\n")

    def test_windows_and_old_mac_line_endings_read_the_same(self):
        for end in ("\r\n", "\r"):
            result = handler.check_rows(csv_of(GOOD).replace("\n", end))
            self.assertEqual([r["row_id"] for r in result["good"]], ["R99"])

    def test_a_control_character_is_a_bad_row(self):
        result = handler.check_rows(csv_of(GOOD.replace("Job failed", "Job\x00failed")))
        self.assertIn("control character", result["bad"][0]["reason"])

    def test_each_rule_names_its_reason(self):
        cases = {
            ",AS-1,A Title,SR-1,Aster,Failed,E-1101,2026-11-02,n,HOME": "row_id is blank",
            "R 1,AS-1,A Title,SR-1,Aster,Failed,E-1101,2026-11-02,n,HOME": "row_id may hold only",
            "R1,AS-1,A Title,SR-1,Aster,Failed,,2026-11-02,n,HOME": "status_code is blank",
            "R1,AS-1,A Title,SR-1,Aster,Failed,E-1101,11/02/2026,n,HOME": "is not YYYY-MM-DD",
            "R1,AS-1,=HYPERLINK(1),SR-1,Aster,Failed,E-1101,2026-11-02,n,HOME": "read as a formula",
            "R1,AS-1,A Title,SR-1,Aster,Failed,E-1101,2026-11-02,n,HOME,extra": "more values than the header",
        }
        for line, reason in cases.items():
            with self.subTest(line=line):
                result = handler.check_rows(csv_of(line))
                self.assertEqual(result["good"], [])
                self.assertIn(reason, result["bad"][0]["reason"])

    def test_same_row_id_with_different_values_is_bad_not_a_duplicate(self):
        result = handler.check_rows(csv_of(GOOD, GOOD.replace("HOME", "EAST")))
        self.assertEqual(len(result["good"]), 1)
        self.assertEqual(result["duplicates"], 0)
        self.assertIn("already used on line 2", result["bad"][0]["reason"])

    def test_spaces_around_a_value_do_not_hide_a_duplicate(self):
        result = handler.check_rows(csv_of(GOOD, GOOD.replace("Aster", " Aster ")))
        self.assertEqual(result["duplicates"], 1)


class Process(unittest.TestCase):
    def run_file(self, text, intake=None):
        posted = []

        def fake_post(rows, source):
            posted.append(rows)
            return intake or {"appended": len(rows)}

        with mock.patch.object(handler, "read_object", return_value=text), \
             mock.patch.object(handler, "post_rows", side_effect=fake_post), \
             mock.patch("builtins.print"):
            log = handler.process("bucket", "exports/a.csv")
        return log, posted

    def test_good_rows_go_in_one_request_and_the_log_counts_everything(self):
        log, posted = self.run_file(CHECK_FILE)
        self.assertEqual(len(posted), 1)
        self.assertEqual(len(posted[0]), 5)
        self.assertEqual((log["good"], log["bad"], log["duplicates"]), (5, 1, 1))
        self.assertEqual(log["intake"], {"appended": 5})
        json.dumps(log)  # the log line must be JSON

    def test_nothing_is_posted_when_no_row_is_good(self):
        log, posted = self.run_file(csv_of("R1,,,,,,,,,"))
        self.assertEqual(posted, [])
        self.assertEqual(log["intake"], "nothing to post")

    def test_a_rejected_file_is_logged_not_raised(self):
        with mock.patch.object(handler, "read_object", side_effect=handler.FileRejected("too big")), \
             mock.patch("builtins.print"):
            log = handler.process("bucket", "exports/a.csv")
        self.assertEqual(log["rejected"], "too big")

    def test_a_failed_post_raises_so_lambda_retries(self):
        with mock.patch.object(handler, "read_object", return_value=CHECK_FILE), \
             mock.patch.object(handler, "post_rows", side_effect=OSError("503")), \
             mock.patch("builtins.print"):
            with self.assertRaises(OSError):
                handler.process("bucket", "exports/a.csv")


class Handler(unittest.TestCase):
    def test_the_s3_key_is_url_decoded(self):
        event = {"Records": [{"s3": {"bucket": {"name": "b"}, "object": {"key": "exports/nov+2+export.csv"}}}]}
        with mock.patch.object(handler, "process", return_value={}) as process:
            handler.handler(event, None)
        process.assert_called_once_with("b", "exports/nov 2 export.csv")


if __name__ == "__main__":
    unittest.main()
