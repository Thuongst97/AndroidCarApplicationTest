import pytest
from fakes import FakeApp, Script

from AgentRobot.agent import Agent, AgentError, Settings


def agent(app, *answers, images=True, **settings):
    llm = Script(*answers, images=images)
    return Agent(llm, app, app, Settings(settle=0, **settings)), llm


def passed(**more):
    return "finish", {"status": "passed", "reason": "ok", **more}


def test_same_prompt_on_two_layouts():
    for layout, plus in (("a", 2), ("b", 1)):
        app = FakeApp(layout=layout)
        a, llm = agent(app, ("tap", {"element": 2}), ("tap", {"element": plus}), passed(seen=["21.5°"]))
        assert a.run("raise the temperature").status == "passed"
        assert app.temp == 21.5
        # The change stays in the conversation, also when the old screen is gone.
        assert any('No longer on the screen: "21.0°"' in text for _, text, _ in llm.asked[-1][0])


def test_invented_proof_is_sent_back():
    a, llm = agent(FakeApp(broken=True), ("tap", {"element": 2}), ("tap", {"element": 2}), passed(seen=["21.5°"]),
                   ("finish", {"status": "failed", "reason": "stays at 21.0"}))
    result = a.run("raise the temperature")
    assert result.status == "failed" and result.steps == 4
    assert "were not on any screen" in llm.asked[-1][0][-1][1]


def test_passed_needs_proof_and_an_action():
    a, llm = agent(FakeApp(), passed(seen=["Climate"]), passed(), passed(seen=["Climate"]))
    assert a.run("look").status == "passed"
    assert "not done anything" in llm.asked[1][0][-1][1]
    assert "Give the proof" in llm.asked[2][0][-1][1]


def test_picture_is_no_proof_for_a_model_without_eyes():
    a, _ = agent(FakeApp(), passed(seen_in_picture="blue"), passed(seen=["Media"]), images=False)
    assert a.run("x", "verify").steps == 2


def test_verify_get_and_find_cannot_change_the_app():
    for mode in ("verify", "get", "find"):
        app = FakeApp()
        a, llm = agent(app, ("tap", {"element": 1}), ("finish", {"status": "blocked", "reason": "no"}))
        a.run("x", mode)
        assert app.done == []
        assert llm.asked[0][1] == ["scroll", "wait", "finish"]


def test_get_and_find():
    app = FakeApp()
    app.page = "climate"
    assert agent(app, passed(value="21.0", seen=["21.0°"]))[0].run("temperature", "get").value == "21.0"
    assert agent(app, passed(element=2))[0].run("plus", "find").element.center == (250, 250)


def test_find_by_position_uses_model_coordinates():
    a, _ = agent(FakeApp(), passed(x=500, y=1000), coordinates="1000")
    assert a.run("dial", "find").element.center == (400, 479)


def test_only_the_newest_picture_and_two_screens_are_sent():
    a, llm = agent(FakeApp(), *[("wait", {"seconds": i}) for i in (0, 0.01, 0.02, 0.03)], ("finish", {"status": "blocked", "reason": ""}))
    a.run("the task")
    messages = llm.asked[-1][0]
    assert sum(images for *_, images in messages) == 1 and messages[-1][2] == 1
    assert sum("Screen 800" in text for _, text, _ in messages) == 2
    assert "Task: the task" in messages[1][1]


def test_limits():
    a, _ = agent(FakeApp(), *[("wait", {"seconds": 0})] * 5)
    result = a.run("x", max_steps=3)
    assert (result.status, result.steps) == ("blocked", 3)
    with pytest.raises(AgentError):
        agent(FakeApp(), "hello", ("nothing", {}), ("tap", {"element": 99}))[0].run("x")
    with pytest.raises(ValueError):
        agent(FakeApp())[0].run("  ")


def test_repeating_without_effect_gives_a_hint():
    a, llm = agent(FakeApp(), *[("tap", {"element": 1})] * 3, ("finish", {"status": "blocked", "reason": ""}))
    a.run("x")
    assert any("Try another way" in text for _, text, _ in llm.asked[-1][0])


def test_adb_shell_only_reads():
    for command in ("rm -r /sdcard", "getprop; reboot", "getprop | sh", "getprop $(reboot)", "getprop\nreboot", "getpropx"):
        app = FakeApp()
        agent(app, ("adb_shell", {"command": command}), ("finish", {"status": "blocked", "reason": ""}))[0].run("x")
        assert app.done == [], command
    app = FakeApp()
    agent(app, ("adb_shell", {"command": "adb shell getprop ro.build.id"}), ("finish", {"status": "blocked", "reason": ""}))[0].run("x")
    assert app.done == [("shell", "getprop ro.build.id")]


def test_find_wants_number_and_name_of_the_same_element():
    a, llm = agent(FakeApp(), passed(element=1, name="Climate"), passed(element=2, name="Climate"))
    assert a.run("the Climate app", "find").element.label == "Climate"
    assert 'Element 1 is Button "Media", not "Climate"' in llm.asked[1][0][-1][1]
    # A description in the words of the model does not point to another element.
    assert agent(FakeApp(), passed(element=1, name="music symbol"))[0].run("music", "find").steps == 1


def test_every_prompt_is_complete():
    for mode in ("do", "verify", "get", "find"):
        a, llm = agent(FakeApp(), ("finish", {"status": "blocked", "reason": ""}), instructions="It is a car.")
        a.run("x", mode)
        system = llm.asked[0][0][0][1]
        assert "{" not in system and "It is a car." in system
        assert ("tap_xy" in system) == (mode == "do")


def test_a_model_that_goes_in_circles_is_stopped():
    a, _ = agent(FakeApp(), *[("scroll", {"direction": "down"})] * 9)
    result = a.run("the delete button of Profile9", "find")
    assert (result.status, result.steps) == ("blocked", 4) and "without an effect" in result.reason
