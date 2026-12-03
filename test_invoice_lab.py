import json
import unittest

from invoice_lab import InvoiceTask, reset


class InvoiceVerifierTests(unittest.TestCase):
    def setUp(self):
        invoice = (
            "HÓA ĐƠN ĐIỆN GIẢ LẬP\n"
            "Chỉ số đầu kỳ này: 1.250 kWh\n"
            "Chỉ số cuối kỳ này: 1.274 kWh\n"
            "Đơn giá kỳ này: 2.000 đ/kWh"
        )
        self.task = InvoiceTask(0, "ordered", invoice, "electricity", 1250, 1274, 2000)
        self.answer = {
            "utility": "electricity",
            "meter_start": 1250,
            "meter_end": 1274,
            "usage": 24,
            "unit_price_vnd": 2000,
            "total_vnd": 48000,
        }

    def test_correct_answer_passes(self):
        self.assertEqual(self.task.step(json.dumps(self.answer)).status, "PASS")

    def test_shifted_readings_fail_even_when_arithmetic_is_correct(self):
        self.answer.update(meter_start=1251, meter_end=1275)
        self.assertEqual(self.answer["meter_end"] - self.answer["meter_start"], self.answer["usage"])
        self.assertEqual(self.answer["usage"] * self.answer["unit_price_vnd"], self.answer["total_vnd"])
        verdict = self.task.step(json.dumps(self.answer))
        self.assertEqual(verdict.status, "FAIL")
        self.assertIn("meter_start: expected 1250", verdict.reason)
        self.assertIn("meter_end: expected 1274", verdict.reason)

    def test_wrong_arithmetic_fails(self):
        self.answer.update(usage=25, total_vnd=50000)
        verdict = self.task.step(json.dumps(self.answer))
        self.assertEqual(verdict.status, "FAIL")
        self.assertIn("usage: expected 24", verdict.reason)
        self.assertIn("total_vnd: expected 48000", verdict.reason)

    def test_wrong_types_fail(self):
        self.answer.update(meter_start=True, usage=24.0, total_vnd="48000")
        verdict = self.task.step(json.dumps(self.answer))
        self.assertEqual(verdict.status, "FAIL")
        for field in ("meter_start", "usage", "total_vnd"):
            self.assertIn(f"{field}: expected int", verdict.reason)

    def test_duplicate_key_fails_even_when_the_last_value_is_correct(self):
        response = '{"total_vnd": 0, ' + json.dumps(self.answer)[1:]
        verdict = self.task.step(response)
        self.assertEqual(verdict.status, "FAIL")
        self.assertIn("duplicate key 'total_vnd'", verdict.reason)

    def test_wrong_fields_fail(self):
        self.answer["currency"] = "VND"
        del self.answer["total_vnd"]
        verdict = self.task.step(json.dumps(self.answer))
        self.assertEqual(verdict.status, "FAIL")
        self.assertIn("missing=['total_vnd'], extra=['currency']", verdict.reason)

    def test_malformed_or_non_object_response_fails(self):
        for response in ("not JSON", "[]", "null"):
            with self.subTest(response=response):
                self.assertEqual(self.task.step(response).status, "FAIL")


class InvoiceEnvironmentTests(unittest.TestCase):
    def test_reset_is_repeatable_and_covers_both_utilities_and_all_layouts(self):
        tasks = [reset(seed) for seed in range(6)]
        self.assertEqual(tasks, [reset(seed) for seed in range(6)])
        self.assertEqual(len({(task.utility, task.layout) for task in tasks}), 6)
        for task in tasks:
            with self.subTest(seed=task.seed):
                self.assertIn("Chỉ số đầu kỳ này:", task.prompt)
                self.assertEqual("Tổng tiền kỳ trước:" in task.prompt, task.layout == "previous_period")
                self.assertEqual(task.step(json.dumps(task.expected)).status, "PASS")


if __name__ == "__main__":
    unittest.main()
