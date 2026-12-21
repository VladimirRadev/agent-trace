from typing import ClassVar

import pytest
import sentry_sdk
from openai.types.chat import ChatCompletion
from sentry_sdk.transport import Transport

from trace_agent import telemetry


class _Capture(Transport):
    spans: ClassVar[list[dict]] = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.type == "span":
                for s in item.payload.json["items"]:
                    s["attrs"] = {k: v["value"] for k, v in s["attributes"].items()}
                    _Capture.spans.append(s)


@pytest.fixture
def spans():
    """Every span the SDK would have sent, in finish order; attrs flattened to plain values."""
    _Capture.spans = []
    telemetry.init("https://key@o1.ingest.sentry.io/1", transport=_Capture)
    yield lambda: (sentry_sdk.flush(), _Capture.spans)[1]
    sentry_sdk.get_client().close()


def completion(content=None, tool_calls=None, tokens=(10, 5), finish="stop", **extra_msg):
    msg = {"role": "assistant", "content": content, **extra_msg}
    if tool_calls:
        msg["tool_calls"] = [{"id": f"call_{i}", "type": "function",
                              "function": {"name": n, "arguments": a}} for i, (n, a) in enumerate(tool_calls)]
        finish = "tool_calls"
    return ChatCompletion.model_validate({
        "id": "cmpl-1", "object": "chat.completion", "created": 0, "model": "test-model-resp",
        "choices": [{"index": 0, "finish_reason": finish, "message": msg}],
        "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1], "total_tokens": sum(tokens)},
    })


class FakeClient:
    """Stands in for openai.OpenAI: returns scripted completions and records each request."""

    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
