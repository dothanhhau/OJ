# VNOJ cho lớp C++ và kiểm tra trên SEB Windows

**Trạng thái ngày 26/12/2026** — bản thử nghiệm trên nhánh `feature/classroom-seb`. Chưa triển khai lên máy chủ của trường. Không dùng cho kỳ thi tính điểm trước khi hoàn tất mục 6. Chỉ sử dụng tài khoản giả và đề mẫu khi chạy thử.

## 1. Phạm vi phiên bản này

| Nhu cầu | Có sẵn trong VNOJ | Thay đổi ở nhánh này và cấu hình cần làm |
|---|---|---|
| Viết C++ trong trình duyệt | Ace trong trang bài và trang nộp | Lưu nháp theo tài khoản, bài, kỳ thi và ngôn ngữ trên trình duyệt khi luyện tập. Tắt lưu cục bộ khi thi SEB. |
| Chạy với dữ liệu tự nhập | Form nộp để chấm điểm | Nút Chạy thử C++17, ô nhập cả trường hợp rỗng, hủy khi đang chờ, xem stdout, stderr, trạng thái và thời gian. Bật worker riêng sau khi nghiệm thu. |
| Chấm test | Bridge, máy chấm và bộ so sánh, hỗ trợ nhiều ngôn ngữ | Khai báo CPP17 và nạp đề. Hai đề mẫu mỗi đề 50 cặp .inp/.out, gồm bài chấm kết quả hàm. |
| Tài khoản, quản lý lớp | User, Profile, Organization, duyệt thành viên | Nhập CSV hoặc XLSX theo lớp, phát mật khẩu ban đầu, giao bài có hạn, đếm lỗi và xuất bảng tiến độ Excel. |
| Kỳ thi | Contest, phân quyền, giới hạn thời gian và bảng điểm | Dùng kỳ thi riêng theo lớp hoặc danh sách. Có thể bật/tắt chạy thử và tải tệp. |
| SEB | Chưa thấy tích hợp tương ứng ở phiên bản gốc đã kiểm tra | Kiểm tra hai khóa trên từng yêu cầu qua HTTPS, ràng buộc phiên, cho giáo viên đặt lại. Cần tạo cấu hình .seb bằng ứng dụng của SEB và thử trên Windows thật. |

Chạy thử dùng C++17. Các ngôn ngữ khác vẫn đi qua quy trình nộp và máy chấm của VNOJ nếu đã cài trình biên dịch. Tính năng chạy thử cần bài có dữ liệu và ít nhất một máy chấm khả dụng để giao diện VNOJ hiện form.

## 2. Môi trường máy chủ thử nghiệm

Dùng hai vai trò Linux tách biệt. Máy web phục vụ HTTPS, Django và Bridge. Cơ sở dữ liệu, bộ nhớ đệm và broker chỉ nhận kết nối nội bộ. Máy thực thi chạy Judge với tài khoản riêng. Worker chạy thử dùng Docker rootless và gVisor trên máy thực thi hoặc máy thứ ba. Không gắn Docker socket vào web, không đưa khóa SEB, mã truy cập, đề mật hoặc kết nối CSDL vào container chạy bài. Không chia sẻ tài khoản hệ điều hành giữa Judge và worker.

### Web và CSDL

