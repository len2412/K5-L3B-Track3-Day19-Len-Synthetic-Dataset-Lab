# Lab 19 · Dataset hóa đơn điện nước giả lập

Model đọc một hóa đơn tiếng Việt và trả về JSON gồm loại hóa đơn, chỉ số đầu kỳ, chỉ số cuối kỳ, lượng tiêu thụ, đơn giá và tổng tiền. Task luyện phân biệt số liệu kỳ hiện tại với kỳ trước, đồng thời kiểm tra phép tính từ các số đọc được.

## Environment và verifier

`reset(seed)` tạo hóa đơn và đáp án chuẩn từ cùng dữ liệu. Model nhận nội dung hóa đơn cùng yêu cầu định dạng. `step(response)` chấm một lần nộp và trả `PASS` hoặc `FAIL` kèm lý do. Verifier kiểm cấu trúc JSON, kiểu dữ liệu, giá trị gốc trên hóa đơn và hai phép tính `lượng tiêu thụ = chỉ số cuối − chỉ số đầu` và `tổng tiền = lượng tiêu thụ × đơn giá`. [Environment](invoice_lab.py)

**Ca thử lừa.** Hóa đơn có chỉ số `1250` và `1274`. Khi đổi thành `1251` và `1275`, kết quả vẫn là `24 kWh` và `48.000 đ`. Unit test xác nhận verifier trả `FAIL` cho cả hai chỉ số sai vì nó đối chiếu với hóa đơn. Đáp án đúng trả `PASS`. [Unit tests](test_invoice_lab.py)

## Dataset và kết quả

Lần chạy chính dùng `gemma3:4b-it-qat` qua Ollama, với 12 hóa đơn (seed 0–11), mỗi hóa đơn chạy hai lượt. Trong **24 lượt**, **14 PASS và được giữ**, **10 FAIL**. Tỉ lệ PASS là **58,3%**. Chẳng hạn, ở seed 4 model trả `5.580 đ` thay vì `55.800 đ`.

Mỗi dòng lưu mã seed, số lần thử, nội dung hóa đơn, phản hồi gốc của model, kết quả chấm và lý do. Giữ mọi lượt `PASS` theo từng lần thử. File `rejected.jsonl` lưu mọi lượt `FAIL` để xem lỗi. [Mẫu giữ lại](data/accepted.jsonl) · [Mẫu bị loại](data/rejected.jsonl) · [Số liệu và cấu hình](data/summary.json)

## Chạy lại

Dùng Python 3.10 trở lên. Hai lệnh đầu chạy offline bằng thư viện chuẩn. Lệnh `audit` dựng lại hóa đơn từ seed, chấm lại mọi phản hồi đã lưu và đối chiếu số liệu.

```text
python -m unittest -v
python run_lab.py audit data
```

Để sinh lượt mới, mở Ollama trên máy rồi chạy hai lệnh dưới đây. Phản hồi mới có thể thay đổi giữa các lần chạy hoặc trên máy khác.

```text
ollama pull gemma3:4b-it-qat
python run_lab.py generate --out data_replay --model gemma3:4b-it-qat --tasks 12 --attempts 2 --start-seed 0 --temperature 0.4
```

**Giới hạn.** Hóa đơn là văn bản giả lập, dùng một đơn giá, không có VAT, phụ phí, giá bậc thang hay OCR. Kết quả chỉ phản ánh mẫu nhỏ và một model. Hai lượt của mỗi hóa đơn có cùng kết quả chấm nên dữ liệu chưa có cặp PASS/FAIL cho cùng một hóa đơn. Nhóm sử dụng Codex để hỗ trợ viết code, unit test và tài liệu.

[Thông tin nhóm](TEAM.md) · [Rubric](RUBRIC.md) · [Guide của lab](guide/index.html)
