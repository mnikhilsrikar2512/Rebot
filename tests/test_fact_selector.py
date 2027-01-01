import json

import httpx
import pytest

from chatbot_api.config import settings
from chatbot_api.services import fact_selector
from tests.test_api import auth_header, client

CONTEXT = {
    "overview": "Income INR 90,000, expense INR 60,000, net INR 30,000 this month.",
    "budget_utilization": 62.5,
    "score": 82,
    "strengths": ["Positive monthly balance"],
    "improvements": ["Cap dining spend", "Track utility bills", "Review weekly"],
}


@pytest.fixture
def model(monkeypatch):
    """Stand in for Ollama: set reply to fact ids, raw text or an error."""
    monkeypatch.setattr(settings, "model_name", "test-model")
    state = {"reply": [1], "requests": []}

    def post(url, json=None, timeout=None):
        state["requests"].append(json)
        if isinstance(state["reply"], Exception):
            raise state["reply"]
        content = state["reply"] if isinstance(state["reply"], str) else _ids(state["reply"])
        return httpx.Response(200, json={"message": {"content": content}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(fact_selector.httpx, "post", post)
    return state


def _ids(ids):
    return json.dumps({"fact_ids": ids})


def ask(verbose=False):
    response = client.post(
        "/v1/chat",
        headers=auth_header("tnt_demo", "2"),
        json={"message": {"role": "user", "content": "how is my budget"}, "verbose": verbose},
    )
    assert response.status_code == 200
    return response.json()


def test_reply_is_built_from_the_chosen_facts_in_order(model):
    model["reply"] = [3, 2, 3]
    answer = fact_selector.answer_from_facts("score?", CONTEXT)
    assert answer == "Your current score is 82.\nYou have used 62.5% of your budget this month."


def test_no_matching_fact_is_said_plainly(model):
    model["reply"] = []
    assert fact_selector.answer_from_facts("rent?", CONTEXT) == fact_selector.NOT_COVERED


def test_suggestions_follow_the_tenant_limit():
    facts = fact_selector.account_facts(CONTEXT, max_suggestions=1)
    assert [fact for fact in facts if fact.startswith("Suggestion")] == ["Suggestion: Cap dining spend."]


@pytest.mark.parametrize(
    "reply",
    [httpx.ConnectError("down"), httpx.ReadTimeout("slow"), "not json", "{}", "[]", '{"fact_ids": ["x"]}'],
)
def test_unusable_model_falls_back_to_templates(model, reply):
    model["reply"] = reply
    payload = ask()
    assert payload["usage"]["model"] == "templates"
    assert "model_unavailable_fallback_templates" in payload["warnings"]
    assert payload["message"]["content"]


def test_chat_uses_the_model_and_only_this_users_facts(model):
    payload = ask()
    assert payload["usage"]["model"] == "test-model"
    assert payload["message"]["content"].startswith("Income remains stable")
    prompt = model["requests"][0]["messages"][0]["content"]
    assert "Diversified income" not in prompt  # Jane's account, in the same tenant


def test_verbose_requests_keep_the_template(model):
    payload = ask(verbose=True)
    assert payload["usage"]["model"] == "templates"
    assert "Explanation:" in payload["message"]["content"]
    assert model["requests"] == []
