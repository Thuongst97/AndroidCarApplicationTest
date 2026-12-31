"""python -m AgentRobot, for computers where the command agent-robot is not in PATH."""
import sys

from .cli import main

sys.exit(main())
