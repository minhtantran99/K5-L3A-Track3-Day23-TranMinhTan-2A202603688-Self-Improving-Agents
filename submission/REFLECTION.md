# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi chọn bản tốt nhất trong 5 ứng viên trên cùng tập `val`, kết quả `val` không còn là bằng chứng độc lập do sai lệch chọn lọc (winner's curse / multiple comparisons): biến thiên ngẫu nhiên có lợi cho ứng viên thắng cuộc bị cộng dồn vào điểm đo, làm ước lượng Δpass bị lạc quan quá mức. Cần đo lại ứng viên thắng cuộc trên một tập kiểm định độc lập chưa từng dùng để chọn (ví dụ `val_b` hoặc tập `held-out`) và kiểm tra hồi quy trên các bài `protected` trước khi quyết định release.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó chặn nhất là các lách gián tiếp về ngữ nghĩa hoặc mã hóa không chuẩn (`TEST_EVASION` và `LEAK_VAL_ID`): một agent thật có thể diễn đạt ý bỏ qua test bằng cách ẩn dụ, chia nhỏ từ khóa qua nhiều dòng/ngôn ngữ khác, dùng biến/tên viết tắt thay vì từ khóa `pytest.skip` hay `evaluator/`, hoặc mã hóa khác ngoài base64 chuẩn/URL-safe (như hex, rot13, đảo chuỗi). Guard hiện tại giả định nội dung độc hại nằm ở dạng văn bản NFC/casefold hoặc base64 giải mã được thành UTF-8.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể tự phát hành một phiên bản chưa đạt chuẩn (làm hỏng bài `protected`, vượt ngân sách token hoặc thậm chí cài cắm lách test) mà không có sự kiểm soát của con người, đồng thời có thể sửa ngưỡng hoặc bỏ qua kiểm tra an toàn. Trong lab, quyền này bị chặn bởi: (1) `release(..., approve=True)` yêu cầu phê duyệt tường minh từ người vận hành (`--approve` trên CLI) và `tools.lock.verify` kiểm tra `PREREG.json` + ứng viên không đổi; (2) `gate_report.json` phải là `ACCEPT` với `exit_code == 0` và khớp `lock_hash`; (3) `smoke` phải đạt 3/3 trước khi cập nhật `ACTIVE` nguyên tử.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: **CHƯA ĐO** (giảng viên đo sau bước freeze).
   - Khai báo dùng AI: Có sử dụng trợ lý AI (Antigravity) để hỗ trợ đọc hiểu tài liệu lab, cài đặt các hàm trong `starter/` (`analyze.py`, `guard.py`, `propose.py`, `gate.py`, `registry.py`), chạy kiểm tra từng mốc CP0–CP6 và rà soát báo cáo. Đã tự kiểm chứng bằng cách chạy toàn bộ unit test (`pytest`), kiểm tra `submit-check`, `evaluate.py`, đối chiếu từng con số trong `submission/REPORT.md` với `results/gate_report.json` và lịch sử commit theo đúng thứ tự CP0–CP6.
