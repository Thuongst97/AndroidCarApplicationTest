# Server và proxy của Device Hub

Dùng chung device trong team: ai cũng thấy device nào đang rảnh, chọn dùng trong bao lâu, và trong lúc đó không ai khác kết nối vào được. [English](README.md)

```
máy của thành viên                             máy test
adb, Android Studio -> proxy (khay) ---------> server (:8888) -> adb -> USB -> device 1
scrcpy                 127.0.0.1:15555         ai đang giữ gì           USB -> device 2
```

![Proxy](../docs/images/hub-mine.webp)
![Tray](../docs/images/hub-tray.webp)

- **Server**: giữ danh sách device và người đang dùng, chuyển dữ liệu adb, mở trang web và cho tải proxy.
- **Proxy**: app nằm ở khay hệ thống. Nó tạo một địa chỉ trên máy bạn cho mỗi device bạn đang giữ.

## 1. Build một lần

Bỏ qua bước này nếu dùng bản đã build sẵn trong repo, thư mục `tools/device-hub/release/`.

Cần Node 22+ và Go 1.26+. Trong `tools/device-hub`:

```
npm install
npm run release        # tạo release/: server cho Linux và Windows, trang web, proxy
```

## 2. Chạy server trên máy test

Cắm device vào máy test qua USB và cho phép USB debugging. Chép `device-hub-server.exe` (Linux: `device-hub-server`) trong `release/` sang máy đó rồi chạy. Chỉ cần một file này, trang web và proxy nằm sẵn bên trong. Nó tự tạo `server.json` và `data/` cạnh nó. Mở `http://<máy test>:8888`.

**Device tự hiện ra.** Server hỏi adb của máy test mỗi 2 giây. Bấm **Sửa** để đặt tên, loại, vị trí và nhóm cho device. Device chưa được cho phép sẽ hiện "Chưa cho phép USB debugging". Device đã xóa thì không tự hiện lại, trừ khi bạn thêm serial của nó bằng tay. Tắt tính năng này bằng `adb.auto_add`.

Máy của thành viên không bao giờ nối thẳng tới device: server mở mọi kết nối qua adb của chính nó. Không cần `adb tcpip`, không cần mở cổng trên device. Device trong mạng cũng dùng được: bấm **Thêm device** và nhập `IP:cổng`.

| `server.json` | Ý nghĩa |
|---|---|
| `adb.name` | tên hoặc đường dẫn đầy đủ của adb trên máy test, ví dụ `adb1` hoặc `D:\tools\adbd.exe`. Server chỉ chạy nó để bật adb khi adb chưa chạy. |
| `links` | nút trên thanh trên cùng, cho trang web khác chạy trên cùng máy server, ví dụ `{ "name": "Robo_System", "port": 8386 }`. Địa chỉ lấy theo server, có ở cả proxy. `[]` là không có nút nào. |
| `adb.server` | địa chỉ của adb server, thường là `127.0.0.1:5037` |

Tên này chỉ có trong file, không có trên trang web, vì trang không có đăng nhập và ai cũng có thể dùng ô đó để chạy một chương trình trên máy test.

## 3. Mỗi thành viên

1. Mở trang của server, bấm **Tải proxy cho Windows** rồi chạy file `device-hub-proxy.exe` vừa tải, không cần giải nén. Bản Linux vẫn là zip, vì file tải lẻ sẽ mất quyền chạy. Proxy đã biết sẵn địa chỉ server.
2. Nhập tên của bạn, chỉ một lần.
3. Chọn device đang rảnh, trên trang hoặc trong menu của icon ở khay, và chọn dùng bao lâu. Proxy tự chạy `adb connect`, device hiện ra trong Android Studio.
4. Dùng xong thì bấm **Trả device**. Thoát proxy cũng trả luôn device.

File exe chưa được ký, nên Windows SmartScreen có thể cảnh báo ở lần đầu: More info, Run anyway. Device USB chỉ cần cho phép máy test một lần. Device nối bằng `IP:cổng` thì hỏi từng máy tính mới.

### Mượn device đang có người dùng

![Yêu cầu mượn hiện ở người đang giữ device](../docs/images/hub-borrow.webp)

1. Bấm **Hỏi mượn** trên device đó và chọn thời gian. Mỗi device chỉ có một người hỏi mượn tại một thời điểm.
2. Người đang dùng nhận thông báo và chọn **Đồng ý** hoặc **Từ chối**.
3. Đồng ý thì device chuyển sang bạn ngay, các kết nối cũ bị cắt. Từ chối, hoặc không trả lời trong 2 phút, thì người kia vẫn giữ device và bạn được báo.

Nếu device được trả trong lúc bạn đang đợi, bạn là người nhận tiếp theo.

