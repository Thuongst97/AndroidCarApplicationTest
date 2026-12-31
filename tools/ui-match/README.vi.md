# UI Match

[English](README.md) · **Khung trò chuyện: dán liên kết Figma, trợ lý làm từ ca kiểm thử đến báo cáo**, [cách dùng](docs/GUIDE.vi.md#khung-trò-chuyện-gửi-một-liên-kết-trợ-lý-làm-phần-còn-lại), [kết nối LLM](docs/CUSTOM_LLM.md) · **Cách dùng và cách nghiệm thu: [docs/GUIDE.vi.md](docs/GUIDE.vi.md)**

So giao diện của ứng dụng Android trên thiết bị với thiết kế Figma, rồi chỉ ra chính xác thành phần nào lệch và lệch
bao nhiêu. Chạy trên máy của bạn, không gửi gì ra ngoài trừ lệnh đọc tệp Figma.

Có hai cách dùng:

| Cách | Cần gì | Kết quả |
|---|---|---|
| So nhanh bằng ảnh | Ảnh PNG xuất từ Figma, thiết bị nối ADB | Các vùng khác nhau |
| Đầy đủ | Figma token, kho mã có kiểm thử Compose | Số đo từng thành phần: vị trí, kích thước, chữ, màu |

## Cài đặt

Cần Python 3.11 trở lên, JDK và `adb` trong PATH (hoặc đặt `ANDROID_HOME`).

**Cài vào kho mã của ứng dụng** (nên dùng): chép thư mục [`release/ui-match`](../../release/ui-match) vào gốc
kho mã của ứng dụng rồi chạy setup. Đồng nghiệp pull kho mã về và chỉ cần chạy setup.

| Windows | macOS, Linux |
|---|---|
| bấm đúp `ui-match\setup.bat` | `sh ui-match/setup.sh` |

Setup cài UI Match vào một môi trường riêng, hỏi token Figma, kiểm tra máy, thêm kỹ năng cho trợ lý lập trình rồi mở ứng dụng web. Những lần sau
chỉ cần `ui-match\ui-match.bat serve` hoặc `sh ui-match/ui-match.sh serve`. Máy không vào được PyPI thì tạo bộ cài với `--offline`, trên máy
cùng hệ điều hành và cùng phiên bản Python. Chi tiết: [kit/README.vi.md](kit/README.vi.md).

**Cài bằng tay** từ source:

```bash
cd tools/ui-match
python -m venv .venv
.venv/bin/pip install -e .        # Windows: .venv\Scripts\pip install -e .
.venv/bin/ui-match serve          # Windows: .venv\Scripts\ui-match serve
```

Mở http://127.0.0.1:8000, vào **Dự án và báo cáo** và bấm **Xem dữ liệu mẫu** để xem thử khi chưa có thiết bị và token.

Đổi ngôn ngữ ở góc trên bên phải; báo cáo HTML tải về cũng theo ngôn ngữ đang chọn.
Với lệnh trong terminal thì đặt `UI_MATCH_LANG=en`. JSON không đổi theo ngôn ngữ.

## So nhanh bằng ảnh

1. **Tạo dự án**, rồi ở trang **Thiết kế** chọn **Tải lên ảnh**.
2. Mở màn hình cần kiểm tra trên thiết bị, vào trang **Thiết bị** và bấm **Chụp**.
3. **Chạy so sánh** và xem báo cáo.

## Luồng đầy đủ với kho mã và kỹ năng

Tạo `ui-match/screens.yaml` ở gốc kho mã:

```yaml
project: climate
figma_file: AbC123                  # phần sau /design/ trong liên kết Figma
frame_unit: dp                      # hoặc px, khi đó điền density trong Cài đặt
android:
  module: ":app"
  package: com.example.climate
  theme: com.example.climate.ui.theme.ClimateTheme   # không bắt buộc
  unit_tests: [":app:testDebugUnitTest"]             # không bắt buộc, chạy khi nghiệm thu
  locale: vi-VN                                      # ba dòng này không bắt buộc, cần Compose 1.7 trở lên
  font_scale: 1.0
  night: true
screens:
  - id: climate_default             # tên màn hình, cũng là tên kiểm thử
    figma_node: "12:345"            # node-id trong liên kết của khung
    composable: com.example.climate.ui.ClimateScreen
    fixture: com.example.climate.Fixtures.default    # tham số truyền vào composable
```

`locale`, `font_scale` và `night` cố định ngôn ngữ, cỡ chữ và chế độ tối khi chụp, nên cài đặt của thiết bị không làm
đổi kết quả. Giờ và dữ liệu thì cố định trong fixture; phần không cố định được thì dùng vùng che.

Màn hình cần nhiều hơn một tham số thì dùng `render` (một hàm `@Composable` trong source kiểm thử) thay cho
`fixture`. Cần thao tác trước khi chụp thì thêm `prepare` (hàm mở rộng của `ComposeContentTestRule`).
Mẫu thật: [`ui-match/screens.yaml`](../../ui-match/screens.yaml) và
[`Fixtures.kt`](../../manual/src/uiMatch/java/com/aurelia/manual/uimatch/Fixtures.kt).

Có liên kết Figma thì `ui-match cases "<link>"` tự tạo tệp này, ca kiểm thử kèm ảnh mẫu và màn hình trống:
[hướng dẫn](docs/GUIDE.vi.md#tạo-ca-kiểm-thử-từ-figma-trước).

| Bước | Lệnh hoặc nơi làm | Ai làm |
|---|---|---|
| 1. Đọc Figma | `ui-match sync` | kỹ năng |
| 2. Sinh tệp thẻ và kiểm thử | `ui-match gen` | kỹ năng |
| 3. Xác nhận phần ghép | trang **Ghép thành phần** | người |
| 4. Implement | theo `ui-match status` | skill |
| 5. Chạy kiểm thử và so | `ui-match run --build` | kỹ năng |
| 6. Xem và duyệt lỗi | trang báo cáo | người |
| 7. Kiểm tra lần cuối | `ui-match verify`, rồi bấm **nghiệm thu** | kỹ năng, sau đó người |

Kỹ năng cho trợ lý lập trình nằm ở [`ui_match/skills`](ui_match/skills/figma-to-compose/SKILL.md). Cài vào kho mã của ứng dụng bằng
`ui-match install-skill`:

| Trợ lý | Lệnh |
|---|---|
| GitHub Copilot (`.github/skills`) | `ui-match install-skill` |
| Claude Code, Codex, Cursor, Gemini | `ui-match install-skill --agent claude` (`codex`, `cursor`, `gemini`) |
| Trợ lý khác đọc `.agents/skills` | `ui-match install-skill --agent agents` |
| Có thư mục kỹ năng riêng | `ui-match install-skill --dir <thư mục>` |
| Không có kỹ năng, chỉ đọc tệp hướng dẫn | `ui-match install-skill --agents-md` |

`ui-match run` vẽ màn hình ngay trên máy và chạy cả kiểm thử hành vi, không cần thiết bị, máy ảo hay APK; thêm `--on-device` để chạy trên thiết bị
([hướng dẫn](docs/GUIDE.vi.md#không-cần-thiết-bị-robolectric)). `verify` chạy trên thiết bị; `verify --robolectric` không cần thiết bị, và báo cáo ghi rõ điều đó.

Mọi lệnh có `--json` và `--screen`. Mã thoát của `run` và `verify`: 0 đạt, 1 chưa đạt, 2 lỗi. Lỗi là không
so được (biên dịch lỗi, mất thiết bị, sai kích thước), không phải giao diện sai. Thêm `--out report/`
để lưu tệp HTML và JSON.

### Một máy kiểm thử dùng chung

Chạy UI Match trên một PC, nối thiết bị qua mạng, rồi mở ứng dụng web từ máy khác: [hướng dẫn](docs/GUIDE.vi.md#một-máy-kiểm-thử-dùng-chung).

### Nhiều thiết bị

Chọn nhiều thiết bị ở trang **Chạy so sánh**, hoặc dùng `--all-devices` (hay `--device A --device B`) với `run` và
`verify`. Các thiết bị chạy cùng lúc, APK chỉ biên dịch một lần, và kết quả chung là kết quả xấu nhất. Trang so giữa các
thiết bị mở từ **Báo cáo**. Với `--json`, chạy nhiều thiết bị trả về `{"result", "report_url", "runs": [...]}`, mỗi phần
tử của `runs` có cùng định dạng như khi chạy một thiết bị; `--out` ghi mỗi thiết bị vào một thư mục con.

Các thiết bị cần có cùng kích thước dp với khung, ví dụ 800 × 480 ở 160 dpi và 1600 × 960 ở 320 dpi. Khác kích thước
thì thiết bị đó báo lỗi.

Commit cả thư mục `ui-match/` và các tệp được sinh. Đồng nghiệp pull về rồi mở **Cài đặt**, bấm
**Nạp lại từ kho mã**.

### Tên lớp trong Figma

Lớp tên `#btn_temp_up` sẽ thành thẻ `btn_temp_up`. Khung không có lớp `#` nào thì mọi tên dạng
`snake_case` được coi là thẻ. Đổi tên lớp không làm đổi thẻ, vì thẻ gắn với node id trong tệp khóa.

## Kết quả được tính thế nào

- Với thông số Figma: đếm từng tiêu chí (có mặt, x, y, rộng, cao, chữ, cỡ chữ, độ đậm, màu, bo góc, hình ảnh). Với ảnh: đếm từng ô
  16 × 16 px. Hai điểm số này không so với nhau được.
- đạt khi điểm từ 95% trở lên và không còn lỗi mức Cao nào chưa duyệt. Ngưỡng đổi trong **Cài đặt**.
- Tiêu chí không đo được thì ghi là không kiểm tra được, không tính là đạt.
- `Chấp nhận` và `Báo nhầm` cần tên và lý do. Khi giá trị đo thay đổi thì lỗi mở lại.

`ui-match verify` báo chưa đạt khi tệp được sinh, thông số, tệp khóa, ngưỡng, vùng che hoặc phần ghép khác bản đã được
người xác nhận, hoặc khi kiểm thử có sẵn bị lỗi, bị xóa hay bị tắt.

## Bảo mật và giới hạn

- Token cần quyền `file_content:read`, thêm `file_metadata:read` để kiểm tra bản thiết kế mới mà không tốn lượt gọi, được lưu dạng chữ thường trong `ui-match.db` của thư mục dữ liệu, nên cả team
  dùng chung khi mở cùng một máy chủ. Ai có tệp này thì đọc được các tệp Figma mà token đọc được, nên không commit hay gửi tệp này đi.
  Nếu có biến môi trường `FIGMA_TOKEN` thì dùng biến đó trước.
- Máy chủ chỉ mở ở `127.0.0.1` và từ chối yêu cầu từ trang web khác. Với `serve --share` thì mọi máy trong mạng mở được mà không cần
  mật khẩu, và điều khiển được thiết bị, chạy kiểm thử, duyệt kết quả. Chỉ dùng trong mạng bạn tin tưởng.
- Thư mục `data/` không vào Git.
- `verify` phát hiện việc sửa tệp và cấu hình. Nó không chặn được một chương trình có toàn quyền trên máy
  và cố ý sửa cả cơ sở dữ liệu. Vì vậy bước cuối luôn là người duyệt, và `ui-match/approvals.json` nên được xem khi
  xem lại mã.
- Chụp qua uiautomator chỉ đọc được thành phần của màn hình chính, và không có cỡ chữ, màu chữ.
- Ứng dụng chạy ở user khác 0 (Android Automotive) cần `adb root` để lấy ảnh từ kiểm thử.

## Phát triển

```bash
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```

Chữ trong mã là tiếng Việt, bản tiếng Anh ở `ui_match/locales/en.json`. Thiếu bản dịch thì `tests/test_i18n.py` báo lỗi.
Kiểm thử dùng Figma giả và thiết bị giả, không cần mạng.
Màn hình trực tiếp dùng phần máy chủ của scrcpy (Apache 2.0): [vendor](ui_match/vendor/README.md).

Phần mềm nguồn mở đi kèm và giấy phép: [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md) (tiếng Anh).
