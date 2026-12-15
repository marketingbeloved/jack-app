"""Content Plan — June 2026 as a week-by-week calendar grid (matches Darya's Google Sheets layout)."""

from __future__ import annotations

import base64
import html
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import streamlit as st

_URL_RE = re.compile(r"https?://[^\s)\]]+")

# ─── Команда: кто отвечает за пост (аватарка в углу ячейки) ──────────────────
# Исполнитель выбирается ЯВНО на каждом посте (поле "owner" = slug имени), список
# берётся из живой команды (общая база). Известным людям — фирменный цвет/инициал,
# новым — цвет из палитры + первая буква имени.
_AVATARS_DIR = Path(__file__).resolve().parent.parent / "assets" / "avatars"
# gen — имя в родительном падеже («для Вики», «от Дины»); role — для какого ТЗ (graphics/video).
_OWNER_STYLE = {
    "vika":  {"name": "Вика",  "gen": "Вики",  "dat": "Вике",  "initial": "В", "color": "#3D7EDB", "role": "graphics"},
    "dina":  {"name": "Дина",  "gen": "Дины",  "dat": "Дине",  "initial": "Д", "color": "#D9568C", "role": "video"},
    "tanya": {"name": "Таня",  "gen": "Тани",  "dat": "Тане",  "initial": "Т", "color": "#E0902B", "role": "TOBYDIC"},
    "darya": {"name": "Дарья", "gen": "Дарьи", "dat": "Дарье", "initial": "Д", "color": "#2BB58C", "role": "admin"},
    "maria": {"name": "Мария", "gen": "Марии", "dat": "Марии", "initial": "М", "color": "#7A5FC2", "role": "smm"},
}
_PALETTE = ["#7A5FC2", "#2BB58C", "#C2557A", "#4F9D69", "#B5642B", "#5566C2"]

# Легаси-посевы без поля owner: эти ID исторически были на Вике, остальное — Дина.
_VIKA_IDS = {"p0206a", "p0806a", "p1606a", "p2206a", "p3006a", "p0306a", "p1006a"}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _team_owners() -> dict:
    """slug→{name,initial,color} по ЖИВОЙ команде (из общей базы). Меняешь команду в
    сайдбаре — список исполнителей на постах меняется сразу у всех."""
    try:
        from models import shared_store
        team = shared_store.get_team()
    except Exception:
        team = []
    owners: dict = {}
    for i, m in enumerate(team):
        nm = (m.get("name") or "").strip()
        if not nm:
            continue
        s = _slug(nm)
        base = dict(_OWNER_STYLE[s]) if s in _OWNER_STYLE else {
            "name": nm, "gen": nm, "initial": nm[0].upper(), "color": _PALETTE[i % len(_PALETTE)]}
        # роль из живой команды важнее (Сергей может её менять), но не затираем фирменную пустой
        if m.get("role"):
            base["role"] = str(m["role"]).strip()
        base.setdefault("role", "")
        base.setdefault("gen", base["name"])
        base.setdefault("dat", base["name"])
        owners[s] = base
    return owners


def _owner_meta(slug: str, owners: dict | None = None) -> dict:
    """Стиль аватарки для slug: из живой команды → из фирменного словаря → серая заглушка."""
    if owners and slug in owners:
        return owners[slug]
    if slug in _OWNER_STYLE:
        return dict(_OWNER_STYLE[slug])
    return {"name": slug.title() or "?", "gen": slug.title() or "?",
            "dat": slug.title() or "?", "initial": (slug[:1].upper() or "?"),
            "color": "#8A93A3", "role": ""}


def _owner_of(item: dict) -> str:
    """Явно выбранный исполнитель; для старых постов без поля — легаси-правило."""
    o = item.get("owner")
    if o:
        return o
    return "vika" if item.get("id") in _VIKA_IDS else "dina"


_AVATAR_CACHE: dict = {}


def _avatar_src(owner: str) -> str:
    """data: URI фото из assets/avatars/<owner>.(png|jpg|jpeg|webp). Кэш по mtime файла."""
    for ext in ("png", "jpg", "jpeg", "webp"):
        f = _AVATARS_DIR / f"{owner}.{ext}"
        if f.exists():
            key = (owner, f.stat().st_mtime)
            if key in _AVATAR_CACHE:
                return _AVATAR_CACHE[key]
            mime = "jpeg" if ext in ("jpg", "jpeg") else ext
            uri = f"data:image/{mime};base64," + base64.b64encode(f.read_bytes()).decode()
            _AVATAR_CACHE[key] = uri
            return uri
    # No local file (e.g. in the cloud) → load the photo from Supabase (kept private,
    # NOT in the public repo). Cached once per process.
    return _db_avatar(owner)


_AVATAR_DB_CACHE: dict = {}


def _db_avatar(owner: str) -> str:
    """Avatar data-URI из Supabase (__avatar_<slug>__.b64) — напрямую, минуя
    plan_briefs.load_all() (тот выбрасывает все '__'-строки и прятал бы фото).
    Кэш по процессу, ленивая загрузка по slug."""
    if owner in _AVATAR_DB_CACHE:
        return _AVATAR_DB_CACHE[owner]
    try:
        from models import shared_store
        uri = shared_store.get_avatar(owner)
        if uri:
            _AVATAR_DB_CACHE[owner] = uri
        return uri
    except Exception:
        return ""


def _avatar_html(slug: str, owners: dict | None = None) -> str:
    o = _owner_meta(slug, owners)
    src = _avatar_src(slug)
    inner = (f'<img src="{src}" alt="{o["name"]}">' if src else f'<span>{o["initial"]}</span>')
    return f'<div class="avatar" title="{o["name"]}" style="background:{o["color"]};">{inner}</div>'


def _save_avatar(owner: str, uploaded) -> None:
    """Save an uploaded photo as the avatar for owner: local file (Mac) + общая база (облако)."""
    _AVATARS_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = _AVATARS_DIR / f"{owner}.{ext}"
        if p.exists():
            p.unlink()
    name = (uploaded.name or "").lower()
    ext = "jpg" if name.endswith((".jpg", ".jpeg")) else ("webp" if name.endswith(".webp") else "png")
    raw = uploaded.getvalue()
    (_AVATARS_DIR / f"{owner}.{ext}").write_bytes(raw)
    # Дублируем в общую базу, чтобы фото пережило ребут облака и увидела вся команда.
    try:
        from models import shared_store
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        uri = f"data:image/{mime};base64," + base64.b64encode(raw).decode()
        shared_store.put_avatar(owner, uri)
        _AVATAR_DB_CACHE[owner] = uri  # видно сразу, без повторной загрузки из базы
    except Exception:
        pass


def _avatar_uploader(owners: dict) -> None:
    """In-app upload фото для всей команды — кружки в углу постов станут фотографиями."""
    with st.expander("👤 Фото команды — поставь аватарки", expanded=False):
        st.caption("Выбери фото с компа для любого члена команды — кружок в углу его постов станет фотографией.")
        members = list(owners.items())
        for row_start in range(0, len(members), 2):
            cols = st.columns(2)
            for (slug, o), col in zip(members[row_start:row_start + 2], cols):
                with col:
                    cur = _avatar_src(slug)
                    if cur:
                        st.markdown(
                            f'<img src="{cur}" style="width:56px;height:56px;border-radius:50%;'
                            f'object-fit:cover;border:2px solid {o["color"]};">',
                            unsafe_allow_html=True,
                        )
                    up = st.file_uploader(f"Фото — {o['name']}", type=["png", "jpg", "jpeg", "webp"],
                                          key=f"av_up_{slug}")
                    if up is not None:
                        sig = f"{up.name}:{up.size}"
                        if st.session_state.get(f"av_sig_{slug}") != sig:
                            _save_avatar(slug, up)
                            st.session_state[f"av_sig_{slug}"] = sig
                            st.success(f"Готово — фото {o['name']} в кружках ✅")
                            st.rerun()


def _now() -> str:
    return datetime.now().strftime("%d.%m %H:%M")


def _clickable_links(field: str) -> str:
    """Turn a link field (one or several URLs) into clickable markdown links."""
    urls = _URL_RE.findall(field or "")
    if not urls:
        return ""
    if len(urls) == 1:
        return f"[открыть ссылку →]({urls[0]})"
    return " · ".join(f"[ссылка {i + 1} →]({u})" for i, u in enumerate(urls))


def _linkify(text: str) -> str:
    """Make bare URLs in the ТЗ clickable, without breaking existing [text](url) links."""
    # Skip URLs that are already the target of a markdown link: preceded by '(' .
    return re.sub(r"(?<!\()(https?://[^\s)\]]+)", r"[\1](\1)", text or "")


