"""T-B-40 — extension robots_parser : rules_for_family + is_disallowed."""

from __future__ import annotations

from logs_analyzer.services.robots_parser import (
    is_disallowed,
    parse_robots,
    rules_for_family,
)


def test_rules_for_family_specific_match() -> None:
    content = """
User-agent: GPTBot
Disallow: /private/
Allow: /private/public/

User-agent: *
Disallow: /admin/
"""
    robots = parse_robots(content)
    allow, disallow = rules_for_family(robots, "gptbot")
    # GPTBot rules union with *
    assert "/private/" in disallow
    assert "/admin/" in disallow
    assert "/private/public/" in allow


def test_rules_for_family_no_specific_falls_back_to_star() -> None:
    content = """
User-agent: *
Disallow: /admin/
"""
    robots = parse_robots(content)
    allow, disallow = rules_for_family(robots, "claudebot")
    assert "/admin/" in disallow
    assert allow == []


def test_rules_for_family_unknown_family_returns_only_star() -> None:
    content = """
User-agent: *
Disallow: /
"""
    robots = parse_robots(content)
    allow, disallow = rules_for_family(robots, "googlebot")
    # googlebot n'est pas dans _FAMILY_UA_TOKENS, mais * matche
    assert "/" in disallow
    assert allow == []


def test_is_disallowed_simple_prefix() -> None:
    assert is_disallowed("/admin/users", allow=[], disallow=["/admin/"]) is True
    assert is_disallowed("/public/page", allow=[], disallow=["/admin/"]) is False


def test_is_disallowed_allow_overrides() -> None:
    # /private/ disallowed but /private/public/ allowed (more specific)
    assert (
        is_disallowed(
            "/private/public/x",
            allow=["/private/public/"],
            disallow=["/private/"],
        )
        is False
    )
    # /private/secret/ still disallowed
    assert (
        is_disallowed(
            "/private/secret/x",
            allow=["/private/public/"],
            disallow=["/private/"],
        )
        is True
    )


def test_is_disallowed_empty_paths_ignored() -> None:
    assert is_disallowed("/anywhere", allow=[], disallow=[""]) is False


def test_claude_bot_token_alias() -> None:
    """anthropic-ai et ClaudeBot tous deux mappent claudebot."""
    content = """
User-agent: anthropic-ai
Disallow: /paywall/
"""
    robots = parse_robots(content)
    _allow, disallow = rules_for_family(robots, "claudebot")
    assert "/paywall/" in disallow
