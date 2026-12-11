"""Draws the design document's figures as SVG: python docs/figures/make_figures.py (no dependencies).

Each figure is laid out by hand on a 900-unit-wide canvas, which the PDF prints 17 cm wide, so a 15-unit font prints
at about 8 pt. Text wraps to its box by an average glyph width (Arial, Cyrillic included)."""

from html import escape
from pathlib import Path

OUT = Path(__file__).parent
WIDTH = 900
FONT = "Arial, Helvetica, sans-serif"
GLYPH = 0.52  # average Arial glyph width, in font sizes

INK, MUTED, ARROW = "#1F2937", "#4B5563", "#4B5563"
PREP = ("#EAF2FB", "#3B6EA8")  # (fill, stroke) of each stage
PREP_MODEL = ("#D3E4F7", "#3B6EA8")
ANALYSIS = ("#F1ECFA", "#6B4FA3")
REVIEW = ("#FDF4E3", "#B7791F")
STORE = ("#F3F4F6", "#6B7280")
ERROR = ("#FDECEC", "#B42318")
OK = ("#EAF6EE", "#2F7D4A")
PLAIN = ("#FFFFFF", "#6B7280")


def wrap(text: str, width: float, size: float) -> list[str]:
    """Words of `text` in lines that fit `width` at font `size`; '\n' forces a break."""
    lines: list[str] = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and len(trial) * size * GLYPH > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


class Figure:
    def __init__(self, height: int):
        self.height = height
        self.parts: list[str] = []

    def text(self, x, y, s, size=15, weight="normal", anchor="start", color=INK, italic=False):
        style = ' font-style="italic"' if italic else ""
        self.parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'fill="{color}"{style}>{escape(s)}</text>'
        )

    def label(self, x, y, s, size=13, anchor="middle", italic=True):
        """Text on a white patch, so it stays readable where it crosses a line."""
        w = len(s) * size * GLYPH + 8
        left = {"start": x - 4, "middle": x - w / 2, "end": x - w + 4}[anchor]
        self.parts.append(f'<rect x="{left}" y="{y - size}" width="{w}" height="{size + 5}" fill="#FFFFFF"/>')
        self.text(x, y, s, size, "normal", anchor, MUTED, italic)

    def line(self, x1, y1, x2, y2, dashed=True):
        dash = ' stroke-dasharray="4 4"' if dashed else ""
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#9CA3AF" stroke-width="1.2"{dash}/>')

    def box(self, x, y, w, h, title, body="", colors=PLAIN, size=15, dashed=False, radius=8, title_size=None):
        """A rounded box with a bold title and wrapped body text, both centred vertically and horizontally."""
        fill, stroke = colors
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="1.5"{dash}/>'
        )
        ts = title_size or size + 1
        head = wrap(title, w - 16, ts) if title else []
        lines = wrap(body, w - 16, size) if body else []
        lead = 1.25
        total = len(head) * ts * lead + len(lines) * size * lead
        cy = y + (h - total) / 2 + ts * 0.9
        for line in head:
            self.text(x + w / 2, cy, line, ts, "bold", "middle")
            cy += ts * lead
        for line in lines:
            self.text(x + w / 2, cy, line, size, "normal", "middle", MUTED)
            cy += size * lead

    def group(self, x, y, w, h, label, colors, note="", dashed=False):
        """A stage: a tinted area with its label at the top left and a note at the top right."""
        fill, stroke = colors
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="1.5"{dash}/>'
        )
        self.text(x + 12, y + 22, label, 16, "bold", color=stroke)
        if note:
            self.text(x + w - 12, y + 22, note, 14, "bold", "end", stroke)

    def diamond(self, cx, cy, w, h, lines, colors=PLAIN, size=15):
        fill, stroke = colors
        pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
        self.parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        y = cy - (len(lines) - 1) * size * 0.62 + size * 0.35
        for line in lines:
            self.text(cx, y, line, size, "bold", "middle")
            y += size * 1.25

    def arrow(self, points, label="", label_at=None, dashed=False, size=13, anchor="middle"):
        """A polyline from the first point to the last, with a head at the end and an optional label."""
        d = " ".join(f"{x},{y}" for x, y in points)
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(
            f'<polyline points="{d}" fill="none" stroke="{ARROW}" stroke-width="1.6"{dash} marker-end="url(#head)"/>'
        )
        if label:
            (x1, y1), (x2, y2) = points[0], points[1]
            lx, ly = label_at or ((x1 + x2) / 2, (y1 + y2) / 2 - 6)
            self.text(lx, ly, label, size, "normal", anchor, MUTED, italic=True)

    def save(self, name: str) -> None:
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {self.height}" '
            f'width="{WIDTH}" height="{self.height}" font-family="{FONT}">\n'
            '<defs><marker id="head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{ARROW}"/></marker></defs>\n'
            '<rect width="100%" height="100%" fill="#FFFFFF"/>\n'
        )
        (OUT / f"{name}.svg").write_text(head + "\n".join(self.parts) + "\n</svg>\n", encoding="utf-8")


