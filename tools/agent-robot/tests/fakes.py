"""A pretended climate app and a scripted model, so the tests need no device and no network."""
from PIL import Image

from AgentRobot.llm import LLM, Reply, ToolCall


class FakeApp:
    """Home with a Climate icon, then a screen with a temperature. broken: "+" does nothing."""
    name = "fake"
    serial = "fake"
    display = 0

    def __init__(self, broken=False, layout="a"):
        self.page, self.temp, self.broken, self.layout = "home", 21.0, broken, layout
        self.done = []

    def xml(self):
        if self.page == "home":
            body = node("Button", "Media", (0, 0, 200, 100), click=True) + node("Button", "Climate", (200, 0, 400, 100), click=True)
        elif self.layout == "a":
            body = (node("TextView", f"{self.temp}°", (100, 200, 200, 300))
                    + node("Button", "+", (200, 200, 300, 300), click=True, desc="Increase temperature"))
        else:
            body = (node("View", "", (600, 0, 700, 100), click=True, inner=node("TextView", "▲", (620, 10, 680, 90)))
                    + node("TextView", f"{self.temp}°", (600, 100, 700, 200)))
        return f'<hierarchy rotation="0"><node class="android.widget.FrameLayout" bounds="[0,0][800,480]" package="car">{body}</node></hierarchy>'

    def screenshot(self):
        return Image.new("RGB", (800, 480), "black")

    def tap(self, x, y):
        self.done.append(("tap", x, y))
        if self.page == "home" and 200 <= x < 400 and y < 100:
            self.page = "climate"
        elif self.page == "climate" and not self.broken:
            x1, y1 = (200, 200) if self.layout == "a" else (600, 0)
            if x1 <= x < x1 + 100 and y1 <= y < y1 + 100:
                self.temp += 0.5

    def swipe(self, *args):
        self.done.append(("swipe", *args))

    def key(self, name):
        self.done.append(("key", name))

    def shell(self, command, timeout=60):
        self.done.append(("shell", command))
        return "ok"

    def type_text(self, text):
        self.done.append(("type", text))


def node(cls, text, box, click=False, desc="", inner="", **more):
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in more.items())
    return (f'<node class="android.widget.{cls}" text="{text}" content-desc="{desc}" clickable="{str(click).lower()}" '
            f'bounds="[{box[0]},{box[1]}][{box[2]},{box[3]}]" package="car"{extra}>{inner}</node>')


class Script(LLM):
    """Gives the prepared answers in order and keeps what it was asked."""

    def __init__(self, *answers, images=True):
        self.answers, self.supports_images, self.asked = list(answers), images, []

    def chat(self, messages, tools):
        self.asked.append(([(m.role, m.text, len(m.images)) for m in messages], [t["name"] for t in tools]))
        answer = self.answers.pop(0)
        if isinstance(answer, str):
            return Reply(text=answer)
        name, args = answer
        return Reply(text="because", tool_calls=[ToolCall(name, args)], input_tokens=10, output_tokens=2)