Chuẩn bị Linux, Python 3.12, trình biên dịch và thư viện phát triển Python, MariaDB/MySQL, libxml2, libxslt, gettext, pkg-config, Node.js và npm. Dùng MySQL 8 hoặc MariaDB có hỗ trợ SKIP LOCKED, utf8mb4 và múi giờ hệ thống chính xác. Dùng hướng dẫn [cài VNOJ](https://vnoi-admin.github.io/vnoj-docs/#/site/installation) cho cấu hình hệ thống và reverse proxy. Các lệnh sau dùng nhánh này.

```bash
git clone --recurse-submodules --branch feature/classroom-seb https://github.com/dothanhhau/OJ.git
cd OJ
python3.12 -m venv ../venv-oj
source ../venv-oj/bin/activate
python -m pip install -r requirements.txt
npm ci
./make_style.sh
```

Tạo `dmoj/local_settings.py` riêng ngoài Git. Cấu hình tối thiểu cần rà soát như sau.

- Đặt DEBUG=False, ALLOWED_HOSTS chính xác, SECRET_KEY ngẫu nhiên riêng, tắt REGISTRATION_OPEN nếu chỉ giáo viên tạo tài khoản. Sao lưu khóa dùng để giải mã các trường Fernet cùng quy trình phục hồi bí mật. Thay toàn bộ khóa mẫu của Event Daemon khi bật dịch vụ này.
- Đặt DATABASES, STATIC_ROOT, MEDIA_ROOT và DMOJ_PROBLEM_DATA_ROOT. Cấm phục vụ thư mục bộ test qua web. Đồng bộ đúng dữ liệu giữa site và máy chấm. Đặt CACHES dùng Redis hoặc Memcached dùng chung. Cấu hình broker cho Celery theo hạ tầng.
- Chỉ mở HTTPS cho học sinh. Bật SESSION_COOKIE_SECURE và CSRF_COOKIE_SECURE. Với reverse proxy, chỉ tin tiêu đề chuyển tiếp do chính proxy thiết lập. Giữ nguyên máy chủ, cổng công khai, đường dẫn, chuỗi truy vấn và hai tiêu đề SEB. Tắt cache cho nội dung riêng và phiên thi.
- Giữ CLASSROOM_RUN_ENABLED=False cho đến khi máy chạy thử qua kiểm tra. Không sao chép mật khẩu hoặc cấu hình từ .ci.settings.py vào môi trường thật.

```bash
python manage.py check
python manage.py migrate --plan
python manage.py migrate
python manage.py compilejsi18n
python manage.py collectstatic --noinput
python manage.py check --deploy
# Chỉ cho CSDL mới, không nạp đè dữ liệu lớp hiện có
python manage.py loaddata language_small navbar
python manage.py createsuperuser
```

Thiết lập tên miền của Sites trong admin và xác nhận mã ngôn ngữ CPP17 đang hoạt động. Chạy ứng dụng WSGI sau reverse proxy, `python manage.py runbridged` và `celery -A dmoj_celery worker -l INFO` dưới trình quản lý dịch vụ. Nếu bật cập nhật trực tiếp, cấu hình `websocket/config.js`, `websocket/daemon.js` và WSS. Chỉ cho phép máy chấm kết nối địa chỉ nội bộ BRIDGED_JUDGE_ADDRESS (mặc định cổng 9999), ứng dụng kết nối BRIDGED_DJANGO_ADDRESS (9998). Không mở hai cổng này ra Internet.

### Máy chấm chính thức

Dùng bản [judge-server 2375961](https://github.com/VNOI-Admin/judge-server/tree/2375961747a412db42e63dc13a8010ba4df68e29) trong môi trường Python riêng vì hai dự án đều có module dmoj. Cần Linux hỗ trợ sandbox chính thức, libseccomp-dev và G++. Không vô hiệu hóa chính sách an toàn của máy chủ để ép kiểm thử chạy.

```bash
git clone https://github.com/VNOI-Admin/judge-server.git
cd judge-server
git checkout --detach 2375961747a412db42e63dc13a8010ba4df68e29
python3.12 -m venv ../venv-judge
source ../venv-judge/bin/activate
python -m pip install .
dmoj-autoconf
```

Tạo Judge trong admin với tên và khóa riêng, đặt thông tin tương ứng trong cấu hình máy chấm theo [tài liệu VNOJ](https://vnoi-admin.github.io/vnoj-docs/). Khai báo đường dẫn kho đề, g++17 và địa chỉ Bridge. Kiểm tra Judge Online, biên dịch mẫu và chấm thật trước khi cho học sinh nộp. Không dùng thông tin xác thực thật cho tập lệnh kiểm thử.

**Chi tiết quan trọng** — [Bridge của bản này](../judge/bridge/judge_handler.py) từ chối giao thức 1. [Judge](https://github.com/VNOI-Admin/judge-server/blob/2375961747a412db42e63dc13a8010ba4df68e29/dmoj/judgeenv.py) lại mặc định dùng 1 nếu bỏ trống cấu hình. Với kho mặc định DMOJ_PROBLEM_DATA_ROOT, đặt giao thức 2 và mã kho local như mẫu. Sửa đường dẫn theo máy, cung cấp id và key riêng bằng biến môi trường DMOJ_JUDGE_NAME và DMOJ_JUDGE_KEY qua trình quản lý bí mật.

```yaml
judge_version: 2
problem_storage_globs:
  - id: local
    glob: "/srv/vnoj/problems/*"
runtime:
  g++17: /usr/bin/g++
```

Lệnh ví dụ trong môi trường của Judge là `python -m dmoj bridge.internal -p 9999 -c /etc/vnoj/judge.yml -e CPP17`. Thay bridge.internal bằng tên nội bộ thật, dùng kênh tin cậy và không xuất thông tin xác thực vào log.

### Worker chạy thử

Trên máy riêng có Docker rootless, cgroups v2 và runtime gVisor mang tên runsc, dùng mã cùng commit với máy web, môi trường Python của OJ và cấu hình CSDL nội bộ dành cho worker. Không cho học sinh truy cập tiến trình này. Chạy tại thư mục OJ.

```bash
docker build -t vnoj-classroom:cpp17 classroom_runner/
python -m classroom_runner.verify_container
python manage.py classroom_worker
```

Nếu kiểm tra container thất bại, tiếp tục để tắt Chạy thử. Sau khi đạt, quản lý worker bằng systemd, bật CLASSROOM_RUN_ENABLED=True ở web rồi khởi động lại web. Mỗi worker nhận một lượt, tăng số worker sau khi đo CPU và RAM. Mặc định một học sinh có tối đa một lượt đang chờ hoặc đang chạy, tối đa 20 lượt/phút. Mỗi ô mã và input tối đa 64 KiB. Giới hạn thực thi 2 giây CPU, 4 giây thời gian thực, 256 MiB bộ nhớ địa chỉ và 64 KiB tổng đầu ra. Container còn phải dành tài nguyên cho biên dịch. Worker xóa nguồn và input khi nhận việc, đánh dấu lượt quá 90 giây và dọn dữ liệu hơn 10 phút khi đang hoạt động. Theo dõi EXPIRED, UNAVAILABLE, độ dài hàng đợi và sức khỏe worker.

## 3. Thao tác cho giáo viên

1. Tạo Organization `lop6a`, chỉ định quản trị viên lớp. Chỉ cấp thêm `auth.add_user` cho người được phép tạo tài khoản. Chưa cần quyền quản trị toàn hệ thống.
2. Vào **Bài tập lớp** hoặc `/classroom/groups/lop6a/`. Nhập tệp CSV UTF-8 hoặc XLSX tối đa 1 MiB, tối đa 200 bạn mỗi lần, hai cột văn bản theo mẫu dưới đây. Tên đăng nhập trùng làm hủy đợt nhập. Với tài khoản có sẵn, dùng duyệt thành viên VNOJ. Tệp Excel trả về chứa mật khẩu ban đầu, phải phát riêng, yêu cầu đổi rồi xóa bản phát. Bản này chưa ép đổi mật khẩu lần đầu.
3. Tạo bài luyện tập có tổ chức chủ quản là lớp, đặt is_public=True đồng thời is_organization_private=True. Chọn CPP17, nhập bộ test và kiểm tra tài khoản lớp khác bị từ chối. Giao bài, đặt hạn theo giờ Việt Nam. Giao lại cùng bài cập nhật hạn. Bài nộp muộn vẫn được ghi nhận và đánh dấu AC trễ.
4. Học sinh mở đề, chọn C++17, gõ chương trình, chạy thử rồi nộp bài chính thức. Kiểm tra giáo viên thấy đủ hàng, học sinh chỉ thấy dòng của mình. Báo cáo chỉ tính lần nộp ngoài kỳ thi kể từ khi giao và thống kê lỗi theo số lượt. Điểm kỳ thi xem ở bảng xếp hạng riêng.

```csv
username,fullname
hs0601,Nguyễn An
hs0602,Trần Bình
```

## 4. Hai bài mẫu

Từ thư mục OJ, chạy `python scripts/classroom_fixtures.py /tmp/vnoj-mau` vào thư mục mới. Mỗi thư mục đề chứa init.yml, cases.zip và chương trình minh họa trong tests. Tạo hai bài được quản lý thủ công cùng mã, đặt bộ dữ liệu tương ứng trong kho đề theo cấu hình của máy chấm. Chỉ triển khai dữ liệu và grader, không phát thư mục tests cho học sinh.

- **schooladd** yêu cầu tính tổng hai số. Nhập `10 20` phải in `30`. Dùng thêm lời giải cố tình sai, lỗi biên dịch, quá thời gian để kiểm tra WA, CE, TLE.
- **schoolfunc** chấm giá trị hàm `long long xuLy(int a, int b)` tính tích. Học sinh có thể nộp cả chương trình có main. [SignatureGrader tại phiên bản này](https://github.com/VNOI-Admin/judge-server/blob/2375961747a412db42e63dc13a8010ba4df68e29/dmoj/graders/signature.py) đổi tên main của học sinh khi allow_main=false. Do grader.cpp có main riêng, mẫu chọn false để tránh trùng hàm. Kiểm tra hàm sai nhưng main in đúng phải bị loại. Ở chế độ chạy thử, chương trình thực thi main của học sinh. Nếu muốn đánh giá đồng thời main và hàm, cần hai phép chấm riêng.

## 5. Thi với Safe Exam Browser

1. Tạo kỳ thi riêng cho lớp hoặc danh sách thí sinh, đặt thời gian, bật hiển thị, tắt thi ảo. Dùng đề chưa công bố, không dùng lại đề lớp hay đề của kỳ thi khác. Không bật đăng ký trước nếu chỉ cho vào SEB trong giờ thi. Không cấp quyền chỉnh sửa kỳ thi cho thí sinh.
2. Mở tab SEB của kỳ thi hoặc `/classroom/exams/<ma-ky-thi>/`. Trên SEB Configuration Tool cho Windows, đặt Start URL đúng địa chỉ HTTPS trang kỳ thi. Giới hạn truy cập vào các đường dẫn đăng nhập, đề, nộp, xem trạng thái và tài nguyên cần thiết. Kiểm tra cả đường dẫn AJAX và nội dung nhúng. Cấm công cụ ngoài, clipboard ngoài và tải tệp theo quy chế lớp. Cấu hình mật khẩu thoát do giám thị giữ.
3. Bật gửi khóa kiểm tra. Lưu cấu hình .seb cuối cùng rồi sao chép Config Key và Browser Exam Key vào tab SEB. Mỗi bản Windows được chấp nhận dùng một dòng BEK. Thay đổi cấu hình hoặc bản ứng dụng phải kiểm tra lại khóa trước buổi thi. Không ghi khóa vào Git hay log. Mặc định tắt chạy thử và tải tệp khi bật SEB.
4. Mở tệp trên máy học sinh, đăng nhập, vào thi. Máy chủ kiểm tra HTTPS, giờ thi, thành viên, phiên, ConfigKeyHash và RequestHash cho URL đang yêu cầu. Thử trên máy Windows đúng phiên bản, kiểm tra chuyển hướng sau đăng nhập, thứ tự tham số, nút nộp, tải lại, rớt mạng, mất cookie và thoát. Khi thay máy, xác minh học sinh, đóng SEB cũ, giáo viên đặt lại phiên rồi đăng nhập lại. Không cộng thời gian tự động.
5. Sau kỳ thi, giữ đề riêng cho tới khi giáo viên quyết định công bố. Tắt chính sách trước khi công bố đề. Thử truy cập bằng tài khoản học sinh, vì quản trị viên và người có quyền sửa kỳ thi có quyền xem riêng.

Phạm vi hiện tại là SEB Windows gửi cả hai tiêu đề HTTP. Chưa hỗ trợ đường xác thực JavaScript cho macOS/iOS. SEB hạn chế ứng dụng trên máy thi, vẫn cần giám sát thiết bị thứ hai và tài khoản. Xem [tài liệu Config Key](https://safeexambrowser.org/developer/seb-config-key.html) và [hướng dẫn SEB Windows](https://safeexambrowser.org/windows/win_usermanual_en.html).

## 6. Kiểm thử và quyết định đưa vào lớp

Dùng CSDL thử nghiệm tách biệt. Tại thư mục OJ trong môi trường Python của site, sau khi dựng CSS và tài nguyên giao diện, chạy như sau.

```bash
python manage.py test judge urlshortener --noinput
python -m unittest classroom_runner.test_samples
python -m pip install playwright
python -m playwright install chromium
python manage.py test scripts.classroom_browser scripts.classroom_load --noinput
```

Riêng máy chấm dùng môi trường Python của Judge. Tạo tệp YAML thử nghiệm chỉ gồm phần runtime như ở mục 2, không chứa khóa thật. Từ thư mục OJ chạy lệnh sau với hai đường dẫn thật.

```bash
bash scripts/verify_classroom_judge.sh /srv/src/judge-server /etc/vnoj/fixture-runtime.yml
```

| Đã kiểm tra | Kết quả thực nghiệm | Giới hạn của kết quả |
|---|---|---|
| Django 5.2 và MariaDB 11.8 | 244/244 gồm 218 kiểm thử gốc và 26 kiểm thử mới | CSDL thử nghiệm. Đã chạy migration 0247. Chưa nâng cấp CSDL thật. |
| Chromium và Ace | Gửi mã và input, đọc kết quả an toàn, phục hồi nháp, không tạo Submission | Trình duyệt và Django thật, phản hồi máy chạy được giả lập. |
| 50 tài khoản đồng thời | 50 yêu cầu vào hàng, 4 luồng xử lý, đủ kết quả đúng chủ, không phát sinh bài nộp. p95 vào hàng 1,685 giây ở lần đo sau | Django test client, CSDL thật, công đoạn thực thi giả lập. Không thể dùng con số này để cam kết thời gian chạy code. |
| C++17 và Docker | 7 bài kiểm thử ngắn về biên dịch, chạy, lỗi và giới hạn. [GitHub Actions](https://github.com/dothanhhau/OJ/actions/runs/51886567967) xác nhận 5 ví dụ trong container | CI dùng runc chỉ với ví dụ cố định do người phát triển viết. Cần nghiệm thu runsc trên máy thực. |
| Judge chính thức | 19 kiểm thử thành phần. Kiểm tra riêng 100 đáp án đúng và 100 đáp án sai bằng bộ so sánh chuẩn. [Job judge](https://github.com/dothanhhau/OJ/actions/runs/51886567967) thực thi thật 100/100 AC trên hai đề | Máy phát triển chặn ptrace. Tập lệnh từ chối kết quả Skipped kể cả khi chương trình thoát với mã 0. |
| SEB | Kiểm tra quyền, khóa sai, sai URL, thiếu HTTPS, phiên khác, thu hồi thành viên, hết giờ, đường nộp thay thế, truy cập đề và mã người khác | Dùng tiêu đề giả lập trong kiểm thử Django. Chưa có xác nhận bằng SEB Windows thật. |

**Kiểm tra xuyên suốt** — [kịch bản Django đến Judge](../scripts/classroom_bridge.py) dùng MySQL tạm trên GitHub Actions. Kịch bản gửi hai bài qua trang nộp, nhận kết quả từ máy chấm thật và kiểm tra điểm cùng các bản ghi testcase. Mỗi bài phải có AC, WA và CE như dự kiến. Trường hợp WA của schoolfunc có main in đúng nhưng hàm sai. Kiểm tra trạng thái của cả hai workflow tại [trang Actions của nhánh](https://github.com/dothanhhau/OJ/actions?query=branch%3Afeature%2Fclassroom-seb), mở job judge và xem bước Grade via the Django submission view. Kịch bản chỉ chạy trong môi trường CI biệt lập.

**Điều kiện bắt buộc trước kỳ thi thật**

- Chạy thử tại hạ tầng đích với một giáo viên, hai lớp riêng và ít nhất hai máy Windows. Kiểm tra đủ các ca trong [kế hoạch](KE_HOACH_LOP_HOC.md), gồm lỗi cấu hình, gián đoạn mạng và khôi phục phiên. Kiểm tra các tài nguyên CSS, Ace, WebSocket, cập nhật kết quả và quyền khi truy cập URL trực tiếp. Trình duyệt thường phải bị chặn ở kỳ thi SEB và vẫn dùng được ở lớp luyện tập.
- Xác nhận worker thật chạy được `python -m classroom_runner.verify_container` với runsc. Kiểm tra cgroups, giới hạn CPU, RAM, timeout, dọn tài nguyên và khởi động lại. Không đổi sang runtime kém cô lập hơn khi kiểm tra thất bại.
- Đo 50 máy hoặc phiên trình duyệt đang hoạt động với bài A+B và worker thật. Mục tiêu đề xuất là p95 dưới 5 giây từ lúc bấm Chạy thử đến lúc hiện kết quả và dưới 10 giây từ Nộp bài đến lúc có điểm. Đo cả khi nộp dồn cuối giờ. Đối chiếu từng mã bài nộp với điểm, không để mất, trùng hoặc nhầm chủ. Tăng số worker hoặc tài nguyên nếu không đạt.
- Kiểm tra `check --deploy`, cảnh báo phụ thuộc và phiên bản thư viện tại ngày triển khai. Lưu bản sao CSDL, khóa mã hóa, đề và cấu hình. Thử phục hồi vào máy tách biệt. Khi lỗi, tạm ngừng nhận bài, đối chiếu hàng đợi và bài đã nhận, giữ dữ liệu mới, khôi phục mã cùng phiên bản CSDL tương thích. Chỉ tắt yêu cầu SEB khi giám thị đã dừng thi và bảo đảm không làm lộ đề.

## 7. Chỉ dẫn cho người phát triển và nguồn đối chiếu

| Thành phần | Tệp |
|---|---|
| Lớp và tiến độ | [Views](../judge/views/classroom.py), [giao diện lớp](../templates/organization/classroom.html), [models](../judge/models/classroom.py), [migration](../judge/migrations/0247_classroom.py) |
| Ace và Run | [Mẫu form](../templates/problem/submit-form.html), [nháp](../templates/problem/submit-js.html), [JS](../resources/classroom-run.js), [API](../judge/views/code_run.py), [worker](../judge/management/commands/classroom_worker.py), [container](../classroom_runner/container.py), [giới hạn](../classroom_runner/execute.py) |
| Bảo vệ thi | [Middleware](../judge/exam.py), [chính sách](../judge/views/exam_settings.py), [đường dẫn](../judge/classroom_urls.py), [kiểm tra nộp](../judge/views/problem.py) |
| Kiểm thử | [Django](../judge/tests/test_classroom.py), [Chromium](../scripts/classroom_browser.py), [đồng thời](../scripts/classroom_load.py), [sinh đề](../scripts/classroom_fixtures.py), [tích hợp](../.github/workflows/classroom.yml) |

Khi kiểm tra, danh sách GitHub Releases của [OJ](https://github.com/VNOI-Admin/OJ/releases), [judge-server](https://github.com/VNOI-Admin/judge-server/releases) và [vnoj-docker](https://github.com/VNOI-Admin/vnoj-docker/releases) đều trống. Dùng [commit OJ gốc](https://github.com/VNOI-Admin/OJ/tree/3b4577391edb63ed3626e55459751b293203ea5a) và commit máy chấm đã ghi ở mục 2. Ghi thêm SHA của nhánh đã nghiệm thu khi phát hành nội bộ.

Các issue dùng để xác định hạng mục cần kiểm tra, không coi là bằng chứng đã sửa ở thượng nguồn. Xem [OJ #498 về Django](https://github.com/VNOI-Admin/OJ/issues/498), [#481 về truy cập trực tiếp](https://github.com/VNOI-Admin/OJ/issues/481), [#512 về phạm vi đề thi](https://github.com/VNOI-Admin/OJ/issues/512), [Judge #46 về nguồn build](https://github.com/VNOI-Admin/judge-server/issues/46) và [Docker #10 về gói phụ thuộc](https://github.com/VNOI-Admin/vnoj-docker/issues/10).