def pipeline() -> None:
    f = Figure(424)
    # row 1: the recording and the preprocessing stage
    f.box(0, 62, 110, 120, "Запись", "mp4, от 1 до 4 часов, в S3", STORE)
    f.group(135, 30, 765, 185, "Предобработка", PREP, "$0,16 за час · измерено")
    steps = [
        ("Метаданные", "длина, частота кадров, размер", "код"),
        ("Ключевые кадры", "первый и устоявшийся кадр каждой сцены", "код"),
        ("Типы экранов", "игра, меню, загрузка, реклама, система", "Gemini"),
        ("Тепловая карта", "кадры, где меняется обычно неподвижное", "код"),
        ("Части", "всплески изменений с названием: туториал, оффер…", "Gemini"),
        ("Кадры для агента", "около 600 из 109 тысяч", "код"),
    ]
    x, w, gap = 147, 114, 10
    for i, (title, body, who) in enumerate(steps):
        f.box(x, 45 + 10, w, 128, title, f"{body}\n({who})", PREP_MODEL if who == "Gemini" else PLAIN, 13, title_size=14)
        if i < len(steps) - 1:
            f.arrow([(x + w, 119), (x + w + gap, 119)])
        x += w + gap
    f.arrow([(110, 122), (135, 122)])
    f.text(147, 205, "Gemini Decision 1: недорогая модель, читает кадры. Код: OpenCV и PyAV.", 13, color=MUTED, italic=True)

    # row 2: analysis, review, storage, the analyst
    y, h = 265, 140
    f.group(0, 245, 330, 175, "Анализ", ANALYSIS, "$1,64 за час · измерено")
    f.box(12, y + 10, 306, h - 15, "Агент Claude Sonnet 5.5",
          "сам ходит по таймлайну (timeline, look, grab), записывает находки по чек-листу каждой роли "
          "с кадром-доказательством, пишет отчёт для роли", PLAIN, 13)
    f.group(350, 245, 255, 175, "Проверка", REVIEW, "по желанию · ≈ $1,86", dashed=True)
    f.box(362, y + 10, 231, h - 15, "Claude Sonnet 5.5",
          "отдельно по каждой находке: виден ли факт на её кадре? подтверждено, частично, неверно, "
          "не проверить", PLAIN, 13)
    f.box(625, y + 5, 120, h - 5, "PostgreSQL и S3", "находки, отчёты, кадры, стоимость", STORE, 13)
    f.box(765, y + 5, 135, h - 5, "Аналитик", "видео, находки с кадрами, отчёты, чат", STORE, 13)
    f.arrow([(840, 215), (840, 232), (165, 232), (165, 245)])  # preprocessing -> analysis
    f.arrow([(330, 335), (350, 335)])
    f.arrow([(605, 335), (625, 335)])
    f.arrow([(745, 335), (765, 335)])
    f.save("pipeline")


