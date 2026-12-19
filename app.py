import streamlit as st
import random
import time

from questions import QUESTIONS

st.set_page_config(page_title="Госэкзамен", page_icon="🎓", layout="wide")

# ============================================================
# 1. НАСТРОЙКИ
# ============================================================
GRADING = {
    "5": {"min": 90, "label": "Отлично"},
    "4": {"min": 75, "label": "Хорошо"},
    "3": {"min": 60, "label": "Удовлетворительно"},
    "2": {"min": 0,  "label": "Неудовлетворительно"},
}

TOPICS         = ["ОргУпр", "РегЛС", "Биотех", "КонтрКач", "ТехПроизв"]
EXAM_QUESTIONS = 5     # 5 = по 1 из каждой дисциплины
EXAM_MINUTES   = 10

try:
    from streamlit_autorefresh import st_autorefresh
    _HAS_AR = True
except ImportError:
    _HAS_AR = False


# ============================================================
# 2. ОЦЕНИВАНИЕ ПО КЛЮЧЕВЫМ ФРАЗАМ
# ============================================================
def _norm(s: str) -> str:
    return (s or "").lower().replace("ё", "е")


def evaluate_answer(text: str, keywords: list[str]):
    """Возвращает (доля найденных, найденные, ненайденные)."""
    if not text or not keywords:
        return 0.0, [], list(keywords or [])
    t = _norm(text)
    found, missed = [], []
    for kw in keywords:
        k = _norm(kw)
        if k in t:
            found.append(kw)
            continue
        parts = [w for w in k.split() if len(w) > 3]
        if parts and sum(1 for w in parts if w in t) / len(parts) >= 0.7:
            found.append(kw)
        else:
            missed.append(kw)
    return len(found) / len(keywords), found, missed


def grade_of(score: float):
    """score 0..1 → (оценка, подпись, балл 0-100)."""
    points = round(score * 100)
    for g in ("5", "4", "3", "2"):
        if points >= GRADING[g]["min"]:
            return g, GRADING[g]["label"], points
    return "2", GRADING["2"]["label"], points


# ============================================================
# 3. ВЫБОРКА ВОПРОСОВ
# ============================================================
def _pick_by_topics(count_per_topic: int = 1):
    """По 1 случайному вопросу из каждой дисциплины."""
    by_topic = {t: [] for t in TOPICS}
    for q in QUESTIONS:
        t = q.get("topic")
        if t in by_topic:
            by_topic[t].append(q)
    res = []
    for t in TOPICS:
        pool = by_topic[t]
        if not pool:
            continue
        k = min(count_per_topic, len(pool))
        res.extend(random.sample(pool, k))
    return res


def pick_ticket():
    return _pick_by_topics(1)


def pick_exam():
    return _pick_by_topics(1)


