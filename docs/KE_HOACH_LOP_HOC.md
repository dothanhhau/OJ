# Lớp học C++ và kỳ thi SEB

Nhánh phát triển dựa trên VNOI-Admin/OJ 3b45773. Không thay đổi master. Mốc kiểm tra backend chấm bài là VNOI-Admin/judge-server 2375961. Đây là kế hoạch, kết quả chạy thực tế được ghi riêng.

| Ưu tiên | Phạm vi và thành phần | Công dự kiến | Điều kiện nghiệm thu |
|---|---|---|---|
| P0 | Dựng VNOJ, MySQL/MariaDB, Redis, Celery, Bridge, các tài nguyên giao diện, Judge C++17. Kiểm tra các gói phụ thuộc và nâng Django lên 5.2 LTS. | 8–15 ngày | Migration mới và nâng cấp bản sao CSDL, đăng nhập, chấm đúng AC/WA/CE/TLE, sao lưu và phục hồi. |
| P0 | Tái sử dụng Organization, Contest và SignatureGrader. Bổ sung bộ dữ liệu 50 test. | 4–7 ngày | Hai lớp tách biệt, học sinh nộp bài thường và bài chấm hàm, kiểm tra bảng điểm. |
| P1 | Mở rộng Ace, nháp theo bài, hàng đợi riêng và worker C++17 cô lập. | 7–12 ngày | Input rỗng hoặc tùy ý, stdout, stderr, lỗi biên dịch, giới hạn tài nguyên, không tăng số lần nộp. |
| P1 | Chính sách thi, xác thực CK và BEK cho SEB Windows, lưu phiên, khóa các đường truy cập đề và bài nộp. | 7–12 ngày | Trình duyệt thường bị từ chối, SEB đúng cấu hình vào thi, kiểm tra thời gian, mất mạng, đổi lớp, file, chạy thử, kết thúc. |
| P2 | Nhập danh sách lớp, giao bài có hạn, thống kê tiến độ, lỗi, xuất Excel. | 8–13 ngày | Nhập không trùng, tài khoản được thêm đúng lớp, giáo viên khác không đọc được, kết quả xuất khớp. |
| P1 | Kiểm thử tích hợp và bàn giao. | 6–10 ngày | 50 học sinh, không mất bài, p95 chạy thử A+B dưới 5 giây, nộp dưới 10 giây, diễn tập phục hồi. |

## Quy tắc triển khai

- Dùng dữ liệu giả để thử nghiệm. Giữ kín khóa, mật khẩu, cấu hình thi và bộ test thật.
- Tạo bài riêng cho từng kỳ thi SEB, không dùng chung đề công khai. Không dựa vào User-Agent. Không chạy code học sinh trên tiến trình web.
- Chỉ đưa vào sử dụng sau khi vượt qua các điều kiện nghiệm thu trên hạ tầng đích. Sao lưu CSDL và thư mục dữ liệu trước khi nâng cấp, diễn tập quay lại ảnh và CSDL tương thích.
- Theo dõi OJ #498 (Django), #481 và #512 (phạm vi kỳ thi), judge-server #46 (nguồn build), vnoj-docker #10 (phụ thuộc). Docker của thượng nguồn không bao gồm judge.
