"""Phase 6.1 étape 1 — segments nommés centralisés (/segments)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_session(client: TestClient, label: str = "seg") -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": label, "site_url": "https://example.com"},
    )
    return res.json()["id"]


def _create_segment(
    client: TestClient,
    sid: str,
    *,
    name: str = "Pages produit",
    scope: str = "session",
    params: dict | None = None,
) -> dict:
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={
            "name": name,
            "scope": scope,
            "params": params or {"section": "produit", "indexable": "true"},
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_create_and_list_session_segment(client: TestClient) -> None:
    sid = _create_session(client)
    seg = _create_segment(client, sid)
    assert seg["scope"] == "session"
    assert seg["version"] == 1
    assert seg["params"] == {"section": "produit", "indexable": "true"}

    listed = client.get(f"/api/v1/sessions/{sid}/segments").json()
    assert [s["id"] for s in listed] == [seg["id"]]


def test_project_segment_visible_on_all_project_sessions(
    client: TestClient,
) -> None:
    """Le cœur de 6.1 : défini une fois au projet, visible partout."""
    sid_a = _create_session(client, "a")
    sid_b = _create_session(client, "b")
    # Les deux sessions tombent dans le projet par défaut (T-B-49).
    seg = _create_segment(client, sid_a, name="Blog", scope="project")
    assert seg["project_id"]

    for sid in (sid_a, sid_b):
        listed = client.get(f"/api/v1/sessions/{sid}/segments").json()
        assert any(s["id"] == seg["id"] for s in listed), sid


def test_session_segment_not_visible_elsewhere(client: TestClient) -> None:
    sid_a = _create_session(client, "a")
    sid_b = _create_session(client, "b")
    seg = _create_segment(client, sid_a, scope="session")

    listed_b = client.get(f"/api/v1/sessions/{sid_b}/segments").json()
    assert all(s["id"] != seg["id"] for s in listed_b)


def test_patch_bumps_version_and_snapshots_revision(client: TestClient) -> None:
    sid = _create_session(client)
    seg = _create_segment(client, sid)

    res = client.patch(
        f"/api/v1/segments/{seg['id']}",
        json={"params": {"section": "blog"}},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["version"] == 2
    assert body["params"] == {"section": "blog"}

    revisions = client.get(f"/api/v1/segments/{seg['id']}/revisions").json()
    assert len(revisions) == 1
    assert revisions[0]["version"] == 1
    assert revisions[0]["params"] == {"section": "produit", "indexable": "true"}


def test_delete_segment_purges_revisions(client: TestClient) -> None:
    sid = _create_session(client)
    seg = _create_segment(client, sid)
    client.patch(f"/api/v1/segments/{seg['id']}", json={"name": "V2"})

    assert client.delete(f"/api/v1/segments/{seg['id']}").status_code == 204
    assert client.get(f"/api/v1/segments/{seg['id']}/revisions").status_code == 404


def test_params_whitelist_rejects_unknown_keys(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={"name": "X", "params": {"evil": "1; DROP TABLE"}},
    )
    assert res.status_code == 422
    assert "unknown segment params" in res.text


def test_params_regex_guard(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={"name": "X", "params": {"url_regex": "((((((((((((("}},
    )
    assert res.status_code == 422


def test_empty_params_rejected(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={"name": "X", "params": {}},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Étape 2 — résolution serveur ?segment_id= sur les endpoints analytics
# ---------------------------------------------------------------------------

_GOOGLEBOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
_BINGBOT_UA = "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"


def _seed_hits(client: TestClient) -> str:
    """3 hits : googlebot /blog/a et /produit/b, bingbot /produit/c."""
    import io

    sid = _create_session(client, "resolve")
    log = (
        f'66.249.66.1 - - [10/Apr/2026:09:00:00 +0000] "GET /blog/a HTTP/1.1" 200 10 "-" "{_GOOGLEBOT_UA}"\n'
        f'66.249.66.1 - - [10/Apr/2026:09:30:00 +0000] "GET /produit/b HTTP/1.1" 200 10 "-" "{_GOOGLEBOT_UA}"\n'
        f'157.55.39.1 - - [10/Apr/2026:10:00:00 +0000] "GET /produit/c HTTP/1.1" 200 10 "-" "{_BINGBOT_UA}"\n'
    )
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?mode=replace",
        files={"file": ("x.log", io.BytesIO(log.encode()), "text/plain")},
    )
    assert res.status_code == 202, res.text
    return sid


def _top_paths(client: TestClient, sid: str, qs: str) -> list[str]:
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?{qs}")
    assert res.status_code == 200, res.text
    return [row["url_path"] for row in res.json()["items"]]


def test_segment_id_resolves_server_side(client: TestClient) -> None:
    """?segment_id= applique les params du segment nommé sans les copier."""
    sid = _seed_hits(client)
    seg = _create_segment(client, sid, name="Blog", params={"section": "blog"})

    assert _top_paths(client, sid, f"segment_id={seg['id']}") == ["/blog/a"]
    # Sans segment : les deux hits googlebot (défaut produit de top-urls).
    assert len(_top_paths(client, sid, "")) == 2


def test_explicit_param_overrides_segment(client: TestClient) -> None:
    sid = _seed_hits(client)
    seg = _create_segment(client, sid, name="Blog", params={"section": "blog"})

    paths = _top_paths(client, sid, f"segment_id={seg['id']}&section=produit")
    assert paths == ["/produit/b"]


def test_segment_bot_family_applies_and_yields_to_explicit(
    client: TestClient,
) -> None:
    """Sur un endpoint à bot_family OPTIONNEL (/bots), le segment s'applique.

    NB : les endpoints à défaut produit (top-urls force googlebot) gardent
    leur défaut — le bot_family d'un segment n'y a d'effet que si le
    client omet aussi le défaut, ce qui est impossible aujourd'hui.
    Limitation documentée dans _segment_resolve.
    """
    sid = _seed_hits(client)
    seg = _create_segment(client, sid, name="Bing only", params={"bot_family": "bingbot"})

    def families(qs: str) -> set[str]:
        res = client.get(f"/api/v1/sessions/{sid}/bots?{qs}")
        assert res.status_code == 200, res.text
        return {row["bot_family"] for row in res.json()}

    assert families("") == {"googlebot", "bingbot"}
    assert families(f"segment_id={seg['id']}") == {"bingbot"}
    # Le param explicite de l'endpoint garde la priorité.
    assert families(f"segment_id={seg['id']}&bot_family=googlebot") == {"googlebot"}


def test_segment_is_living_not_frozen(client: TestClient) -> None:
    """Modifier le segment change le résultat des requêtes qui le référencent."""
    sid = _seed_hits(client)
    seg = _create_segment(client, sid, name="Vivant", params={"section": "blog"})
    assert _top_paths(client, sid, f"segment_id={seg['id']}") == ["/blog/a"]

    client.patch(f"/api/v1/segments/{seg['id']}", json={"params": {"section": "produit"}})
    assert _top_paths(client, sid, f"segment_id={seg['id']}") == ["/produit/b"]


def test_unknown_segment_id_is_404(client: TestClient) -> None:
    sid = _seed_hits(client)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?segment_id=nope")
    assert res.status_code == 404
