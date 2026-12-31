# agent-robot

Thư viện Robot Framework để test app Android bằng prompt. Một AI agent đọc màn hình, tìm thứ bạn mô tả, bấm vào và kiểm tra kết quả.

Dùng cho những chỗ Appium không ổn định, ví dụ item chỉ có xpath và xpath đó đổi theo từng bản build. Thư viện chạy chung được với test AppiumLibrary đang có.

[English](README.md) · [Nối với LLM của công ty](docs/CUSTOM_LLM.md) (tiếng Anh)

```robot
*** Settings ***
Library    AgentRobot

*** Test Cases ***
Tăng nhiệt độ
    Agent Do    Trên home screen, tìm app Climate và mở lên.
    ...         Sau đó bấm nút tăng nhiệt độ ghế lái một lần.
    ...         Nhiệt độ ghế lái phải cao hơn lúc trước.
```

## Bắt đầu

Cần Python 3.11 trở lên và `adb`. Cài vào đúng Python đang chạy test Robot của bạn:

- Từ bản release (thư mục `release/agent-robot`, hoặc `agent-robot-….zip`): bấm đúp `setup.bat` trên Windows, hoặc `sh setup.sh` trên macOS và Linux. Nếu test chạy trong virtual environment, chỉ ra Python của nó: `setup.bat C:\path\to\venv\Scripts\python.exe`.
- Từ source, ở thư mục gốc của repo: `pip install ./tools/agent-robot`

Sau đó, trong thư mục chứa test của bạn:

1. `agent-robot init` tạo `agent-robot.yaml`, `company_llm.py` và `climate.robot`.
2. Khai báo LLM trong `agent-robot.yaml`. Nếu LLM có API riêng, xem [Nối với LLM của công ty](docs/CUSTOM_LLM.md).
3. `agent-robot doctor` kiểm tra thiết bị và LLM, và báo chỗ nào sai.
4. `robot --outputdir results climate.robot`

`log.html` có từng bước: agent thấy gì, làm gì và vì sao.

## Keyword

| Keyword | Tác dụng |
|---|---|
| `Agent Do    <việc>` | Làm cả việc và kiểm tra kết quả mà prompt yêu cầu |
| `Agent Click    <item>` | Tìm một item và bấm. Thay cho lệnh click bằng xpath không ổn định |
| `Agent Find    <item>` | Tìm một item, trả về `x`, `y`, `bounds`, `text`, `id`, … và không bấm |
| `Agent Verify    <câu mô tả>` | Fail nếu câu mô tả không đúng với màn hình. Ở đây agent không được bấm |
| `Agent Get    <câu hỏi>` | Trả về một giá trị trên màn hình để Robot Framework so sánh |
| `Open App    <package>`, `Press Device Key    home` | Đưa máy về trạng thái ban đầu, không dùng AI |

Test fail với `FAILED:` khi app sai, và với `BLOCKED:` khi agent không test được, ví dụ không tìm thấy item.

Nên dùng cái nào: với giá trị chính xác, để agent đọc và để Robot Framework so sánh (`Agent Get` và `Should Be Equal`). Một `Agent Click` gọi LLM ít hơn `Agent Do` và dễ lặp lại hơn.

### Trong hệ thống test Robot của bạn

1. Giải nén bản release và chạy setup với Python của hệ thống đó, hoặc thêm gói vào bước cài đặt của hệ thống: `pip install agent-robot/agent_robot-<version>-py3-none-any.whl`.
2. Đặt `agent-robot.yaml` (và `company_llm.py` nếu dùng) cạnh các suite, hoặc để ở bất kỳ đâu và cho biến môi trường `AGENT_ROBOT_CONFIG` trỏ tới file đó. Key lấy từ biến môi trường.
3. Thêm `Library    AgentRobot` vào suite hoặc file resource dùng chung. Runner và lệnh `robot` giữ nguyên. Ảnh chụp nằm trong thư mục output, cạnh `log.html`.

### Nhiều item giống nhau

Nói rõ item nằm ở hàng nào hoặc vị trí nào: `Agent Click    nút xoá của Profile2`, hoặc `nút xoá thứ ba từ trên xuống`. Agent được cho biết chữ nằm cạnh mỗi icon và thứ tự của nó trong cột, còn một ảnh thứ hai phóng to từng icon không có tên. Khi chỉ ảnh mới cho biết điều này (không có id, chữ hay mô tả) thì LLM phải xem được ảnh.

## Trong test Appium đang có

Chỉ thay dòng không ổn định:

```robot
Open Application    http://127.0.0.1:4723    platformName=Android    automationName=UiAutomator2
Click Element       id=com.car:id/open_menu
Agent Click         icon sưởi ghế của ghế lái
Element Should Be Visible    id=com.car:id/seat_level
```

Android chỉ cho một kết nối UI Automator tại một thời điểm. Với `tree: auto`, agent đọc device tree từ phiên Appium đang mở nên hai bên chạy chung được. Thao tác bấm và chụp màn hình đi qua adb. Phiên Appium và `agent-robot.yaml` phải dùng cùng một thiết bị. Nếu đã cài uiautomator2, hãy mở phiên Appium trước keyword agent đầu tiên của test.