def infrastructure() -> None:
    f = Figure(350)
    f.box(0, 115, 120, 80, "Аналитик", "браузер", STORE)
    f.group(140, 70, 190, 170, "Cloudflare", PLAIN)
    f.box(152, 100, 166, 120, "Интерфейс", "React, TypeScript: игры, разборы, находки, чат", PLAIN, 13)
    f.group(350, 0, 410, 350, "Railway", PLAIN)
    f.box(362, 100, 160, 100, "API", "FastAPI: загрузки, задачи, результаты, кадры, чат", PLAIN, 13)
    f.box(585, 35, 160, 100, "PostgreSQL", "данные, очередь задач, контрольные точки LangGraph", PLAIN, 13)
    f.box(585, 175, 160, 90, "Воркеры × N", "LangGraph, по одной задаче на процесс", PLAIN, 13)
    f.box(362, 290, 383, 50, "S3-хранилище", "записи, карты изменений, кэш кадров", PLAIN, 13, title_size=14)
    f.box(780, 160, 120, 110, "API моделей", "Gemini: предобработка. Claude: анализ, чат", PREP_MODEL, 13)
    f.arrow([(120, 155), (152, 155)])
    f.arrow([(318, 150), (362, 150)])
    f.arrow([(522, 125), (585, 95)], "задача", (545, 98), anchor="middle")
    f.arrow([(665, 175), (665, 135)], "берут задачу", (673, 160), anchor="start")
    f.arrow([(745, 220), (780, 220)])
    f.arrow([(665, 265), (665, 290)])
    f.arrow([(442, 200), (442, 290)], "кадры по запросу", (450, 250), anchor="start")
    f.arrow([(60, 195), (60, 315), (362, 315)], dashed=True)
    f.text(70, 278, "загрузка и просмотр видео", 13, color=MUTED, italic=True)
    f.text(70, 296, "по подписанной ссылке", 13, color=MUTED, italic=True)
    f.save("infrastructure")


def failure() -> None:
    f = Figure(250)
    f.box(0, 100, 120, 60, "Шаг падает", "", ERROR)
    f.diamond(250, 130, 180, 110, ["Временная", "ошибка?"])
    f.text(250, 205, "429, таймаут, 5xx", 13, anchor="middle", color=MUTED, italic=True)
    f.box(160, 0, 180, 46, "Повтор с паузой", "до 3 попыток", OK, 13)
    f.box(430, 85, 200, 90, "Задача остановлена", "failed или budget; интерфейс показывает шаг и ошибку", ERROR, 13)
    f.box(680, 15, 220, 100, "Retry", "продолжает с упавшего шага; готовые шаги не повторяются", OK, 13)
    f.box(680, 140, 220, 100, "Перезапуск этапа", "предобработка, анализ или проверка заново с контрольной "
          "точки перед этапом", PLAIN, 13)
    f.arrow([(120, 130), (160, 130)])
    f.arrow([(250, 75), (250, 46)], "да", (258, 66), anchor="start")
    f.arrow([(160, 23), (60, 23), (60, 100)])
    f.arrow([(340, 23), (530, 23), (530, 85)], dashed=True)
    f.text(435, 15, "3 попытки не помогли", 13, anchor="middle", color=MUTED, italic=True)
    f.arrow([(340, 130), (430, 130)], "нет", (385, 122))
    f.arrow([(630, 115), (680, 65)])
    f.arrow([(630, 145), (680, 190)])
    f.save("failure")


