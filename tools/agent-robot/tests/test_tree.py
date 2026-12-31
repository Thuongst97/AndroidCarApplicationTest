import pytest

from AgentRobot.device import DeviceError
from AgentRobot.device.tree import AdbTree, AutoTree


class Shell:
    def __init__(self, *answers):
        self.answers, self.commands = list(answers), []

    def shell(self, command):
        self.commands.append("--windows" in command)
        return self.answers.pop(0)


def test_old_android_without_windows_option():
    shell = Shell("Unknown option", "junk <hierarchy/>", "<hierarchy/>")
    tree = AdbTree(shell)
    assert tree.xml() == "<hierarchy/>" and tree.xml() == "<hierarchy/>"
    assert shell.commands == [True, False, False]


def test_animation_does_not_switch_the_windows_option_off():
    shell = Shell("ERROR: could not get idle state.", "ERROR: could not get idle state.", "<displays/>")
    tree = AdbTree(shell)
    with pytest.raises(DeviceError, match="stop moving"):
        tree.xml()
    assert tree.xml() == "<displays/>" and shell.commands[-1]


def test_auto_prefers_appium_and_falls_back_to_adb(monkeypatch):
    class Broken:
        name = "uiautomator2"

        def __init__(self, device): pass

        def xml(self):
            raise DeviceError("not allowed")

    class Driver:
        page_source = "<from-appium/>"

    monkeypatch.setattr("AgentRobot.device.tree.UiAutomator2Tree", Broken)
    monkeypatch.setattr("AgentRobot.device.tree.appium_driver", lambda: None)
    tree = AutoTree(Shell("<from-adb/>"))
    assert (tree.xml(), tree.name) == ("<from-adb/>", "adb")
    monkeypatch.setattr("AgentRobot.device.tree.appium_driver", Driver)
    assert (tree.xml(), tree.name) == ("<from-appium/>", "appium")
