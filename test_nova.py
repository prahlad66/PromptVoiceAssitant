"""Comprehensive automated test suite for NOVA – AI Voice Assistant.

Covers:
- Homepage and static asset delivery
- Security headers and configuration secrecy
- Request validation and rate limiting
- Built-in tasks (time, date, intro, jokes)
- External website actions with user confirmation
- Google search direct queries and multi-turn follow-ups
- Safe mathematical calculation and code-injection prevention
- Gemini AI integration and graceful error handling
- Database persistence, multi-user session isolation, and history clearing
- Verification that no weather APIs or remnants exist
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import app as nova_app
import database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create a Flask test client backed by an isolated temporary SQLite database."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    db_file = str(tmp_path / "test_nova.db")
    flask_app = nova_app.create_app(db_path=db_file)
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as test_client:
        yield test_client


def test_index_and_static_assets(client):
    """Verify index route renders correctly with all key controls and static assets load."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    required_element_ids = (
        "mic-btn",
        "waveform-canvas",
        "voice-select",
        "mute-btn",
        "stop-speak-btn",
        "clear-history-btn",
        "confirm-modal",
        "theme-toggle-btn",
        "header-status-badge",
        "storage-engine-label",
    )
    for element_id in required_element_ids:
        assert element_id in html, f"Missing element #{element_id} in index.html"

    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/js/script.js").status_code == 200


def test_security_headers_present(client):
    """Ensure security headers are applied to HTTP responses."""
    res = client.get("/")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in res.headers
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_health_endpoint_and_storage_engine(client, monkeypatch: pytest.MonkeyPatch):
    """Verify health endpoint never leaks secret keys and reports active storage engine."""
    monkeypatch.setenv("GEMINI_API_KEY", "secret-test-key-12345")
    res = client.get("/api/health")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["status"] == "ok"
    assert payload["assistant"] == "NOVA"
    assert payload["gemini_configured"] is True
    assert payload["storage_engine"] == "SQLite"
    assert "weather" not in payload
    # Raw payload check
    raw = res.get_data(as_text=True)
    assert "secret-test-key-12345" not in raw


