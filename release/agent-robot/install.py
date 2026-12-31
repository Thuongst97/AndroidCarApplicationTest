"""Installs the package next to this file into the Python that runs this script. Started by setup.bat and setup.sh."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    wheels = sorted(HERE.glob("agent_robot-*.whl"))
    if len(wheels) != 1:
        print(f"There must be exactly one agent_robot .whl file in {HERE}, not {len(wheels)}. Unpack the release again.")
        return 1
    print(f"Installing {wheels[0].name} into {sys.executable}", flush=True)
    command = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    if (HERE / "wheels").is_dir():  # an offline release brings all libraries
        command += ["--no-index", "--find-links", str(HERE / "wheels")]
    if subprocess.run([*command, str(wheels[0])]).returncode:
        print("\npip could not install it. Without access to PyPI, use a release that was made with --offline for "
              f"Python {sys.version_info[0]}.{sys.version_info[1]}. If the message is about an externally managed "
              "environment, create a virtual environment and give its Python to the setup.")
        return 1
    print("\nDone. Next, in the folder of your tests:\n"
          f'  "{sys.executable}" -m AgentRobot init      creates agent-robot.yaml, company_llm.py and an example\n'
          f'  "{sys.executable}" -m AgentRobot doctor    checks the device and the model')
    return 0


if __name__ == "__main__":
    sys.exit(main())
