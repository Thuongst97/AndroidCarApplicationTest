"""Parser for the raw output of `am instrument -r` (same rules as ATR's InstrumentationParser.kt).

The output is a sequence of status blocks::

    INSTRUMENTATION_STATUS: class=com.app.FooTest
    INSTRUMENTATION_STATUS: test=bar
    INSTRUMENTATION_STATUS: stack=java.lang.AssertionError: ...   <- values may span lines
        at com.app.FooTest.bar(FooTest.kt:12)
    INSTRUMENTATION_STATUS_CODE: -2
    ...
    INSTRUMENTATION_RESULT: stream=...
    INSTRUMENTATION_CODE: -1
"""
from __future__ import annotations

from dataclasses import dataclass, field

CODE_START = 1
CODE_OK = 0
CODE_ERROR = -1
CODE_FAILURE = -2
CODE_IGNORED = -3
CODE_ASSUMPTION = -4

PASS, FAIL, SKIP, ERROR = "PASS", "FAIL", "SKIP", "ERROR"


@dataclass(frozen=True, order=True)
class TestId:
    class_name: str
    method: str

    @property
    def full_name(self) -> str:
        return f"{self.class_name}#{self.method}"

    @property
    def simple_class_name(self) -> str:
        return self.class_name.rsplit(".", 1)[-1]

    @staticmethod
    def parse(text: str) -> "TestId":
        if "#" not in text:
            raise ValueError(f"Expected 'pkg.Class#method', got '{text}'")
        cls, method = text.split("#", 1)
        return TestId(cls.strip(), method.strip())


@dataclass
class StatusBlock:
    code: int
    values: dict

    @property
    def class_name(self):
        return self.values.get("class")

    @property
    def test(self):
        return self.values.get("test")


@dataclass
class Output:
    blocks: list = field(default_factory=list)
    result: dict = field(default_factory=dict)
    code: int | None = None
    failure: str | None = None


@dataclass
class Outcome:
    status: str
    message: str | None = None
    stack_trace: str | None = None


def _key_value(s: str):
    i = s.find("=")
    return (s, "") if i < 0 else (s[:i], s[i + 1:])


def _to_int(s: str, default=None):
    try:
        return int(s.strip())
    except ValueError:
        return default


def parse(text: str) -> Output:
    out = Output()
    current: dict = {}
    active = current
    last_key = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("INSTRUMENTATION_STATUS: "):
            k, v = _key_value(line[len("INSTRUMENTATION_STATUS: "):])
            current[k] = v
            active, last_key = current, k
        elif line.startswith("INSTRUMENTATION_STATUS_CODE: "):
            out.blocks.append(StatusBlock(_to_int(line.split(": ", 1)[1], CODE_ERROR), dict(current)))
            current = {}
            active, last_key = current, None
        elif line.startswith("INSTRUMENTATION_RESULT: "):
            k, v = _key_value(line[len("INSTRUMENTATION_RESULT: "):])
            out.result[k] = v
            active, last_key = out.result, k
        elif line.startswith("INSTRUMENTATION_CODE: "):
            out.code = _to_int(line.split(": ", 1)[1])
            last_key = None
        elif line.startswith("INSTRUMENTATION_FAILED: "):
            out.failure = line[len("INSTRUMENTATION_FAILED: "):].strip()
            last_key = None
        elif last_key is not None:
            active[last_key] = active[last_key] + "\n" + line
    return out


def listed_tests(output: Output) -> list:
    """Tests reported by a `-e log true` (list-only) run, in order, without duplicates."""
    seen, tests = set(), []
    for b in output.blocks:
        if b.code == CODE_START and b.class_name and b.test:
            t = TestId(b.class_name, b.test)
            if t not in seen:
                seen.add(t)
                tests.append(t)
    return tests


def outcome_of(test: TestId, output: Output, timed_out: bool = False) -> Outcome:
    """Outcome of one test from a run that targeted only that test."""
    if timed_out:
        return Outcome(ERROR, "Timed out: test did not finish within the time limit")
    if output.failure:
        return Outcome(ERROR, f"Instrumentation failed: {output.failure}")
    end = None
    for b in output.blocks:
        if b.code != CODE_START and b.class_name == test.class_name and b.test == test.method:
            end = b
    if end is None:
        msg = ": ".join(x for x in (output.result.get("shortMsg"), output.result.get("longMsg")) if x)
        if not msg:
            started = any(b.code == CODE_START for b in output.blocks)
            msg = "Test did not report a result (process crashed?)" if started else "Test was not found or did not start"
        stream = (output.result.get("stream") or "").strip() or None
        return Outcome(ERROR, msg, stream)
    stack = (end.values.get("stack") or "").strip() or None
    status = {CODE_OK: PASS, CODE_FAILURE: FAIL, CODE_IGNORED: SKIP, CODE_ASSUMPTION: SKIP}.get(end.code, ERROR)
    if status == PASS:
        return Outcome(PASS)
    message = stack.splitlines()[0].strip() if stack else None
    return Outcome(status, message, stack)
