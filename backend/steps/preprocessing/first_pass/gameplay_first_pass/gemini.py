"""first_pass.gemini: Gemini Decision 1 names each scene's screen with one of the five section types, then the ad rules
turn the answers into sections. The default first pass: 99.2% of Pixel Flow's and 98.6% of Clash of Clans' frames agree
with the hand labels, about $0.045 an hour of video.

Model:  gemini-decision-1 (gameplay_agent_kit.gemini).
Call:   one request per scene, `gemini_parallel_requests` (a setting) in flight at once: its first frame's
        thumbnail as the only input, and one choice question over the section types with their definitions and
        SECTION_RULE (core). No neighbouring frames: the Decisions API takes no conversation. The prompts never
        name the game, although the runs measured above named it.
Rules:  join_ads, then short_ads_to_neighbours (rules.py).
"""

from typing import Any

from gameplay_agent_kit.gemini import RECORDING, ask, gemini_client, image_block, usage
from gameplay_agent_kit.parallel import in_parallel
from gameplay_core.models import FrameRef
from gameplay_core.roles import SECTION_RULE, SECTION_TYPES
from gameplay_core.steps import FirstPassInput, FirstPassOutput, StepContext
from gameplay_first_pass.rules import join_ads, scene_starts, sections, short_ads_to_neighbours
from gameplay_media.frames import cached_frame

RESOLUTION = "low"  # the thumbnails have a 180 px short side; "low" allows up to 280 tokens per image, so a higher
#                     setting cannot add detail the frame does not have


def question() -> dict:
    """One choice question over the section types, with their definitions and the section rule."""
    return {
        "type": "choice",
        "instructions": f"The image is a key frame from {RECORDING}, shrunk to low resolution. Which type of screen "
        f"does it show? {SECTION_RULE}",
        "criteria": SECTION_TYPES,
    }


def decision_input(jpeg: bytes) -> list[dict]:
    """The frame as the request's only input block."""
    return [image_block(jpeg, RESOLUTION)]


class GeminiFirstPass:
    slot, name, version = "first_pass", "gemini", "1"

    def __init__(self, client: Any = None):
        self.client = client  # a fake in tests; the real client is built on first use

    def run(self, ctx: StepContext, inputs: FirstPassInput) -> FirstPassOutput:
        video = inputs.video
        if not video.duration:
            raise ValueError(f"video {video.id} has no duration; run ingest first")
        client = self.client or gemini_client()
        starts = scene_starts(inputs.frames)

        def name(fr: FrameRef) -> tuple[str, int]:
            jpeg = cached_frame(ctx.store, video, fr.t, "thumb", lambda: ctx.video_path(video))
            (screen, _), tokens = ask(client, decision_input(jpeg), question(), key="screen_type")
            return screen, tokens

        named = 0

        def record(_: int, answer: tuple[str, int]) -> None:
            nonlocal named
            named += 1
            ctx.record_usage(usage(answer[1]))
            ctx.progress("Naming each scene's screen", named, len(starts))

        ctx.progress("Naming each scene's screen", 0, len(starts))
        answers = in_parallel(name, starts, ctx.settings.gemini_parallel_requests, record)
        types = [ty for ty, _ in answers]
        times = [fr.t for fr in starts]
        types = short_ads_to_neighbours(join_ads(types), times, end=video.duration)
        return FirstPassOutput(sections=sections(video, list(zip(times, types, strict=True))))
