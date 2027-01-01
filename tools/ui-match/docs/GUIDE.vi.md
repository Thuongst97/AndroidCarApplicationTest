# Hướng dẫn dùng UI Match

Có hai cách dùng, tùy việc ai viết mã giao diện.

| Bạn muốn | Dùng | Ai sửa mã |
|---|---|---|
| Kiểm tra màn hình đã có, rồi nghiệm thu | [Ứng dụng web](#1-kiểm-tra-và-nghiệm-thu-bằng-ứng-dụng-web) | Không ai |
| Làm màn hình mới từ Figma | [Trợ lý với kỹ năng `figma-to-compose`](#2-dùng-trợ-lý-lập-trình-để-viết-giao-diện-từ-đầu-đến-cuối) | Trợ lý |

Cài đặt: [README](../README.vi.md#cài-đặt). Bản tiếng Anh: [GUIDE.md](GUIDE.md).

Nếu cài bằng setup trong kho mã của ứng dụng, đứng ở gốc kho mã và gõ `ui-match\ui-match.bat` (Windows) hoặc `sh ui-match/ui-match.sh`
(macOS, Linux) ở mọi chỗ hướng dẫn này viết `ui-match`.

**Ghép thành phần**, **Thiết bị** và **Cài đặt** nằm trong menu **Khác**, ở bên phải các trang của dự án.

## Khung trò chuyện: gửi một liên kết, trợ lý làm phần còn lại

Trang đầu tiên là khung trò chuyện. Các trang khác vẫn còn cho người muốn làm từng bước bằng tay: bấm **Dự án và báo cáo** ở trên cùng.

1. Chọn thư mục ứng dụng ở dưới ô nhắn tin, dán liên kết Figma rồi gửi.
2. Trợ lý đọc bản thiết kế, nhận ra các màn hình, đưa ra kế hoạch, lấy ảnh mẫu và tạo ca kiểm thử. Chưa có token Figma thì trợ lý sẽ hỏi.
3. Xem ảnh ngay trong khung trò chuyện. Tất cả đã được chọn sẵn: **Duyệt** để nhận, **Cần sửa** để gửi góp ý cho trợ lý, **Bỏ đã chọn** để xóa. Trang Ca kiểm thử hiện cùng nội dung.
4. Trợ lý tự viết kiểm thử, chạy và so với Figma. Trợ lý không viết giao diện của ứng dụng. Chỗ nào chưa có giao diện hoặc khác Figma thì trợ lý liệt kê từng thành phần.
   Bấm **Sao chép cho trợ lý lập trình**, đưa nội dung đó cho trợ lý viết giao diện, xong thì nhắn “chạy kiểm thử”.
5. Xem báo cáo rồi bấm **nghiệm thu** ở đó. Chỉ người dùng bấm được.

**Tiến trình của trợ lý** ở cạnh khung trò chuyện cho thấy ngay trợ lý đang chạy bước nào, bước nào xong, bước nào lỗi. Bấm vào một bước để tới đúng chỗ đó trong khung trò chuyện.

### Hỏi tôi hay Toàn quyền

Chọn ở dưới ô nhắn tin. **Hỏi tôi** là mặc định: trợ lý dừng lại để bạn duyệt ảnh và ca kiểm thử. **Toàn quyền** thì trợ lý làm một mạch từ liên kết đến báo cáo. Trợ lý tự duyệt ảnh và ca kiểm thử, rồi chạy kiểm tra lần cuối ngay trên máy tính, không
cần thiết bị. Bạn chỉ xem báo cáo rồi bấm **nghiệm thu**. Chỉ người dùng đổi được chế độ, lúc nào cũng được.

- Báo cáo ghi rõ màn hình nào do trợ lý duyệt, và cảnh báo những ảnh trông không ổn. Hãy nhìn ảnh Figma trước: có đúng màn hình cần làm không?
- Trợ lý vẫn không được đổi ngưỡng, vùng che, chấp nhận khác biệt hay bấm **nghiệm thu**.

### Báo cáo chứng minh điều gì

Với mỗi màn hình, báo cáo hiện ảnh Figma, ảnh ứng dụng và hai ảnh chồng lên nhau, chỗ khác nhau khoanh đỏ. Bấm **Bằng chứng** để xem: ảnh mẫu lấy từ đâu, ai duyệt ca kiểm thử, khớp bao nhiêu
giá trị, kiểm thử hành vi nào đạt, và điều gì **chưa** được kiểm tra.

**Giao diện cần viết**, ở báo cáo và trong khung trò chuyện, là phần cho trợ lý lập trình: màn hình chưa có, thành phần chưa có hoặc khác Figma, kiểm thử hành vi chưa đạt.
**Kiểm thử còn thiếu** là phần của trợ lý UI Match. Khi có LLM thì trợ lý tự viết, hoặc bấm **Để trợ lý viết kiểm thử**.

Nhắn “chạy kiểm thử” để so lại. Khi Figma thay đổi thì dán lại liên kết, trợ lý chỉ làm phần đã đổi. **Dừng** để ngừng bất cứ lúc nào, **Hoàn tác** để trả lại các tệp mà trợ lý
đã đổi sau tin nhắn cuối.

Nói chuyện tự do và viết kiểm thử thì cần một LLM: sửa tệp `ui-match/internal_llm.py` hoặc bấm **Kết nối LLM** (GitHub Copilot, hoặc địa chỉ kiểu OpenAI), xem [CUSTOM_LLM.md](CUSTOM_LLM.md). Chưa có LLM thì trợ lý vẫn làm mọi bước trừ viết kiểm thử hành vi, và
vẫn chạy kiểm thử được cho các màn hình ứng dụng đã có. Trợ lý lập trình của bạn viết giao diện, bằng nội dung sao chép ở trên hoặc bằng các kỹ năng ở dưới.

## Tạo ca kiểm thử từ Figma trước

Chưa cần có giao diện. Mỗi màn hình trong Figma thành một ca kiểm thử với ảnh mẫu và giá trị cần đạt của từng thành phần.

1. Chạy `ui-match serve`, mở http://127.0.0.1:8000/projects rồi bấm **Tạo dự án**.
2. Nhập thư mục kho mã, rồi đưa thiết kế vào bằng [tệp từ tiện ích hoặc liên kết](#chọn-màn-hình-trong-figma).
3. Trang **Ca kiểm thử** mở ra: danh sách ca kiểm thử bên trái, ảnh mẫu của ca kiểm thử đang chọn bên phải, chi tiết trong bảng bên dưới. Số trên ảnh trùng với số trong bảng.

![Trang ca kiểm thử](images/cases.vi.png)

Mỗi màn hình có hai loại ca kiểm thử:

| Loại | Ai viết | Ví dụ |
|---|---|---|
| Giao diện | UI Match, tự đo từ Figma | Nút + ở 400, 200, rộng 96 dp |
| Hành vi | Trợ lý, xem [phần 2](#2-dùng-trợ-lý-lập-trình-để-viết-giao-diện-từ-đầu-đến-cuối) | Bấm + thì nhiệt độ tăng 0,5 độ |

Ca kiểm thử nào trợ lý tự đoán thì có nhãn **Trợ lý tự đoán** và nằm trên cùng. Thanh duyệt luôn hiện ở cuối màn hình:
bấm **Duyệt** hoặc **Không duyệt**. Bấm **Không duyệt** thì chọn tiếp: **Gửi góp ý** để trợ lý sửa, hoặc **Xóa luôn** ca kiểm thử đó. Muốn làm nhiều màn hình một lần thì tick trong danh sách, hoặc tick ô trên cùng để chọn tất cả. Trợ lý sửa xong thì màn hình đó chờ bạn duyệt lại. Trang tự chuyển sang màn hình tiếp theo.

Không có kho mã thì chọn **Chỉ xem thiết kế, so ảnh** khi tạo dự án, rồi điền tên và liên kết Figma. Bạn xem được ảnh mẫu và ca kiểm thử giao diện.

Làm bằng terminal thì đứng trong kho mã và chạy:

```
ui-match cases "https://www.figma.com/design/..." --all
```

### Một liên kết chung, trợ lý tự tạo, bạn duyệt

Cách ít việc nhất cho bản thiết kế lớn có title, bảng phiên bản và nhiều màn hình chung một chỗ. Chỉ cần quyền xem tệp.

1. Trong kho mã của ứng dụng, nhắn trợ lý kèm một liên kết của trang hoặc khung lớn chứa các màn hình:

   > Use the figma-test-cases skill. Design: LINK. The display is 1920x720.

2. Trợ lý đọc bản thiết kế một lần, bỏ title, bảng phiên bản, ghi chú và phiên bản cũ, đặt tên rồi tạo ca kiểm thử cho từng màn hình và cửa sổ nổi. Trợ lý báo đã lấy gì và bỏ gì.
3. Trợ lý tự mở trang **Ca kiểm thử**. Bạn xem từng ảnh. Đúng thì duyệt. Lấy nhầm thì bấm **Không duyệt** rồi gửi góp ý để trợ lý chọn lại. Thừa thì bấm **Không duyệt** rồi **Xóa luôn**. Có thể tick nhiều màn hình để làm một lần.

Đọc bản thiết kế rồi tạo ca kiểm thử thường tốn 3 lượt gọi Figma, mỗi ảnh trợ lý cần xem thêm tốn 1 lượt. Tài khoản View chỉ có tối đa 20 lượt mỗi tháng, nên dán liên kết của trang hoặc khung lớn thay vì cả tệp.

### Chọn màn hình trong Figma

Muốn tự chọn thì chọn ngay trong Figma, UI Match lấy đúng những gì bạn chọn.

**Tiện ích UI Match Xuất**, khi bạn có tài khoản Full hoặc Dev và quyền sửa tệp. Không cần token.

1. Cài một lần: bấm **Chưa cài tiện ích?** ở trang **Tạo dự án** để tải và giải nén. Trong ứng dụng Figma trên máy tính, vào Plugins, Development, Import plugin from manifest, rồi chọn `manifest.json`.
2. Mở tệp thiết kế, chạy **UI Match Xuất**. Chọn các màn hình (Ctrl+bấm để chọn khung nằm sâu bên trong, giữ Shift để chọn nhiều), bấm **Thêm**. Đổi tên nếu cần. Lần sau mở lại, danh sách vẫn còn.
3. Bản thiết kế vẽ nhỏ hơn màn hình xe thì chọn cỡ ở **Màn hình thật của xe**. Màn hình cùng tỷ lệ được đổi về cỡ đó, cửa sổ nổi và nút giữ nguyên.
4. Bấm **Xuất**, rồi kéo tệp `.uimatch.json` vào trang **Tạo dự án**, hoặc trang **Thiết kế**, tab **Tiện ích Figma**. Khi bản thiết kế đổi thì xuất lại và kéo vào trang **Thiết kế**.

**Liên kết từng màn hình**, khi bạn chỉ có quyền xem. Chuột phải vào khung, chọn Copy link to selection, rồi dán mỗi dòng một liên kết. Mỗi liên kết là đúng một màn hình.

Terminal nhận cả hai: `ui-match cases avn.uimatch.json` hoặc `ui-match cases "<link 1>" "<link 2>"`.

### Để UI Match tự tìm màn hình

Dán một liên kết của cả tệp hoặc của một khung lớn.

**Nhiều màn hình nằm trong một khung lớn.** Một khung như `2.1` thường chứa cả chục màn hình, xung quanh có chú thích và mũi tên. Mỗi màn hình bên trong
thành một ca kiểm thử riêng, phần nằm ngoài màn hình được bỏ qua. Dán liên kết của `2.1` thì chỉ lấy các màn hình trong đó. Khi tạo dự án, hoặc ở trang **Thiết kế**, bạn thấy ảnh
của cả bản thiết kế với khung xanh quanh từng màn hình tìm được: bấm vào một mục để chọn hoặc bỏ chọn, kể cả cửa sổ nổi. Danh sách bên dưới ảnh là cùng lựa chọn đó, kèm tên,
và **Chọn nhanh theo cỡ** (không bắt buộc) để lấy mọi mục cùng một cỡ. Trong terminal, `ui-match frames <link>` cho xem đã tìm được gì,
và `--size 1920x720` để nói rõ cỡ màn hình khi công cụ đoán sai. Cửa sổ nổi hay nút bạn chọn thêm thì được kiểm thử riêng như thành phần. Màn hình chỉ là một tấm ảnh dán vào thì chỉ so bằng ảnh, không có số đo từng thành phần.
Chú thích vẽ đè lên màn hình, nằm bên trong khung của nó, vẫn bị tính là
một phần của màn hình: hãy bỏ qua nó ở **Ghép thành phần**.

**Một mục gồm cả title, bảng phiên bản và các màn hình**, như bản thiết kế của các hãng xe: chọn cỡ màn hình thật của xe ở phía trên ảnh, rồi kéo chuột quanh từng màn hình.
Khung giữ đúng tỷ lệ màn hình, tự bám vào mép màn hình, và lấy dòng chữ phía trên làm tên. Màn hình được đổi về cỡ thật, nên bản thiết kế vẽ nhỏ còn một nửa vẫn so được.
Chỉ phần nằm trong khung được dùng. **Cỡ tự do** dành cho cửa sổ nổi hoặc nút. Khung nằm cố định trong mục: người thiết kế dời màn hình đi chỗ khác thì kéo lại.

Kho mã có nhiều ứng dụng thì thêm `--module app`. Các tệp được tạo:

| Tệp | Là gì |
|---|---|
| `ui-match/specs/<tên>.png` | Ảnh mẫu từ Figma |
| `ui-match/cases/<tên>.md` | Ca kiểm thử: ảnh mẫu, các bước, giá trị cần đạt |
| `ui-match/behaviour/<tên>.yaml` | Ca kiểm thử hành vi, do trợ lý viết |
| `...FigmaTest.kt` | kiểm thử Compose để chạy trên thiết bị |
| `...Screen.kt` | Màn hình trống để kiểm thử biên dịch được, chỉ tạo khi ứng dụng chưa có |
| `ui-match/screens.yaml` | Khung nào ứng với composable nào |

Chạy ngay thì kiểm thử báo chưa đạt vì màn hình còn trống. Làm giao diện xong thì chính kiểm thử đó chuyển sang đạt.
Đặt tên khung dạng `Climate / Default` và `Climate / Off` thì công cụ hiểu là hai trạng thái của một màn hình.
Màn hình ứng dụng đã có sẵn thì không cần duyệt ở đây, chỉ cần xác nhận ở **Ghép thành phần** như phần 1.

## 1. Kiểm tra và nghiệm thu bằng ứng dụng web

Chạy trên PC đang cắm thiết bị, rồi mở http://127.0.0.1:8000/projects.

```
ui-match serve
```

Chưa có thiết bị thì bấm **Xem dữ liệu mẫu** để xem một báo cáo hoàn chỉnh.

### So nhanh bằng ảnh

Chỉ để xem sơ bộ: tìm được vùng khác nhau, không có tên thành phần hay số đo, và **không nghiệm thu được**.

1. **Tạo dự án**, đặt tên.
2. **Thiết kế**, **Tải lên ảnh**: tệp PNG xuất từ Figma.
3. Mở màn hình cần kiểm tra trên thiết bị. Vào trang **Thiết bị** và bấm **Chụp**. Ảnh chỉ lấy vùng của ứng dụng đang mở, không có status bar hay ứng dụng khác. Ứng dụng vẽ tràn xuống dưới status bar thì phần đó vẫn còn trong ảnh. Nếu trong **Cài đặt** có khai báo phần hệ thống che thì chụp cả màn hình.
4. **Chạy so sánh**.

### Xem và điều khiển thiết bị

Trang **Thiết bị** hiện trực tiếp màn hình của thiết bị. Bấm để chạm, kéo để vuốt, gõ bằng bàn phím, và có nút Quay lại, Màn hình chính, Ứng dụng gần đây.

![Trang thiết bị](images/device.vi.png)

- **Chọn thiết bị** trong ô chọn ở phía trên để hiện màn hình của nó. Trợ lý lập trình cũng chạy kiểm thử trên thiết bị đó.
- **Quản lý thiết bị** cho xem thông tin từng thiết bị và xóa thiết bị khỏi danh sách. Thiết bị đã xóa không tự hiện lại, bấm **Thêm lại** khi cần.
- **Mượt / Nét**: Nét gửi đúng cỡ màn hình của thiết bị, đủ số hình mỗi giây mà màn hình đó hiện. Mượt cho video nhỏ hơn, hợp với thiết bị hoặc mạng yếu.
  Video đi qua WebRTC (UDP). Nơi chặn UDP, như phần lớn container, trang tự chuyển sang video qua WebSocket sau 2,5 giây và báo
  **Trực tiếp qua WebSocket**. Chỉ trình duyệt không phát được H.264 mới phải xem bằng ảnh chậm.
- **Khi kiểm thử đang chạy thì điều khiển bị khóa** để không ai làm hỏng kết quả. Trang của lần chạy cũng có màn hình trực tiếp.
- **Khi trợ lý chạy kiểm thử**, mọi trang đều có thanh báo ở phía trên, kèm liên kết tới lần chạy đó.
- **Thiết bị khởi động lại xong** thì trang tự nối lại.

### Kiểm tra đầy đủ bằng kiểm thử Compose

Kho mã cần tệp `ui-match/screens.yaml`, cho biết khung Figma nào ứng với composable nào
([mẫu tệp](../README.vi.md#luồng-đầy-đủ-với-kho-mã-và-kỹ-năng)).

1. **Tạo dự án**, nhập thư mục kho mã.
2. **Thiết kế**: dán token Figma và liên kết tệp, bấm kiểm tra, chọn khung rồi bấm **Tạo ca kiểm thử**. Bước này cũng sinh luôn thẻ và kiểm thử chụp giao diện.
3. **Ghép thành phần** (cần cho nghiệm thu, làm sau lần chạy đầu thì dễ hơn): xem mỗi lớp Figma đã ghép đúng thành phần chưa, nhập tên rồi xác nhận. Các ô ở đầu bảng tick cả cột, nút **Xác nhận cả ... màn hình** dùng cặp ứng dụng gợi ý cho mọi màn hình đang chờ. Mỗi màn hình chỉ làm một lần, và làm lại khi có thành phần thêm hoặc mất.

   ![Ghép thành phần](images/mapping.vi.png)

4. **Chạy so sánh**: chọn màn hình rồi chạy. Mặc định chạy ngay trên máy này, không cần thiết bị, xong tự mở ảnh giao diện chồng lên Figma. Muốn chụp trên thiết bị thật thì chọn **Trên thiết bị**, khi đó UI Match tự biên dịch lại APK nếu mã đã đổi.
5. Mở báo cáo. Bấm vào số trên ảnh để xem lỗi đó.

   ![Báo cáo đang mở chi tiết một lỗi](images/report.vi.png)

   Số trên ảnh: đỏ là mức Cao, cam là Vừa, xám là Thấp, xanh lá **đạt** là phần tử đạt mọi tiêu chí. Các nút phía trên
   ảnh dùng để ẩn hoặc hiện từng loại.

   Nút **Chi tiết** ở mỗi lỗi mở đúng phần đó của hai ảnh và ảnh chồng lên nhau. **Ẩn giao diện thiết bị** tắt và bật ảnh của
   thiết bị, thanh trượt trộn hai ảnh, đường đỏ khoanh chỗ khác nhau. Số % là phần ảnh không bị khoanh đỏ, chỉ để tham khảo
   và không làm đổi điểm.

   Màn hình dài như 1920 × 720 thì hai ảnh xếp chồng lên nhau cho to. Bấm **Trái**, **Giữa**, **Phải** để xem từng vùng,
   dùng nút + và − để phóng to, rồi kéo ảnh để di chuyển. Hai ảnh luôn ở cùng một chỗ.

### Nút, biểu tượng và cửa sổ nổi

- **Trong một màn hình**, mỗi lớp tên `#tag` và mỗi chữ được so riêng: vị trí, kích thước, chữ và màu. Biểu tượng cần đặt tên
  trên Figma như `#icon_sunroof` và gắn cùng `testTag` trong ứng dụng. Không có tên thì nó được so
  chung với phần tử bao quanh, và không được so nếu phần tử đó chỉ là chữ kèm biểu tượng, ví dụ một mục của thanh điều hướng.
- **Cửa sổ nổi đang mở hay nút đang bấm** là một trạng thái khác của màn hình: vẽ thành khung riêng, ví dụ `Home / Popup open`,
  rồi dùng `prepare` trong `screens.yaml` để mở nó. `Dialog` và `Popup` của Compose có trong ảnh chụp.
- **Chỉ một phần nhỏ**: chọn khung của nó ở trang **Thiết kế** và đánh dấu **Thành phần**. Kiểm thử chỉ dựng riêng phần đó, đúng cỡ
  khung. Các variant của thành phần Figma cũng có trong danh sách, ví dụ `Button / State=Pressed`.

### Không cần thiết bị: Robolectric

Đây là cách chạy mặc định của `ui-match run` và trang **Chạy so sánh**. Màn hình được vẽ ngay trên máy này bằng chính phần vẽ của Android và mã thật
của ứng dụng. Không cần thiết bị hay máy ảo, và không đổi gì trong tệp biên dịch của ứng dụng.

![Chọn nơi chạy ở trang Chạy so sánh](images/run.vi.png)

- **Chạy cả kiểm thử hành vi** có ghi trong `ui-match/behaviour/<id>.yaml`. Có kiểm thử chưa đạt thì lần chạy là chưa đạt.
- **Xong tự mở ảnh chồng lớp.** Trong terminal thì dùng `ui-match run --open`.
- Từ lần chạy thứ hai, ba màn hình mất khoảng 15 giây. Lần đầu cần mạng để tải Android dùng cho Robolectric từ Maven.
- Cỡ màn hình lấy theo thiết bị đã dùng gần nhất, chưa có thì theo thiết kế.
- Nó không phải thiết bị thật: không có font, cài đặt và thanh hệ thống của hãng. Vẫn kiểm tra lần cuối được khi không có thiết bị, và báo cáo sẽ ghi rõ. Trước khi release nên chạy một lần trên thiết bị.
- Muốn chạy trên thiết bị: `ui-match run --on-device`, hoặc `--device <serial>`.

### Duyệt từng lỗi

Các khác biệt có vẻ cùng một nguyên nhân được gom vào **một dòng**. Bấm vào dòng đó để xem từng cái. Có bốn kiểu gom:

- **Lệch giống nhau**: nhiều phần tử lệch cùng một khoảng, thường do khung chứa hoặc khoảng cách chung.
- **Chữ cùng hẹp hơn hoặc rộng hơn**: có thể Figma và ứng dụng dùng font khác nhau.
- **Chữ chỉ khác con số**: có thể là dữ liệu mẫu. Nếu đúng vậy, đánh dấu **Chữ động** trong **Ghép thành phần**.
- **Chưa gắn testTag**: phần tử có trên màn hình nhưng chưa đo được.

Việc gom chỉ để dễ đọc, không đổi điểm và không đổi đạt hay chưa đạt.

| Nút | Khi nào | Lần chạy sau |
|---|---|---|
| **Lỗi thật** | Mã sai | Vẫn báo |
| **Chấp nhận** | Khác nhưng được đồng ý | Không tính là lỗi nếu giá trị không đổi |
| **Báo nhầm** | Công cụ sai | Không báo, được đếm trong Cài đặt |

**Chấp nhận** và **Báo nhầm** cần tên và lý do. Tick nhiều lỗi, cả nhóm, hoặc **Chọn tất cả** để quyết định một lần.

- **đạt** của màn hình: điểm từ 95% trở lên và không còn lỗi mức Cao chưa duyệt. Sai biểu tượng hoặc sai màu là mức Cao, nên màn hình chưa đạt dù điểm cao.
- **đạt** của một phần tử: đúng vị trí, kích thước, chữ, cỡ chữ, màu, bo góc, và ảnh của nó giống Figma từ 95% trở lên. Đúng số đo mà ảnh
  giống ít hơn thì là lỗi mức Cao nếu là biểu tượng, hình hoặc màu, và mức Vừa nếu chỉ là font của chữ. Biểu tượng được so riêng cả nét vẽ lẫn màu, vì biểu tượng chỉ chiếm vài phần trăm của nút. Phần tử nằm bên trong được tính riêng. Hai mức 95% này và mức lệch cho phép đều chỉnh được trong **Cài đặt**.
- **Màn hình đạt vẫn có thể còn lỗi Vừa và Thấp**, ví dụ khác font hoặc lệch vài dp. Hãy xem hết danh sách khác biệt trước khi nghiệm thu.
- **chưa đạt**: Giao diện khác thiết kế.
- **lỗi**: không so được (biên dịch, thiết bị, sai kích thước). Sửa nguyên nhân rồi chạy lại.

### Để kết quả chính xác hơn

- **Ảnh Figma không nhỏ hơn màn hình thiết bị.** Ảnh nhỏ thì biểu tượng gần giống nhau và viền mỏng trông như nhau. Trang **Thiết kế** có cảnh báo, bấm đồng bộ lại để lấy ảnh rõ hơn.
- **Dùng cùng một font trong Figma và ứng dụng.** Khác font thì hầu hết các chữ đều bị báo khác chiều rộng.
- **Mỗi lớp `#tag` trong Figma cần cùng `testTag` trong ứng dụng.** Thiếu `testTag` thì phần tử không đo được: nút có chữ bị báo chưa gắn testTag, biểu tượng bị báo không có.
- **Lệch từ 2 dp trở xuống không bị báo.** Mức này đổi được trong **Cài đặt**.

### Nghiệm thu

Đạt chưa phải là xong. Một màn hình thành **đã nghiệm thu** qua hai bước:

1. **Công cụ kiểm tra lần cuối.** Vào **Chạy so sánh**, đánh dấu **Kiểm tra lần cuối để nghiệm thu** rồi chạy, trên máy này hoặc trên thiết bị. Trong terminal thì dùng `ui-match verify`, không có thiết bị thì `ui-match verify --robolectric`. Bước này
   biên dịch sạch, chạy lại các màn hình, kiểm tra không ai sửa kiểm thử được sinh, ngưỡng hay vùng che, chạy các kiểm thử có sẵn
   của ứng dụng, và kiểm tra mỗi ca kiểm thử hành vi đã duyệt đều có kiểm thử đạt. Nó lâu hơn một lần chạy thường.
2. **Người duyệt.** Mở báo cáo của lần chạy đó, mở màn hình, so hai ảnh, nhập tên rồi bấm **nghiệm thu màn hình này**.

   ![Nút nghiệm thu](images/verify.vi.png)

Nút này chỉ hiện trong báo cáo của lần chạy nghiệm thu đã đạt. Không thấy nút thì trang có ghi lý do.
Tên người duyệt, biên dịch của thiết bị và phiên bản thiết kế được lưu lại. Khi người thiết kế đổi khung và bạn đồng bộ lại, màn hình
chuyển thành **CHANGED** và cần kiểm tra lại.

### Một máy kiểm thử dùng chung

UI Match và thiết bị ở một PC, những người khác mở ứng dụng web bằng trình duyệt.

1. Trên máy kiểm thử, chạy `ui-match serve`. Lệnh in ra địa chỉ cho máy khác, ví dụ `http://192.168.1.20:8000`.
2. Ở trang **Thiết bị**, mở **Nối thiết bị qua mạng** và nhập địa chỉ của thiết bị, ví dụ `192.168.1.50:5555`. Việc này giống `adb connect`.
3. Trên máy khác trong cùng mạng, mở địa chỉ ở bước 1.

Khi Windows hỏi có cho Python dùng mạng không, hãy cho phép, cả với mạng Public. Nếu Windows không hỏi nữa: mở **Windows Security**,
**Firewall & network protection**, **Allow an ứng dụng through firewall**, rồi đánh dấu cả hai cột ở dòng Python. Nếu không, máy khác không mở được trang.

**Chạy trong container hoặc pod**: mở cổng ra ngoài (`docker run -p 8000:8000 …`, hoặc Service) rồi chạy `ui-match serve --port 8000`. Mở bằng tên hay địa chỉ nào cũng
được, kể cả qua proxy hoặc Ingress, miễn là proxy cho WebSocket đi qua. Container cần có `adb` và nối được tới thiết bị, ví dụ `adb connect 192.168.1.50:5555`.
Trang quay mãi không ra nghĩa là chưa mở cổng. Địa chỉ mà `serve` in ra là địa chỉ bên trong container.

Ứng dụng web không có mật khẩu. Ai trong mạng cũng điều khiển được thiết bị, chạy kiểm thử và duyệt kết quả. Muốn chỉ máy đó mở được thì chạy `ui-match serve --local`.

## 2. Dùng trợ lý lập trình để viết giao diện từ đầu đến cuối

Kỹ năng `figma-to-compose` để trợ lý làm trọn từ liên kết Figma đến báo cáo: đọc Figma, viết kiểm thử, viết giao diện, chạy kiểm thử ngay trên máy,
rồi sửa chỗ lệch, tối đa 3 vòng.

![Workflow](images/workflow.vi.svg)

Cài một lần cho mỗi kho mã: `ui-match install-skill` ([lệnh cho từng trợ lý](../README.vi.md#luồng-đầy-đủ-với-kho-mã-và-kỹ-năng)). Sau đó nhắn trợ lý:

> Use the figma-to-compose skill. Build this screen from Figma: LINK_FRAME. The + button raises the temperature by 0.5 degrees, up to 30.

Hãy nói rõ bấm nút thì xảy ra gì, vì Figma không cho biết điều đó. Bạn có thể nhắn bằng tiếng Việt.

Bạn làm hai việc:

1. **Duyệt ca kiểm thử một lần.** Trợ lý xuất ảnh màn hình và biểu tượng từ Figma, viết ca kiểm thử hành vi, rồi chạy `ui-match review`: lệnh này tự mở ứng dụng web ở trang **Ca kiểm thử** và chờ. Bạn duyệt, ghi góp ý hoặc bỏ màn hình thừa. Có góp ý thì trợ lý sửa và hỏi lại. Duyệt xong thì trợ lý tự viết kiểm thử, viết giao diện và chạy, bạn không phải nhắn gì. Nếu bạn duyệt trễ quá khoảng 30 phút, trợ lý dừng: nhắn "continue" sau khi duyệt.
2. **Duyệt ở cuối.** Có thiết bị thì cắm vào. Trợ lý chạy `ui-match verify`, không có thiết bị thì `ui-match verify --robolectric`. Bạn mở báo cáo và bấm **nghiệm thu** như phần trên. Trợ lý không làm thay được bước này.

Muốn trợ lý chỉ kiểm tra màn hình đã có, không sửa mã:

> Use the figma-to-compose skill to check the screen climate_default against Figma. Do not change code.

## 3. Khi bản thiết kế trong Figma thay đổi

> Use the figma-sync-design skill. The design in Figma has changed.

Trợ lý chạy `ui-match updates`, so Figma với bản đang dùng, rồi chỉ làm phần cần làm:

| Kết quả | Việc cần làm |
|---|---|
| Không đổi, hoặc chỉ có node id mới | Không sửa mã |
| Có element thêm, bỏ hoặc đổi chữ | Sửa kiểm thử và giao diện |
| Đổi kích thước, vị trí, màu, biểu tượng hoặc ảnh | Sửa giao diện |
| Khung mới | Viết kiểm thử và viết giao diện |
| Khung không còn | Bạn quyết định |

Bạn cũng xem được ở trang **Thiết kế**, nút **Kiểm tra Figma**. Nếu token có thêm quyền `file_metadata:read`, UI Match hỏi phiên bản của tệp trước.
Phiên bản không đổi thì dừng luôn, không tốn lượt đọc tệp nào.

UI Match không dựa vào node id: người thiết kế copy hoặc vẽ lại màn hình thì id đổi dù nội dung như cũ, còn sửa trực tiếp thì id có thể giữ nguyên.

## 4. Xuất biểu tượng và ảnh từ Figma

> Use the figma-export-assets skill for the screen climate_default.

`ui-match assets --screen climate_default` tìm biểu tượng và ảnh của các element rồi xuất vào `ui-match/assets/`: biểu tượng thành SVG và Android vector drawable,
ảnh thành PNG. Biểu tượng dùng ở nhiều màn hình chỉ xuất một lần. Biểu tượng có gradient hoặc mask chỉ có SVG, vì vector drawable của UI Match không hỗ trợ.

**Cửa sổ nổi, nút, widget (không phải cả màn hình):** đưa liên kết tổng, trợ lý tự tìm cửa sổ nổi. Muốn lấy đúng một phần, trong Figma chọn nó, bấm chuột phải,
**Copy/Paste as**, **Copy link to selection**, rồi nhắn trợ lý:

> Use the figma-to-compose skill. Take only this popup: LINK.

UI Match lưu ảnh và số đo riêng của phần đó trong `ui-match/specs/`, và chỉ chụp, so sánh composable đó.

## Khi gặp lỗi

| Thấy gì | Làm gì |
|---|---|
| Không biết đang thiếu gì | `ui-match doctor` liệt kê: token, Java, kho mã, và thiết bị (chỉ cần khi kiểm tra trên thiết bị) |
| Màn hình trực tiếp không lên | Đọc lý do trên trang. Nếu thiết bị mất kết nối, chạy `adb devices` trên PC đang chạy UI Match |
| lỗi sai kích thước | Thiết bị phải có kích thước dp bằng khung |
| nghiệm thu chưa đạt vì tệp bị đổi | Khôi phục tệp từ Git. Nếu thay đổi là đúng thì xác nhận ở trang **Quy trình** hoặc **Ghép thành phần** |
| nghiệm thu chưa đạt vì ca kiểm thử chưa duyệt hoặc chưa có kiểm thử | Duyệt ở trang **Ca kiểm thử**, hoặc nhắn trợ lý viết kiểm thử cho ca kiểm thử đó |
| nghiệm thu chưa đạt vì kiểm thử có sẵn bị lỗi | Sửa ứng dụng hoặc kiểm thử, rồi chạy nghiệm thu lại |
| Đồng hồ, bản đồ luôn bị báo khác | Vẽ vùng che ở trang **Ghép thành phần** |
