"""Settings from environment variables (prefix GA_). Every variable is listed in deploy/.env.example."""

from pathlib import Path

from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

from gameplay_core.steps import SLOTS

# The plugin a slot runs when neither the job nor GA_DEFAULT_PLUGINS names one: the real one, so every run is a live
# run. Stubs and fault injection stay for the tests and deploy/e2e.py, which name them.
LIVE_PLUGINS: dict[str, str] = {
    "ingest": "pyav",
    "sampling": "scenes",
    "first_pass": "gemini",
    "heatmap": "lasting",
    "segments": "gemini",
    "default_set": "trips",
    "analysis": "sonnet",
    "proof_check": "claude",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GA_")

    database_url: str  # SQLAlchemy URL, e.g. postgresql+psycopg://user:password@host:5432/db
    s3_endpoint_url: str | None = None  # MinIO's URL; None means AWS
    s3_bucket: str = "gameplay-analyzer"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    # The bucket's address as the browser reaches it, for signed playback and upload links. Inside Docker Compose
    # the API reaches storage at http://s3:9000, which a browser cannot open. None: the same as s3_endpoint_url.
    s3_public_endpoint_url: str | None = None
    # The frontend's addresses, which the bucket lets upload to it (the browser PUTs straight to the bucket). JSON list.
    s3_cors_origins: list[str] = []
    # Chrome follows the playback redirect once and seeks on the bucket link itself, so a seek after this fails and
    # the player reloads its source (measured). 1 hour: the longest recording runs 61 minutes, so one link covers
    # watching it through, and the reload (checked in Chrome only) is rarely needed.
    playback_link_seconds: int = 3600
    upload_link_seconds: int = 3600  # the link only has to outlive the wait before the upload starts
    work_dir: Path = Path("work")  # local copies of videos while a job runs
    default_plugins: dict[str, str] = {}  # slot -> plugin; slots left out run their live plugin (LIVE_PLUGINS)
    stub_step_seconds: float = 0.0  # how long each stub step takes, for trying the run page's live views locally
    worker_poll_seconds: float = 1.0  # how long an idle worker waits before looking for a queued job again

    # Agents (backend/steps/analysis/AGENTS.md has the sources). API keys are not settings: the SDKs read
    # ANTHROPIC_API_KEY and GEMINI_API_KEY themselves.
    # Gemini requests in flight at once (the first pass names every scene). Not measured: 16 stays under the paid
    # tier's 1,500 requests a minute (a third-party figure, not Google's) if a request takes about a second; the SDK
    # retries a request that hits the rate limit.
    gemini_parallel_requests: PositiveInt = 16
    analysis_model: str = "claude-sonnet-5-5"
    analysis_effort: str = "high"  # high is Anthropic's recommended minimum for intelligence-sensitive work and
    #                                 Sonnet 5.5's default
    analysis_budget_usd: float = 20.0  # per step; the loop stops when it is passed (a measured hour cost $1.42-1.64)
    look_resolution: int = 70  # % of a thumbnail's size that look's sheets show by default
    proof_check_model: str = "claude-sonnet-5-5"  # until the blind cards pick Haiku 5.5 or Sonnet 5.5
    proof_check_effort: str = "high"  # the analysis agent's setting, for the same reason
    proof_check_budget_usd: float = 20.0  # per step; the analysis agent's limit
    # Cloudflare Access in front of the hosted API (deploy/AGENTS.md): the team domain
    # (https://<team>.cloudflareaccess.com) and the application's AUD tag. Unset in Docker Compose.
    access_team_domain: str | None = None
    access_aud: str | None = None
    chat_budget_usd: float | None = None  # per conversation; none by default: the API key's own spending limit

    def plugin_for(self, slot: str) -> str:
        if slot not in SLOTS:
            raise KeyError(slot)
        return self.default_plugins.get(slot, LIVE_PLUGINS[slot])