# ─── Формат поста — что именно снимаем/рисуем ────────────────────────────────
# Выбирается при заведении поста в ячейке и уходит Джеку в ТЗ: без формата он
# угадывал «рилс или карусель» сам, и Вика с Диной получали не то, что ждали.
POST_FORMATS = {
    "": "— не указан",
    "reel": "🎬 рилс",
    "carousel": "🖼 карусель",
    "animation": "✨ анимация",
    "static": "🖼 статика",
    "lifestyle": "📷 life pic (статичное фото)",
    "blogger_photo": "🐶 фото от блогера",
    "promo": "🏷 промо / акция",
}


# ─── Colour system — Дарины 3 категории + белый (некрашеный) ─────────────────
# Цвет ставится ЯВНО на каждый пост (поле "type"), как в Google-таблице — не авто.
TYPE_COLORS = {
    "engaging": {"bg": "#D9F0D1", "border": "#86C45E", "text": "#3A6B2A", "label": "Вовлекающий"},
    "selling":  {"bg": "#F4C7C7", "border": "#E68585", "text": "#8E2424", "label": "Продающий"},
    "viral":    {"bg": "#D7CBE8", "border": "#A88FCE", "text": "#553A8B", "label": "Вирусный"},
    "neutral":  {"bg": "#FFFFFF", "border": "#D9E2EE", "text": "#2B2A28", "label": ""},
}


# ─── Plan data — keyed by date (DD.MM) ──────────────────────────────────────
# Перенос 1-в-1 из реального Google-КП Дарьи (июнь 2026). Mon–Fri заполнены,
# выходные пустые. "type" = цвет ячейки как в таблице: engaging(зел)/selling(крас)/
# viral(фиол)/neutral(бел). "pillar" — для контекста ТЗ (Джеку), на цвет не влияет.
_PLAN_BELOVEDPETS: dict[str, list[dict]] = {
    # неделя 1
    "02.06": [{"id": "p0206a", "title": "фото от блогера", "type": "engaging", "pillar": "Community / UGC"}],
    "03.06": [{"id": "p0306a", "title": "hemp oil carousel canada", "type": "selling", "pillar": "Product Highlight"}],
    "04.06": [{"id": "p0406a", "title": "uk new liquids reel", "type": "neutral", "pillar": "Product Highlight"}],
    "05.06": [{"id": "p0506a", "title": "tuna mix life pic red cat", "type": "neutral", "pillar": "Product Highlight"}],

    # неделя 2
    "08.06": [{"id": "p0806a", "title": "фото от блогера", "type": "engaging", "pillar": "Community / UGC"}],
    "09.06": [{"id": "p0906a", "title": "life pic flea spot on", "type": "neutral", "pillar": "Product Highlight"}],
    "10.06": [{"id": "p1006a", "title": "eye wipes carousel uk", "type": "selling", "pillar": "Product Highlight"}],
    "11.06": [{"id": "p1106a", "title": "faire canada reel invite", "type": "selling", "pillar": "Faire B2B"}],
    "12.06": [{"id": "p1206a", "title": "life pic chicken cubes", "type": "neutral", "pillar": "Product Highlight"}],

    # неделя 3
    "15.06": [{"id": "p1506a", "title": "resize amazon video duck strips", "type": "neutral", "pillar": "Amazon Video"}],
    "16.06": [{"id": "p1606a", "title": "фото от блогера", "type": "engaging", "pillar": "Community / UGC"}],
    "17.06": [{"id": "p1706a", "title": "amazon prime day canada", "type": "neutral", "pillar": "Promo / Discount"}],
    "18.06": [{"id": "p1806a", "title": "faire uk reel invite", "type": "selling", "pillar": "Faire B2B"}],
    "19.06": [{"id": "p1906a", "title": "amazon prime day uk", "type": "neutral", "pillar": "Promo / Discount"}],

    # неделя 4
    "22.06": [{"id": "p2206a", "title": "фото от блогера", "type": "engaging", "pillar": "Community / UGC"}],
    "23.06": [{"id": "p2306a", "title": "reel follow up amazon prime day uk and ca", "type": "neutral", "pillar": "Promo / Discount"}],
    "24.06": [{"id": "p2406a", "title": "subscribe & save canada amazon", "type": "selling", "pillar": "Promo / Discount"}],
    "25.06": [{"id": "p2506a", "title": "reel invite to fb group amazon blogers", "type": "neutral", "pillar": "Community / UGC"}],
    "26.06": [{"id": "p2606a", "title": "cat podcast new", "type": "viral", "pillar": "Trend"}],

    # неделя 5
    "29.06": [{"id": "p2906a", "title": "subscribe & save uk amazon", "type": "selling", "pillar": "Promo / Discount"}],
    "30.06": [{"id": "p3006a", "title": "фото от блогера", "type": "engaging", "pillar": "Community / UGC"}],
}

# TODO TOBYDIC: вставить реальный июньский план Тани (даты+темы), как у BelovedPets.
# Пока пусто — Таня увидит каркас календаря без потерь BP-плана.
_PLAN_TOBYDIC: dict[str, list[dict]] = {}

# План по бренду — render() берёт нужный по st.session_state["brand"].
PLANS_BY_BRAND: dict[str, dict[str, list[dict]]] = {
    "BelovedPets": _PLAN_BELOVEDPETS,
    "Tobydic": _PLAN_TOBYDIC,
}

# ─── Какие месяцы показывает календарь ───────────────────────────────────────
# Раньше список месяцев был вписан в код руками, и каждый новый месяц приходилось
# просить добавить: 28 сентября нельзя было завести пост на 1 октября, потому что
# октября просто не существовало в селекторе. Теперь месяцы считаются от сегодняшней
# даты и уходят вперёд на горизонт планирования — 1 октября в списке сразу есть
# ноябрь и декабрь. Просить добавить месяц больше не нужно никогда.
_RU_MONTHS = ("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль",
              "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")

# На сколько месяцев вперёд открыт календарь (горизонт планирования).
PLAN_AHEAD_MONTHS = 3
# За сколько дней до конца месяца календарь начинает ОТКРЫВАТЬСЯ на следующем:
# в последнюю неделю текущий месяц уже прожит, планируют следующий.
SWITCH_DEFAULT_DAYS_LEFT = 7


def month_label(year: int, month: int) -> str:
    """«Октябрь 2026» — подпись месяца в селекторе и в разделителе календаря."""
    return f"{_RU_MONTHS[month - 1]} {year}"


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    i = year * 12 + (month - 1) + delta
    return i // 12, i % 12 + 1


def months_available(today: date | None = None, plan: dict | None = None) -> dict:
    """Месяцы календаря по порядку: прошлый, текущий и PLAN_AHEAD_MONTHS вперёд.

    `plan` больше ни на что не влияет — месяцы вперёд открыты всегда; параметр
    оставлен, чтобы не ломать вызовы.
    """
    today = today or date.today()
    out: dict = {}
    for delta in range(-1, PLAN_AHEAD_MONTHS + 1):
        y, m = _shift_month(today.year, today.month, delta)
        out[month_label(y, m)] = (y, m)
    return out


def default_month(today: date | None = None) -> tuple[int, int]:
    """Месяц, который открывается сам: в последнюю неделю — уже следующий."""
    today = today or date.today()
    cy, cm = today.year, today.month
    last_day = ((date(cy + 1, 1, 1) if cm == 12 else date(cy, cm + 1, 1)) - timedelta(days=1)).day
    if last_day - today.day + 1 <= SWITCH_DEFAULT_DAYS_LEFT:
        return _shift_month(cy, cm, 1)
    return cy, cm


def views_available(today: date | None = None, plan: dict | None = None) -> dict:
    """Периоды для селектора «Период». Первый в списке открывается по умолчанию.

    Открывается тот месяц, который сейчас планируют: текущий, а в последнюю неделю —
    уже следующий (в конце сентября работа идёт над октябрём, открывать прожитый
    сентябрь бессмысленно). Дальше по списку — остальные месяцы горизонта вперёд
    (1 октября это ноябрь и декабрь), совмещённый вид двух соседних месяцев и
    прошлый месяц — заглянуть в то, что уже вышло. Июнь-август лежат в базе там же,
    просто вне этого списка (бэкап — cache/backups/plan-2026-09-07.json).
    """
    today = today or date.today()
    cy, cm = today.year, today.month
    dy, dm = default_month(today)
    py, pm = _shift_month(cy, cm, -1)
    ny, nm = _shift_month(dy, dm, 1)

    months = months_available(today, plan)
    prev_label = month_label(py, pm)
    default_label = month_label(dy, dm)

    views: dict = {default_label: [months[default_label]]}
    # дальше — хронологически все остальные месяцы горизонта, прошлый в самый конец
    for label, (y, m) in months.items():
        if label in (default_label, prev_label):
            continue
        views[label] = [(y, m)]
    # совмещённый вид: открытый месяц + следующий за ним (так удобно переносить посты)
    if month_label(ny, nm) in months:
        views[f"{_RU_MONTHS[dm - 1]} + {month_label(ny, nm)}"] = [(dy, dm), (ny, nm)]
    views[prev_label] = [months[prev_label]]
    return views


