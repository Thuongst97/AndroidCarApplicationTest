# UI Match

[English](README.md) · **Khung chat: dán link Figma, agent làm phần còn lại**, [cách dùng](docs/GUIDE.vi.md#khung-chat-gửi-một-link-agent-làm-phần-còn-lại), [kết nối LLM](docs/CUSTOM_LLM.md) · **Cách dùng và cách Verify: [docs/GUIDE.vi.md](docs/GUIDE.vi.md)**

So UI của app Android trên device với thiết kế Figma, rồi chỉ ra chính xác thành phần nào lệch và lệch
bao nhiêu. Chạy trên máy của bạn, không gửi gì ra ngoài trừ lệnh đọc file Figma.

Có hai cách dùng:

| Cách | Cần gì | Kết quả |
|---|---|---|
| So nhanh bằng ảnh | Ảnh PNG xuất từ Figma, device nối ADB | Các vùng khác nhau |
| Đầy đủ | Figma token, repo có Compose test | Số đo từng thành phần: vị trí, kích thước, chữ, màu |

## Cài đặt

Cần Python 3.11 trở lên, JDK và `adb` trong PATH (hoặc đặt `ANDROID_HOME`).

**Cài vào repo của app** (nên dùng): chép thư mục [`release/ui-match`](../../release/ui-match) vào gốc
repo của app rồi chạy setup. Đồng nghiệp pull repo về và chỉ cần chạy setup.

| Windows | macOS, Linux |
|---|---|
| bấm đúp `ui-match\setup.bat` | `sh ui-match/setup.sh` |

Setup cài UI Match vào một môi trường riêng, hỏi token Figma, kiểm tra máy, thêm skill cho coding agent rồi mở web app. Những lần sau
chỉ cần `ui-match\ui-match.bat serve` hoặc `sh ui-match/ui-match.sh serve`. Máy không vào được PyPI thì tạo bộ cài với `--offline`, trên máy
cùng hệ điều hành và cùng version Python. Chi tiết: [kit/README.vi.md](kit/README.vi.md).

**Cài bằng tay** từ source:

```bash
cd tools/ui-match
python -m venv .venv
.venv/bin/pip install -e .        # Windows: .venv\Scripts\pip install -e .
.venv/bin/ui-match serve          # Windows: .venv\Scripts\ui-match serve
```

Mở http://127.0.0.1:8000, vào **Project và báo cáo** và bấm **Xem dữ liệu mẫu** để xem thử khi chưa có device và token.

Đổi ngôn ngữ ở góc trên bên phải; report HTML tải về cũng theo ngôn ngữ đang chọn.
Với lệnh trong terminal thì đặt `UI_MATCH_LANG=en`. JSON không đổi theo ngôn ngữ.

## So nhanh bằng ảnh

1. **Tạo project**, rồi ở trang **Thiết kế** chọn **Upload ảnh**.
2. Mở màn hình cần kiểm tra trên device, vào trang **Device** và bấm **Chụp**.
3. **Chạy so sánh** và xem report.

## Luồng đầy đủ với repo và skill

Tạo `ui-match/screens.yaml` ở gốc repo:

```yaml
project: climate
figma_file: AbC123                  # phần sau /design/ trong link Figma
frame_unit: dp                      # hoặc px, khi đó điền density trong Cài đặt
android:
  module: ":app"
  package: com.example.climate
  theme: com.example.climate.ui.theme.ClimateTheme   # không bắt buộc
  unit_tests: [":app:testDebugUnitTest"]             # không bắt buộc, verify sẽ chạy
  locale: vi-VN                                      # ba dòng này không bắt buộc, cần Compose 1.7 trở lên
  font_scale: 1.0
  night: true
screens:
  - id: climate_default             # tên screen, cũng là tên test
    figma_node: "12:345"            # node-id trong link của frame
    composable: com.example.climate.ui.ClimateScreen
    fixture: com.example.climate.Fixtures.default    # tham số truyền vào composable
```

`locale`, `font_scale` và `night` cố định ngôn ngữ, cỡ chữ và chế độ tối khi chụp, nên cài đặt của device không làm
đổi kết quả. Giờ và dữ liệu thì cố định trong fixture; phần không cố định được thì dùng vùng che.

Màn hình cần nhiều hơn một tham số thì dùng `render` (một hàm `@Composable` trong source test) thay cho
`fixture`. Cần thao tác trước khi chụp thì thêm `prepare` (hàm mở rộng của `ComposeContentTestRule`).
Mẫu thật: [`ui-match/screens.yaml`](../../ui-match/screens.yaml) và
[`Fixtures.kt`](../../manual/src/uiMatch/java/com/aurelia/manual/uimatch/Fixtures.kt).

Có link Figma thì `ui-match cases "<link>"` tự tạo file này, test case kèm ảnh mẫu và màn hình trống:
[hướng dẫn](docs/GUIDE.vi.md#tạo-test-case-từ-figma-trước).

| Bước | Lệnh hoặc nơi làm | Ai làm |
|---|---|---|
| 1. Đọc Figma | `ui-match sync` | skill |
| 2. Sinh file tag và test | `ui-match gen` | skill |
| 3. Xác nhận mapping | trang **Ghép thành phần** | người |
| 4. Implement | theo `ui-match status` | skill |
| 5. Chạy test và so | `ui-match run --build` | skill |
| 6. Xem và duyệt lỗi | trang report | người |
| 7. Kiểm tra lần cuối | `ui-match verify`, rồi bấm **Verify** | skill, sau đó người |

Skill cho coding agent nằm ở [`ui_match/skills`](ui_match/skills/figma-to-compose/SKILL.md). Cài vào repo của app bằng
`ui-match install-skill`:

| Agent | Lệnh |
|---|---|
| GitHub Copilot (`.github/skills`) | `ui-match install-skill` |
| Claude Code, Codex, Cursor, Gemini | `ui-match install-skill --agent claude` (`codex`, `cursor`, `gemini`) |
| Agent khác đọc `.agents/skills` | `ui-match install-skill --agent agents` |
| Có thư mục skill riêng | `ui-match install-skill --dir <thư mục>` |
| Không có skill, chỉ đọc file hướng dẫn | `ui-match install-skill --agents-md` |

`ui-match run` vẽ màn hình ngay trên máy và chạy cả test hành vi, không cần device, emulator hay APK; thêm `--on-device` để chạy trên device
([hướng dẫn](docs/GUIDE.vi.md#không-cần-device-robolectric)). `verify` chạy trên device; `verify --robolectric` không cần device, và report ghi rõ điều đó.

Mọi lệnh có `--json` và `--screen`. Mã thoát của `run` và `verify`: 0 PASS, 1 FAIL, 2 ERROR. ERROR là không
so được (build lỗi, mất device, sai kích thước), không phải UI sai. Thêm `--out report/`
để lưu file HTML và JSON.

### Một máy test dùng chung

Chạy UI Match trên một PC, nối device qua mạng, rồi mở web app từ máy khác: [hướng dẫn](docs/GUIDE.vi.md#một-máy-test-dùng-chung).

### Nhiều device

Chọn nhiều device ở trang **Chạy so sánh**, hoặc dùng `--all-devices` (hay `--device A --device B`) với `run` và
`verify`. Các device chạy cùng lúc, APK chỉ build một lần, và kết quả chung là kết quả xấu nhất. Trang so giữa các
device mở từ **Báo cáo**. Với `--json`, chạy nhiều device trả về `{"result", "report_url", "runs": [...]}`, mỗi phần
tử của `runs` có cùng định dạng như khi chạy một device; `--out` ghi mỗi device vào một thư mục con.

Các device cần có cùng kích thước dp với frame, ví dụ 800 × 480 ở 160 dpi và 1600 × 960 ở 320 dpi. Khác kích thước
thì device đó báo ERROR.

Commit cả thư mục `ui-match/` và các file được sinh. Đồng nghiệp pull về rồi mở **Cài đặt**, bấm
**Nạp lại từ repo**.

### Tên layer trong Figma

Layer tên `#btn_temp_up` sẽ thành tag `btn_temp_up`. Frame không có layer `#` nào thì mọi tên dạng
`snake_case` được coi là tag. Đổi tên layer không làm đổi tag, vì tag gắn với node id trong lock file.

## Kết quả được tính thế nào

- Với spec Figma: đếm từng tiêu chí (có mặt, x, y, rộng, cao, chữ, cỡ chữ, độ đậm, màu, bo góc, hình ảnh). Với ảnh: đếm từng ô
  16 × 16 px. Hai điểm số này không so với nhau được.
- PASS khi điểm từ 95% trở lên và không còn lỗi mức Cao nào chưa duyệt. Ngưỡng đổi trong **Cài đặt**.
- Tiêu chí không đo được thì ghi là không kiểm tra được, không tính là đạt.
- `Chấp nhận` và `Báo nhầm` cần tên và lý do. Khi giá trị đo thay đổi thì lỗi mở lại.

`ui-match verify` báo FAIL khi file được sinh, spec, lock file, ngưỡng, vùng che hoặc mapping khác bản đã được
người xác nhận, hoặc khi test có sẵn bị lỗi, bị xóa hay bị tắt.

## Bảo mật và giới hạn

- Token cần quyền `file_content:read`, thêm `file_metadata:read` để kiểm tra design mới mà không tốn lượt gọi, được lưu dạng chữ thường trong `ui-match.db` của thư mục dữ liệu, nên cả team
  dùng chung khi mở cùng một server. Ai có file này thì đọc được các file Figma mà token đọc được, nên không commit hay gửi file này đi.
  Nếu có biến môi trường `FIGMA_TOKEN` thì dùng biến đó trước.
- Server chỉ mở ở `127.0.0.1` và từ chối yêu cầu từ trang web khác. Với `serve --share` thì mọi máy trong mạng mở được mà không cần
  mật khẩu, và điều khiển được device, chạy test, duyệt kết quả. Chỉ dùng trong mạng bạn tin tưởng.
- Thư mục `data/` không vào Git.
- `verify` phát hiện việc sửa file và cấu hình. Nó không chặn được một chương trình có toàn quyền trên máy
  và cố ý sửa cả database. Vì vậy bước cuối luôn là người duyệt, và `ui-match/approvals.json` nên được xem khi
  review code.
- Chụp qua uiautomator chỉ đọc được thành phần của màn hình chính, và không có cỡ chữ, màu chữ.
- App chạy ở user khác 0 (Android Automotive) cần `adb root` để lấy ảnh từ test.

## Phát triển

```bash
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```

Chữ trong code là tiếng Việt, bản tiếng Anh ở `ui_match/locales/en.json`. Thiếu bản dịch thì `tests/test_i18n.py` báo lỗi.
Test dùng Figma giả và device giả, không cần mạng.
Màn hình trực tiếp dùng phần server của scrcpy (Apache 2.0): [vendor](ui_match/vendor/README.md).

Phần mềm nguồn mở đi kèm và giấy phép: [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md) (tiếng Anh).
