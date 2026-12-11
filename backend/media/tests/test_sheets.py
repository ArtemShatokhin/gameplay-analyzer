import io

import pytest
from PIL import Image

from gameplay_media.images import STRIP
from gameplay_media.sheets import GAP, LONG_EDGE, MAX_IMAGE_TOKENS, sheet_grid, sheets, tokens


def jpeg(w, h, grey=120):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (grey, grey, grey)).save(buf, format="JPEG")
    return buf.getvalue()


def size(data):
    return Image.open(io.BytesIO(data)).size


def fits(w, h):
    return max(w, h) <= LONG_EDGE and tokens(w, h) <= MAX_IMAGE_TOKENS


def span(n, cell):
    """n cells side by side with a gap between each two."""
    return n * cell + (n - 1) * GAP


def height(rows, ch):
    """rows of cells with a gap between each two and a margin above the first and below the last."""
    return span(rows, ch) + 2 * GAP


@pytest.mark.parametrize("cw, ch", [(180, 417), (126, 300), (180, 109)])  # portrait, 70% portrait, landscape
def test_sheet_grid_is_the_most_cells_that_fit_one_image(cw, ch):
    cols, rows = sheet_grid(cw, ch)
    assert fits(span(cols, cw), height(rows, ch))
    assert not fits(span(cols + 1, cw), height(rows, ch)) or not fits(span(cols, cw), height(rows + 1, ch))


def test_tiles_are_separated_by_white_space_so_a_label_cannot_pass_for_the_tile_above():
    """With tiles touching, the next row's time strip sat right under a tile and read as its caption. White space also
    runs above the first row and below the last."""
    frames = [(float(i), jpeg(180, 389)) for i in range(12)]
    (times, data), *_ = sheets(frames, 100)
    sheet = Image.open(io.BytesIO(data)).convert("L")
    cw, ch = 180, 389 + STRIP
    cols, rows = sheet_grid(cw, ch)
    w, h = span(cols, cw), height(2, ch)  # 12 frames fill one row and part of a second
    assert sheet.size == (w, h)
    xs = range(0, w, 7)
    between_columns = [sheet.getpixel((cw + GAP // 2, y)) for y in range(GAP, GAP + ch, 7)]
    between_rows = [sheet.getpixel((x, GAP + ch + GAP // 2)) for x in xs]
    above_and_below = [sheet.getpixel((x, y)) for x in xs for y in (GAP // 2, h - GAP // 2)]
    assert min(between_columns + between_rows + above_and_below) > 240
    second_tile = (cw + GAP + cw // 2, GAP + STRIP + 389 // 2)  # the middle of the second tile's frame
    assert abs(sheet.getpixel(second_tile) - 120) < 10


def test_tokens_count_28_px_patches_rounding_up():
    assert tokens(28, 28) == 1 and tokens(29, 28) == 2 and tokens(2576, 1456) == 92 * 52


def test_sheets_run_in_time_order_and_hold_more_frames_at_a_lower_resolution():
    frames = [(float(i), jpeg(180, 389)) for i in range(120)]
    full, low = sheets(frames, 100), sheets(frames, 70)
    assert len(full[0][0]) < len(low[0][0])
    assert [t for part, _ in full for t in part] == [float(i) for i in range(120)]
    assert all(fits(*size(data)) for _, data in full + low)


def test_sheets_are_deterministic_so_the_prompt_cache_holds():
    frames = [(float(i), jpeg(180, 389, grey=10 * i)) for i in range(12)]
    assert sheets(frames, 70) == sheets(frames, 70)
