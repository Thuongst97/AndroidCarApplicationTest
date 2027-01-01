# UI Match trong kho mã này

UI Match so giao diện trên thiết bị với thiết kế Figma. Thư mục này dùng để cài UI Match lên máy của bạn. [English](README.md)

## Cài đặt

1. Đặt thư mục `ui-match` này vào gốc kho mã của ứng dụng Android, cạnh tệp `settings.gradle`.
2. Chạy setup:
   - Windows: bấm đúp `ui-match\setup.bat`
   - macOS, Linux: `sh ui-match/setup.sh`

Setup cài UI Match vào một môi trường riêng, hỏi token Figma, kiểm tra `adb` và Java, thêm kỹ năng cho GitHub Copilot
(`.github/skills/`) và các trợ lý khác của kho mã, rồi mở ứng dụng web.
Trang đầu tiên là khung trò chuyện: dán liên kết Figma, trợ lý làm phần còn lại. Để trợ lý viết được kiểm thử thì điền tệp `internal_llm.py`, xem [CUSTOM_LLM.md](CUSTOM_LLM.md). Máy cần có Python 3.11 trở lên, JDK và Android SDK.

Commit thư mục này và thư mục kỹ năng. Đồng nghiệp chỉ cần chạy setup một lần trên mỗi máy.

## Hằng ngày

| | Windows | macOS, Linux |
|---|---|---|
| Mở ứng dụng web | bấm đúp `ui-match\ui-match.bat` | `sh ui-match/ui-match.sh` |
| Chỉ cho máy này mở | `ui-match\ui-match.bat serve --local` | `sh ui-match/ui-match.sh serve --local` |
| Các lệnh khác | `ui-match\ui-match.bat --help` | `sh ui-match/ui-match.sh --help` |

**Cập nhật:** thay tệp `.whl` trong thư mục này, xóa tệp cũ, rồi chạy lại setup.

**Máy không vào được PyPI:** dùng bộ cài được tạo với `--offline`. Bộ đó có thêm thư mục `wheels`, nên setup không cần mạng.
Bộ này nặng khoảng 180 MB, nên gửi dạng tệp và đừng commit thư mục `wheels`.
