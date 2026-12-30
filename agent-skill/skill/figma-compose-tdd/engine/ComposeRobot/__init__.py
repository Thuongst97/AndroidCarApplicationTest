"""ComposeRobot: run Jetpack Compose UI tests through Robot Framework.

- Library:  ``Library    ComposeRobot    atr.yml`` gives `Run Compose Test` and friends.
- Parser:   ``robot --parser ComposeRobot.ComposeParser ...`` turns ``*.compose`` files into suites.
"""
from .library import ComposeRobot
from .parser import ComposeParser

__all__ = ["ComposeRobot", "ComposeParser"]
