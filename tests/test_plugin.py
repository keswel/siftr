from unittest import TestCase
from unittest.mock import Mock, call, patch

from siftr import UI, Plugin, Table, TerminalUI, checks
from siftr.plugin import BatchRunner, SessionExpired
from siftr.queue import PasteQueue


class CheckTests(TestCase):
    def test_duplicate_numeric_and_text_identifiers(self):
        flags = checks.repeated(["007", "7", "Box", "box", "Box"])
        self.assertEqual(list(flags), [1, 4])

    def test_highest_run_wins_tie_in_unsorted_list(self):
        ids = ["2", "14", "1", "13", "14"]
        reason = "It doesn't follow the other SKUs (13 to 14)."
        self.assertEqual(checks.outside_sequence(ids, "SKU"), {0: reason, 2: reason})
        self.assertEqual(checks.outside_sequence([]), {})

    def test_review_keeps_first_reason_and_preserves_order_and_flags(self):
        ask = Mock(side_effect=["n", "y"])
        ids = ["1", "1", "6", "7"]
        reviewed = checks.review(ids, [checks.repeated, checks.outside_sequence], ask)
        self.assertEqual(reviewed, [("1", True), ("6", False), ("7", False)])
        self.assertEqual(
            ask.call_args_list[-1], call("1", "It's already in this list.")
        )


class PluginTests(TestCase):
    def setUp(self):
        self.ui = Mock(spec=UI)
        self.plugin = Plugin()
        self.plugin.checks = [checks.repeated]
        self.plugin.fetch = Mock(side_effect=lambda value, session: {"sku": value})
        self.queue = Mock(spec=PasteQueue)
        self.runner = BatchRunner(self.plugin, self.ui, "first", self.queue)

    def test_review_cancellation(self):
        self.ui.confirm.return_value = "c"
        self.assertIsNone(self.plugin.review(["A", "A"], self.ui))
        self.plugin.fetch.assert_not_called()

    def test_review_and_prepare_pass_kept_flags_without_skipped_rows(self):
        self.plugin.confirm_duplicate = Mock(side_effect=["y", "n"])
        self.plugin.prepare_record = lambda row, flagged, ui: {
            **row,
            "flagged": flagged,
        }
        accepted = self.plugin.review(["A", "A", "B", "B"], self.ui)
        self.assertEqual(self.runner.run(accepted), 3)
        self.assertEqual(
            self.queue.enqueue.call_args_list,
            [
                call({"sku": "A", "flagged": False}),
                call({"sku": "A", "flagged": True}),
                call({"sku": "B", "flagged": False}),
            ],
        )
        self.assertEqual(
            self.queue.set_progress.call_args_list,
            [call((1, 3)), call((2, 3)), call((3, 3)), call(None)],
        )

    def test_no_login_required_by_default(self):
        self.runner.session = self.plugin.login(self.ui)
        self.runner.run([("A", False)])
        self.plugin.fetch.assert_called_once_with("A", None)
        self.assertEqual(self.ui.mock_calls, [])

    def test_empty_batch(self):
        self.assertEqual(self.runner.run([]), 0)
        self.plugin.fetch.assert_not_called()

    def test_renewal_retries_only_failed_id_and_persists_across_batches(self):
        self.plugin.login = Mock(return_value="next")
        self.plugin.fetch.side_effect = ["A", SessionExpired(), "B", "C"]
        self.assertEqual(self.runner.run([("A", False), ("B", True)]), 2)
        self.assertEqual(self.runner.run([("C", False)]), 1)
        self.plugin.login.assert_called_once_with(self.ui)
        self.assertEqual(
            self.plugin.fetch.call_args_list,
            [
                call("A", "first"),
                call("B", "first"),
                call("B", "next"),
                call("C", "next"),
            ],
        )
        self.assertEqual(
            self.queue.enqueue.call_args_list, [call("A"), call("B"), call("C")]
        )

    def test_renewal_cancel_and_second_expiry_skip_entire_remainder(self):
        for renewed in (False, True):
            with self.subTest(renewed=renewed):
                self.plugin.fetch = Mock(
                    side_effect=["A", SessionExpired(), SessionExpired()]
                )
                self.plugin.renew = Mock(return_value="next" if renewed else None)
                self.plugin.skipped = Mock()
                count = self.runner.run([("A", False), ("B", False), ("C", True)])
                self.assertEqual(count, 1)
                self.assertEqual(self.plugin.fetch.call_count, 3 if renewed else 2)
                self.plugin.renew.assert_called_once_with(self.ui, "first")
                self.plugin.skipped.assert_called_once_with(
                    self.ui, ["B", "C"], renewed=renewed
                )
                self.queue.set_progress.assert_called_with(None)

    def test_filtered_records_and_missing_records_do_not_count(self):
        self.plugin.fetch.side_effect = [None, "discard", 0]
        self.plugin.prepare_record = Mock(side_effect=[None, 0])
        self.assertEqual(self.runner.run([("A", False), ("B", True), ("C", False)]), 1)
        self.queue.enqueue.assert_called_once_with(0)

    def test_unexpected_error_clears_progress_and_allows_next_batch(self):
        self.plugin.fetch.side_effect = ["A", OSError("unavailable"), "B"]
        with self.assertRaisesRegex(OSError, "unavailable"):
            self.runner.run([("A", False), ("B", False)])
        self.queue.set_progress.assert_called_with(None)
        self.assertEqual(self.runner.run([("B", False)]), 1)
        self.assertEqual(self.queue.enqueue.call_args_list, [call("A"), call("B")])


class TerminalTests(TestCase):
    def test_confirm_reprompts(self):
        with (
            patch("builtins.input", side_effect=["", "unknown", " Cancel "]),
            patch("builtins.print") as report,
        ):
            self.assertEqual(TerminalUI().confirm("Continue?"), "c")
            self.assertEqual(report.call_count, 2)

    def test_secret_prompt_uses_hidden_input(self):
        with patch("siftr.ui.getpass", return_value="example") as prompt:
            self.assertEqual(TerminalUI().ask("Secret", secret=True), "example")
            prompt.assert_called_once_with("Secret")


class TableTests(TestCase):
    def test_declaration_keeps_a_snapshot(self):
        columns = ["sku", "size"]
        choices = {"size": ["S", "M"]}
        table = Table("stock", columns, "sku", choices)
        columns.clear()
        choices["size"].clear()
        self.assertEqual(table.columns, ("sku", "size"))
        self.assertEqual(table.choices["size"], ("S", "M"))

    def test_invalid_declarations(self):
        for columns, key, choices in [
            (["sku"], "other", {}),
            (["sku", "sku"], "sku", {}),
            (["sku"], "sku", {"other": ["S"]}),
            (["sku"], "sku", {"sku": "ABC"}),
        ]:
            with (
                self.subTest(columns=columns, key=key, choices=choices),
                self.assertRaises(ValueError),
            ):
                Table("stock", columns, key, choices)