def test_input_validation(client):
    """Verify request sanitization, format checks, and session ID validation."""
    assert client.post("/api/chat", data="not-a-json-payload").status_code == 400
    assert client.post("/api/chat", json={"message": "   "}).status_code == 400
    assert client.post("/api/chat", json={"message": 12345}).status_code == 400
    assert client.post("/api/chat", json={"message": "x" * 2001}).status_code == 400
    assert (
        client.post(
            "/api/chat", json={"message": "hello", "session_id": "../../bad_path"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/chat", json={"message": "hello", "session_id": "bad/id"}
        ).status_code
        == 400
    )


def test_rate_limiting_protection(client):
    """Verify rate limiter blocks excessive requests."""
    session_id = "test_rate_session"
    # Make multiple quick requests to test the sliding window limiter
    responses = [
        client.post(
            "/api/chat",
            json={"message": f"Time request {i}", "session_id": session_id},
        )
        for i in range(40)
    ]
    status_codes = [r.status_code for r in responses]
    # At least the later requests should be 429
    assert 429 in status_codes


def test_builtin_tasks_time_date_intro_joke(client):
    """Verify built-in commands: time, date, introduction, and jokes, including wake-word prefixes."""
    time_res = client.post("/api/chat", json={"message": "What is the current time?"})
    assert time_res.status_code == 200
    assert "current time is" in time_res.get_json()["reply"].lower()

    # Wake word prefix on time
    time_wake = client.post("/api/chat", json={"message": "Hey Nova, what is the current time?"})
    assert time_wake.status_code == 200
    assert "current time is" in time_wake.get_json()["reply"].lower()

    date_res = client.post("/api/chat", json={"message": "What is today's date?"})
    assert date_res.status_code == 200
    assert "today's date is" in date_res.get_json()["reply"].lower()

    intro_res = client.post("/api/chat", json={"message": "Introduce yourself."})
    assert intro_res.status_code == 200
    assert "NOVA" in intro_res.get_json()["reply"]

    # "hello Nova introduce yourself" (exact query from user)
    intro_wake = client.post("/api/chat", json={"message": "hello Nova introduce yourself"})
    assert intro_wake.status_code == 200
    assert "NOVA" in intro_wake.get_json()["reply"]

    # "hello Nova" (greeting)
    greet_res = client.post("/api/chat", json={"message": "hello Nova"})
    assert greet_res.status_code == 200
    assert "hello" in greet_res.get_json()["reply"].lower()

    joke_res = client.post("/api/chat", json={"message": "Tell me a joke."})
    assert joke_res.status_code == 200
    assert len(joke_res.get_json()["reply"]) > 10


def test_external_site_commands_require_confirmation(client):
    """External site intents must provide action payload for frontend confirmation."""
    cases = [
        ("Open Google.", "https://www.google.com", "Google"),
        ("Open YouTube.", "https://www.youtube.com", "YouTube"),
        ("Open Gmail.", "https://mail.google.com", "Gmail"),
    ]
    for prompt, expected_url, expected_label in cases:
        res = client.post("/api/chat", json={"message": prompt})
        assert res.status_code == 200
        data = res.get_json()
        assert data["action"]["type"] == "open_url"
        assert data["action"]["url"] == expected_url
        assert data["action"]["label"] == expected_label


def test_google_search_direct_and_followup(client):
    """Verify Google search extraction, multi-turn query prompting, and cancellation."""
    # Direct search
    res = client.post(
        "/api/chat",
        json={"message": "Search Flask deployment on Google", "session_id": "search_sess"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["action"]["type"] == "open_url"
    assert data["action"]["url"] == "https://www.google.com/search?q=Flask+deployment"

    # Multi-turn search prompt
    ask_res = client.post(
        "/api/chat",
        json={"message": "Search on Google", "session_id": "search_sess"},
    )
    assert ask_res.status_code == 200
    assert "what would you like me to search" in ask_res.get_json()["reply"].lower()

    # Cancel search
    cancel_res = client.post(
        "/api/chat",
        json={"message": "cancel", "session_id": "search_sess"},
    )
    assert cancel_res.status_code == 200
    assert "cancelled" in cancel_res.get_json()["reply"].lower()

    # Restart search and answer
    client.post(
        "/api/chat",
        json={"message": "Search Google", "session_id": "search_sess"},
    )
    follow_res = client.post(
        "/api/chat",
        json={"message": "Neon PostgreSQL", "session_id": "search_sess"},
    )
    assert follow_res.status_code == 200
    assert "Neon+PostgreSQL" in follow_res.get_json()["action"]["url"]


def test_safe_math_calculator_and_security(client):
    """Ensure math calculator accurately computes allowed expressions and blocks code execution."""
    assert "110" in client.post("/api/chat", json={"message": "Calculate 25 * 4 + 10"}).get_json()["reply"]
    assert "30" in client.post("/api/chat", json={"message": "What is 15 percent of 200?"}).get_json()["reply"]
    assert "12" in client.post("/api/chat", json={"message": "What is the square root of 144?"}).get_json()["reply"]
    assert "divide by zero" in client.post("/api/chat", json={"message": "Calculate 10 / 0"}).get_json()["reply"].lower()

    # Advanced allowed functions
    assert "5" in client.post("/api/chat", json={"message": "Calculate abs(-5)"}).get_json()["reply"]

    # Security: disallowed operations must return None (not evaluated)
    assert nova_app.try_evaluate_math("Calculate __import__('os').system('echo pwned')") is None
    assert nova_app.try_evaluate_math("Calculate open('/etc/passwd').read()") is None
    assert nova_app.try_evaluate_math("Calculate 2 ** 1000") is None


def test_gemini_missing_key_and_sdk_handling(client, monkeypatch: pytest.MonkeyPatch):
    """Verify Gemini AI integration: missing key fallback, context passing, and error handling."""
    # 1. Missing API key returns guidance
    no_key_res = client.post(
        "/api/chat",
        json={"message": "Explain quantum computing", "session_id": "gem_sess"},
    )
    assert no_key_res.status_code == 200
    assert "gemini_api_key is missing" in no_key_res.get_json()["reply"].lower()

    # 2. Mocked Gemini SDK success with context
    monkeypatch.setenv("GEMINI_API_KEY", "valid-test-key")
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text="Quantum computing leverages superposition and entanglement."
    )

    with patch("app.genai.Client", return_value=mock_client):
        ok_res = client.post(
            "/api/chat",
            json={"message": "Can you summarize that in one sentence?", "session_id": "gem_sess"},
        )
        assert ok_res.status_code == 200
        data = ok_res.get_json()
        assert data["intent"] == "gemini"
        assert "superposition" in data["reply"]

    # 3. Quota error handled gracefully
    mock_quota_err = MagicMock()
    mock_quota_err.models.generate_content.side_effect = RuntimeError("429 resource exhausted quota")
    with patch("app.genai.Client", return_value=mock_quota_err):
        err_res = client.post(
            "/api/chat",
            json={"message": "Tell me about Jupiter", "session_id": "gem_sess"},
        )
        assert err_res.status_code == 200
        assert "quota" in err_res.get_json()["reply"].lower()


def test_session_isolation_and_database_persistence(client):
    """Verify separate users have completely isolated chat histories."""
    sess_a = "user_alpha_123"
    sess_b = "user_beta_456"

    # User A chats
    client.post("/api/chat", json={"message": "What is the current time?", "session_id": sess_a})
    client.post("/api/chat", json={"message": "Tell me a joke.", "session_id": sess_a})

    # User B chats
    client.post("/api/chat", json={"message": "What is today's date?", "session_id": sess_b})

    # User A should have 4 messages (2 user + 2 assistant)
    hist_a = client.get(f"/api/history?session_id={sess_a}").get_json()["messages"]
    assert len(hist_a) == 4
    for m in hist_a:
        assert m["session_id"] == sess_a

    # User B should have 2 messages (1 user + 1 assistant)
    hist_b = client.get(f"/api/history?session_id={sess_b}").get_json()["messages"]
    assert len(hist_b) == 2
    for m in hist_b:
        assert m["session_id"] == sess_b

    # Clearing User A's history must NOT touch User B's history
    clear_a = client.delete(f"/api/history?session_id={sess_a}")
    assert clear_a.status_code == 200
    assert clear_a.get_json()["deleted_count"] == 4

    hist_a_after = client.get(f"/api/history?session_id={sess_a}").get_json()["messages"]
    assert len(hist_a_after) == 0

    hist_b_after = client.get(f"/api/history?session_id={sess_b}").get_json()["messages"]
    assert len(hist_b_after) == 2


def test_database_module_direct(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Directly test database module functions."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    db_file = str(tmp_path / "unit_test.db")
    database.init_db(db_path=db_file)

    msg = database.save_message(
        role="user",
        content="Hello database",
        intent="chat",
        metadata={"source": "test"},
        session_id="unit_sess",
        db_path=db_file,
    )
    assert msg["id"] is not None
    assert msg["content"] == "Hello database"
    assert msg["metadata"] == {"source": "test"}

    history = database.get_history(session_id="unit_sess", db_path=db_file)
    assert len(history) == 1

    context = database.get_recent_context(session_id="unit_sess", db_path=db_file)
    assert context == [{"role": "user", "content": "Hello database"}]

    # Pending action
    database.set_pending_action("test_action", session_id="unit_sess", db_path=db_file)
    assert database.get_pending_action(session_id="unit_sess", db_path=db_file) == "test_action"
    database.set_pending_action(None, session_id="unit_sess", db_path=db_file)
    assert database.get_pending_action(session_id="unit_sess", db_path=db_file) is None

    # Unsupported role raises ValueError
    with pytest.raises(ValueError, match="Unsupported role"):
        database.save_message(role="hacker", content="bad", db_path=db_file)

    deleted = database.clear_history(session_id="unit_sess", db_path=db_file)
    assert deleted == 1


def test_no_weather_functionality_or_leakage(client):
    """Verify that no weather APIs or weather remnants exist in the assistant."""
    res = client.get("/api/health")
    payload = res.get_json()
    assert "weather" not in payload
    assert "weather_configured" not in payload

    # Weather prompt is treated as normal conversational query for Gemini (not a built-in weather task)
    chat_res = client.post("/api/chat", json={"message": "What is the weather in Tokyo?"})
    assert chat_res.status_code == 200
    data = chat_res.get_json()
    # Since GEMINI_API_KEY is not set, it falls back to Gemini configuration prompt
    assert data["intent"] in {"gemini", "error"}
    assert "weather" not in data.get("action", {}) if data.get("action") else True
