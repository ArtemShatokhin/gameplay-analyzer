"""Contact sheets: stamped thumbnails pasted into one JPEG, as many as fit one image that Claude's vision keeps
without shrinking it, with white space between the tiles. Deterministic (the same frames give the same bytes), so a
rebuilt request hits the prompt cache."""

import io

from PIL import Image

from gameplay_media.images import STAMP_QUALITY, stamped

LONG_EDGE = 2576  # px, the longest edge an image keeps in the high-resolution tier (Anthropic's vision docs)
MAX_IMAGE_TOKENS = 4784  # visual tokens one image may use in that tier
TOKEN_PX = 28  # one visual token is a 28x28-px patch
GAP = 18  # px of white between two tiles, across and down: with tiles touching, the next row's time strip sat right
#           under a tile and read as its caption.
WHITE = (255, 255, 255)


def tokens(w: int, h: int) -> int:
    return -(-w // TOKEN_PX) * -(-h // TOKEN_PX)


def _span(n: int, cell: int) -> int:
    """px of n cells side by side with a gap between each two."""
    return n * cell + (n - 1) * GAP


def _height(rows: int, ch: int) -> int:
    """px of rows of cells with a gap between each two, plus a margin of GAP above the first row and below the last."""
    return _span(rows, ch) + 2 * GAP


def sheet_grid(cw: int, ch: int) -> tuple[int, int]:
    """(cols, rows): the most cells of cw x ch px, with gaps between them and margins above and below, that fit one
    image without it being shrunk."""
    best = (0, 1, 1)
    for cols in range(1, LONG_EDGE // cw + 1):
        for rows in range(1, LONG_EDGE // ch + 1):
            w, h = _span(cols, cw), _height(rows, ch)
            if max(w, h) <= LONG_EDGE and tokens(w, h) <= MAX_IMAGE_TOKENS and cols * rows > best[0]:
                best = (cols * rows, cols, rows)
    return best[1], best[2]


def sheets(frames: list[tuple[float, bytes]], resolution: int = 100) -> list[tuple[list[float], bytes]]:
    """JPEG contact sheets of (t, thumbnail JPEG) frames, each stamped with its time and scaled to `resolution`
    percent, in time order left to right and top to bottom, with white space between the tiles and above and below
    them. Returns (the sheet's times, its JPEG) per sheet."""
    cells = [Image.open(io.BytesIO(stamped(jpeg, t, resolution))).convert("RGB") for t, jpeg in frames]
    if not cells:
        return []
    cw, ch = max(c.size[0] for c in cells), max(c.size[1] for c in cells)
    cols, rows = sheet_grid(cw, ch)
    out = []
    for i in range(0, len(cells), cols * rows):
        part = cells[i : i + cols * rows]
        used_rows = -(-len(part) // cols)
        sheet = Image.new("RGB", (_span(min(cols, len(part)), cw), _height(used_rows, ch)), WHITE)
        for j, c in enumerate(part):
            sheet.paste(c, ((j % cols) * (cw + GAP), GAP + (j // cols) * (ch + GAP)))
        buf = io.BytesIO()
        sheet.save(buf, format="JPEG", quality=STAMP_QUALITY)  # 95
        out.append(([t for t, _ in frames[i : i + cols * rows]], buf.getvalue()))
    return out
