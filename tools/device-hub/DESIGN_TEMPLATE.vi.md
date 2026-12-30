# Design template cho web tool

Cách làm một trang có giao diện và cách dùng giống UI Match và Device Hub. Đưa file này cho người làm hoặc cho coding agent. Tab **UI kit** trong app cho xem trực tiếp mọi thành phần.

## 1. Nguyên tắc

1. **Trang trung tính, nội dung mới có màu.** Trang chỉ có xám nhạt và trắng, trên cùng là một hàng trắng có tên app, các tab và người đang dùng. Không có mảng tối lớn. Xanh dương là thứ bấm được hoặc đang chọn. Màn hình device là thứ duy nhất nhiều màu, đặt trên nền sáng nhạt.
2. **Mỗi màu một nghĩa.** Xanh lá là đạt, đỏ là không đạt, vàng nâu là lỗi hệ thống, xanh dương là đang chọn, đang chạy và tiến độ.
3. **Không bao giờ chỉ dùng màu.** Trạng thái luôn có icon và chữ: `✓ PASS`, `✕ FAIL`.
4. **Mỗi trang một nút chính**, màu xanh dương, nói rõ việc sẽ làm: "Chạy test", không phải "OK".
5. **Menu nằm trên cùng**, để màn hình xe rất rộng có đủ chiều ngang.
6. **Mặc định là nhiều.** Danh sách có tìm, lọc, chọn nhiều dòng. Form nhận nhiều device, nhiều image, nhiều test.
7. **Nói rõ lý do.** Thứ không chọn được vẫn hiện, kèm lý do. Ô nhập sai thì nói cần sửa gì.
8. **Hỏi trước khi gây hại.** Xóa, xóa dữ liệu và dừng flash mở hộp hỏi lại. Việc khác thì không hỏi.

## 2. Tokens

Tất cả nằm trong `src/styles/tokens.css`. Không file nào khác chứa màu, font hay cỡ chữ.

| Nhóm | Giá trị |
|---|---|
| Cỡ chữ | 12, 13, **14 (thường)**, 16 (tên phần), 24 (tên trang), 32 (số lớn) |
| Độ đậm | 400 chữ thường, 500 nút và nhãn, 600 tiêu đề |
| Font | Be Vietnam Pro cho chữ, IBM Plex Mono cho tên file, build, serial và log |
| Khoảng cách | bội số của 4: 4, 8, 12, 16, 20, 24, 32 |
| Bo góc | 6 tag, 8 nút và ô nhập, 12 panel và thẻ |
| Đường kẻ | 1px `--line` giữa các phần, `--line-strong` quanh nút và ô nhập. Không đổ bóng, trừ menu và hộp thoại. |
| Icon | khung 16 x 16, nét 1.5, không tô (`src/ui/icons.tsx`) |

## 3. Bốn kiểu trang

Mọi tab chỉ gồm bốn kiểu này. Chọn kiểu trước khi viết code.

**Tổng quan**: `PageHead`, `Tiles`, rồi `Split` với việc đang chạy ở bên trái và việc cần xem lại ở bên phải.

![Tổng quan](docs/images/overview.webp)

**Danh sách**: `PageHead tab` (thanh tab đã ghi tên nên trang không lặp lại) với một nút "... mới", `Tiles` nếu con số có ích, rồi `Collection`.

![Danh sách](docs/images/devices.webp)

**Tạo mới**: `PageHead`, rồi `Composer`: các phần đánh số ở bên trái, tóm tắt và nút chính ở bên phải. Chọn loại trước, tới tùy chọn của loại đó, tới device, rồi tới thời gian.

![Test mới](docs/images/new-test.webp)

**Chi tiết**: `PageHead` có trạng thái, `Tiles`, mọi việc (`Matrix` hoặc `Items`), rồi việc đang chọn với `Facts` và `Log`.

![Kết quả test](docs/images/test-run.webp)

## 4. Thành phần dùng chung (`src/ui`)

| Thành phần | Dùng cho |
|---|---|
| `PageHead`, `Panel`, `Stack`, `Row`, `Split` | bố cục trang |
| `Cells`, `PanelFoot` | panel của một việc đang chạy: các con số cạnh nhau, thiết lập ở dưới |
| `Button`, `Segments`, `Menu`, `Dialog` | hành động; `Segments` khi chọn một trong 2 đến 6 thứ |
| `StatusPill`, `Online`, `Tag`, `Count`, `Progress`, `Steps` | trạng thái |
| `Tiles`, `Facts`, `Items`, `Notice`, `Empty` | thông tin |
| `Collection` | mọi danh sách: tìm, lọc, thẻ hoặc bảng, ẩn hiện cột, sắp xếp, thao tác trên nhiều dòng |
| `Form` | mọi form, vẽ từ một danh sách ô nhập |
| `Choices` | chọn một loại, hoặc thêm nhiều loại |
| `Composer` | mọi trang tạo mới |
| `DevicePicker`, `Screen`, `DeviceCard` | device |
| `Matrix`, `Week`, `Log` | bảng test x device, lịch tuần, log |

## 5. Cấu trúc