def code_map() -> None:
    """The packages and which imports which (arrows point at what is imported)."""
    f = Figure(520)
    f.box(0, 0, 300, 60, "frontend", "React, TypeScript; клиент API сгенерирован из OpenAPI", STORE, 13)
    f.box(0, 95, 300, 70, "api", "FastAPI: загрузки, задачи, результаты, кадры, чат; задачи только ставит в очередь",
          PLAIN, 13)
    f.box(600, 95, 300, 70, "worker", "берёт задачу из очереди и запускает граф задачи", PLAIN, 13)
    f.box(0, 200, 240, 70, "chat", "чат аналитика: продолжает разговор агента анализа", PLAIN, 13)
    f.box(330, 200, 240, 70, "db", "SQLAlchemy, Alembic: очередь задач, результаты", PLAIN, 13)
    f.box(600, 200, 300, 70, "pipeline", "граф LangGraph: этапы, повторы, контрольные точки, сбои по заказу", PLAIN,
          13)
    f.group(0, 305, 900, 115, "steps: по пакету на шаг, в каждом настоящий плагин и заглушка stub", PREP)
    slots = [("ingest", "pyav"), ("sampling", "scenes"), ("first_pass", "gemini"), ("heatmap", "lasting"),
             ("segments", "gemini"), ("default_set", "trips"), ("analysis", "sonnet"), ("proof_check", "claude")]
    x, w = 10, 103
    for slot, real in slots:
        f.box(x, 340, w, 68, slot, real, PLAIN, 13, title_size=13)
        x += w + 8
    f.box(0, 450, 200, 65, "agent_kit", "цикл агента Claude, look и grab", PLAIN, 13)
    f.box(230, 450, 200, 65, "media", "декодирование, кадры, листы миниатюр", PLAIN, 13)
    f.box(460, 450, 440, 65, "core", "контракты: модели, интерфейс шага, реестр, протоколы хранилищ, настройки",
          ANALYSIS, 13)
    f.arrow([(150, 60), (150, 95)], "HTTP", (158, 83), anchor="start")
    f.arrow([(120, 165), (120, 200)])
    f.arrow([(300, 145), (400, 200)])
    f.arrow([(600, 145), (500, 200)])
    f.arrow([(750, 165), (750, 200)])
    f.arrow([(750, 270), (750, 305)], "находит шаги через реестр (entry points)", (742, 292), anchor="end")
    f.label(560, 438, "все пакеты импортируют core; шаги ещё media, агенты ещё agent_kit", 13)
    f.save("code_map")


def run_sequence() -> None:
    """One run from the analyst's click to the proof frame on screen."""
    f = Figure(525)
    cols = {"Браузер": 70, "API": 290, "PostgreSQL": 480, "Воркер": 660, "S3": 830}
    for name, x in cols.items():
        f.box(x - 70, 0, 140, 40, name, "", STORE, 14)
        f.line(x, 40, x, 520)
    rows = [
        ("Браузер", "API", "1. POST /uploads: подписанная ссылка"),
        ("Браузер", "S3", "2. PUT записи прямо в хранилище"),
        ("Браузер", "API", "3. POST /uploads/{id}/complete"),
        ("Браузер", "API", "4. POST /jobs: «Анализировать»"),
        ("API", "PostgreSQL", "5. строка jobs: queued"),
        ("Воркер", "PostgreSQL", "6. забирает задачу (SKIP LOCKED)"),
        ("Воркер", "S3", "7. скачивает запись"),
        ("Воркер", "PostgreSQL", "8. после каждого шага: результат и контрольная точка"),
        ("Воркер", "PostgreSQL", "9. находки, отчёты; задача succeeded"),
        ("Браузер", "API", "10. GET /jobs/{id} каждые 2 с, находки"),
        ("Браузер", "API", "11. GET /videos/{id}/frame?t=…"),
        ("API", "S3", "12. кадр из записи, в кэш"),
        ("API", "Браузер", "13. JPEG: кадр-доказательство"),
    ]
    y = 76
    for a, b, text in rows:
        x1, x2 = cols[a], cols[b]
        end = x2 - 4 if x2 > x1 else x2 + 4
        f.arrow([(x1, y), (end, y)], dashed=a == "API" and b == "Браузер")
        f.label((x1 + x2) / 2, y - 6, text, 13)
        y += 35
    f.save("run_sequence")


if __name__ == "__main__":
    pipeline()
    infrastructure()
    failure()
    code_map()
    run_sequence()
