"""One place that calls the model, and counts tokens and cost."""
import os

import litellm

litellm.suppress_debug_info = True

MODEL = os.environ.get("BILLCHECK_MODEL", "vertex_ai/gemini-3.5-flash")
# How much the model thinks before answering: low, medium or high. Use "default" to leave it to the model.
REASONING = os.environ.get("BILLCHECK_REASONING", "low")


class Usage:
    def __init__(self):
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cost = 0.0

    def add(self, response):
        self.calls += 1
        self.prompt_tokens += response.usage.prompt_tokens or 0
        self.completion_tokens += response.usage.completion_tokens or 0
        try:
            self.cost += litellm.completion_cost(completion_response=response)
        except Exception:
            pass  # price unknown for this model; tokens are still counted


def complete(messages, usage=None, model=None, **kwargs):
    """Call the model and return its message. Retries because Vertex rate-limits bursts."""
    if REASONING != "default":
        kwargs.setdefault("reasoning_effort", REASONING)
    response = litellm.completion(model=model or MODEL, vertex_location="global", messages=messages,
                                  num_retries=5, **kwargs)
    if usage is not None:
        usage.add(response)
    return response.choices[0].message
