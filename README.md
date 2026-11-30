# Spell Quest

Website học từ vựng tiếng Anh theo từng bài trong sách. Mỗi bài là **một file JSON**. Trang chủ, trò chơi và **Bản đồ từ vựng 3D** đều tự sinh từ các file đó.

## Thêm bài học mới

1. Sao chép `data/lessons/_template.json` thành `data/lessons/06-ten-bai.json`. Số đầu tên file phải trùng với `id`.
2. Điền nội dung bài. Phần nào chưa có thì để `[]`.
3. Đưa lên GitHub:

```bash
git add data
git commit -m "Thêm bài 6"
git push
```

Khoảng một phút sau website có bài mới, và các từ của bài đã nằm trên bản đồ 3D. Nếu file có lỗi, GitHub Actions báo đúng file và vị trí lỗi, còn website giữ nguyên bản đang chạy.

Sửa bài cũ cũng vậy: sửa file JSON rồi push.

## Cấu trúc file bài học

| Trường | Bắt buộc | Nội dung |
|---|---|---|
| `id` | có | Số bài |
| `title` | có | Tên bài |
| `words` | có | Phần 1: Viết từ, đồng thời là dữ liệu của bản đồ 3D |
| `quiz` | | Phần 2: Trắc nghiệm lỗi thường gặp |
| `exercises` | | Phần 3: Bài tập trong sách |
| `lint` | | Quy tắc dò lỗi cho phần 3 |
| `topics` | | Chủ đề **mới** trên bản đồ 3D, chỉ cần `id`, `vi`, `en`. Vị trí và màu do build tự tính |
| `links` | | Cặp từ liên quan trên bản đồ 3D, ví dụ `["bride", "groom"]` |

Mỗi từ trong `words`:

```json
{
  "w": "honeymoon",
  "ipa": "ˈhʌnimuːn",
  "t": "danh từ",
  "vi": "tuần trăng mật",
  "topic": "marriage",
  "q": "Ngay sau đám cưới, hai vợ chồng xách va li đi Đà Lạt vài ngày. Chuyến đi ấy chính là điều này.",
  "def": "A holiday that two people take just after their wedding.",
  "sit": "What do you call the trip a newly married couple takes together after the wedding?",
  "vdef": "Kỳ nghỉ của hai vợ chồng ngay sau đám cưới.",
  "ex": "They went on their ___ to Italy."
}
```

- `w`, `vi`, `t`, `topic` là bắt buộc, và cần ít nhất một câu gợi ý hoặc `img` (ảnh).
- Câu gợi ý có nhiều dạng. Mỗi lần gặp một từ, trò chơi bốc ngẫu nhiên một dạng (không lặp lại dạng lần trước) để luyện nhớ từ chứ không nhớ mặt câu gợi ý. Người học bấm **ĐỔI GỢI Ý** (phím `5`) để xem dạng khác, nhưng mất điểm thưởng.

  | Trường | Dạng | Ví dụ với *overcome* |
  |---|---|---|
  | `def` | Định nghĩa tiếng Anh | To successfully deal with a difficult situation. |
  | `sit` | Tình huống tiếng Anh | What do you do when you face a difficult problem and get past it? |
  | `ex` (có `___`) | Ngữ cảnh | She managed to ___ her fear of speaking in public. |
  | `vdef` | Giải nghĩa tiếng Việt | Vượt qua được một khó khăn hoặc trở ngại. |
  | `q` | Tình huống tiếng Việt | Bạn sợ nói trước đám đông nhưng cuối cùng vẫn lên thuyết trình được. Bạn đã làm gì với nỗi sợ? |
  | `img` | Nhìn hình (kèm `h`) | |

  Câu gợi ý không được chứa chính từ cần đoán; `import_lessons --check` cảnh báo nếu lộ đáp án hoặc thiếu `def`, `sit`, `vdef`.
- `topic` dùng mã có sẵn trong `data/topics.json`. Nếu cần chủ đề mới, khai báo trong `topics` của bài.
- Trong `quiz`, đáp án đúng luôn đặt **đầu tiên** trong `o`, trò chơi tự trộn.
- Mở file bằng VS Code sẽ có gợi ý và kiểm tra trường nhờ `data/lesson.schema.json`.

### Bài có ảnh

Đặt ảnh vào thư mục trùng tên file bài, ví dụ `data/images/06-ten-bai/coat.jpg`, rồi ghi `"img": "img/coat.jpg"` trong từ đó.

## Chạy thử trên máy

Cần Python 3.12 trở lên. Lần đầu:

```bash
cp .env.example .env.local                 # rồi mở .env.local, bỏ dấu # ở DATABASE_URL và dán chuỗi kết nối Supabase
cd backend
python -m venv .venv && . .venv/bin/activate   # hoặc: uv venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_lessons             # kiểm tra data/ rồi nạp vào database
# Tài khoản đăng nhập (nút ☁) là tài khoản Supabase Auth, thêm trong Supabase Dashboard → Authentication → Users
python manage.py createsuperuser            # (không bắt buộc) vào trang quản trị /admin/
```