# ─── Каналы — у Threads свой календарь ───────────────────────────────────────
# Threads — канал узнаваемости без продаж (решение Марии, 2026-11-03), поэтому его
# план живёт отдельно (ключ plan_<brand>_threads) и не мешается с IG/TikTok.
# Переключатель канала — вверху страницы; всё ниже читает его из session_state.
CHANNELS = {"main": "📸 Instagram / TikTok", "threads": "🧵 Threads", "substack": "📰 Substack"}

# Substack (бриф Марии, 2026-12-14, проект BP-Work/09 Substack): письмо раз в неделю
# (вс 8:00 NY) + 5 Notes в неделю (будни вечером NY). Три автора по рубрикам:
# Health — Дарья, Behavior — Маша, Ingredients — Таня. Только тексты: ТЗ Вике отсюда
# не ставим (у неё всё есть).
SUBSTACK_FORMATS = {
    "": "— не указан",
    "article": "✉️ письмо (вс 8:00 NY)",
    "note": "✏️ Note (шаблон не выбран)",
    # 5 шаблонов Вики 1080×1350 — текст на карточке строго в лимиты шаблона
    "note_quote": "💬 Note · цитата",
    "note_mythfact": "❌ Note · миф / факт",
    "note_checklist": "✅ Note · чек-лист",
    "note_infographic": "📊 Note · инфографика",
    "note_photo": "📷 Note · фото с подписью",
}
SUBSTACK_TEXT_FORMATS = tuple(SUBSTACK_FORMATS)
SUBSTACK_RUBRICS = ("Health", "Behavior", "Ingredients")

THREADS_FORMATS = {
    "": "— не указан",
    "question": "❓ вопрос дня",
    "thread": "🧵 ветка-польза",
    "opinion": "💬 мнение / опрос",
    "story": "🧡 история / сообщество",
    "photo": "📸 игра / ветка с фото",
}
# Рубрика из плана → формат (для загрузки плана из ресёрча).
# Порядок важен: «фото-ветка» — это фото, а не ветка-польза.
_THREADS_RUBRIC_FMT = (("фото", "photo"), ("игра", "photo"), ("пропуск", "photo"),
                       ("ветка", "thread"), ("вопрос", "question"), ("мнение", "opinion"),
                       ("опрос", "opinion"), ("разговор", "opinion"), ("истори", "story"),
                       ("сообществ", "story"), ("праздник", "story"))
_THREADS_SEEDS = {  # бренд → (файл плана Threads, период)
    "BelovedPets": ("threads_seed.json", "09.11–04.12"),
    "Tobydic": ("threads_seed_tobydic.json", "16.11–11.12"),
}


def _threads_seed(brand: str) -> Path | None:
    name = _THREADS_SEEDS.get(brand, ("",))[0]
    f = Path(__file__).resolve().parent.parent / "models" / name if name else None
    return f if f and f.exists() else None


def _channel() -> str:
    return st.session_state.get("plan_channel", "main")


def _is_threads() -> bool:
    return _channel() == "threads"


def _is_substack() -> bool:
    return _channel() == "substack"


def _is_text_item(item: dict) -> bool:
    """В ячейке готовый текст (пишет Джек), а не ТЗ исполнителю."""
    if _is_threads():
        return True
    return _is_substack() and item.get("format", "") in SUBSTACK_TEXT_FORMATS


def _formats() -> dict:
    if _is_threads():
        return THREADS_FORMATS
    return SUBSTACK_FORMATS if _is_substack() else POST_FORMATS


def _post_types() -> list[str]:
    # В Threads продающих постов нет — категорию «Продающий» даже не предлагаем.
    # В Substack тоже ничего не продаём (решение Марии, 2026-12-14).
    return (["engaging", "viral", "neutral"] if _channel() in ("threads", "substack")
            else ["engaging", "selling", "viral", "neutral"])


# ─── Plan store (общая база) — даты/темы синхронятся у всех 4, правятся в UI ──
def _plan_key(brand: str) -> str:
    ch = _channel()
    return f"plan_{brand.lower()}" + ("" if ch == "main" else f"_{ch}")


def load_plan(brand: str) -> dict:
    """Сетка плана из общей базы (Supabase). Первый раз засевается из захардкоженного
    каркаса (чтобы июньский BelovedPets не потерялся), дальше — источник правды облако."""
    seed = {} if _channel() != "main" else PLANS_BY_BRAND.get(brand, {})
    try:
        from models import shared_store
        if shared_store.configured():
            cloud = shared_store.get_json(_plan_key(brand), None)
            if cloud is None:
                # Засевать шаблоном — ТОЛЬКО если база ответила «такого ключа нет».
                # Сбой сети раньше принимался за «плана нет», и шаблон стирал весь план.
                try:
                    missing = not shared_store.exists(_plan_key(brand))
                except shared_store.StoreUnavailable:
                    raise RuntimeError("База контент-плана не ответила — обновите страницу через минуту. "
                                       "Ничего не сохранено и не стёрто.")
                if missing and seed:
                    shared_store.put_json(_plan_key(brand), seed)
                return dict(seed)
            return cloud
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        # Раньше тут молча отдавался шаблон июня, и следующее сохранение затирало весь план.
        raise RuntimeError(f"Не удалось прочитать контент-план ({type(e).__name__}). Обновите "
                           f"страницу. Ничего не сохранено и не стёрто.") from e
    return dict(seed)


def _save_plan(brand: str, plan: dict) -> None:
    """Сохранить план. Страховки после потери плана 2026-12-15:
    • копия прошлой версии на каждый день (ключ plan_..._backup_ГГГГММДД, 14 дней в базе);
    • если новый план «худеет» больше чем на 3 дня разом — не сохраняем: это сбой, а не правка."""
    from datetime import date
    from models import shared_store
    key = _plan_key(brand)
    try:
        current = shared_store.get_json(key, None)
    except Exception:
        current = None
    if isinstance(current, dict) and current:
        lost = [d for d in current if d not in plan]
        if len(lost) > 3:
            raise RuntimeError(f"Не сохраняю: из плана пропало бы {len(lost)} дней разом "
                               f"({', '.join(sorted(lost)[:5])}…). Обновите страницу и повторите.")
        try:
            bkey = f"{key}_backup_{date.today():%Y%m%d}"
            if shared_store.get_json(bkey, None) is None:
                shared_store.put_json(bkey, current)
        except Exception:
            pass
    shared_store.put_json(key, plan)


def add_plan_post(brand: str, date_key: str, title: str, ptype: str, pillar: str,
                  owner: str = "", fmt: str = "") -> str:
    import uuid
    plan = load_plan(brand)
    pid = (f"{brand[:2].lower()}{ {'threads': 'th', 'substack': 'sb'}.get(_channel(), '') }"
           f"{date_key.replace('.', '')}{uuid.uuid4().hex[:3]}")
    plan.setdefault(date_key, []).append(
        {"id": pid, "title": title.strip(), "type": ptype, "pillar": pillar.strip(),
         "owner": owner, "format": (fmt or "").strip()})
    _save_plan(brand, plan)
    return pid


def seed_threads_plan(brand: str, owner: str = "maria") -> int:
    """Загрузить 20 постов плана Threads бренда (файл из _THREADS_SEEDS) в календарь Threads.

    Тексты постов из плана ложатся сразу в ячейки как «Текст поста» — их остаётся
    проверить и опубликовать. Повторное нажатие не дублирует: тема на ту же дату
    пропускается. Возвращает, сколько постов добавлено.
    """
    import json
    import uuid
    from models import plan_briefs

    seeds = json.loads(_threads_seed(brand).read_text(encoding="utf-8"))
    plan = load_plan(brand)
    briefs: dict[str, dict] = {}
    for s in seeds:
        day = plan.setdefault(s["date"], [])
        if any(p.get("title") == s["title"] for p in day):
            continue
        rub = s["rubric"].lower()
        fmt = next((f for k, f in _THREADS_RUBRIC_FMT if k in rub), "")
        pid = f"{brand[:2].lower()}th{s['date'].replace('.', '')}{uuid.uuid4().hex[:3]}"
        day.append({"id": pid, "title": s["title"], "type": s["type"], "pillar": s["rubric"],
                    "owner": owner, "format": fmt})
        text = s["text"]
        if s.get("tag"):
            text += f"\n\nТег: {s['tag']}"
        if s.get("picture"):
            text += f"\nКартинка: {s['picture']}"
        if s.get("note"):
            text += f"\n\n_{s['note']}_"
        briefs[pid] = {"text": text.strip(), "link": "", "title": s["title"],
                       "pillar": s["rubric"], "for": owner, "updated": _now(), "wish": ""}
    added = len(briefs)
    # Сначала тексты, потом план: если база не ответит, в календаре не появятся
    # пустые посты без текста. Один запрос на все 20 вместо 60.
    plan_briefs.save_many(briefs)
    if added:
        _save_plan(brand, plan)
    return added


