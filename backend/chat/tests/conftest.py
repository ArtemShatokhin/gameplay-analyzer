import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from gameplay_agent_kit.loop import Agent, AgentConfig
from gameplay_agent_kit.saved import save_conversation
from gameplay_agent_kit.testing import FakeClient, reply, text
from gameplay_analysis.sonnet import AnalysisTools, conversation_prefix, system_prompt
from gameplay_chat import Chat
from gameplay_core.models import FrameKind, FrameRef, JobSpec, Report, Section, SectionSource, Video
from gameplay_core.roles import ROLES
from gameplay_core.steps import FirstPassOutput, SamplingOutput
from gameplay_core.testing import FakeObjectStore
from gameplay_db import Database
from gameplay_db.tables import Base
from gameplay_media.testing import make_clip


class Settings:
    look_resolution = 70
    analysis_model = "claude-sonnet-5-5"
    analysis_effort = "high"
    chat_budget_usd = None


@pytest.fixture
def world(tmp_path):
    """A finished run of a 3 s clip: its key frames and sections in the database, and (for `analysed`) its analysis
    conversation saved as the analysis step saves it."""
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db, objects = Database(engine), FakeObjectStore()
    clip = make_clip(tmp_path / "clip.mp4")
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4", duration=3.0, fps=10)
    db.add_video(video)
    job = db.add_job(JobSpec(video_id="v1"))
    frames = [FrameRef(video_id="v1", t=t, kind=FrameKind.settled) for t in (0.5, 1.5, 2.5)]
    db.save_output(job, "sampling", SamplingOutput(frames=frames))
    sections = [Section(video_id="v1", start=0, end=3, type="gameplay", source=SectionSource.first_pass)]
    db.save_output(job, "first_pass", FirstPassOutput(sections=sections))

    def chat(replies):
        client = FakeClient(replies)
        return Chat(db, objects, Settings(), InMemorySaver(), lambda v: clip, client), client

    def analysed():
        tools = AnalysisTools(objects, video, lambda: clip, frames, sections, 70)
        tools.reports = {r: Report(role=r, text="r") for r in ROLES}  # a finished analysis: nothing missing
        agent = Agent(
            FakeClient([reply(text("Done."))]),
            AgentConfig("claude-sonnet-5-5", "high", 20.0),
            system_prompt(70),
            tools,
            lambda u: None,
        )
        agent.run("Begin.")
        save_conversation(objects, conversation_prefix(job), agent)
        return agent

    return type(
        "World",
        (),
        dict(db=db, objects=objects, job=job, video=video, chat=staticmethod(chat), analysed=staticmethod(analysed)),
    )
