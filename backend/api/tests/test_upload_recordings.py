"""The pre-upload script (deploy/AGENTS.md): recordings put into the app before review through the API's own
three-step upload, so the bucket and the database end up as after an upload from the UI."""

import httpx
import pytest

from gameplay_api.upload_recordings import access_headers, upload_recordings


@pytest.fixture
def bucket(services):
    """Stands in for the bucket behind the signed links: a PUT stores the body under the link's key."""

    def put(request: httpx.Request) -> httpx.Response:
        assert request.method == "PUT" and "authorization" not in request.headers  # the link is the credential
        services.objects.put_bytes(request.url.path.lstrip("/"), request.read(), "video/mp4")
        return httpx.Response(200)

    return httpx.Client(transport=httpx.MockTransport(put))


def files(tmp_path, *names):
    out = []
    for name in names:
        (tmp_path / name).write_bytes(name.encode())
        out.append(tmp_path / name)
    return out


def test_recordings_go_to_the_bucket_and_are_registered_under_their_game(client, services, bucket, tmp_path):
    upload_recordings(client, bucket, "Pixel Flow", files(tmp_path, "day 1.mp4", "day 2.mp4"))
    [game] = client.get("/games").json()
    assert (game["name"], game["recordings"]) == ("Pixel Flow", 2)
    videos = client.get("/videos", params={"game_id": game["id"]}).json()
    assert sorted(v["filename"] for v in videos) == ["day 1.mp4", "day 2.mp4"]
    assert {services.objects.get_bytes(v["storage_key"]) for v in videos} == {b"day 1.mp4", b"day 2.mp4"}


def test_a_second_run_skips_what_is_there_and_finds_the_game_in_any_case(client, bucket, tmp_path):
    """So it can run again after a failure without making copies."""
    one, two = files(tmp_path, "one.mp4", "two.mp4")
    assert upload_recordings(client, bucket, "Pixel Flow", [one]) == ["one.mp4"]
    assert upload_recordings(client, bucket, "pixel flow", [one, two]) == ["two.mp4"]
    [game] = client.get("/games").json()
    assert (game["name"], game["recordings"]) == ("Pixel Flow", 2)


def test_behind_cloudflare_access_the_api_calls_carry_the_service_token():
    env = {"CF_ACCESS_CLIENT_ID": "id.access", "CF_ACCESS_CLIENT_SECRET": "secret"}
    assert access_headers(env) == {"CF-Access-Client-Id": "id.access", "CF-Access-Client-Secret": "secret"}
    assert access_headers({}) == {}
    with pytest.raises(SystemExit, match="both"):
        access_headers({"CF_ACCESS_CLIENT_ID": "id.access"})
