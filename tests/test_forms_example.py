from unittest import TestCase
from unittest.mock import Mock, call

from siftr import UI
from siftr.forms_example import preview


class RepairTests(TestCase):
    def setUp(self):
        self.ui = Mock(spec=UI)
        self.ui.ask.return_value = "r1 R2 R1"

    def test_previews_separate_forms_without_submitting(self):
        self.ui.confirm.return_value = "n"
        preview(self.ui)
        self.ui.confirm.assert_called_once()
        self.assertEqual(
            self.ui.report.call_args_list,
            [
                call("Ticket R1 (1 of 2)"),
                call("Ticket R2 (2 of 2)"),
                call("R1<Tab>Printer<Tab>Paper jam"),
                call("R2<Tab>Tablet<Tab>Cracked screen"),
            ],
        )

    def test_accepting_duplicate_prepares_another_form(self):
        self.ui.confirm.return_value = "y"
        preview(self.ui)
        reports = self.ui.report.call_args_list
        self.assertEqual(len(reports), 6)
        self.assertEqual(reports[3], reports[5])

    def test_cancellation_stops_the_whole_batch(self):
        self.ui.confirm.return_value = "c"
        preview(self.ui)
        self.ui.report.assert_called_once_with("No forms prepared.")

    def test_unknown_ticket_stops_before_review(self):
        self.ui.ask.return_value = "R1 R1 R3"
        preview(self.ui)
        self.ui.confirm.assert_not_called()
        self.ui.report.assert_called_once_with("Unknown tickets: R3")
