"""Puts recordings into the app before review (deploy/AGENTS.md, "Demo recordings pre-uploaded"). Each file goes
through the API's own three-step upload: a signed link, the file straight to the bucket, then the video registered
under its game. A file whose game already has a recording of that name is skipped, so the script can run again after
a failure. Run from a local machine against the hosted API (or the local stack), once per game:

    uv run --package gameplay-api python -m gameplay_api.upload_recordings --api https://<site>/api \
        --game "Pixel Flow" "AI - тестовое задание/Pixel Flow (4h)"/*.mp4

Behind Cloudflare Access the API calls need a service token (an Access policy with the Service Auth action): set
CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET. The upload to the bucket needs none; its signed link is the
credential."""

import argparse
import io
import os
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx

TOKEN = {"CF_ACCESS_CLIENT_ID": "CF-Access-Client-Id", "CF_ACCESS_CLIENT_SECRET": "CF-Access-Client-Secret"}


def access_headers(env: Mapping[str, str]) -> dict[str, str]:
    """Cloudflare Access's service token headers, when the environment has the token."""
    got = {header: env[var] for var, header in TOKEN.items() if env.get(var)}
    if got and len(got) < len(TOKEN):
        raise SystemExit(f"a service token needs both {' and '.join(TOKEN)}")
    return got


def _json(response: httpx.Response) -> Any:
    if response.is_error:
        raise SystemExit(
            f"{response.request.method} {response.request.url.path}: {response.status_code} {response.text}"
        )
    return response.json()


def find_or_create_game(api: httpx.Client, name: str) -> dict:
    """The game of that name in any case (as the UI reuses it), or a new one."""
    same = [g for g in _json(api.get("/games", params={"q": name})) if g["name"].casefold() == name.casefold()]
    return same[0] if same else _json(api.post("/games", json={"name": name}))


def upload_recordings(api: httpx.Client, bucket: httpx.Client, game_name: str, paths: list[Path]) -> list[str]:
    """Uploads the files the game does not have yet; returns their names."""
    game = find_or_create_game(api, game_name)
    have = {v["filename"] for v in _json(api.get("/videos", params={"game_id": game["id"]}))}
    done = []
    for path in paths:
        if path.name in have:
            print(f"skip {path.name}: {game['name']} has it already")
            continue
        size = path.stat().st_size
        print(f"upload {path.name} ({size / 2**20:,.0f} MB) ...", flush=True)
        began = time.monotonic()
        upload = _json(api.post("/uploads", json={"filename": path.name}))
        with path.open("rb") as f:
            # S3 takes a PUT only with its length known (no chunked encoding), so it is given and the file streamed
            body = iter(lambda: f.read(io.DEFAULT_BUFFER_SIZE), b"")
            put = bucket.put(upload["upload_url"], content=body, headers={"Content-Length": str(size)})
        if put.is_error:
            raise SystemExit(f"upload of {path.name} to the bucket failed: {put.status_code} {put.text}")
        _json(api.post(f"/uploads/{upload['id']}/complete", json={"filename": path.name, "game_id": game["id"]}))
        print(f"  done in {time.monotonic() - began:,.0f} s", flush=True)
        done.append(path.name)
    return done


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Upload recordings into a game through the API.")
    parser.add_argument("--api", required=True, help="the API's address, e.g. http://127.0.0.1:8080/api")
    parser.add_argument("--game", required=True, help="the game's name; created if there is none")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    missing = [str(p) for p in args.files if not p.is_file()]
    if missing:
        raise SystemExit(f"not files: {', '.join(missing)}")
    with (
        httpx.Client(base_url=args.api, headers=access_headers(os.environ)) as api,
        httpx.Client() as bucket,
    ):
        done = upload_recordings(api, bucket, args.game, args.files)
    print(f"{len(done)} uploaded, {len(args.files) - len(done)} skipped", file=sys.stderr)


if __name__ == "__main__":
    main()
