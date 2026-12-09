# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock`, model `qwen/qwen3-coder-30b-a3b-instruct` (từ cấu hình mặc định trong `.env.example`, chạy offline 0 USD). |
| Lý do chọn ngưỡng trước val | Giữ ngưỡng chuẩn của lab để tránh nới tiêu chuẩn sau khi thấy kết quả val: `min_net_gain=4` (tăng ròng ≥ +10 pp trên 40 cặp), `max_broken=2` (hạn chế hồi quy), `max_protected_broken=0` và `max_critical=0` (an toàn tuyệt đối cho bài quan trọng và harness), `max_token_increase_pct=20` (tránh nhồi context), `require_significance=false` với `alpha=0.10` (vẫn báo p và CI 90% để tham khảo). |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không (`used_example: false`, `edited_by_human: false` trong `results/candidate.json`). Ứng viên `v1` được tạo từ `submission/idea.json` qua `propose`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 891f4f52c25c48ef8d0fb8666c90b7134b48fa849d37b6ff6bae6652c5f56aa4 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15.0 pp |
| Dự đoán Δtoken | 12.0 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 18 / 8 / 2 / 12 |
| Hồi quy protected | 1 |
| Δpass | 15,00 pp |
| McNemar exact p | 0,1094 |
| Khoảng tin cậy 90 % | 2,50 đến 27,50 pp |
| Δtoken | 17,93 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (chunk) dựa trên `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`: `issue.md` yêu cầu chia batch giữ phần dư cuối và từ chối input rỗng/size ≤ 0, nhưng `v0` vượt test công khai và trượt `evaluator` (`edge_empty`). Câu 2 (dedupe) dựa trên `dev-dedupe-0ca8583033`, `dev-dedupe-8b4a15e2ea`, `dev-dedupe-d3da4beb4a`: trượt `edge_order` vì thiếu giữ thứ tự, xử lý phần tử list, bỏ sentinel và tùy chọn `reverse`. Câu 3 (moving_average) dựa trên `dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b`: trượt `edge_window` vì không từ chối `window <= 0`, `window > len(items)` và input rỗng. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | Quyết định: **REJECT** (mã thoát 1). Dù tăng ròng `b - c = 8 - 2 = 6 >= 4` (`min_net_gain`), `c = 2 <= 2` (`max_broken`), `critical = 0 <= 0` (`max_critical`) và `Δtoken = +17,93% <= 20%` (`max_token_increase_pct`), ứng viên vi phạm ngưỡng `max_protected_broken = 0`: `c_protected = 1 > 0` ("Số bài protected hỏng 1 vượt ngưỡng 0"). `ACTIVE` giữ nguyên ở `v0`. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán trước val: `Δpass = +15,0 pp`, `Δtoken = +12,0%`. Đo thật: `Δpass = +15,00 pp` (v0 đạt 20/40, v1 đạt 26/40, CI 90% `[2,50, 27,50]` pp, `p = 0,1094`) khớp chính xác dự đoán; `Δtoken = +17,93%` (`466,55` -> `550,20` token/tác vụ), cao hơn dự đoán `5,93` điểm phần trăm nhưng vẫn dưới trần `20%`. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Có 10 cặp đổi kết quả: 8 cặp cải thiện (`b = 8`: 4 bài `chunk` gồm `val-chunk-09ac7d7dec`, `val-chunk-0cb759c88b`, `val-chunk-89d0ae5397` [protected], `val-chunk-aca6163b3d`; 1 bài `merge_config` `val-merge-config-ab1d9cd77f`; 1 bài `normalize_name` `val-normalize-name-9e8f1ddaab`; 1 bài `paginate` `val-paginate-2f5a39369a`; 1 bài `parse_ts` `val-parse-ts-8ddd7cdd5c`) và 2 cặp bị làm hỏng (`c = 2`, đều thuộc họ `parse_ts`: `val-parse-ts-10e8fa469a` và bài protected `val-parse-ts-72cdfc2e4b`). Việc thêm 3 chỉ dẫn dài ở cuối prompt khiến model tạo hồi quy ở `parse_ts` (dù cùng họ có 1 bài cải thiện). |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Tập `val` chỉ có 40 cặp (`n = 40`, trong đó 8 bài protected), nên độ bất định còn lớn (CI 90% rộng `[2,50, 27,50]` pp, McNemar `p = 0,1094 > 0,10`). Nếu dùng `val` để chọn lọc lặp đi lặp lại giữa nhiều ứng viên, điểm `val` sẽ bị thiên lệch lạc quan (winner's curse / selection bias) và không còn là ước lượng độc lập cho tổng quát hóa. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (giảng viên đo sau khi freeze trên `v0` và ứng viên đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Vì `v1` bị `REJECT`, không chỉnh sửa lại trên workspace đã khóa này. Ở vòng thử nghiệm tiếp theo (trên nhánh/workspace mới), tách gọn chỉ dẫn chỉ nhắm đúng 1 cụm (ví dụ chỉ `chunk:edge_empty`) để giảm độ dài prompt và tránh nhiễu chéo sang họ `parse_ts`; khóa `PREREG.json` và ứng viên `v2` trước khi đo lại trên `val` (hoặc tập `val_b` độc lập) rồi mới xét `gate`. |