def set_plan_owner(brand: str, date_key: str, pid: str, owner: str) -> None:
    """Сменить исполнителя поста — сохраняется в общую базу, видит вся команда сразу."""
    plan = load_plan(brand)
    for p in plan.get(date_key, []):
        if p.get("id") == pid:
            p["owner"] = owner
            _save_plan(brand, plan)
            return


def update_plan_post(brand: str, date_key: str, pid: str, *, title: str | None = None,
                     ptype: str | None = None, pillar: str | None = None,
                     new_date: str | None = None, fmt: str | None = None) -> str:
    """Правка поста на месте: тема, цвет-категория, пиллар, перенос на другой день.

    Раньше этого не было вовсе — тему можно было только удалить и завести заново, теряя
    вместе с постом и написанное ТЗ. Возвращает дату, где пост оказался.
    """
    plan = load_plan(brand)
    posts = plan.get(date_key) or []
    target = next((p for p in posts if p.get("id") == pid), None)
    if target is None:
        return date_key

    if title is not None:
        target["title"] = title.strip() or target.get("title", "")
    if ptype is not None:
        target["type"] = ptype
    if pillar is not None:
        target["pillar"] = pillar.strip()
    if fmt is not None:
        target["format"] = fmt.strip()

    landed = date_key
    if new_date and new_date != date_key:
        plan[date_key] = [p for p in posts if p.get("id") != pid]
        if not plan[date_key]:
            plan.pop(date_key, None)
        plan.setdefault(new_date, []).append(target)
        landed = new_date

    _save_plan(brand, plan)
    return landed


def delete_plan_post(brand: str, date_key: str, pid: str) -> None:
    plan = load_plan(brand)
    if date_key in plan:
        plan[date_key] = [p for p in plan[date_key] if p.get("id") != pid]
        if not plan[date_key]:
            plan.pop(date_key, None)
        _save_plan(brand, plan)


def _month_weeks(year: int, month: int) -> list[date]:
    """Список Monday-начал недель, покрывающих весь месяц."""
    first = date(year, month, 1)
    start = first - timedelta(days=first.weekday())  # понедельник на/до 1-го
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last = nxt - timedelta(days=1)
    weeks, wk = [], start
    while wk <= last:
        weeks.append(wk)
        wk += timedelta(weeks=1)
    return weeks


def _render_calendar(year: int, month: int, plan: dict, briefs: dict, brand: str,
                     market: str, owners: dict) -> None:
    """Сетка одного месяца по неделям. Дни соседних месяцев — пустые клетки (для выравнивания)."""
    for week_start in _month_weeks(year, month):
        cols = st.columns(7, gap="small")
        for day_offset in range(7):
            d = week_start + timedelta(days=day_offset)
            with cols[day_offset]:
                if d.year != year or d.month != month:
                    with st.container(border=True):
                        st.markdown('<div class="cell-outside">&nbsp;</div>',
                                    unsafe_allow_html=True)
                    continue
                key = d.strftime("%d.%m")
                _render_cell(d, key, plan.get(key, []), briefs, brand, market, owners)



def _recovery_panel() -> None:
    """🛟 Версии ТЗ, которые есть на сервере сайта, но не в общей базе (2026-12-15)."""
    try:
        from models import plan_briefs
        diffs = plan_briefs.server_only_versions()
    except Exception as e:  # noqa: BLE001
        st.caption(f"🛟 Проверка версий ТЗ не удалась: {e}")
        return
    if not diffs:
        return
    diffs.sort(key=lambda d: d["server"].get("updated", ""), reverse=True)
    with st.expander(f"🛟 Найдены версии ТЗ, которых нет в базе: {len(diffs)} — проверьте и верните",
                     expanded=True):
        st.caption("Это копии ваших сохранений на сервере сайта. В общую базу они не дошли. "
                   "Время в ТЗ — UTC (на 2 часа меньше Киева).")
        import json as _json
        st.download_button("⬇️ Скачать все версии с сервера (JSON)",
                           _json.dumps(diffs, ensure_ascii=False, indent=1),
                           file_name="tz-server-versions.json", key="rec_dl")
        if st.button("↩️ Вернуть ВСЕ версии с сервера в базу", key="rec_all"):
            for d in diffs:
                plan_briefs.restore_server_version(d["id"])
            st.success(f"Вернула {len(diffs)} ТЗ.")
            st.rerun()
        for d in diffs[:60]:
            sv, cl = d["server"], d["cloud"]
            st.markdown(f"**{d['id']}** · {sv.get('title', '')} · сервер: {sv.get('updated', '—')} · "
                        f"база: {cl.get('updated', 'нет') if cl else 'нет'}"
                        + (f"  \n🔗 {sv['link']}" if sv.get("link") and sv.get("link") != cl.get("link") else ""))
            c1, c2 = st.columns(2)
            c1.text_area("На сервере", sv.get("text", ""), height=120, key=f"rec_s_{d['id']}", disabled=True)
            c2.text_area("В базе", cl.get("text", ""), height=120, key=f"rec_c_{d['id']}", disabled=True)
            if st.button("↩️ Вернуть эту версию", key=f"rec_{d['id']}"):
                plan_briefs.restore_server_version(d["id"])
                st.rerun()