### Khi adb có tên khác

Một số máy chặn chương trình tên `adb`. Mở **Cấu hình** của proxy và nhập tên dùng được trên máy đó, ví dụ `adbd`, `adb1`, hoặc đường dẫn đầy đủ. Proxy dùng tên này cho mọi việc, kể cả scrcpy, và các lệnh nó hiện ra cũng dùng tên này. Nếu IT chủ ý chặn adb, hãy hỏi họ trước.

### Màn hình với scrcpy

- **Mở màn hình** trên trang hoặc trong menu ở khay sẽ mở device bằng [scrcpy](https://github.com/Genymobile/scrcpy).
- **Luôn mở màn hình** (trên trang, trong cấu hình và menu ở khay) mở scrcpy khi bạn nhận device, sau khi device khởi động lại hoặc lỏng cáp, và cả khi bạn lỡ tắt cửa sổ. Muốn tắt hẳn thì bấm **Đóng màn hình** trên trang.
- **Mở lại** thay cửa sổ đang có bằng cửa sổ mới, dùng khi nó bị treo.
- Sau khi khởi động lại, proxy đợi Android khởi động xong, tối đa 5 phút, rồi mới mở màn hình.
- Proxy kiểm tra kết nối liên tục, hiện trạng thái, và báo khi mất device cũng như khi có lại.
- Chỉ xem thì không tính là hoạt động, chạm thì có. Nếu chỉ xem, bấm **Tôi vẫn đang dùng**.

scrcpy miễn phí (Apache 2.0) và không nằm trong gói này. Nếu scrcpy có trong PATH thì proxy tự tìm thấy. Nếu không thì nhập đường dẫn trong **Cấu hình**. Hoặc làm một lần cho cả team: giải nén bản Windows vào `downloads/scrcpy-windows/` cạnh server (Linux: `downloads/scrcpy-linux/`), khi đó mọi bản tải proxy đều có sẵn.

## Khi nào device được trả

Theo điều kiện nào đến trước:

| Lý do | Mặc định | Chỉnh trong `server.json` |
|---|---|---|
| Hết thời gian đã chọn | 60 phút, tối đa 480 | `lease.default_minutes`, `lease.max_minutes` |
| Không có hoạt động | 5 phút | `lease.idle_minutes`. Mỗi người có thể chọn số khác, tối đa `lease.max_idle_minutes` |
| Người dùng tự trả | | |

`max_idle_minutes: 0` là bỏ giới hạn, khi đó chọn `0` nghĩa là không bao giờ tự trả. Sửa xong thì chạy lại server.

Trước khi hết giờ hoặc tự trả 1 phút, proxy hiện thông báo của hệ thống. Nút trên thông báo mở trang của proxy để gia hạn hoặc bấm dùng tiếp. Khi trả, server cắt kết nối ngay, kể cả đang có lệnh chạy.

**Hoạt động** là những gì đi qua proxy: lệnh, kết quả lệnh, cài app, chép file, chạm màn hình qua scrcpy. `activity.quiet` là những dịch vụ không tính, ví dụ logcat của Android Studio đang mở. `activity.busy` là việc giữ device suốt lúc chạy dù không in ra gì, ví dụ `am instrument`. Dữ liệu mà adb mã hóa (wireless debugging dùng mã ghép nối) thì không đọc được: khi đó chỉ tính những gì máy tính gửi đi, nên hãy chọn thời gian dài hơn cho test dài.

Khởi động lại server hoặc proxy không làm mất lượt đang dùng.

## Nên biết

- Chương trình chạy ngay trên máy test, ví dụ UI Match, dùng thẳng device của máy đó. Hub không thấy và không chặn được.
- `adb reverse` và `adb tcpip` bị từ chối với device USB, vì chúng tác động lên máy test hoặc làm mất kết nối USB. `adb forward` dùng được.
- Không có đăng nhập. Tên là do mỗi người tự nhập, nên chỉ để server trong mạng công ty.
- Hiện chỉ tab Device có backend. Flash, tải image, test và lịch vẫn là bản demo của frontend, nên server ẩn các tab đó (`tabs`).
- Địa chỉ của mỗi device trên máy bạn không đổi: 127.0.0.1:15555, 15557, v.v.
- Thiết lập của proxy: `%AppData%\device-hub\proxy.json`, log nằm cạnh đó. Trên Linux là `~/.config/device-hub/`. Thêm `-no-tray` để chạy không có icon.
- Trên Linux, icon chỉ hiện khi desktop hỗ trợ StatusNotifier (GNOME cần extension AppIndicator). Không có icon thì trang vẫn dùng được. Chưa có bản macOS.
