import httpx

from bbq_me.platform.db.queries import Query, build


def sql(text: str) -> Query:
    return build({"q": text}, {}).q


async def start(api: httpx.AsyncClient, title: str = "Auth rework", **extra) -> dict:
    response = await api.post(
        "/api/sessions", json={"title": title, "repo_path": "/repo", **extra}, headers={"Accept": "application/json"}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_start_answers_in_markdown_by_default(api: httpx.AsyncClient):
    response = await api.post("/api/sessions", json={"title": "Auth rework", "repo_path": "/repo"})
    assert response.status_code == 201
    assert response.headers["content-type"].startswith("text/markdown")
    assert response.text.startswith("# Session s_")
    assert "export BBQ_ME_SESSION=" in response.text


async def test_list_current_show_update_close(api: httpx.AsyncClient):
    first = await start(api, "First")
    second = await start(api, "Second")
    listing = await api.get("/api/sessions")
    assert "| First |" in listing.text and "| Second |" in listing.text

    current = (await api.get("/api/sessions/current", headers={"Accept": "application/json"})).json()
    assert current["id"] == second["id"]

    updated = await api.patch(f"/api/sessions/{first['id']}", json={"branch": "feature/x"})
    assert "branch: `feature/x`" in updated.text
    current = (await api.get("/api/sessions/current", headers={"Accept": "application/json"})).json()
    assert current["id"] == first["id"]  # most recently touched

    closed = await api.post(f"/api/sessions/{first['id']}/close")
    assert "phase: **done**" in closed.text
    again = await api.post(f"/api/sessions/{first['id']}/close")
    assert again.status_code == 409
    assert again.text.startswith("**Error:**")


async def test_errors_are_markdown_or_json(api: httpx.AsyncClient):
    missing = await api.get("/api/sessions/s_missing")
    assert missing.status_code == 404
    assert missing.text == "**Error:** no session s_missing\n"
    invalid = await api.post(
        "/api/sessions", json={"title": "", "repo_path": "/repo"}, headers={"Accept": "application/json"}
    )
    assert invalid.status_code == 422
    assert "title" in invalid.json()["error"]


async def test_api_requires_the_token(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as anonymous:
        assert (await anonymous.get("/api/sessions")).status_code == 401
        wrong = await anonymous.get("/api/sessions", headers={"Authorization": "Bearer nope"})
        assert wrong.status_code == 401


async def test_ui_lists_and_creates_sessions(ui: httpx.AsyncClient):
    page = await ui.get("/ui/sessions")
    assert page.status_code == 200
    created = await ui.post("/ui/sessions", data={"title": "From the UI", "repo_path": "/repo"})
    assert created.status_code == 303
    session_page = await ui.get(created.headers["location"])
    assert "From the UI" in session_page.text
    assert 'hx-sse:connect="/ui/events?session=' in session_page.text


async def test_ui_requires_login(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as anonymous:
        denied = await anonymous.get("/ui/sessions")
        assert denied.status_code == 401 and "bbq-me open" in denied.text
        assert denied.headers["content-type"].startswith("text/html")
        login = await anonymous.get("/login", params={"token": "test-token"})
        assert login.status_code == 303
        assert "bbq_me_auth" in login.headers["set-cookie"]


async def test_sessions_show_what_waits_for_the_user(api: httpx.AsyncClient, ui: httpx.AsyncClient):
    session = await start(api, "Waiting")
    questions = "## Which database?\nchoices: SQLite | Postgres\n"
    await api.post(
        f"/api/sessions/{session['id']}/grill/rounds", content=questions, headers={"Content-Type": "text/markdown"}
    )
    shown = (await api.get(f"/api/sessions/{session['id']}", headers={"Accept": "application/json"})).json()
    assert shown["waiting_for"] == "answers"
    assert "Your answers" in (await ui.get("/ui/sessions")).text
    header = (await ui.get(f"/ui/sessions/{session['id']}/header")).text
    assert 'data-attention="grill"' in header and "● Your answers · Waiting" in header


async def test_a_session_started_here_belongs_to_this_server(api: httpx.AsyncClient, settings):
    response = await api.post(
        "/api/sessions",
        json={"title": "Auth", "repo_path": "/repo", "remote": "git@github.com:acme/app.git"},
        headers={"Accept": "application/json"},
    )
    session = response.json()
    assert session["project"] == "github.com/acme/app"
    assert session["owner"] == settings.person.actor and session["home"] == settings.home


async def test_the_current_session_is_the_latest_of_this_person_in_this_project(app, api: httpx.AsyncClient):
    mine = await start(api, "Mine", remote="git@github.com:acme/app.git")
    other_project = await start(api, "Other repo", remote="git@github.com:acme/other.git")
    platform = app.state.platform
    async with platform.uow() as tx:  # a colleague's newer session in the same project
        await tx.conn.execute(
            sql("UPDATE sessions SET owner = 'Bob <bob@example.com>', updated_at = 'z' WHERE id = :id"),
            id=other_project["id"],
        )
    colleagues = await start(api, "Bob's", remote="https://github.com/acme/app")
    async with platform.uow() as tx:
        await tx.conn.execute(
            sql("UPDATE sessions SET owner = 'Bob <bob@example.com>' WHERE id = :id"),
            id=colleagues["id"],
        )

    def current(**params: str):
        return api.get("/api/sessions/current", params=params, headers={"Accept": "application/json"})

    here = {"repo": "/work/app", "remote": "https://github.com/acme/app.git"}
    assert (await current(**here)).json()["id"] == mine["id"]
    assert (await current()).json()["id"] == mine["id"]  # without a project: still only mine
    missing = await current(repo="/work/nothing")
    assert missing.status_code == 404 and "no open session of yours in nothing" in missing.text