```
public/config/   các loại và tùy chọn, file JSON, đọc khi mở trang
src/core/        config, form, lịch, router. Không có giao diện.
src/api/         api.ts là hợp đồng với backend, mock.ts là dữ liệu mẫu, hub.ts là server trong hub/
src/ui/          thành phần dùng chung. Nơi duy nhất có thẻ HTML và class.
src/modules/     mỗi tab một file, chỉ ghép từ src/ui
src/locales/     chữ trên giao diện, mỗi ngôn ngữ một file
src/styles/      tokens.css, app.css
```

`npm test` báo lỗi khi một trang trong `src/modules` có CSS riêng, có `<button>`, `<input>` hay `<table>` tự viết, có class lạ, hoặc khi màu và font nằm ngoài `tokens.css`. Nhờ vậy mọi tab luôn giống nhau. Khi trang cần thứ mới, thêm nó vào `src/ui` và vào UI kit.

## 6. Cách mở rộng

**Thêm loại test.** Thêm một mục vào `public/config/test-types.json` rồi tải lại trang. Loại mới hiện ngay trong Test mới, Lịch mới, bộ lọc và báo cáo.

```json
{
  "id": "audio-latency",
  "group": "performance",
  "label": { "vi": "Độ trễ âm thanh", "en": "Audio latency" },
  "description": { "vi": "Đo từ lúc chạm tới khi có tiếng", "en": "From touch to sound" },
  "icon": "gauge",
  "minutes": 4,
  "result": "metric",
  "unit": "ms",
  "deviceTypes": ["avn-wide"],
  "steps": ["Play", "Measure"],
  "fields": [
    { "id": "volume", "kind": "number", "label": "Volume", "default": 50, "min": 0, "max": 100, "unit": "%" }
  ]
}
```

`result` là `cases` (12/12), `score` (96.4%), `metric` (một số và đơn vị) hoặc `exit` (exit code). Bỏ `deviceTypes` nếu chạy được trên mọi device. Backend vẫn phải biết cách chạy loại mới này.

**Thêm loại device, nguồn image, cách flash.** Làm tương tự trong `device-types.json`, `image-sources.json` và `flash-methods.json`. `flashMethods` của loại device nói nó nhận cách flash nào. `multi` của nguồn image là tên ô nhập chứa mỗi dòng một image. `"danger": true` ở một ô nhập làm hộp xác nhận chuyển đỏ.

**Ô nhập.** `kind` là `text`, `number`, `textarea`, `select`, `segments`, `multi`, `toggle`, `date` hoặc `time`. Tất cả nhận `label`, `hint`, `default`, `required`. Có thêm `pattern`, `min`, `max`, `step`, `unit`, `mono`, `"width": "full"` và `"showIf": { "field": "suite", "is": "filter" }`.

**Viết sai file JSON** thì app dừng lại và nói rõ file nào, mục nào, giá trị nào được phép.

**Thêm kiểu ô nhập.** Thêm một mục vào `fieldKinds` trong `src/ui/fields.tsx`.

**Thêm tab.** Viết component trong `src/modules`, thêm một dòng vào `src/modules/index.tsx`, thêm tên vào `src/locales`, và `{ "module": "..." }` vào `nav` trong `app.json`.

**Thêm ngôn ngữ.** Chép `src/locales/en.ts`, thêm vào `src/locales/index.ts` và vào `languages` trong `app.json`. Thiếu chữ nào thì không build được.

**Nối backend thật.** Viết một class theo `src/api/api.ts`: `snapshot()` trả toàn bộ dữ liệu, `subscribe()` báo khi có thay đổi (WebSocket hoặc server-sent events), các hàm còn lại là lệnh. Sau đó đổi một dòng trong `src/main.tsx`. Các trang không phải sửa.

## 7. Câu chữ

- Ngắn và dễ hiểu: "Thêm device", "Dừng flash?".
- Nút, hộp thoại và tên trang dùng cùng một động từ.
- Thời gian viết theo cách dễ đọc: "hôm nay 22:00", "Mất kết nối 3 giờ".
- Danh sách trống nói đang thiếu gì và có sẵn nút để thêm.

## 8. Kiểm tra trước khi giao

- [ ] Trang thuộc một trong bốn kiểu trên.
- [ ] `npm test` và `npm run build` đều chạy được.
- [ ] Dùng được với 0, 1 và 100 dòng, ở chiều ngang 390, 1440 và 1920.
- [ ] Cả hai ngôn ngữ đều vừa chỗ, phím Tab tới được mọi thứ.
- [ ] Thành phần dùng chung mới đã có trong UI kit.

## 9. Đề bài mẫu để giao việc

> Làm trang **[tên]** cho [app]. Theo đúng `tools/device-hub/DESIGN_TEMPLATE.vi.md`. Đây là trang kiểu **[tổng quan / danh sách / tạo mới / chi tiết]**. Chỉ dùng thành phần trong `src/ui`, đặt các loại và tùy chọn trong `public/config`, không thêm màu, font hay CSS trong trang. Trang phải xử lý được nhiều [device / image / test] cùng lúc. Gửi ảnh chụp ở chiều ngang 1440 và 390, kèm kết quả `npm test`.
