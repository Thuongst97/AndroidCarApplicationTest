"""Connects the agent to the model of your company. Only `ask` has to be changed.

Use it in agent-robot.yaml. Everything next to `class` becomes an argument of __init__:

    llm:
      class: company_llm.py:CompanyLLM
      url: https://llm.company.example/ask
      token: ${COMPANY_LLM_TOKEN}
"""
import base64
import json
import urllib.request

from AgentRobot import LLMError, PromptLLM


class CompanyLLM(PromptLLM):
    supports_images = True  # False when the model cannot see pictures

    def __init__(self, url, token=""):
        self.url = url
        self.token = token

    def ask(self, messages):
        """messages: a list with .role ("system", "user" or "assistant"), .text and .images (JPEG bytes).

        Return the text of the model. The agent has already described its tools in the first
        message and reads the JSON in the answer, so no tool calling is needed here.
        """
        body = {
            "messages": [
                {"role": m.role, "text": m.text, "images": [base64.b64encode(i).decode() for i in m.images]}
                for m in messages
            ]
        }
        request = urllib.request.Request(
            self.url,
            json.dumps(body).encode(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read())["answer"]
        except (OSError, KeyError, ValueError) as e:
            raise LLMError(f"The company model gave no answer: {e}") from e
