"""A one-action environment for synthetic Vietnamese utility invoices."""

from dataclasses import dataclass
import json
import random


OUTPUT_FIELDS = (
    "utility",
    "meter_start",
    "meter_end",
    "usage",
    "unit_price_vnd",
    "total_vnd",
)
LAYOUTS = ("ordered", "shuffled", "previous_period")


@dataclass(frozen=True)
class Verdict:
    status: str
    reason: str


@dataclass(frozen=True)
class InvoiceTask:
    seed: int
    layout: str
    invoice: str
    utility: str
    meter_start: int
    meter_end: int
    unit_price_vnd: int

    @property
    def expected(self) -> dict[str, str | int]:
        usage = self.meter_end - self.meter_start
        return {
            "utility": self.utility,
            "meter_start": self.meter_start,
            "meter_end": self.meter_end,
            "usage": usage,
            "unit_price_vnd": self.unit_price_vnd,
            "total_vnd": usage * self.unit_price_vnd,
        }

    @property
    def prompt(self) -> str:
        keys = ", ".join(OUTPUT_FIELDS)
        return (
            "Đọc hóa đơn giả lập và trả về đúng một object JSON với các trường: "
            f"{keys}. Giá trị utility là electricity cho điện hoặc water cho nước. "
            "Năm trường còn lại là số nguyên JSON, bỏ đơn vị và dấu phân cách hàng nghìn. "
            "Chỉ dùng số liệu kỳ này. usage = meter_end - meter_start. "
            "total_vnd = usage * unit_price_vnd. Không có thuế hay phụ phí.\n\n"
            f"{self.invoice}"
        )

    def step(self, response: str) -> Verdict:
        """Submit one text answer and finish the attempt."""
        return verify(self, response)


def format_invoice_number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def reset(seed: int) -> InvoiceTask:
    """Recreate the same invoice and answer from the same seed."""
    rng = random.Random(seed)
    layout = LAYOUTS[(seed // 2) % len(LAYOUTS)]
    if seed % 2 == 0:
        utility, title, unit = "electricity", "ĐIỆN", "kWh"
        meter_start = rng.randint(1100, 4900)
        usage = rng.randint(12, 60)
        unit_price = rng.choice((1800, 2000, 2500))
    else:
        utility, title, unit = "water", "NƯỚC", "m³"
        meter_start = rng.randint(100, 400)
        usage = rng.randint(3, 21)
        unit_price = rng.choice((6000, 8500, 10000))

    meter_end = meter_start + usage
    lines = [
        f"Chỉ số đầu kỳ này: {format_invoice_number(meter_start)} {unit}",
        f"Chỉ số cuối kỳ này: {format_invoice_number(meter_end)} {unit}",
        f"Đơn giá kỳ này: {format_invoice_number(unit_price)} đ/{unit}",
    ]
    if layout == "previous_period":
        previous_usage = usage + rng.randint(1, 10)
        lines.extend((
            f"Tiêu thụ kỳ trước: {previous_usage} {unit}",
            f"Tổng tiền kỳ trước: {format_invoice_number(previous_usage * unit_price)} đ",
        ))
    if layout != "ordered":
        rng.shuffle(lines)
    invoice = "\n".join([f"HÓA ĐƠN {title} GIẢ LẬP #{seed:06d}", *lines])
    return InvoiceTask(seed, layout, invoice, utility, meter_start, meter_end, unit_price)


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def verify(task: InvoiceTask, response: str) -> Verdict:
    """Check the output schema, source values, and arithmetic against the task."""
    try:
        answer = json.loads(response, object_pairs_hook=unique_object)
    except (ValueError, RecursionError) as error:
        return Verdict("FAIL", f"Invalid JSON: {error}")
    if not isinstance(answer, dict):
        return Verdict("FAIL", "Expected a single JSON object")

    expected = task.expected
    missing = sorted(expected.keys() - answer.keys())
    extra = sorted(answer.keys() - expected.keys())
    if missing or extra:
        return Verdict("FAIL", f"Wrong fields (missing={missing}, extra={extra})")

    mismatches = []
    for key, expected_value in expected.items():
        value = answer[key]
        if type(value) is not type(expected_value):
            mismatches.append(f"{key}: expected {type(expected_value).__name__}")
        elif value != expected_value:
            mismatches.append(f"{key}: expected {expected_value!r}, got {value!r}")
    if mismatches:
        return Verdict("FAIL", "; ".join(mismatches))
    return Verdict("PASS", "All fields match the invoice and its calculations")