def render():
    _recovery_panel()
    brand = st.session_state.get("brand", "BelovedPets")

    st.radio("Канал", list(CHANNELS.keys()), format_func=CHANNELS.get, horizontal=True,
             key="plan_channel", label_visibility="collapsed")
    threads = _is_threads()
    substack = _is_substack()

    # План читаем ДО селектора: если посты на следующий месяц уже заведены, месяц
    # показываем, не дожидаясь 20-го числа.
    plan = load_plan(brand)
    views = views_available(plan=plan)

    view_label = st.selectbox("Период", list(views.keys()), index=0, key="plan_view")
    view_months = views[view_label]

    # Завести пост можно в любой открытый месяц, а не только в выбранный период —
    # иначе, стоя в сентябре, нельзя было выбрать 1 октября.
    all_months = sorted(set(list(months_available(plan=plan).values()) + view_months))
    fy, fm = all_months[0]
    ly, lm = all_months[-1]
    add_min = date(fy, fm, 1)
    add_max = (date(ly + 1, 1, 1) if lm == 12 else date(ly, lm + 1, 1)) - timedelta(days=1)
    add_default = max(add_min, min(add_max, date.today()))

    if threads:
        st.markdown(f"# 🧵 Threads · {brand} · {view_label}")
        shop = "Amazon" if brand.upper() == "TOBYDIC" else "Shopify"
        st.caption("Threads = узнаваемость, без продаж: ни товаров, ни цен, ни ссылок на магазин. "
                   f"Путь: Threads → Instagram → {shop}. 5 постов в неделю, пн–пт. "
                   "В ячейке — готовый текст поста; публикуем только после «да».")
        legend = (_legend_pill("engaging", "вопрос, ветка-польза, история, опрос")
                  + _legend_pill("viral", "фото-ветка, игра, праздник"))
    elif substack:
        st.markdown(f"# 📰 Substack · {brand} · {view_label}")
        st.caption("Письмо раз в неделю (вс 8:00 NY) + 5 Notes в неделю (будни вечером NY). "
                   "В «Пиллар» пиши рубрику — Health (Дарья) / Behavior (Маша) / "
                   "Ingredients (Таня): по ней Джек пишет в нужном голосе и ставит подпись. "
                   "Публикуем только после «да» Дарьи.")
        legend = (_legend_pill("engaging", "Notes")
                  + _legend_pill("viral", "письмо недели"))
    else:
        st.markdown(f"# 📅 Контент-план · {brand} · {view_label}")
        st.caption("Календарь по неделям · цвет = категория · ➕ ТЗ в ячейке = Джек пишет ТЗ Вике. "
                   "Даты/темы добавляются внизу (➕ Добавить пост) — появляются у всей команды сразу.")
        legend = (_legend_pill("engaging", "фото от блогера, забота, обучение")
                  + _legend_pill("selling", "карусели, Amazon, Faire, промо")
                  + _legend_pill("viral", "виральный, тренды, POV, мемы"))

    st.markdown(
        f'<div style="display:flex; gap:10px; flex-wrap:wrap; margin: 8px 0 20px 0;">{legend}</div>',
        unsafe_allow_html=True,
    )

    from models import plan_briefs
    if not st.session_state.get("_briefs_synced"):
        try:
            plan_briefs.ensure_synced()  # re-push any local-only ТЗ to the shared cloud
        except Exception:
            pass
        st.session_state["_briefs_synced"] = True
    briefs = plan_briefs.load_all()

    if threads and _threads_seed(brand):
        with st.expander(f"📥 План Threads из ресёрча — 20 постов, {_THREADS_SEEDS[brand][1]}",
                         expanded=not plan):
            st.caption("Темы и готовые тексты постов ляжут в календарь Threads у всей команды. "
                       "Повторное нажатие ничего не задвоит.")
            if st.button("📥 Загрузить 20 постов", key="seed_threads", type="primary"):
                try:
                    with st.spinner("🐾 Загружаю 20 постов в календарь Threads…"):
                        n = seed_threads_plan(brand)
                except Exception as e:
                    st.error(f"Общая база не ответила, посты не загружены. Нажми ещё раз через минуту. ({e})")
                    st.stop()
                st.success(f"Добавлено постов: {n}." if n else "Все 20 постов уже в календаре.")
                st.rerun()
    elif not plan:
        st.info(f"План **{brand}** ещё пустой. Добавь даты и темы внизу — форма **«➕ Добавить пост»**. "
                f"Появятся ячейки, и их сразу увидит вся команда (без зипов и пересылок).")

    st.markdown(_GRID_CSS, unsafe_allow_html=True)

    if substack:
        market = "US"
        st.caption("Нажми на пост в ячейке → 💬/➕ Текст. Формат (письмо / Note) выбирается "
                   "при добавлении поста.")
    elif threads:
        market = "US"
        st.caption("Нажми на пост в ячейке → там текст поста. 💬 = текст уже есть, "
                   "➕ = Джек напишет текст по теме.")
    else:
        mc1, _ = st.columns([1, 3])
        # По умолчанию рынка НЕТ. Раньше здесь первым стоял UK, и он молча уезжал во все ТЗ
        # и на страницы Дины в Notion — хотя никто его не выбирал.
        market = mc1.selectbox(
            "Рынок (если важен)", ["— не указывать", "US", "UK", "CA"], index=0,
            key="vika_market", help="Пусто — Джек не пишет рынок в ТЗ и не ставит его Дине в Notion.")
        market = "" if market.startswith("—") else market
        st.caption("Нажми **➕ ТЗ** прямо в ячейке → Джек напишет ТЗ для Вики, оно сохранится в коммент (видят все 4). 💬 = ТЗ уже есть.")

    owners = _team_owners()
    _avatar_uploader(owners)

    # ─── Календарь — выбранный период (один или несколько месяцев) ────────────
    for vy, vm in view_months:
        if len(view_months) > 1:
            mlabel = month_label(vy, vm)
            st.markdown(f'<div class="month-divider">📅 {mlabel}</div>', unsafe_allow_html=True)
        _render_calendar(vy, vm, plan, briefs, brand, market, owners)

    st.markdown("<br/>", unsafe_allow_html=True)
    if not threads:
        n_comments = len([1 for e in briefs.values() if e.get("text")])
        st.caption(f"💬 {n_comments} ТЗ для Вики сохранено в этом плане")

    # ─── Добавить / удалить пост в плане (синхронно у всех 4) ─────────────────
    with st.expander("➕ Добавить пост в план", expanded=(not plan)):
        st.caption("Добавляешь один раз — видят все. Без зипов и пересылок.")
        with st.form("add_plan_post", clear_on_submit=True):
            ac1, ac2 = st.columns(2)
            add_date = ac1.date_input("Дата", value=add_default,
                                      min_value=add_min, max_value=add_max,
                                      key="add_plan_date")
            add_type = ac2.selectbox("Тип (цвет ячейки)", _post_types(), key="add_plan_type")
            add_title = st.text_input("Тема поста", placeholder="напр. duck strips POV reel", key="add_plan_title")
            pc1, pc2 = st.columns(2)
            add_pillar = pc1.text_input("Пиллар (контекст Джеку, необязательно)",
                                        placeholder="напр. Product Highlight", key="add_plan_pillar")
            _own_slugs = list(owners.keys())
            add_owner = pc2.selectbox(
                "👤 Исполнитель", _own_slugs,
                format_func=lambda s: owners.get(s, {}).get("name", s),
                key="add_plan_owner") if _own_slugs else ""
            if st.form_submit_button("Добавить", type="primary", use_container_width=True):
                if add_title.strip():
                    add_plan_post(brand, add_date.strftime("%d.%m"), add_title, add_type,
                                  add_pillar, add_owner or "")
                    st.success(f"✓ {add_date.strftime('%d.%m')} — {add_title.strip()}. Видно всей команде.")
                    st.rerun()
                else:
                    st.warning("Впиши тему поста.")

        # удалить ошибочный пост
        flat = [(dk, p) for dk, posts in sorted(plan.items()) for p in posts]
        if flat:
            st.markdown("---")
            labels = {f"{dk} · {p['title']}": (dk, p["id"]) for dk, p in flat}
            to_del = st.selectbox("Удалить пост", ["—"] + list(labels.keys()), key="del_plan_sel")
            if st.button("🗑 Удалить", key="del_plan_btn") and to_del != "—":
                dk, pid = labels[to_del]
                delete_plan_post(brand, dk, pid)
                st.success("Удалено.")
                st.rerun()

    # ─── Brief Jack form ─────────────────────────────────────────────────────
    # Концепты рилсов строятся вокруг товаров — для Threads это не нужно.
    if threads or substack:
        return
    st.markdown('<div class="section-label" style="margin-top:24px;">🚀 Brief Jack to generate concepts</div>', unsafe_allow_html=True)
    with st.form("brief_jack"):
        bc1, bc2 = st.columns(2)
        with bc1:
            n_concepts = st.number_input("How many concepts?", min_value=1, max_value=20, value=3, step=1)
            markets_in = st.multiselect("Markets", ["US", "UK", "CA"], default=["UK"])
        with bc2:
            from models.products import brand_products, short_title as _short
            # Только товары выбранного бренда: раньше у Тани тут был каталог Beloved Pets.
            all_skus = [_short(p, 60) for p in brand_products(brand)]
            products_in = st.multiselect("Focus products", all_skus, default=all_skus[:3])
        pillars_in = st.multiselect("Pillars", ["Pet Care Tip", "Heartwarming", "Product Highlight", "Community / UGC", "Education", "Meme / POV", "Trend", "Comedy", "Amazon Video", "Faire B2B"])
        context_in = st.text_area("Extra context", placeholder="hooks to avoid, seasonal angles, tone notes…", height=70)
        go = st.form_submit_button("🐾 Ask Jack to generate", type="primary", use_container_width=True)

    if go:
        if not products_in or not markets_in:
            st.error("Pick markets and at least one product")
        else:
            from models.jack_engine import generate_concepts
            with st.spinner("🐾 Jack is thinking — generating concept seeds via Claude…"):
                concepts = generate_concepts({
                    "brand": brand,
                    "n": int(n_concepts),
                    "markets": markets_in,
                    "products": products_in,
                    "pillars": pillars_in,
                    "context": context_in,
                })
            if concepts and "error" in concepts[0]:
                st.error(concepts[0]["error"])
                if concepts[0].get("raw"):
                    st.code(concepts[0]["raw"])
            else:
                st.success(f"Jack generated {len(concepts)} concept(s). Review them in Jack Workspace → Pipeline → To approve.")


