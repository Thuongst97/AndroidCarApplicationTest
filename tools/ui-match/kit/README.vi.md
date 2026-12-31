# UI Match trong repo này

UI Match so UI trên device với thiết kế Figma. Thư mục này dùng để cài UI Match lên máy của bạn. [English](README.md)

## Cài đặt

1. Đặt thư mục `ui-match` này vào gốc repo của app Android, cạnh file `settings.gradle`.
2. Chạy setup:
   - Windows: bấm đúp `ui-match\setup.bat`
   - macOS, Linux: `sh ui-match/setup.sh`

Setup cài UI Match vào một môi trường riêng, hỏi token Figma, kiểm tra `adb` và Java, thêm skill cho GitHub Copilot
(`.github/skills/`) và các agent khác của repo, rồi mở web app.
Trang đầu tiên là khung chat: dán link Figma, agent làm phần còn lại. Để agent viết được code thì kết nối LLM, xem [CUSTOM_LLM.md](CUSTOM_LLM.md). Máy cần có Python 3.11 trở lên, JDK và Android SDK.

Commit thư mục này và thư mục skill. Đồng nghiệp chỉ cần chạy setup một lần trên mỗi máy.

## Hằng ngày

| | Windows | macOS, Linux |
|---|---|---|
| Mở web app | `ui-match\ui-match.bat serve` | `sh ui-match/ui-match.sh serve` |
| Chỉ cho máy này mở | thêm `--local` | thêm `--local` |
| Các lệnh khác | `ui-match\ui-match.bat --help` | `sh ui-match/ui-match.sh --help` |

**Cập nhật:** thay file `.whl` trong thư mục này, xóa file cũ, rồi chạy lại setup.

**Máy không vào được PyPI:** dùng bộ cài được tạo với `--offline`. Bộ đó có thêm thư mục `wheels`, nên setup không cần mạng.
Bộ này nặng khoảng 180 MB, nên gửi dạng file và đừng commit thư mục `wheels`.
