# Hướng dẫn dùng UI Match

Có hai cách dùng, tùy việc ai viết code UI.

| Bạn muốn | Dùng | Ai sửa code |
|---|---|---|
| Kiểm tra màn hình đã có, rồi Verify | [Web app](#1-kiểm-tra-và-verify-bằng-web-app) | Không ai |
| Làm màn hình mới từ Figma | [Agent với skill `figma-to-compose`](#2-dùng-agent-để-implement-full-workflow) | Agent |

Cài đặt: [README](../README.vi.md#cài-đặt). Bản tiếng Anh: [GUIDE.md](GUIDE.md).

Nếu cài bằng setup trong repo của app, đứng ở gốc repo và gõ `ui-match\ui-match.bat` (Windows) hoặc `sh ui-match/ui-match.sh`
(macOS, Linux) ở mọi chỗ hướng dẫn này viết `ui-match`.

## Khung chat: gửi một link, agent làm phần còn lại

Trang đầu tiên là khung chat. Các trang khác vẫn còn cho người muốn làm từng bước bằng tay: bấm **Project và báo cáo** ở trên cùng.

1. Chọn thư mục app ở dưới ô nhắn tin, dán link Figma rồi gửi.
2. Agent đọc design, nhận ra các màn hình, đưa ra plan, lấy ảnh mẫu và tạo test case. Chưa có token Figma thì agent sẽ hỏi.
3. Xem ảnh ngay trong khung chat. Tất cả đã được chọn sẵn: **Duyệt** để nhận, **Cần sửa** để gửi góp ý cho agent, **Bỏ đã chọn** để xóa. Trang Test case hiện cùng nội dung.
4. Agent tự làm tiếp: viết test, viết code Compose, chạy, so với Figma, sửa. Bấm vào kết quả trong khung chat để mở báo cáo.
5. Xem báo cáo rồi bấm **Verify** ở đó. Chỉ người dùng bấm được.

**Flow của agent** ở cạnh khung chat cho thấy ngay agent đang chạy bước nào, bước nào xong, bước nào lỗi. Bấm vào một bước để tới đúng chỗ đó trong khung chat.

### Permission grant hay Bypass permission

Chọn ở dưới ô nhắn tin. **Permission grant** là mặc định: agent dừng lại để bạn duyệt ảnh và test case. **Bypass permission** thì agent làm một mạch từ link đến báo cáo. Agent tự duyệt ảnh và test case, rồi chạy kiểm tra lần cuối ngay trên máy tính, không
cần device. Bạn chỉ xem báo cáo rồi bấm **Verify**. Chỉ người dùng đổi được chế độ, lúc nào cũng được.

- Báo cáo ghi rõ màn hình nào do agent duyệt, và cảnh báo những ảnh trông không ổn. Hãy nhìn ảnh Figma trước: có đúng màn hình cần làm không?
- Agent vẫn không được đổi ngưỡng, vùng che, chấp nhận khác biệt hay bấm **Verify**.

### Báo cáo chứng minh điều gì

Với mỗi màn hình, báo cáo hiện ảnh Figma, ảnh app và hai ảnh chồng lên nhau, chỗ khác nhau khoanh đỏ. Ở dưới là: ảnh mẫu lấy từ đâu, ai duyệt test case, khớp bao nhiêu
giá trị, test hành vi nào đạt, và điều gì **chưa** được kiểm tra.

Mục **Còn thiếu**, ở đầu báo cáo và dưới kết quả trong khung chat, liệt kê những gì chưa ai viết trong cả app: màn hình chưa có UI, test case chưa có test, màn hình chưa có
test case hành vi. Bấm **Để agent làm tiếp** thì agent làm luôn danh sách này (cần kết nối LLM).

Nhắn “chạy test” để so lại. Khi Figma thay đổi thì dán lại link, agent chỉ làm phần đã đổi. **Dừng** để ngừng bất cứ lúc nào, **Hoàn tác** để trả lại các file mà agent
đã đổi sau tin nhắn cuối.

Nói chuyện tự do và viết code Compose thì cần một LLM: bấm **Kết nối LLM**, xem [CUSTOM_LLM.md](CUSTOM_LLM.md). Chưa có LLM thì agent vẫn làm mọi bước trừ viết code, và
vẫn chạy test được cho các màn hình app đã có. Coding agent của công ty vẫn viết code được bằng các skill ở dưới.

## Tạo test case từ Figma trước

Chưa cần có UI. Mỗi màn hình trong Figma thành một test case với ảnh mẫu và giá trị cần đạt của từng thành phần.

1. Chạy `ui-match serve`, mở http://127.0.0.1:8000/projects rồi bấm **Tạo project**.
2. Nhập thư mục repo, rồi đưa thiết kế vào bằng [file từ plugin hoặc link](#chọn-màn-hình-trong-figma).
3. Trang **Test case** mở ra: danh sách test case bên trái, ảnh mẫu của test case đang chọn bên phải, chi tiết trong bảng bên dưới. Số trên ảnh trùng với số trong bảng.

![Trang Test case](images/cases.vi.png)

Mỗi màn hình có hai loại case:

| Loại | Ai viết | Ví dụ |
|---|---|---|
| Giao diện | UI Match, tự đo từ Figma | Nút + ở 400, 200, rộng 96 dp |
| Hành vi | Agent, xem [phần 2](#2-dùng-agent-để-implement-full-workflow) | Bấm + thì nhiệt độ tăng 0,5 độ |

Case nào agent tự đoán thì có nhãn **Agent tự đoán** và nằm trên cùng. Thanh duyệt luôn hiện ở cuối màn hình:
bấm **Duyệt** hoặc **Không duyệt**. Bấm **Không duyệt** thì chọn tiếp: **Gửi góp ý** để agent sửa, hoặc **Xóa luôn** test case đó. Muốn làm nhiều màn hình một lần thì tick trong danh sách, hoặc tick ô trên cùng để chọn tất cả. Agent sửa xong thì màn hình đó chờ bạn duyệt lại. Trang tự chuyển sang màn hình tiếp theo.

Không có repo thì chọn **Chỉ xem thiết kế, so ảnh** khi tạo project, rồi điền tên và link Figma. Bạn xem được ảnh mẫu và case giao diện.

Làm bằng terminal thì đứng trong repo và chạy:

```
ui-match cases "https://www.figma.com/design/..." --all
```

### Một link chung, agent tự gen, bạn review

Cách ít việc nhất cho design lớn có title, bảng version và nhiều màn hình chung một chỗ. Chỉ cần quyền xem file.

1. Trong repo của app, nhắn agent kèm một link của trang hoặc frame lớn chứa các màn hình:

   > Use the figma-test-cases skill. Design: LINK. The display is 1920x720.

2. Agent đọc design một lần, bỏ title, bảng version, ghi chú và version cũ, đặt tên rồi tạo test case cho từng màn hình và popup. Agent báo đã lấy gì và bỏ gì.
3. Agent tự mở trang **Test case**. Bạn xem từng ảnh. Đúng thì duyệt. Lấy nhầm thì bấm **Không duyệt** rồi gửi góp ý để agent chọn lại. Thừa thì bấm **Không duyệt** rồi **Xóa luôn**. Có thể tick nhiều màn hình để làm một lần.

Đọc design rồi tạo test case thường tốn 3 lượt gọi Figma, mỗi ảnh agent cần xem thêm tốn 1 lượt. Seat View chỉ có tối đa 20 lượt mỗi tháng, nên dán link của trang hoặc frame lớn thay vì cả file.

### Chọn màn hình trong Figma

Muốn tự chọn thì chọn ngay trong Figma, UI Match lấy đúng những gì bạn chọn.

**Plugin UI Match Export**, khi bạn có seat Full hoặc Dev và quyền sửa file. Không cần token.

1. Cài một lần: bấm **Chưa cài plugin?** ở trang **Tạo project** để tải và giải nén. Trong app Figma trên máy tính, vào Plugins, Development, Import plugin from manifest, rồi chọn `manifest.json`.
2. Mở file thiết kế, chạy **UI Match Export**. Chọn các màn hình (Ctrl+bấm để chọn frame nằm sâu bên trong, giữ Shift để chọn nhiều), bấm **Thêm**. Đổi tên nếu cần. Lần sau mở lại, danh sách vẫn còn.
3. Design vẽ nhỏ hơn màn hình xe thì chọn cỡ ở **Màn hình thật của xe**. Màn hình cùng tỷ lệ được đổi về cỡ đó, popup và button giữ nguyên.
4. Bấm **Export**, rồi kéo file `.uimatch.json` vào trang **Tạo project**, hoặc trang **Thiết kế**, tab **Plugin Figma**. Khi design đổi thì export lại và kéo vào trang **Thiết kế**.

**Link từng màn hình**, khi bạn chỉ có quyền xem. Chuột phải vào frame, chọn Copy link to selection, rồi dán mỗi dòng một link. Mỗi link là đúng một màn hình.

Terminal nhận cả hai: `ui-match cases avn.uimatch.json` hoặc `ui-match cases "<link 1>" "<link 2>"`.

### Để UI Match tự tìm màn hình

Dán một link của cả file hoặc của một frame lớn.

**Nhiều màn hình nằm trong một frame lớn.** Một frame như `2.1` thường chứa cả chục màn hình, xung quanh có chú thích và mũi tên. Mỗi màn hình bên trong
thành một test case riêng, phần nằm ngoài màn hình được bỏ qua. Dán link của `2.1` thì chỉ lấy các màn hình trong đó. Khi tạo project, hoặc ở trang **Thiết kế**, bạn thấy ảnh
của cả design với khung xanh quanh từng màn hình tìm được: bấm vào một item để chọn hoặc bỏ chọn, kể cả popup. Danh sách bên dưới ảnh là cùng lựa chọn đó, kèm tên,
và **Chọn nhanh theo cỡ** (không bắt buộc) để lấy mọi item cùng một cỡ. Trong terminal, `ui-match frames <link>` cho xem đã tìm được gì,
và `--size 1920x720` để nói rõ cỡ màn hình khi công cụ đoán sai. Popup hay button bạn chọn thêm thì được test riêng như component. Màn hình chỉ là một tấm ảnh dán vào thì chỉ so bằng ảnh, không có số đo từng thành phần.
Chú thích vẽ đè lên màn hình, nằm bên trong frame của nó, vẫn bị tính là
một phần của màn hình: hãy bỏ qua nó ở **Ghép thành phần**.

**Một item gồm cả title, bảng version và các màn hình**, như design của các hãng xe: chọn cỡ màn hình thật của xe ở phía trên ảnh, rồi kéo chuột quanh từng màn hình.
Khung giữ đúng tỷ lệ màn hình, tự bám vào mép màn hình, và lấy dòng chữ phía trên làm tên. Màn hình được đổi về cỡ thật, nên design vẽ nhỏ còn một nửa vẫn so được.
Chỉ phần nằm trong khung được dùng. **Cỡ tự do** dành cho popup hoặc button. Khung nằm cố định trong item: designer dời màn hình đi chỗ khác thì kéo lại.

Repo có nhiều app thì thêm `--module app`. Các file được tạo:

| File | Là gì |
|---|---|
| `ui-match/specs/<tên>.png` | Ảnh mẫu từ Figma |
| `ui-match/cases/<tên>.md` | Test case: ảnh mẫu, các bước, giá trị cần đạt |
| `ui-match/behaviour/<tên>.yaml` | Case hành vi, do agent viết |
| `...FigmaTest.kt` | Compose test để chạy trên device |
| `...Screen.kt` | Màn hình trống để test biên dịch được, chỉ tạo khi app chưa có |
| `ui-match/screens.yaml` | Frame nào ứng với composable nào |

Chạy ngay thì test báo FAIL vì màn hình còn trống. Làm UI xong thì chính test đó chuyển sang PASS.
Đặt tên frame dạng `Climate / Default` và `Climate / Off` thì công cụ hiểu là hai trạng thái của một màn hình.
Màn hình app đã có sẵn thì không cần duyệt ở đây, chỉ cần xác nhận ở **Ghép thành phần** như phần 1.

## 1. Kiểm tra và Verify bằng web app

Chạy trên PC đang cắm device, rồi mở http://127.0.0.1:8000/projects.

```
ui-match serve
```

Chưa có device thì bấm **Xem dữ liệu mẫu** để xem một report hoàn chỉnh.

### So nhanh bằng ảnh

Chỉ để xem sơ bộ: tìm được vùng khác nhau, không có tên thành phần hay số đo, và **không Verify được**.

1. **Tạo project**, đặt tên.
2. **Thiết kế**, **Upload ảnh**: file PNG xuất từ Figma.
3. Mở màn hình cần kiểm tra trên device. Vào trang **Device** và bấm **Chụp**. Ảnh chỉ lấy vùng của app đang mở, không có status bar hay app khác. App vẽ tràn xuống dưới status bar thì phần đó vẫn còn trong ảnh. Nếu trong **Cài đặt** có khai báo phần hệ thống che thì chụp cả màn hình.
4. **Chạy so sánh**.

### Xem và điều khiển device

Trang **Device** hiện trực tiếp màn hình của device. Bấm để chạm, kéo để vuốt, gõ bằng bàn phím, và có nút Quay lại, Màn hình chính, App gần đây.

![Trang Device](images/device.vi.png)

- **Chọn device** trong ô chọn ở phía trên để hiện màn hình của nó. Coding agent cũng chạy test trên device đó.
- **Quản lý device** cho xem thông tin từng device và xóa device khỏi danh sách. Device đã xóa không tự hiện lại, bấm **Thêm lại** khi cần.
- **Mượt / Nét**: Nét gửi đúng cỡ màn hình của device, đủ số hình mỗi giây mà màn hình đó hiện. Mượt cho video nhỏ hơn, hợp với device hoặc mạng yếu.
  Video đi qua WebRTC (UDP). Nơi chặn UDP, như phần lớn container, trang tự chuyển sang video qua WebSocket sau 2,5 giây và báo
  **Trực tiếp qua WebSocket**. Chỉ trình duyệt không phát được H.264 mới phải xem bằng ảnh chậm.
- **Khi test đang chạy thì điều khiển bị khóa** để không ai làm hỏng kết quả. Trang của lần chạy cũng có màn hình trực tiếp.
- **Khi agent chạy test**, mọi trang đều có thanh báo ở phía trên, kèm link tới lần chạy đó.
- **Device reboot xong** thì trang tự nối lại.

### Kiểm tra đầy đủ bằng Compose test

Repo cần file `ui-match/screens.yaml`, cho biết frame Figma nào ứng với composable nào
([mẫu file](../README.vi.md#luồng-đầy-đủ-với-repo-và-skill)).

1. **Tạo project**, nhập thư mục repo.
2. **Thiết kế**: dán token Figma và link file, bấm kiểm tra, chọn frame rồi bấm **Tạo test case**. Bước này cũng sinh luôn tag và test chụp UI.
3. **Ghép thành phần** (cần cho Verify, làm sau lần chạy đầu thì dễ hơn): xem mỗi layer Figma đã ghép đúng thành phần chưa, nhập tên rồi xác nhận. Các ô ở đầu bảng tick cả cột, nút **Xác nhận cả ... màn hình** dùng cặp app gợi ý cho mọi màn hình đang chờ. Mỗi màn hình chỉ làm một lần, và làm lại khi có thành phần thêm hoặc mất.

   ![Ghép thành phần](images/mapping.vi.png)

4. **Chạy so sánh**: chọn screen rồi chạy. Mặc định chạy ngay trên máy này, không cần device, xong tự mở ảnh UI chồng lên Figma. Muốn chụp trên device thật thì chọn **Trên device**, khi đó UI Match tự build lại APK nếu code đã đổi.
5. Mở report. Bấm vào số trên ảnh để xem lỗi đó.

   ![Report đang mở chi tiết một lỗi](images/report.vi.png)

   Số trên ảnh: đỏ là mức Cao, cam là Vừa, xám là Thấp, xanh lá **PASS** là phần tử đạt mọi tiêu chí. Các nút phía trên
   ảnh dùng để ẩn hoặc hiện từng loại.

   Nút **Chi tiết** ở mỗi lỗi mở đúng phần đó của hai ảnh và ảnh chồng lên nhau. **Ẩn UI device** tắt và bật ảnh của
   device, thanh trượt trộn hai ảnh, đường đỏ khoanh chỗ khác nhau. Số % là phần ảnh không bị khoanh đỏ, chỉ để tham khảo
   và không làm đổi điểm.

   Màn hình dài như 1920 × 720 thì hai ảnh xếp chồng lên nhau cho to. Bấm **Trái**, **Giữa**, **Phải** để xem từng vùng,
   dùng nút + và − để phóng to, rồi kéo ảnh để di chuyển. Hai ảnh luôn ở cùng một chỗ.

### Button, icon và popup

- **Trong một màn hình**, mỗi layer tên `#tag` và mỗi chữ được so riêng: vị trí, kích thước, chữ và màu. Icon cần đặt tên
  trên Figma như `#icon_sunroof` và gắn cùng `testTag` trong app. Không có tên thì nó được so
  chung với phần tử bao quanh, và không được so nếu phần tử đó chỉ là chữ kèm icon, ví dụ một mục của thanh điều hướng.
- **Popup đang mở hay button đang bấm** là một trạng thái khác của màn hình: vẽ thành frame riêng, ví dụ `Home / Popup open`,
  rồi dùng `prepare` trong `screens.yaml` để mở nó. `Dialog` và `Popup` của Compose có trong ảnh chụp.
- **Chỉ một phần nhỏ**: chọn frame của nó ở trang **Thiết kế** và đánh dấu **Component**. Test chỉ dựng riêng phần đó, đúng cỡ
  frame. Các variant của component Figma cũng có trong danh sách, ví dụ `Button / State=Pressed`.

### Không cần device: Robolectric

Đây là cách chạy mặc định của `ui-match run` và trang **Chạy so sánh**. Màn hình được vẽ ngay trên máy này bằng chính phần vẽ của Android và code thật
của app. Không cần device hay emulator, và không đổi gì trong file build của app.

![Chọn nơi chạy ở trang Chạy so sánh](images/run.vi.png)

- **Chạy cả test hành vi** có ghi trong `ui-match/behaviour/<id>.yaml`. Có test chưa đạt thì run là FAIL.
- **Xong tự mở ảnh chồng lớp.** Trong terminal thì dùng `ui-match run --open`.
- Từ lần chạy thứ hai, ba màn hình mất khoảng 15 giây. Lần đầu cần mạng để tải Android dùng cho Robolectric từ Maven.
- Cỡ màn hình lấy theo device đã dùng gần nhất, chưa có thì theo thiết kế.
- Nó không phải device thật: không có font, cài đặt và thanh hệ thống của hãng. Vẫn kiểm tra lần cuối được khi không có device, và báo cáo sẽ ghi rõ. Trước khi release nên chạy một lần trên device.
- Muốn chạy trên device: `ui-match run --on-device`, hoặc `--device <serial>`.

### Duyệt từng lỗi

Các khác biệt có vẻ cùng một nguyên nhân được gom vào **một dòng**. Bấm vào dòng đó để xem từng cái. Có bốn kiểu gom:

- **Lệch giống nhau**: nhiều phần tử lệch cùng một khoảng, thường do khung chứa hoặc khoảng cách chung.
- **Chữ cùng hẹp hơn hoặc rộng hơn**: có thể Figma và app dùng font khác nhau.
- **Chữ chỉ khác con số**: có thể là dữ liệu mẫu. Nếu đúng vậy, đánh dấu **Chữ động** trong **Ghép thành phần**.
- **Chưa gắn testTag**: phần tử có trên màn hình nhưng chưa đo được.

Việc gom chỉ để dễ đọc, không đổi điểm và không đổi PASS hay FAIL.

| Nút | Khi nào | Lần chạy sau |
|---|---|---|
| **Lỗi thật** | Code sai | Vẫn báo |
| **Chấp nhận** | Khác nhưng được đồng ý | Không tính là lỗi nếu giá trị không đổi |
| **Báo nhầm** | Công cụ sai | Không báo, được đếm trong Cài đặt |

**Chấp nhận** và **Báo nhầm** cần tên và lý do. Tick nhiều lỗi, cả nhóm, hoặc **Chọn tất cả** để quyết định một lần.

- **PASS** của màn hình: điểm từ 95% trở lên và không còn lỗi mức Cao chưa duyệt. Sai icon hoặc sai màu là mức Cao, nên màn hình FAIL dù điểm cao.
- **PASS** của một phần tử: đúng vị trí, kích thước, chữ, cỡ chữ, màu, bo góc, và ảnh của nó giống Figma từ 95% trở lên. Đúng số đo mà ảnh
  giống ít hơn thì là lỗi mức Cao nếu là icon, hình hoặc màu, và mức Vừa nếu chỉ là font của chữ. Icon được so riêng cả nét vẽ lẫn màu, vì icon chỉ chiếm vài phần trăm của nút. Phần tử nằm bên trong được tính riêng. Hai mức 95% này và mức lệch cho phép đều chỉnh được trong **Cài đặt**.
- **Màn hình PASS vẫn có thể còn lỗi Vừa và Thấp**, ví dụ khác font hoặc lệch vài dp. Hãy xem hết danh sách khác biệt trước khi Verify.
- **FAIL**: UI khác thiết kế.
- **ERROR**: không so được (build, device, sai kích thước). Sửa nguyên nhân rồi chạy lại.

### Để kết quả chính xác hơn

- **Ảnh Figma không nhỏ hơn màn hình device.** Ảnh nhỏ thì icon gần giống nhau và viền mỏng trông như nhau. Trang **Thiết kế** có cảnh báo, bấm sync lại để lấy ảnh rõ hơn.
- **Dùng cùng một font trong Figma và app.** Khác font thì hầu hết các chữ đều bị báo khác chiều rộng.
- **Mỗi layer `#tag` trong Figma cần cùng `testTag` trong app.** Thiếu `testTag` thì phần tử không đo được: nút có chữ bị báo chưa gắn testTag, icon bị báo không có.
- **Lệch từ 2 dp trở xuống không bị báo.** Mức này đổi được trong **Cài đặt**.

### Verify

PASS chưa phải là xong. Một screen thành **VERIFIED** qua hai bước:

1. **Công cụ kiểm tra lần cuối.** Vào **Chạy so sánh**, đánh dấu **Verify** rồi chạy. Trong terminal thì dùng `ui-match verify`, không có device thì `ui-match verify --robolectric`. Bước này
   build sạch, chạy lại các screen, kiểm tra không ai sửa test được sinh, ngưỡng hay vùng che, chạy các test có sẵn
   của app, và kiểm tra mỗi case hành vi đã duyệt đều có test đạt. Nó lâu hơn một lần chạy thường.
2. **Người duyệt.** Mở report của lần chạy đó, mở screen, so hai ảnh, nhập tên rồi bấm **Verify screen này**.

   ![Nút Verify](images/verify.vi.png)

Nút này chỉ hiện trong report của lần chạy Verify đã đạt. Không thấy nút thì trang có ghi lý do.
Tên người duyệt, build của device và version thiết kế được lưu lại. Khi designer đổi frame và bạn sync lại, screen
chuyển thành **CHANGED** và cần kiểm tra lại.

### Một máy test dùng chung

UI Match và device ở một PC, những người khác mở web app bằng trình duyệt.

1. Trên máy test, chạy `ui-match serve`. Lệnh in ra địa chỉ cho máy khác, ví dụ `http://192.168.1.20:8000`.
2. Ở trang **Device**, mở **Nối device qua mạng** và nhập địa chỉ của device, ví dụ `192.168.1.50:5555`. Việc này giống `adb connect`.
3. Trên máy khác trong cùng mạng, mở địa chỉ ở bước 1.

Khi Windows hỏi có cho Python dùng mạng không, hãy cho phép, cả với mạng Public. Nếu Windows không hỏi nữa: mở **Windows Security**,
**Firewall & network protection**, **Allow an app through firewall**, rồi đánh dấu cả hai cột ở dòng Python. Nếu không, máy khác không mở được trang.

**Chạy trong container hoặc pod**: mở cổng ra ngoài (`docker run -p 8000:8000 …`, hoặc Service) rồi chạy `ui-match serve --port 8000`. Mở bằng tên hay địa chỉ nào cũng
được, kể cả qua proxy hoặc Ingress, miễn là proxy cho WebSocket đi qua. Container cần có `adb` và nối được tới device, ví dụ `adb connect 192.168.1.50:5555`.
Trang quay mãi không ra nghĩa là chưa mở cổng. Địa chỉ mà `serve` in ra là địa chỉ bên trong container.

Web app không có mật khẩu. Ai trong mạng cũng điều khiển được device, chạy test và duyệt kết quả. Muốn chỉ máy đó mở được thì chạy `ui-match serve --local`.

## 2. Dùng agent để implement (full workflow)

Skill `figma-to-compose` để agent làm trọn từ link Figma đến report: đọc Figma, viết test, implement UI, chạy test ngay trên máy,
rồi sửa chỗ lệch, tối đa 3 vòng.

![Workflow](images/workflow.vi.svg)

Cài một lần cho mỗi repo: `ui-match install-skill` ([lệnh cho từng agent](../README.vi.md#luồng-đầy-đủ-với-repo-và-skill)). Sau đó nhắn agent:

> Use the figma-to-compose skill. Build this screen from Figma: LINK_FRAME. The + button raises the temperature by 0.5 degrees, up to 30.

Hãy nói rõ bấm nút thì xảy ra gì, vì Figma không cho biết điều đó. Bạn có thể nhắn bằng tiếng Việt.

Bạn làm hai việc:

1. **Duyệt test case một lần.** Agent xuất ảnh màn hình và icon từ Figma, viết case hành vi, rồi chạy `ui-match review`: lệnh này tự mở web app ở trang **Test case** và chờ. Bạn duyệt, ghi góp ý hoặc bỏ màn hình thừa. Có góp ý thì agent sửa và hỏi lại. Duyệt xong thì agent tự viết test, implement và chạy, bạn không phải nhắn gì. Nếu bạn duyệt trễ quá khoảng 30 phút, agent dừng: nhắn "continue" sau khi duyệt.
2. **Duyệt ở cuối.** Có device thì cắm vào. Agent chạy `ui-match verify`, không có device thì `ui-match verify --robolectric`. Bạn mở report và bấm **Verify** như phần trên. Agent không làm thay được bước này.

Muốn agent chỉ kiểm tra màn hình đã có, không sửa code:

> Use the figma-to-compose skill to check the screen climate_default against Figma. Do not change code.

## 3. Khi design trong Figma thay đổi

> Use the figma-sync-design skill. The design in Figma has changed.

Agent chạy `ui-match updates`, so Figma với bản đang dùng, rồi chỉ làm phần cần làm:

| Kết quả | Việc cần làm |
|---|---|
| Không đổi, hoặc chỉ có node id mới | Không sửa code |
| Có element thêm, bỏ hoặc đổi chữ | Sửa test và UI |
| Đổi kích thước, vị trí, màu, icon hoặc ảnh | Sửa UI |
| Frame mới | Viết test và implement |
| Frame không còn | Bạn quyết định |

Bạn cũng xem được ở trang **Thiết kế**, nút **Kiểm tra Figma**. Nếu token có thêm quyền `file_metadata:read`, UI Match hỏi version của file trước.
Version không đổi thì dừng luôn, không tốn lượt đọc file nào.

UI Match không dựa vào node id: designer copy hoặc vẽ lại màn hình thì id đổi dù nội dung như cũ, còn sửa trực tiếp thì id có thể giữ nguyên.

## 4. Xuất icon và ảnh từ Figma

> Use the figma-export-assets skill for the screen climate_default.

`ui-match assets --screen climate_default` tìm icon và ảnh của các element rồi xuất vào `ui-match/assets/`: icon thành SVG và Android vector drawable,
ảnh thành PNG. Icon dùng ở nhiều màn hình chỉ xuất một lần. Icon có gradient hoặc mask chỉ có SVG, vì vector drawable của UI Match không hỗ trợ.

**Popup, nút, widget (không phải cả màn hình):** đưa link tổng, agent tự tìm popup. Muốn lấy đúng một phần, trong Figma chọn nó, bấm chuột phải,
**Copy/Paste as**, **Copy link to selection**, rồi nhắn agent:

> Use the figma-to-compose skill. Take only this popup: LINK.

UI Match lưu ảnh và số đo riêng của phần đó trong `ui-match/specs/`, và chỉ chụp, so sánh composable đó.

## Khi gặp lỗi

| Thấy gì | Làm gì |
|---|---|
| Không biết đang thiếu gì | `ui-match doctor` liệt kê: token, Java, repo, và device (chỉ cần khi kiểm tra trên device) |
| Màn hình trực tiếp không lên | Đọc lý do trên trang. Nếu device mất kết nối, chạy `adb devices` trên PC đang chạy UI Match |
| ERROR sai kích thước | Device phải có kích thước dp bằng frame |
| Verify FAIL vì file bị đổi | Khôi phục file từ Git. Nếu thay đổi là đúng thì xác nhận ở trang **Pipeline** hoặc **Ghép thành phần** |
| Verify FAIL vì case chưa duyệt hoặc chưa có test | Duyệt ở trang **Test case**, hoặc nhắn agent viết test cho case đó |
| Verify FAIL vì test có sẵn bị lỗi | Sửa app hoặc test, rồi chạy Verify lại |
| Đồng hồ, bản đồ luôn bị báo khác | Vẽ vùng che ở trang **Ghép thành phần** |