# ─── Helpers ────────────────────────────────────────────────────────────────
WEEKDAY_RU = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _new_post_form(d: date, day_key: str, brand: str, owners: dict) -> None:
    """Завести пост прямо в клетке календаря: дата уже известна, остальное — в форме.

    Раньше пост можно было добавить только одной формой внизу страницы, общей на весь
    месяц: нужно было отдельно выбирать дату и мотать вниз. Здесь дата — это сама
    клетка, а ТЗ и ссылку для исполнителя можно вписать сразу, не открывая пост заново.
    """
    from models import plan_briefs

    st.markdown(f"**➕ Новый пост · {day_key} · {WEEKDAY_RU[d.weekday()]}**")
    with st.form(f"newpost_{day_key}", clear_on_submit=False):
        title = st.text_input("Тема поста", key=f"np_title_{day_key}",
                              placeholder="напр. duck strips POV reel")
        c1, c2 = st.columns(2)
        _fm = _formats()
        fmt = c1.selectbox("Формат", list(_fm.keys()),
                           format_func=lambda f: _fm[f], key=f"np_fmt_{day_key}")
        _types = _post_types()
        ptype = c2.selectbox("Категория (цвет)", _types,
                             format_func=lambda t: TYPE_COLORS[t]["label"] or "без категории",
                             key=f"np_type_{day_key}")
        c3, c4 = st.columns(2)
        slugs = list(owners.keys())
        owner = c3.selectbox("👤 Исполнитель", slugs,
                             format_func=lambda x: _owner_meta(x, owners)["name"],
                             key=f"np_owner_{day_key}") if slugs else ""
        pillar = c4.text_input("Пиллар (необязательно)", key=f"np_pillar_{day_key}",
                               placeholder="напр. Product Highlight")
        link = st.text_input("🔗 Ссылка для исполнителя (фото от блогера / референс)",
                             key=f"np_link_{day_key}",
                             placeholder="ссылка на фото или референс — можно несколько")
        brief = st.text_area("📝 ТЗ (если уже есть — впиши сразу)", height=120,
                             key=f"np_brief_{day_key}",
                             placeholder="можно оставить пустым: Джек напишет ТЗ в этой же ячейке")
        submitted = st.form_submit_button("➕ Добавить пост", type="primary",
                                          use_container_width=True)
    if submitted:
        if not title.strip():
            st.warning("Впиши тему поста.")
            return
        pid = add_plan_post(brand, day_key, title, ptype, pillar, owner or "", fmt=fmt)
        if brief.strip() or link.strip():
            plan_briefs.save(pid, brief, title=title.strip(), pillar=pillar.strip(),
                             for_who=owner or "", updated=_now(), link=link)
        st.success(f"✓ {day_key} — {title.strip()}. Видно всей команде.")
        st.rerun()
    st.caption("После добавления в этой же клетке появится кнопка **💬 ТЗ** — там Джек "
               "напишет ТЗ и оттуда же уходит кнопка **📤 Написать ТЗ Дине в Notion**.")


def _render_cell(d: date, key: str, items: list[dict], briefs: dict, brand: str, market: str,
                 owners: dict) -> None:
    """Render one calendar day as a bordered table cell: date header + theme chip(s) + ➕ ТЗ."""
    weekday = WEEKDAY_RU[d.weekday()]
    is_weekend = d.weekday() >= 5
    with st.container(border=True):
        st.markdown(
            f'<div class="cal-date"><strong>{key}</strong> <span>{weekday}</span></div>',
            unsafe_allow_html=True,
        )
        if not items:
            # Выходные — штриховка; будни без постов — просто прочерк.
            st.markdown(
                '<div class="cell-weekend"></div>' if is_weekend
                else '<div class="cell-empty">—</div>',
                unsafe_allow_html=True,
            )
            # Кнопка только там, где ещё можно планировать: прошедшие дни не трогаем,
            # в сентябре 28-го числа «➕ Пост» на 7 сентября — мусор в глазах.
            if d >= date.today():
                with st.popover("➕ Пост", use_container_width=True):
                    _new_post_form(d, key, brand, owners)
            return

        for it in items:
            pid = it["id"]
            c = TYPE_COLORS.get(it.get("type", "neutral"), TYPE_COLORS["neutral"])
            entry = briefs.get(pid, {})
            has = bool(entry.get("text"))
            dot = "💬 " if has else ""
            avatar = _avatar_html(_owner_of(it), owners)
            fmt_label = _formats().get(it.get("format", ""), "") if it.get("format") else ""
            meta = f'<div class="cell-item-meta">{html.escape(fmt_label)}</div>' if fmt_label else ""
            st.markdown(
                f'<div class="cell-item" title="{html.escape(it["title"])}" '
                f'style="background:{c["bg"]};border-color:{c["border"]};color:{c["text"]};">'
                f'{avatar}'
                f'<div class="cell-item-title">{dot}{html.escape(it["title"])}</div>{meta}</div>',
                unsafe_allow_html=True,
            )
            _word = "Текст" if _is_text_item(it) else "ТЗ"
            with st.popover(f"💬 {_word}" if has else f"➕ {_word}", use_container_width=True):
                _brief_editor(pid, it, entry, brand, market, key, owners)



