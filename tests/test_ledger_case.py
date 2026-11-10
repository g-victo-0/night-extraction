from dataclasses import replace
import unittest

from ledger_case import LedgerCase


class LedgerCaseTests(unittest.TestCase):
    def test_generated_cases_have_one_provable_anomaly_and_no_amount_error(self):
        positions = set()
        for seed in range(300):
            case = LedgerCase(seed)
            self.assertEqual(len({r.reference for r in case.records}), 3)
            self.assertEqual(len({r.vendor for r in case.records}), 3)
            # Independently reconstruct the effective registry at each payment time.
            candidates = []
            for index, record in enumerate(case.records):
                account = record.registered
                if record.approved_at is not None and record.approved_at <= record.paid_at:
                    account = record.changed
                if record.actual != account:
                    candidates.append(index)
            self.assertEqual(len(candidates), 1)
            positions.add(candidates[0])
            accepted = [(row, reason) for row in range(3) for reason in range(3)
                        if case.adjudicate(row, reason)]
            self.assertEqual(len(accepted), 1)
            self.assertEqual(accepted[0][0], candidates[0])
            self.assertEqual(case.reasons[accepted[0][1]][0], "approval")
            self.assertEqual(sorted(case.bank_order), [0, 1, 2])
            bank_total = sum(case.records[i].amount for i in case.bank_order)
            self.assertEqual(bank_total, sum(r.amount for r in case.records))
        self.assertEqual(positions, {0, 1, 2})

    def test_pending_request_does_not_change_account_but_approval_does(self):
        case = LedgerCase(15)
        record = case.records[case.anomalies()[0]]
        self.assertLess(record.requested_at, record.paid_at)
        self.assertEqual(record.valid_account(), record.registered)
        approved = replace(record, approved_at=record.paid_at)
        self.assertEqual(approved.valid_account(), record.changed)

    def test_case_reconstruction_is_stable_for_saved_seed(self):
        first, second = LedgerCase(93), LedgerCase(93)
        self.assertEqual(first.records, second.records)
        self.assertEqual(first.reasons, second.reasons)
        self.assertEqual(first.bank_order, second.bank_order)


if __name__ == "__main__":
    unittest.main()
