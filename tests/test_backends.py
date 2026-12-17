import json
import subprocess
from types import SimpleNamespace

import pytest

from triage.backends import BackendError, get_backend
from triage.backends.anthropic_backend import AnthropicBackend
from triage.backends.claude_code import ClaudeCodeBackend
from triage.models import llm_json_schema


def test_factory_selects_by_env(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "claude_code")
    monkeypatch.setenv("CLAUDE_BIN", "claude")
    assert get_backend().name == "claude_code"
    with pytest.raises(ValueError):
        get_backend("gpt")


def test_claude_code_command_disables_tools_and_uses_schema(monkeypatch):
    b = ClaudeCodeBackend(model="sonnet", binary="claude")
    cmd = b.build_command("SYS", llm_json_schema())
    assert cmd[:3] == ["claude", "-p", "--output-format"] and "json" in cmd
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--system-prompt") + 1] == "SYS"
    assert "--json-schema" in cmd and "--no-session-persistence" in cmd and "--strict-mcp-config" in cmd


def _fake_run(stdout, returncode=0):
    return lambda *a, **k: subprocess.CompletedProcess(a, returncode, stdout, "")


def test_claude_code_parses_structured_output(monkeypatch):
    env = {"is_error": False, "result": "ignored", "structured_output": {"a": 1}}
    monkeypatch.setattr(subprocess, "run", _fake_run(json.dumps(env)))
    r = ClaudeCodeBackend(binary="claude").complete_json("s", "u", {})
    assert r.data == {"a": 1}


def test_claude_code_falls_back_to_result_text(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run(json.dumps({"is_error": False, "result": "{\"a\": 2}"})))
    assert ClaudeCodeBackend(binary="claude").complete_json("s", "u", {}).data == '{"a": 2}'


def test_claude_code_errors(monkeypatch):
    b = ClaudeCodeBackend(binary="claude")
    monkeypatch.setattr(subprocess, "run", _fake_run(json.dumps({"is_error": True, "result": "boom"})))
    with pytest.raises(BackendError):
        b.complete_json("s", "u", {})
    monkeypatch.setattr(subprocess, "run", _fake_run("not json"))
    with pytest.raises(BackendError):
        b.complete_json("s", "u", {})
    monkeypatch.setattr(subprocess, "run", _fake_run("", 1))
    with pytest.raises(BackendError):
        b.complete_json("s", "u", {})


class FakeClient:
    def __init__(self, content):
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)
        self._content = content

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=self._content)


def test_anthropic_backend_forces_tool_use():
    block = SimpleNamespace(type="tool_use", name="submit_triage", input={"category": "bug"})
    client = FakeClient([block])
    b = AnthropicBackend(model="claude-test", client=client)
    r = b.complete_json("sys", "user", {"type": "object"})
    kw = client.calls[0]
    assert r.data == {"category": "bug"}
    assert kw["model"] == "claude-test" and kw["tool_choice"] == {"type": "tool", "name": "submit_triage"}
    assert kw["tools"][0]["input_schema"] == {"type": "object"}


def test_anthropic_backend_wraps_sdk_errors():
    def boom(**kw):
        raise RuntimeError("401")

    client = SimpleNamespace(messages=SimpleNamespace(create=boom))
    with pytest.raises(BackendError):
        AnthropicBackend(model="m", client=client).complete_json("s", "u", {})
