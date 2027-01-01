# Third-party software

UI Match uses only free, open source software, with one exception that is off until you connect it: GitHub Copilot, see below. Checked on 2026-12-28 with the versions that pip installs on Linux.

| Part | Used for | License |
|---|---|---|
| OpenCV (`opencv-python-headless`) | resizing, blur, shapes in images | Apache-2.0; its wheel holds FFmpeg (LGPL-2.1+) |
| scikit-image, NumPy, SciPy | colour difference, SSIM | BSD-3-Clause |
| Pillow | reading and writing images | MIT-CMU |
| FastAPI, SQLModel, SQLAlchemy, Pydantic, PyYAML, keyring | web app, database, settings | MIT |
| Starlette, Uvicorn, Jinja2, HTTPX, websockets | web app | BSD-3-Clause |
| python-multipart | uploads | Apache-2.0 |
| aiortc, PyAV (`av`) | live screen of the device | BSD-3-Clause; see below |
| scrcpy server (in `ui_match/vendor`) | live screen of the device | Apache-2.0 |
| Copilot SDK (`microsoft-copilot-sdk`) | GitHub Copilot as the LLM | MIT; see below |
| htmx (in `ui_match/static`) | web app | 0BSD |
| Be Vietnam Pro, IBM Plex Mono (in `ui_match/static/fonts`) | web app | SIL OFL 1.1 |

The packages that these install are under the same kinds of licenses, or MPL-2.0 (certifi), PSF-2.0 (typing-extensions) and ISC (dnspython).

**PyAV:** its ready-made wheel also holds FFmpeg (LGPL) and the video encoders x264 and x265 (GPL-2.0+). UI Match does not
use these encoders: the device encodes the video. The normal kit does not contain PyAV, pip gets it from PyPI on each computer. A kit
made with `--offline` does contain it, so ask your legal team before you give such a kit to anyone outside the company.

**GitHub Copilot:** the SDK is open source, but the Copilot runtime that it downloads is software of GitHub under GitHub's own terms. It is
not in the kit and is downloaded only when somebody connects GitHub Copilot.

Check the license before you add a library.