Những lần sau:

```bash
cd backend && . .venv/bin/activate
python manage.py runserver                  # mở http://localhost:8000
python manage.py import_lessons --check     # chỉ kiểm tra dữ liệu
python manage.py test apps                  # chạy test
```

### Database Supabase Cloud

Tiến độ học và bài học lưu trong Postgres của project Supabase Cloud. Lấy chuỗi kết nối ở Supabase Dashboard → nút **Connect** → **Session pooler**, thay `[YOUR-PASSWORD]` bằng mật khẩu database rồi ghi vào `.env.local`:

```bash
DATABASE_URL=postgresql://postgres.<project-ref>:<mat-khau>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

- Mật khẩu có ký tự `@ : / # ?` thì phải mã hoá URL (ví dụ `@` thành `%40`).
- Kết nối tự bật SSL. Dùng **Transaction pooler** (cổng 6543) cũng được, Django tự tắt server-side cursor.
- Django tạo bảng riêng (`lessons_*`, `progress_*`, `auth_*`, `django_*`), không đụng các bảng cũ, và sau mỗi lần `migrate` tự bật Row Level Security cho các bảng đó. Nhờ vậy Data API của Supabase (khoá anon) không đọc được mật khẩu, phiên đăng nhập hay tiến độ học.
- `python manage.py test` luôn dùng SQLite tạm, không đụng database Supabase.
- **Trên máy (`DJANGO_DEBUG=1`) không sửa được database thật.** Bài học, trình chỉnh sửa, phiên đăng nhập và tiến độ đều ghi vào SQLite `backend/db.sqlite3`; `DATABASE_URL` chỉ được **đọc** (giao dịch read-only) để kiểm tra tài khoản khi đăng nhập. Database thật chỉ được cập nhật bởi bản deploy: push lên `main` → container khởi động chạy `migrate` và `import_lessons`.

Khi `DJANGO_DEBUG=1`, sửa file trong `data/` thì trang web tự nạp lại nội dung ở lần tải trang kế tiếp, không cần chạy lại `import_lessons`.

## Sửa dữ liệu bằng giao diện

Thay vì mở file JSON, có thể sửa bài trong trình duyệt: chạy `python manage.py runserver` rồi mở http://localhost:8000/editor/.

- Mỗi bài có các tab: Thông tin, Từ vựng, Trắc nghiệm, Bài tập, Chủ đề mới, Liên kết, Dò lỗi và JSON (sửa thẳng cả file). Chủ đề chung trong `data/topics.json` nằm ở mục **Chủ đề bản đồ 3D**.
- Cột bên phải kiểm tra dữ liệu ngay khi gõ, dùng đúng quy tắc của `import_lessons --check`. Bấm vào một lỗi để nhảy tới chỗ sai.
- Bấm **Lưu** (hoặc Ctrl+S) để ghi vào `data/`. File được ghi giữ kiểu định dạng cũ nên `git diff` chỉ hiện phần đã sửa. Dữ liệu hợp lệ thì trang web trên máy (SQLite) cập nhật ngay (nút **Xem trên web**); web thật chỉ đổi sau khi push.
- **Tải ảnh lên** ở mỗi từ sẽ chép ảnh vào `data/images/<tên file bài>/` và điền sẵn `img`.
- **＋ Bài mới** tạo bài từ số bài và tên bài. File chỉ được tạo khi bấm Lưu.

Trình chỉnh sửa chỉ bật khi `DJANGO_DEBUG=1` (hoặc `SPELLQUEST_EDITOR=1`) và chỉ nhận kết nối tới `localhost`; trên web thật nó trả về 404. Sửa xong vẫn `git add data`, commit và push như thường.

## Tiến độ học và đăng nhập

Điểm, bài làm, từ hay sai và phiên đang làm dở (đang ở từ nào, câu trắc nghiệm nào, bài tập nào) lưu trên máy trước. Sau khi đăng nhập (nút ☁ góc dưới phải) thì tự đồng bộ giữa iPad và máy tính qua API của Django (`/api/sync`). Mất mạng vẫn học được, có mạng lại sẽ tự gửi.

