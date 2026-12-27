"""Who may use which tool of the agent."""

import pytest

from kaghaz.core.enums import Role
from kaghaz.security.permissions import TOOL_RULES, Permission, Tool, ToolRule, tool_rule

pytestmark = pytest.mark.unit
READING = set(Tool) - {Tool.DRAFT_REPLY}


@pytest.mark.parametrize(
    ("role", "allowed"),
    [(Role.ADMIN, set(Tool)), (Role.CONSULTANT, set(Tool)), (Role.VIEWER, READING)],
)
def test_role_gets_exactly_these_tools(role: Role, allowed: set[Tool]) -> None:
    assert {tool for tool in Tool if tool_rule(role, tool)} == allowed


def test_only_reading_tools_run_without_approval() -> None:
    assert {tool for tool, rule in TOOL_RULES.items() if not rule.needs_approval} == READING


def test_tool_without_a_rule_is_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(TOOL_RULES, Tool.SEARCH_LAW)

    assert tool_rule(Role.ADMIN, Tool.SEARCH_LAW) is None


def test_new_rule_needs_approval_unless_it_says_otherwise() -> None:
    assert ToolRule(Permission.AGENT_RUN).needs_approval
