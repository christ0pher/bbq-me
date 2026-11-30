import httpx
import pytest

from tests.conftest import TOKEN

ELSEWHERE = [
    "https://example.com/",
    "//example.com/",
    "///example.com/",
    "/\\example.com/",
    "/\t/example.com/",
    "/\n/example.com/",
    "\\\\example.com/",
    "example.com",
    "javascript:alert(1)",
    "/\t/[",
    "",
]


@pytest.fixture
async def anonymous(app: object):
    transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_the_login_goes_on_to_a_page_of_this_server(anonymous: httpx.AsyncClient):
    there = await anonymous.get("/login", params={"token": TOKEN, "next": "/ui/sessions/s_1?tab=plan"})
    assert (there.status_code, there.headers["location"]) == (303, "/ui/sessions/s_1?tab=plan")
    assert there.headers["set-cookie"].startswith(f"bbq_me_auth={TOKEN};")
    # A backslash is a slash to a browser, so it is one here: still a page of this server.
    backslash = await anonymous.get("/login", params={"token": TOKEN, "next": "/ui\\sessions"})
    assert backslash.headers["location"] == "/ui/sessions"


@pytest.mark.parametrize("target", ELSEWHERE)
async def test_the_login_and_the_language_switch_never_lead_to_another_site(anonymous: httpx.AsyncClient, target: str):
    login = await anonymous.get("/login", params={"token": TOKEN, "next": target})
    assert (login.status_code, login.headers["location"]) == (303, "/ui/sessions")
    switched = await anonymous.post("/ui/lang", data={"lang": "de", "next": target})
    assert (switched.status_code, switched.headers["location"]) == (303, "/")


@pytest.mark.parametrize("token", ["wrong", "", "tést-tökén", TOKEN + "x"])
async def test_a_wrong_token_is_refused_whatever_it_is_made_of(anonymous: httpx.AsyncClient, token: str):
    login = await anonymous.get("/login", params={"token": token})
    assert login.status_code == 401 and "set-cookie" not in login.headers
    api = await anonymous.get("/api/sessions", headers={"Authorization": b"Bearer " + token.encode("latin-1")})
    assert api.status_code == 401


async def test_the_language_cookie_only_takes_a_language_the_ui_speaks(anonymous: httpx.AsyncClient):
    german = await anonymous.post("/ui/lang", data={"lang": "de", "next": "/ui/sessions"})
    assert german.headers["location"] == "/ui/sessions" and "=de;" in german.headers["set-cookie"]
    unknown = await anonymous.post("/ui/lang", data={"lang": "de; Path=/x\r\nSet-Cookie: a=b", "next": "/"})
    assert unknown.status_code == 303 and "set-cookie" not in unknown.headers