def _brief_editor(pid: str, item: dict, entry: dict, brand: str, market: str, day_key: str,
                  owners: dict) -> None:
    """Generate / edit / save / delete the ТЗ for Vika for one cell (lives inside a popover)."""
    from models import plan_briefs

    st.markdown(f"**{day_key} · {item['title']}**")
    has = bool(entry.get("text"))

    # 👤 Исполнитель поста — выбор из живой команды, сохраняется в общую базу сразу.
    slugs = list(owners.keys())
    cur_owner = _owner_of(item)
    if cur_owner not in slugs:   # исполнитель уже не в команде — покажем его всё равно
        slugs = [cur_owner] + slugs
    sel = st.selectbox(
        "👤 Исполнитель", slugs, index=slugs.index(cur_owner),
        format_func=lambda s: _owner_meta(s, owners)["name"],
        key=f"owner_{pid}",
    )
    if sel != cur_owner:
        set_plan_owner(brand, day_key, pid, sel)
        st.rerun()

    # Имя выбранного исполнителя во всех подписях ниже следует за селектором.
    _meta = _owner_meta(sel, owners)
    who_gen = _meta.get("gen") or _meta["name"]      # родительный: «Вики» / «Дины»
    who_name = _meta["name"]                          # именительный
    who_role = (_meta.get("role") or "").lower()
    substack = _is_substack()
    sb_kind = item.get("format", "") if substack else ""
    threads = _is_text_item(item)   # «текстовый» пост: Threads, статья или Note-текст Substack
    doc = ("текст письма" if sb_kind == "article" else "текст поста") if threads else f"ТЗ для {who_gen}"

    # Сам пост: тема, цвет, пиллар, дата. ТЗ при этом сохраняется — оно привязано к id.
    with st.expander("✏️ Изменить пост (тема, цвет, дата)"):
        e_title = st.text_input("Тема поста", value=item.get("title", ""), key=f"et_{pid}")
        ec1, ec2 = st.columns(2)
        _types = _post_types()
        _cur_type = item.get("type", "neutral")
        e_type = ec1.selectbox(
            "Категория (цвет)", _types,
            index=_types.index(_cur_type) if _cur_type in _types else len(_types) - 1,
            format_func=lambda t: TYPE_COLORS[t]["label"] or "без категории",
            key=f"ety_{pid}")
        e_pillar = ec2.text_input("Пиллар", value=item.get("pillar", ""), key=f"ep_{pid}")
        _fm = _formats()
        _fmts = list(_fm.keys())
        _cur_fmt = item.get("format", "")
        e_fmt = st.selectbox("Формат", _fmts,
                             index=_fmts.index(_cur_fmt) if _cur_fmt in _fmts else 0,
                             format_func=lambda f: _fm[f], key=f"efm_{pid}")
        try:
            _d, _m = day_key.split(".")
            _cur_date = date(date.today().year, int(_m), int(_d))
        except (ValueError, IndexError):
            _cur_date = date.today()
        e_date = st.date_input("Дата", value=_cur_date, key=f"ed_{pid}")
        if st.button("💾 Сохранить пост", key=f"ep_save_{pid}", use_container_width=True):
            landed = update_plan_post(brand, day_key, pid, title=e_title, ptype=e_type,
                                      pillar=e_pillar, new_date=e_date.strftime("%d.%m"),
                                      fmt=e_fmt)
            # Заголовок ТЗ держим в согласии с темой, иначе в списке ТЗ останется старое имя.
            if entry.get("text"):
                plan_briefs.save(pid, entry["text"], title=e_title.strip(), pillar=e_pillar.strip(),
                                 for_who=sel, updated=_now(), link=entry.get("link", ""),
                                 wish=entry.get("wish", ""))
            st.success(f"Сохранено — пост на {landed}. Видно всей команде.")
            st.rerun()

    # Ссылка-исходник (фото блогера для ленты / референс). Джек вставит её в ТЗ.
    link = st.text_input(
        f"🔗 Ссылка для {who_gen} (фото блогера / референс)",
        value=entry.get("link", ""),
        key=f"link_{pid}",
        placeholder="вставь ссылку(и) на фото блогера — можно несколько через пробел",
    )
    # Кликабельные ссылки — чтобы Вика сразу переходила, не копируя.
    clickable = _clickable_links(link)
    if clickable:
        st.markdown("🔗 " + clickable)

    # Что Дарья хочет от поста — Джек пишет ТЗ под это (а не вслепую по одной теме).
    wish = st.text_input(
        f"✍️ Что хочешь от {who_gen}? (необязательно)",
        value=entry.get("wish", ""),
        key=f"wish_{pid}",
        placeholder=("напр.: короче, больше юмора, закончи вопросом про кошек" if threads else
                     "напр.: карусель 4 слайда, добавь UK-флаг, акцент на натуральность"),
    )

    if threads and substack and sb_kind in ("", "note"):
        st.caption("Выбери шаблон Note в «✏️ Изменить пост → Формат» — тогда Джек впишет "
                   "текст карточки в лимиты шаблона.")
    if threads and substack and st.button(
            "🐾 Джек, напиши письмо" if sb_kind == "article" else "🐾 Джек, напиши Note",
            key=f"gen_{pid}", use_container_width=True, type="primary"):
        from models.jack_engine import substack_post
        with st.spinner("🐾 Джек пишет для Substack…" + (" Письмо — до пары минут." if sb_kind == "article" else "")):
            txt = substack_post(title=item["title"], pillar=item.get("pillar", ""),
                                brand=brand, kind=sb_kind or "note", extra=wish)
        if txt.startswith("⚠️") and "\n\n" not in txt:
            st.error(txt)
        else:
            plan_briefs.save(pid, txt, title=item["title"], pillar=item.get("pillar", ""),
                             updated=_now(), link=link, wish=wish)
            st.rerun()

    if threads and not substack and st.button("🐾 Джек, напиши текст поста", key=f"gen_{pid}",
                             use_container_width=True, type="primary"):
        from models.jack_engine import threads_post
        _fmt_now = THREADS_FORMATS.get(item.get("format", ""), "") if item.get("format") else ""
        _extra = (f"Формат: {_fmt_now}. {wish}".strip() if _fmt_now else wish)
        with st.spinner("🐾 Джек пишет пост для Threads…"):
            txt = threads_post(title=item["title"], pillar=item.get("pillar", ""),
                               brand=brand, extra=_extra)
        if txt.startswith("⚠️") and "\n\n" not in txt:
            st.error(txt)
        else:
            plan_briefs.save(pid, txt, title=item["title"], pillar=item.get("pillar", ""),
                             updated=_now(), link=link, wish=wish)
            st.rerun()

    if not threads and st.button(f"🐾 Джек, напиши ТЗ для {who_gen}", key=f"gen_{pid}",
                                 use_container_width=True, type="primary"):
        from models.jack_engine import brief_for_vika
        # Формат поста (рилс / карусель / life pic …) — часть задания, а не догадка Джека.
        _fmt_now = _formats().get(item.get("format", ""), "") if item.get("format") else ""
        _extra = (f"Формат поста: {_fmt_now}. {wish}".strip() if _fmt_now else wish)
        with st.spinner(f"🐾 Джек пишет ТЗ для {who_gen}…"):
            txt = brief_for_vika(title=item["title"], pillar=item["pillar"],
                                 brand=brand, market=market, extra=_extra, link=link,
                                 for_name=who_name, for_role=who_role)
        if txt.startswith("⚠️"):
            st.error(txt)
        else:
            plan_briefs.save(pid, txt, title=item["title"], pillar=item["pillar"],
                             updated=_now(), link=link, wish=wish)
            st.rerun()

    # Поговорить с Джеком по-человечески — он уточнит/посоветует, прежде чем писать ТЗ.
    with st.expander("💬 Обсудить с Джеком (он уточнит / посоветует)"):
        q = st.text_input("Спроси Джека", key=f"ask_{pid}",
                          placeholder="напр.: какой формат тут зайдёт? стоит карусель или один кадр?")
        if st.button("🐾 Спросить", key=f"askbtn_{pid}", use_container_width=True) and q.strip():
            from models.jack_chat import jack_chat_reply
            ctx = (f"Это пост из контент-плана: тема «{item['title']}», пиллар {item['pillar']}"
                   + (f", рынок {market}" if market else "")
                   + f". Мария хочет: {wish or '(пока не сказала)'}.")
            with st.spinner("🐾 Джек думает…"):
                reply = jack_chat_reply([], f"{ctx}\n\nВопрос: {q}", refs=link or "", brand=brand)
            st.session_state[f"jack_reply_{pid}"] = reply
        if st.session_state.get(f"jack_reply_{pid}"):
            st.info("🐾 " + st.session_state[f"jack_reply_{pid}"])

    # Готовое ТЗ — рендерим как markdown (ссылки внутри кликабельны).
    saved_txt = entry.get("text", "")
    if saved_txt:
        st.markdown(f"**📝 {doc[:1].upper() + doc[1:]}:**")
        if threads and sb_kind == "article":
            st.markdown(saved_txt)
        elif threads:
            # Пост показываем строка в строку, как он уйдёт в ленту: markdown склеивал
            # строки и превращал «—» между частями ветки в продолжение абзаца.
            st.markdown("  \n".join(html.escape(l) if l.strip() != "—" else "———"
                                     for l in saved_txt.split("\n")))
        else:
            st.markdown(_linkify(saved_txt))

    with st.expander(f"✏️ Редактировать {'текст' if threads else 'ТЗ'} вручную", expanded=not saved_txt):
        new = st.text_area(
            doc,
            value=saved_txt,
            key=f"cmt_{pid}",
            placeholder=f"нажми кнопку выше — или впиши {doc} руками",
            height=240,
            label_visibility="collapsed",
        )
    if entry.get("updated"):
        st.caption(f"обновлено {entry['updated']}")

    # ─── Отправить ТЗ — ТОЛЬКО вручную, после проверки Дарьей ───────────────────
    # Адрес зависит от исполнителя, а не от кнопки: видео-ТЗ Дины уезжает в её базу
    # Videos в Notion (там формат со сценами), работа остальных живёт в ClickUp.
    # Раньше кнопка всегда называлась «Написать ТЗ Дине в Notion» — и ТЗ для Вики
    # уходило в Динину видео-базу, то есть не туда, куда нужно. Отправку в Notion при
    # этом не отнимаем ни у кого: пока ClickUp не подключён, это единственный путь.
    who_dat = _meta.get("dat") or who_name
    to_notion = "video" in who_role or sel == "dina"

    def _notion_block() -> None:
        sent = entry.get("notion_url") or st.session_state.get(f"notion_ok_{pid}")
        if sent:
            st.success(f"📤 Уже в Notion у Дины: {sent}")
            if st.session_state.get(f"notion_note_{pid}"):
                st.warning("⚠️ " + st.session_state[f"notion_note_{pid}"])
            resend = st.checkbox("обновить ТЗ у Дины (перезапишет ту же страницу)",
                                 key=f"notion_force_{pid}",
                                 help="Правки темы и ТЗ уедут в ту же страницу Notion. "
                                      "Ссылка не поменяется, статус Дины не сбросится.")
        else:
            resend = False
        label = ("📤 Обновить ТЗ у Дины" if sent
                 else ("📤 Написать ТЗ Дине в Notion" if to_notion
                       else "📤 Всё равно отправить в Notion (база Дины)"))
        if st.button(label, key=f"notion_{pid}", use_container_width=True,
                     disabled=bool(sent) and not resend,
                     help="Уходит только сейчас, по этой кнопке. Автоматически — никогда."):
            from models.plan_to_notion import push_post
            with st.spinner("Оформляю ТЗ в Notion…"):
                res = push_post(item, entry, brand=brand, market=market, date_key=day_key,
                                force=resend)
            if res.get("error"):
                st.error(res["error"])
            elif res.get("skipped"):
                st.info(res["skipped"])
            else:
                st.session_state[f"notion_ok_{pid}"] = res.get("url", "")
                # Предупреждение живёт в session_state: сразу после rerun сообщение,
                # показанное здесь, исчезло бы вместе с прогоном скрипта.
                if res.get("note"):
                    st.session_state[f"notion_note_{pid}"] = res["note"]
                st.rerun()

    # Threads публикуем сами, после «да» — ни Notion, ни ClickUp тут не нужны.
    if saved_txt and threads:
        if substack:
            st.caption("Публикуем в Substack вручную, только после «да».")
        else:
            st.caption(f"Части ветки разделены строкой «—», лимит 500 знаков на часть. "
                       "Публикуем вручную, только после «да».")
        try:
            from models.jack_engine import check_threads_post, check_substack_post
            _issues = (check_substack_post(saved_txt, sb_kind or "note") if substack
                       else check_threads_post(saved_txt.split("\n\nТег:")[0]))
        except Exception:
            _issues = []
        for _p in _issues:
            st.warning("⚠️ " + _p)

    if saved_txt and to_notion and not threads:
        st.markdown("---")
        _notion_block()

    if saved_txt and not to_notion and not threads:
        st.markdown("---")
        from models import plan_to_clickup
        sent_cu = entry.get("clickup_url") or st.session_state.get(f"clickup_ok_{pid}")
        if sent_cu:
            st.success(f"📤 Задача у {who_gen} в ClickUp: {sent_cu}")
            resend_cu = st.checkbox("обновить задачу (перезапишет ту же)",
                                    key=f"clickup_force_{pid}",
                                    help="Правки темы и ТЗ уедут в ту же задачу, новая не создастся.")
        else:
            resend_cu = False
        ready, why = plan_to_clickup.configured()
        label = (f"📤 Обновить задачу у {who_gen}" if sent_cu
                 else f"📤 Поставить задачу {who_dat} в ClickUp")
        if st.button(label, key=f"clickup_{pid}", use_container_width=True,
                     disabled=(bool(sent_cu) and not resend_cu) or not ready,
                     help="Уходит только сейчас, по этой кнопке. Автоматически — никогда."):
            with st.spinner("Ставлю задачу в ClickUp…"):
                res = plan_to_clickup.push_task(item, entry, brand=brand, date_key=day_key,
                                                for_name=who_name, force=resend_cu)
            if res.get("error"):
                st.error(res["error"])
            elif res.get("skipped"):
                st.info(res["skipped"])
            else:
                url = res.get("url", "")
                st.session_state[f"clickup_ok_{pid}"] = url
                plan_briefs.save(pid, saved_txt, title=item["title"], pillar=item["pillar"],
                                 for_who=sel, updated=_now(), link=link,
                                 wish=entry.get("wish", ""), clickup_url=url)
                st.rerun()
        if not ready:
            st.caption(f"⚠️ {why}")
        # Старый путь остаётся рабочим, пока ClickUp не подключён.
        with st.expander("…или отправить в Notion, как раньше"):
            st.caption("Это база видео-ТЗ Дины — для графики она не предназначена, "
                       "но путь оставлен, чтобы ничего не встало.")
            _notion_block()

    b1, b2 = st.columns(2)
    if b1.button("💾 Сохранить", key=f"save_{pid}", use_container_width=True):
        plan_briefs.save(pid, new, title=item["title"], pillar=item["pillar"],
                         updated=_now(), link=link)
        st.rerun()
    if has and b2.button("🗑 Удалить текст" if threads else "🗑 Удалить ТЗ", key=f"del_{pid}", use_container_width=True,
                         help="Удалить только текст ТЗ (сам пост в плане останется)."):
        plan_briefs.delete(pid)
        st.rerun()

    # ─── Удалить ВЕСЬ пост из плана (с подтверждением, чтобы не снести случайно) ──
    st.markdown("---")
    _ck = f"delpost_confirm_{pid}"
    if not st.session_state.get(_ck):
        if st.button("🗑 Удалить пост из плана", key=f"delpost_{pid}", use_container_width=True,
                     help="Убрать эту тему из календаря целиком (вместе с ТЗ), у всей команды."):
            st.session_state[_ck] = True
            st.rerun()
    else:
        st.warning(f"Удалить «{item['title']}» ({day_key}) из плана? Уберётся пост и его ТЗ — у всех.")
        dc1, dc2 = st.columns(2)
        if dc1.button("✅ Да, удалить", key=f"delpost_yes_{pid}", use_container_width=True, type="primary"):
            plan_briefs.delete(pid)                 # заодно убираем ТЗ, чтоб не висело сиротой
            delete_plan_post(brand, day_key, pid)   # убираем пост из общего плана
            st.session_state.pop(_ck, None)
            st.rerun()
        if dc2.button("Отмена", key=f"delpost_no_{pid}", use_container_width=True):
            st.session_state.pop(_ck, None)
            st.rerun()