- **Không có đăng ký, chỉ có đăng nhập.** Tài khoản là tài khoản **Supabase Auth**: thêm, xoá, đổi mật khẩu trong Supabase Dashboard → Authentication → Users. Django kiểm tra email và mật khẩu thẳng trong `auth.users` và không lưu mật khẩu; tài khoản bị xoá hoặc khoá trong Supabase thì phiên đăng nhập cũng hết hiệu lực. `createsuperuser` chỉ để vào `/admin/`.
- Lần đầu đăng nhập trên một thiết bị, toàn bộ tiến độ đang có trên thiết bị đó được gửi lên và gộp với tài khoản.
- Chuyển tiến độ cũ (một lần, đã chạy): `python manage.py import_supabase_progress --dry-run` để xem trước, bỏ `--dry-run` để ghi. Lệnh chỉ chạy được trên database thật (`DJANGO_DEBUG=0`), đọc `lesson_progress`, `word_stats` trong database, gộp vào tiến độ của đúng tài khoản Supabase; không tạo tài khoản đăng nhập, không sửa bảng cũ.

## Đưa lên Render

Web chạy trên **Render**: Render build ảnh từ `Dockerfile` theo cấu hình trong `render.yaml` (Blueprint) rồi chạy `backend/start.sh`. Mỗi lần khởi động, container tự chạy `migrate` và `import_lessons`, nên bài học trên web luôn đúng bản trong git. Render chỉ chuyển sang bản mới khi `/healthz/` trả lời được.

Cần có:

- Tài khoản Render, đăng nhập bằng GitHub. Gói **Free** dùng được.
- Database Supabase Cloud. Vẫn dùng Supabase, **không** dùng Postgres của Render, vì đăng nhập kiểm tra tài khoản trong bảng `auth.users` của Supabase. Dùng cùng chuỗi `DATABASE_URL` (Session pooler) như trên máy, xem mục *Database Supabase Cloud*.

Deploy lần đầu:

1. Push code (có `render.yaml`) lên nhánh `main` trên GitHub.
2. Vào https://dashboard.render.com → **New → Blueprint** → chọn repo này.
3. Render đọc `render.yaml` và hỏi giá trị `DATABASE_URL`: dán chuỗi Supabase Session pooler. `DJANGO_SECRET_KEY` được Render tự tạo.
4. Bấm **Deploy Blueprint**. Xong, web có địa chỉ dạng `https://spell-quest-xxxx.onrender.com`. Django tự cho phép tên miền này (biến `RENDER_EXTERNAL_HOSTNAME`), không cần đặt `DJANGO_ALLOWED_HOSTS`. Người học đăng nhập bằng tài khoản Supabase Auth sẵn có.

Tự deploy khi push: mỗi lần push lên `main`, Render đợi workflow **Test** trên GitHub (kiểm tra dữ liệu bài học và chạy test) qua rồi mới deploy (`autoDeployTrigger: checksPass`). File JSON có lỗi thì web giữ nguyên bản đang chạy. Sửa `render.yaml` rồi push thì Render cũng tự cập nhật cấu hình service.

- Gói Free: service ngủ sau 15 phút không có ai dùng; lần mở đầu tiên sau đó mất khoảng một phút để khởi động. Muốn luôn chạy thì đổi `plan: starter` trong `render.yaml`.
- `region: singapore` trong `render.yaml`: nên chọn gần region của database Supabase để trang nhanh hơn. Region chỉ chọn được khi tạo service.
- Tên miền riêng: thêm ở service → **Settings → Custom Domains**, rồi vào **Environment** đặt thêm `DJANGO_ALLOWED_HOSTS=ten-mien.com` và `DJANGO_CSRF_TRUSTED_ORIGINS=https://ten-mien.com` (nhiều giá trị cách nhau bằng dấu phẩy).
- Biến không bắt buộc: `WEB_CONCURRENCY` (số worker gunicorn, mặc định 2), `DATABASE_POOLER_TRANSACTION=1` khi dùng Transaction pooler.

Giữ database miễn phí không bị tạm dừng: trên GitHub, vào **Settings → Secrets and variables → Actions → Variables**, thêm `SITE_URL` (ví dụ `https://spell-quest-xxxx.onrender.com`). Workflow **Keep database active** gọi `/healthz/` hai lần mỗi tuần.

## Thư mục

```text
data/                 Dữ liệu, nguồn gốc của nội dung
  lessons/            Mỗi bài một file JSON
  images/             Ảnh của từng bài
  topics.json         Các chủ đề trên bản đồ 3D
frontend/             Giao diện
  templates/          Trang chủ, trò chơi, bản đồ 3D, trình chỉnh sửa (Django templates)
  static/             JS và CSS: game/, home/, map/, sync/ (đồng bộ), theme/, editor/
backend/              Django
  config/             settings, urls
  apps/lessons/       Bài học: kiểm tra và nạp data/, bố cục bản đồ 3D, các trang
  apps/progress/      Tài khoản, API đăng nhập và đồng bộ tiến độ
  apps/editor/        Trình chỉnh sửa dữ liệu (chỉ chạy trên máy)
Dockerfile            Ảnh chạy Django (gunicorn + whitenoise)
render.yaml           Cấu hình Render (Blueprint): build, health check, biến môi trường
.github/              Test và deploy tự động
```
