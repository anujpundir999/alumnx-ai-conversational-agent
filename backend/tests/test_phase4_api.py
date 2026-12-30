"""Unit tests for Phase 4 LangGraph state machine, auth tokens, and API routes."""

from uuid import uuid4

from app.agent.graph import build_agent_graph
from app.core.security import create_access_token, decode_access_token
from app.main import app


def test_all_prd_api_routes_registered():
    paths = set(app.openapi()["paths"].keys())
    expected = {
        "/health",
        "/auth/login",
        "/auth/me",
        "/conversations",
        "/conversations/{conversation_id}/messages",
        "/chat",
        "/chat/resume",
        "/feedback",
        "/analytics/summary",
        "/analytics/conversations",
    }
    missing = expected - paths
    assert not missing, f"Missing expected API routes: {missing}"


def test_jwt_token_roundtrip():
    uid = uuid4()
    token = create_access_token(uid, "evaluator@alumnx.com", "Evaluator")
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["email"] == "evaluator@alumnx.com"
    assert payload["name"] == "Evaluator"


def test_langgraph_compiles_with_all_branch_nodes():
    graph = build_agent_graph()
    node_names = set(graph.get_graph().nodes.keys())
    for required in (
        "intent_router",
        "rag_node",
        "job_keyword_node",
        "resume_jobs_node",
        "followup_node",
    ):
        assert required in node_names