def _legend_pill(t: str, desc: str) -> str:
    c = TYPE_COLORS[t]
    return (
        f'<span style="display:inline-flex; align-items:center; gap:6px; '
        f'background:{c["bg"]}; color:{c["text"]}; border:1px solid {c["border"]}; '
        f'padding:6px 12px; border-radius:100px; font-weight:700; font-size:0.82rem;">'
        f'<strong>{c["label"]}</strong> · {desc}</span>'
    )


_GRID_CSS = """
<style>
/* Календарь-таблица: клетка недели = st.container(border=True) внутри колонки.
   ВАЖНО: в Streamlit 1.50 рамку рисует stVerticalBlock внутри stLayoutWrapper —
   старого stVerticalBlockBorderWrapper в разметке больше нет, и правило по нему
   молча не работало (клетки жили без нашей рамки и без min-height). */
div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"]
  > div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlock"] {
    min-height: 165px;
    border: 1px solid #C9D4E3 !important;
    border-radius: 6px !important;
    background: #FFFFFF;
}
/* ОДИН ВИД У ВСЕХ. Streamlit в режиме wide растягивает 7 колонок на всю ширину
   монитора: у Тани на широком экране клетки выходили плоскими и однострочными, у
   Дарьи на ноутбуке — узкими, высокими и обрезанными справа. Ширина календаря
   фиксирована, поэтому клетка везде одного размера; на узком экране появляется
   горизонтальная прокрутка вместо обрезанного воскресенья. */
div[data-testid="stMain"] { overflow-x: auto; }
div[data-testid="stMainBlockContainer"] {
    width: 1200px; max-width: 1200px; margin: 0 auto;
}

/* плотнее колонки, чтобы границы читались как сетка */
div[data-testid="stHorizontalBlock"] { gap: 0.4rem !important; align-items: stretch !important; }
/* Ровный ряд: все клетки недели одной высоты, какой бы длины ни была тема.
   Без этого ячейки разъезжались по высоте — длинная подпись распирала свою клетку,
   а соседняя пустая оставалась низкой, и сетка переставала читаться. У Tobydic
   названия тем длиннее, поэтому там это било в глаза сильнее, чем у BelovedPets. */
div[data-testid="stColumn"] { display: flex; }
div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] { width: 100%; height: 100%; }
div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"]
  > div[data-testid="stLayoutWrapper"] { height: 100%; }
.cal-date {
    font-size: 0.74rem;
    color: #4F5B72;
    margin: 2px 0 6px 0;
    display: flex;
    align-items: baseline;
    justify-content: space-between;
}
.cal-date strong { color: #060B17; font-weight: 800; font-size: 0.86rem; }
.cal-date span {
    color: #6B7A91; text-transform: uppercase;
    letter-spacing: 0.06em; font-size: 0.62rem; font-weight: 700;
}
.cell-empty { color: #C9D1DD; font-size: 1.1rem; text-align: center; padding: 8px 0; }
/* выходные — диагональная штриховка */
.cell-weekend {
    min-height: 96px;
    border-radius: 6px;
    background: repeating-linear-gradient(
        45deg, #EEF1F6, #EEF1F6 6px, #F8FAFC 6px, #F8FAFC 12px
    );
}
.cell-item {
    position: relative;
    border: 1px solid;
    border-radius: 8px;
    padding: 6px 8px;
    margin: 6px 0 4px 0;
    font-size: 0.78rem;
    line-height: 1.3;
    font-weight: 600;
}
/* Подпись темы видна целиком: обрезать её нельзя — тема поста и есть то, что
   читают в календаре. Ряд держит общую высоту (см. правило по stColumn выше),
   поэтому длинное название растягивает всю неделю, а не ломает сетку. */
.cell-item-title { font-weight: 700; margin-bottom: 2px; padding-right: 18px; }
/* аватарка ответственного (Вика/Дина) — кружок в правом верхнем углу поста */
.avatar {
    position: absolute;
    top: -9px; right: -7px;
    width: 24px; height: 24px;
    border-radius: 50%;
    border: 2px solid #FFFFFF;
    box-shadow: 0 1px 3px rgba(6,11,23,0.25);
    color: #FFFFFF;
    font-size: 0.66rem;
    font-weight: 800;
    display: flex; align-items: center; justify-content: center;
    overflow: hidden;
    z-index: 2;
}
.avatar img { width: 100%; height: 100%; object-fit: cover; }
.cell-item-meta { font-size: 0.64rem; opacity: 0.82; font-weight: 600; }
/* заголовок-разделитель месяца в режиме «Июнь + Июль» */
.month-divider {
    font-size: 1.15rem; font-weight: 800; color: #1B339E;
    margin: 26px 0 10px 0; padding: 4px 0 8px 2px;
    border-bottom: 2px solid #C9D4E3;
}
/* день соседнего месяца — пустая клетка, только держит сетку */
.cell-outside { min-height: 96px; background: #FAFBFD; }
</style>
"""
