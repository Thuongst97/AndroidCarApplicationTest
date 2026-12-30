# Server và proxy của Device Hub

Dùng chung device trong team: ai cũng thấy device nào đang rảnh, chọn dùng trong bao lâu, và trong lúc đó không ai khác kết nối vào được. [English](README.md)

```
máy của thành viên                            máy ở lab                     device
adb, Android Studio -> proxy (khay) --------> server (:8700) -------------> 192.168.1.20:5555
                       127.0.0.1:15555        ai đang giữ device nào        192.168.1.21:5555
```

![Proxy](../docs/images/hub-mine.webp)
![Tray](../docs/images/hub-tray.webp)

- **Server**: giữ danh sách device và người đang dùng, chuyển dữ liệu adb, mở trang web và cho tải proxy.
- **Proxy**: app nằm ở khay hệ thống. Nó tạo một địa chỉ trên máy bạn cho mỗi device bạn đang giữ.

## 1. Build một lần

Cần Node 22+ và Go 1.26+. Trong `tools/device-hub`:

```
npm install
npm run release        # tạo release/: server cho Linux và Windows, trang web, proxy
```

## 2. Chạy server trên máy lab

Chép `release/` sang máy đó rồi chạy `./device-hub-server` (Windows: `device-hub-server.exe`). Mở `http://<máy lab>:8700`, bấm **Thêm device** và nhập địa chỉ ADB. Device phải mở cổng mạng: với device cắm USB, chạy `adb tcpip 5555` một lần.

Chỉ cho server truy cập cổng 5555 của device (mạng riêng hoặc luật firewall). Nếu không, người khác vẫn có thể `adb connect` thẳng vào device mà không qua hub, và hub không chặn hay thấy được.

## 3. Mỗi thành viên

1. Mở trang của server, bấm **Tải proxy cho Windows** (hoặc Linux). Giải nén, chạy `device-hub-proxy.exe`. Địa chỉ server đã có sẵn, đúng địa chỉ bạn dùng để mở trang.
2. Nhập tên của bạn, chỉ một lần.
3. Chọn device đang rảnh, trên trang hoặc trong menu của icon ở khay, và chọn dùng bao lâu. Proxy tự chạy `adb connect`, device hiện ra trong Android Studio.
4. Dùng xong thì bấm **Trả device**. Thoát proxy cũng trả luôn device.

File exe chưa được ký, nên Windows SmartScreen có thể cảnh báo ở lần đầu: More info, Run anyway. Với bản user, Android sẽ hỏi cho phép từng máy tính mới (khóa adb).

## Khi nào device được trả

Theo điều kiện nào đến trước:

| Lý do | Mặc định | Chỉnh trong `server.json` |
|---|---|---|
| Hết thời gian đã chọn | 60 phút, tối đa 480 | `lease.default_minutes`, `lease.max_minutes` |
| Không có hoạt động | 5 phút | `lease.idle_minutes`. Mỗi người có thể chọn số khác, tối đa `lease.max_idle_minutes` |
| Người dùng tự trả | | |

`max_idle_minutes: 0` là bỏ giới hạn, khi đó chọn `0` nghĩa là không bao giờ tự trả. Sửa xong thì chạy lại server.

Proxy báo trước 5 phút khi sắp hết giờ và trước 1 phút khi sắp tự trả. Khi trả, server cắt kết nối ngay, kể cả đang có lệnh chạy.

**Hoạt động** là những gì đi qua proxy: lệnh, kết quả lệnh, cài app, chép file, chạm màn hình qua scrcpy. `activity.quiet` là những dịch vụ không tính, ví dụ logcat của Android Studio đang mở. `activity.busy` là việc giữ device suốt lúc chạy dù không in ra gì, ví dụ `am instrument`. Dữ liệu mà adb mã hóa (wireless debugging dùng mã ghép nối) thì không đọc được: khi đó chỉ tính những gì máy tính gửi đi, nên hãy chọn thời gian dài hơn cho test dài.

Khởi động lại server hoặc proxy không làm mất lượt đang dùng.

## Nên biết

- Không có đăng nhập. Tên là do mỗi người tự nhập, nên chỉ để server trong mạng công ty.
- Hiện chỉ tab Device có backend. Flash, tải image, test và lịch vẫn là bản demo của frontend, nên server ẩn các tab đó (`tabs`).
- Địa chỉ của mỗi device trên máy bạn không đổi: 127.0.0.1:15555, 15557, v.v.
- Thiết lập của proxy: `%AppData%\device-hub\proxy.json`, log nằm cạnh đó. Trên Linux là `~/.config/device-hub/`. Thêm `-no-tray` để chạy không có icon.
- Trên Linux, icon chỉ hiện khi desktop hỗ trợ StatusNotifier (GNOME cần extension AppIndicator). Không có icon thì trang vẫn dùng được. Chưa có bản macOS.