# ============================================================
# 4. STATE
# ============================================================
def init_state():
    defaults = {
        "mode": None, "queue": [], "idx": 0, "answers": {},
        "results": None, "deadline": None,
        "show_answer": False, "exam_active": False,
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def go_home():
    for k in ["mode", "queue", "idx", "answers", "deadline",
              "show_answer", "exam_active"]:
        st.session_state.pop(k, None)
    init_state()
    st.rerun()


# ============================================================
# 5. ОЦЕНКА СЕССИИ
# ============================================================
def evaluate_session(queue, key_prefix):
    items, total = [], 0.0
    for q in queue:
        ans = st.session_state.get(f"{key_prefix}{q['id']}", "") or ""
        score, found, missed = evaluate_answer(ans, q.get("keywords", []))
        total += score
        g, gl, pts = grade_of(score)
        items.append({
            "id": q["id"], "question": q["question"],
            "topic": q.get("topic", "—"),
            "user_answer": ans, "keywords": q.get("keywords", []),
            "found": found, "missed": missed,
            "score": score, "points": pts,
            "grade": g, "grade_label": gl,
            "reference": q.get("answer", ""),
        })
    avg = total / len(items) if items else 0.0
    ga, gla, avg_pts = grade_of(avg)
    return {"items": items, "average": avg, "average_points": avg_pts,
            "grade": ga, "grade_label": gla, "ts": time.time()}


def finalize(mode, key_prefix):
    res = evaluate_session(st.session_state.queue, key_prefix)
    res["mode"] = mode
    st.session_state.results = res
    st.session_state.exam_active = False
    st.session_state.mode = "review"
    st.rerun()


# ============================================================
# 6. РЕЖИМЫ
# ============================================================
def mode_cram():
    """🎓 Зубрёжка — все вопросы вперемешку, без таймера."""
    if not st.session_state.queue:
        qs = QUESTIONS.copy()
        random.shuffle(qs)
        st.session_state.queue = qs
        st.session_state.idx = 0
        st.session_state.show_answer = False

    total = len(st.session_state.queue)
    i = st.session_state.idx

    if i >= total:
        st.success("🎉 Все вопросы пройдены!")
        if st.button("🔁 Пройти заново"):
            st.session_state.queue = []
            st.session_state.idx = 0
            st.session_state.answers = {}
            st.rerun()
        return

    q = st.session_state.queue[i]
    st.progress(i / total, text=f"Вопрос {i + 1} из {total}")
    st.markdown(f"### Вопрос {i + 1}  ·  _{q.get('topic','—')}_")
    st.info(q["question"])

    st.text_area("Ваш ответ (устно → потом впишите ключевые мысли):",
                 key=f"cram_ans_{q['id']}", height=120)

    if not st.session_state.show_answer:
        if st.button("✅ Проверить", type="primary", use_container_width=True):
            ans = st.session_state.get(f"cram_ans_{q['id']}", "") or ""
            score, found, missed = evaluate_answer(ans, q.get("keywords", []))
            g, gl, pts = grade_of(score)
            st.session_state.answers[q["id"]] = {
                "score": score, "found": found, "missed": missed,
                "grade": g, "grade_label": gl, "points": pts,
            }
            st.session_state.show_answer = True
            st.rerun()
    else:
        r = st.session_state.answers.get(q["id"], {})
        st.markdown("---")
        st.markdown(f"**Оценка:** {r.get('grade','?')} — "
                    f"{r.get('grade_label','')} (**{r.get('points',0)} / 100**)")
        if r.get("found"):
            st.success("✅ Найдено: " + ", ".join(f"«{x}»" for x in r["found"]))
        if r.get("missed"):
            st.warning("❌ Не найдено: " + ", ".join(f"«{x}»" for x in r["missed"]))
        st.markdown("**Эталонный ответ:**")
        st.info(q.get("answer", "—"))

        if st.button("➡️ Следующий вопрос", type="primary", use_container_width=True):
            st.session_state.idx += 1
            st.session_state.show_answer = False
            st.rerun()


def mode_test():
    """📝 Тест — случайный билет: по 1 вопросу из каждой дисциплины. Без таймера."""
    if not st.session_state.queue:
        st.session_state.queue = pick_ticket()
        st.session_state.answers = {}
        st.rerun()

    qs = st.session_state.queue
    if not qs:
        st.warning("В вопросах не указаны темы — проверьте поле 'topic'.")
        return

    st.header("📝 Тест")
    st.caption("В билете 5 вопросов — по одному из каждой дисциплины. Время не ограничено.")

    for i, q in enumerate(qs, 1):
        st.markdown(f"**{i}. [{q.get('topic','—')}]** {q['question']}")
        st.text_area("Ответ:", key=f"test_ans_{q['id']}", height=100)

    col1, col2 = st.columns([2, 1])
    with col1:
        if st.button("📨 Завершить и проверить", type="primary", use_container_width=True):
            finalize("test", "test_ans_")
    with col2:
        if st.button("🔄 Новый билет", use_container_width=True):
            st.session_state.queue = []
            st.session_state.answers = {}
            st.rerun()


def mode_exam():
    """⏱️ Экзамен — по 1 вопросу из каждой дисциплины, с таймером."""
    if not st.session_state.exam_active:
        st.session_state.queue = pick_exam()
        st.session_state.deadline = time.time() + EXAM_MINUTES * 60
        st.session_state.exam_active = True
        st.session_state.answers = {}

    rem = int(st.session_state.deadline - time.time())
    if rem <= 0:
        st.warning("⏰ Время вышло. Ответы приняты как есть.")
        finalize("exam", "exam_ans_")
        return

    if _HAS_AR:
        st_autorefresh(interval=1000, key="exam_tick")

    mm, ss = divmod(rem, 60)
    col1, col2 = st.columns([3, 1])
    col1.markdown(f"### ⏱️ Осталось: **{mm:02d}:{ss:02d}**")
    col2.caption(f"Вопросов: {len(st.session_state.queue)}")

    for i, q in enumerate(st.session_state.queue, 1):
        st.markdown(f"**Вопрос {i}.** [{q.get('topic','—')}] {q['question']}")
        st.text_area("Ответ:", key=f"exam_ans_{q['id']}", height=100)

    if st.button("📨 Завершить экзамен", type="primary", use_container_width=True):
        finalize("exam", "exam_ans_")


def mode_review():
    """📊 Разбор — детальный разбор последней сессии."""
    r = st.session_state.results
    if not r:
        st.info("Пока нет результатов. Сначала пройдите тест или экзамен.")
        return

    st.header("📊 Разбор")
    col1, col2, col3 = st.columns(3)
    col1.metric("Итоговая оценка", f"{r['grade']} — {r['grade_label']}")
    col2.metric("Средний балл", f"{r['average_points']} / 100")
    col3.metric("Вопросов", len(r["items"]))

    if r.get("mode") == "exam" and time.time() > st.session_state.get("deadline", 0):
        st.caption("⏰ Экзамен завершён по истечении времени.")

    st.markdown("---")
    for i, it in enumerate(r["items"], 1):
        title = f"{i}. [{it['topic']}] {it['question'][:70]}{'…' if len(it['question'])>70 else ''} — {it['grade']}"
        with st.expander(title, expanded=(i == 1)):
            st.markdown(f"**Оценка:** {it['grade']} ({it['grade_label']}) — "
                        f"**{it['points']} / 100**")
            st.markdown("**Ваш ответ:**")
            st.info(it["user_answer"] or "_(пусто)_")
            if it["found"]:
                st.success("✅ Найдено: " + ", ".join(f"«{x}»" for x in it["found"]))
            if it["missed"]:
                st.warning("❌ Не найдено: " + ", ".join(f"«{x}»" for x in it["missed"]))
            st.markdown("**Эталонный ответ:**")
            st.info(it["reference"] or "_(не задан)_")


# ============================================================
# 7. БОКОВАЯ ПАНЕЛЬ + РОУТЕР
# ============================================================
init_state()

with st.sidebar:
    st.header("🎯 Режимы")
    if st.button("🎓 Зубрёжка", use_container_width=True):
        st.session_state.queue = []
        st.session_state.idx = 0
        st.session_state.show_answer = False
        st.session_state.mode = "cram"
        st.rerun()
    if st.button("📝 Тест (билет)", use_container_width=True):
        st.session_state.queue = []
        st.session_state.mode = "test"
        st.rerun()
    if st.button("⏱️ Экзамен", use_container_width=True):
        st.session_state.exam_active = False
        st.session_state.queue = []
        st.session_state.mode = "exam"
        st.rerun()
    if st.button("📊 Разбор", use_container_width=True):
        st.session_state.mode = "review"
        st.rerun()
    st.markdown("---")
    if st.button("🏠 Домой", use_container_width=True):
        go_home()

if not QUESTIONS:
    st.title("🎓 Тренажёр госэкзамена")
    st.warning("⚠️ В файле questions.py нет вопросов.")
    st.stop()

mode = st.session_state.mode
if mode is None:
    st.title("🎓 Тренажёр государственного экзамена")
    st.markdown(
        "Выберите режим в **боковой панели слева**:\n\n"
        "- **🎓 Зубрёжка** — все вопросы вперемешку, без таймера\n"
        "- **📝 Тест (билет)** — 5 вопросов, по 1 из каждой дисциплины, без таймера\n"
        "- **⏱️ Экзамен** — 5 вопросов по дисциплинам, с таймером\n"
        "- **📊 Разбор** — детальный разбор последней сессии"
    )
elif mode == "cram":
    mode_cram()
elif mode == "test":
    mode_test()
elif mode == "exam":
    mode_exam()
elif mode == "review":
    mode_review()