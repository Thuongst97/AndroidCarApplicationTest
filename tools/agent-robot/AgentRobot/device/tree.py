"""Where the device tree comes from.

Android allows one UI Automator connection at a time. While an Appium session is open,
`uiautomator dump` breaks it, so the tree then comes from that Appium session.
"""
from __future__ import annotations


from .adb import AdbDevice, DeviceError

DUMP_FILE = "/data/local/tmp/agent-robot.xml"


class AdbTree:
    name = "adb"

    def __init__(self, device: AdbDevice):
        self.device = device
        self.windows = " --windows"

    def xml(self) -> str:
        out = self._dump()
        if "<" not in out and self.windows:
            # Android 10 and older have no --windows. An animation fails with both.
            self.windows, with_windows = "", self.windows
            out = self._dump()
            if "<" not in out:
                self.windows = with_windows
        if "<" not in out:
            reason = "the screen does not stop moving" if "idle" in out else out.strip()[:200] or "no answer"
            raise DeviceError(f"uiautomator gave no device tree: {reason}")
        return out[out.index("<"):]

    def _dump(self) -> str:
        return self.device.shell(f"rm -f {DUMP_FILE}; uiautomator dump{self.windows} {DUMP_FILE} >/dev/null 2>{DUMP_FILE}.err; "
                                 f"cat {DUMP_FILE} 2>/dev/null || cat {DUMP_FILE}.err")

    def type_text(self, text: str) -> None:
        self.device.type_text(text)


class UiAutomator2Tree:
    name = "uiautomator2"

    def __init__(self, device: AdbDevice):
        try:
            import uiautomator2
        except ImportError:
            raise DeviceError('tree: uiautomator2 needs `pip install "agent-robot[uiautomator2]"`') from None
        self.device = device
        self.u2 = uiautomator2.connect(device.serial)

    def xml(self) -> str:
        try:
            return self.u2.dump_hierarchy()
        except Exception as e:  # the library has many error types
            raise DeviceError(f"uiautomator2 gave no device tree: {e}") from e

    def type_text(self, text: str) -> None:
        if text.isascii():
            self.device.type_text(text)
        else:
            self.u2.send_keys(text)


class AppiumTree:
    """driver: an Appium WebDriver, or None to use the open session of AppiumLibrary."""
    name = "appium"

    def __init__(self, device: AdbDevice, driver=None):
        self.device = device
        self._driver = driver

    @property
    def driver(self):
        driver = self._driver or appium_driver()
        if driver is None:
            raise DeviceError("tree: appium needs an open AppiumLibrary session (Open Application)")
        return driver

    def xml(self) -> str:
        try:
            return self.driver.page_source
        except DeviceError:
            raise
        except Exception as e:
            raise DeviceError(f"Appium gave no device tree: {e}") from e

    def type_text(self, text: str) -> None:
        if text.isascii():
            self.device.type_text(text)
        else:
            self.driver.execute_script("mobile: type", {"text": text})


def appium_driver():
    """The open AppiumLibrary session of the running Robot test, if there is one."""
    try:
        from robot.libraries.BuiltIn import BuiltIn
        libraries = BuiltIn().get_library_instance(all=True)
    except Exception:  # not in a Robot run
        return None
    for library in libraries.values():
        current = getattr(library, "_current_application", None)
        if callable(current):
            try:
                return current()
            except Exception:  # no application is open
                return None
    return None


def create_tree_source(kind: str, device: AdbDevice):
    if kind == "adb":
        return AdbTree(device)
    if kind == "uiautomator2":
        return UiAutomator2Tree(device)
    if kind == "appium":
        return AppiumTree(device)
    if kind == "auto":
        return AutoTree(device)
    raise ValueError(f'device.tree must be auto, adb, uiautomator2 or appium, not "{kind}"')


class AutoTree:
    """Appium while a session is open, otherwise uiautomator2 when installed, otherwise adb."""

    def __init__(self, device: AdbDevice):
        self.device = device
        self.appium = AppiumTree(device)
        self.other = None

    @property
    def current(self):
        if appium_driver() is not None:
            return self.appium
        if self.other is None:
            try:
                self.other = UiAutomator2Tree(self.device)
            except DeviceError:
                self.other = AdbTree(self.device)
        return self.other

    @property
    def name(self) -> str:
        return self.current.name

    def xml(self) -> str:
        current = self.current
        try:
            return current.xml()
        except DeviceError:
            if current.name != "uiautomator2":
                raise
        # For example a device that does not allow the helper of uiautomator2.
        self.other = AdbTree(self.device)
        return self.other.xml()

    def type_text(self, text: str) -> None:
        self.current.type_text(text)