## Cách hoạt động

1. Chụp màn hình và lấy device tree. Mỗi phần tử hữu ích có một số, số đó cũng được vẽ trên ảnh.
2. LLM nhận việc cần làm, danh sách và ảnh, rồi trả lời bằng một lệnh gọi tool, ví dụ `tap(element=12)`.
3. Tool chạy, agent nhìn lại màn hình và báo cho LLM biết có gì thay đổi.
4. LLM kết thúc bằng `finish`. Bằng chứng phải là chữ thật sự có trong device tree, nếu không thì câu trả lời bị trả lại.

Các tool: `tap`, `tap_xy`, `long_press`, `swipe`, `scroll`, `type_text`, `press_key`, `wait`, `list_apps`, `open_app`, `adb_shell`. Trong `Agent Click`, `Find`, `Verify` và `Get`, LLM chỉ có `scroll` và `wait`.

`adb_shell` chỉ cho các lệnh đọc như `getprop` và `dumpsys`. `agent.adb_allow` thay danh sách đó, `["*"]` cho phép tất cả, `[]` bỏ tool này.

| Thư mục | Nội dung |
|---|---|
| `AgentRobot/llm` | LLM. Phần duy nhất cần đổi khi dùng LLM khác |
| `AgentRobot/prompts` | Các quy tắc cho agent |
| `AgentRobot/tools.py` | Các tool mà LLM gọi được |
| `AgentRobot/device` | adb, device tree, chụp màn hình |
| `AgentRobot/agent.py`, `library.py`, `cli.py` | Vòng lặp, keyword Robot, dòng lệnh |
| `demo-app` (chỉ có trong repo) | App climate nhỏ có ba bản build để thử agent: hai layout khác nhau và một bản có bug |

## Cài đặt

`agent-robot.yaml` được tìm trong thư mục hiện tại và các thư mục phía trên, hoặc chỉ định: `Library    AgentRobot    config=${CURDIR}/agent-robot.yaml    serial=emulator-5554`. `${NAME}` trong file là biến môi trường.

| Cài đặt | Ý nghĩa |
|---|---|
| `device.serial` | Chỉ cần khi nối nhiều thiết bị |
| `device.display`, `device.screenshot_display` | Màn hình khác của xe. `adb shell dumpsys SurfaceFlinger --display-id` liệt kê số dùng cho ảnh chụp |
| `device.tree` | `auto`: Appium khi có phiên đang mở, nếu không thì uiautomator2 khi đã cài, nếu không thì adb |
| `agent.max_steps`, `agent.timeout` | Giới hạn cho một keyword. Cũng dùng được làm tham số: `Agent Do    …    max_steps=40` |
| `agent.settle` | Số giây chờ sau mỗi thao tác |
| `agent.max_side`, `agent.coordinates` | Kích thước ảnh, và cách LLM tính toạ độ (`image` hoặc `"1000"`) |
| `agent.instructions` | Những điều một tester mới cần biết về app. Được thêm vào mọi prompt |

`pip install uiautomator2` cho device tree nhanh hơn, chạy được cả khi màn hình đang có animation, và gõ được tiếng Việt. Gói này cài một chương trình phụ lên thiết bị. `AGENT_ROBOT_ADB` dành cho máy mà adb có tên khác.

Thử một prompt không cần Robot Framework:

```
agent-robot screen --save screen.jpg
agent-robot do "Mở Climate và tăng nhiệt độ ghế lái"
agent-robot find "nút cộng của ghế lái"
```

## Cần biết

- Ảnh chụp và chữ trên màn hình được gửi tới LLM mà bạn khai báo.
- LLM có thể sai. Bước kiểm tra bằng chứng chặn được chữ bịa ra, không chặn được mọi kết luận sai. Với giá trị chính xác, dùng `Agent Get` và `Should Be Equal`.
- Khi không gửi ảnh (`images: false`), agent không đánh giá được màu hay icon không có chữ.

## Test của thư viện

```
pip install -e "./tools/agent-robot[test]"
cd tools/agent-robot && pytest
```

## Tạo bản release

```
python tools/agent-robot/release/make_release.py
```

Lệnh này chạy test, đóng gói, cài gói vào một môi trường trống và chạy thử ở đó, rồi mới ghi `release/agent-robot` và `release-zip/agent-robot-<version>.zip`. Commit thư mục `release/agent-robot`.

Trước mỗi bản mới, tăng `__version__` trong `AgentRobot/__init__.py` và ghi thay đổi vào `CHANGELOG.md`. Tool sẽ dừng nếu bạn quên, vì pip không cài lại gói đã đổi mà vẫn giữ số version cũ.

Với máy không vào được PyPI, thêm mọi thư viện vào file zip: `--offline --platform win_amd64 --python 3.13`. Platform và version Python phải đúng với máy sẽ cài. Nếu bỏ hai tham số này, gói dành cho máy giống máy của bạn.
