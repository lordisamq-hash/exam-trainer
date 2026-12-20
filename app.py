import streamlit as st
import random
import time
import os
import json

from questions import QUESTIONS

try:
    from groq import Groq
    _HAS_GROQ = True
except ImportError:
    _HAS_GROQ = False

st.set_page_config(page_title="Госэкзамен", page_icon="🎓", layout="wide")

# ============================================================
# НАСТРОЙКИ
# ============================================================
GRADING = {
    "5": {"min": 90, "label": "Отлично"},
    "4": {"min": 75, "label": "Хорошо"},
    "3": {"min": 60, "label": "Удовлетворительно"},
    "2": {"min": 0,  "label": "Неудовлетворительно"},
}

TOPICS          = ["ОргУпр", "РегЛС", "Биотех", "КонтрКач", "ТехПроизв"]
EXAM_QUESTIONS  = 5
EXAM_MINUTES    = 0,5
EXAM_DAILY_HINT = 3
GROQ_MODEL      = "openai/gpt-oss-120b"


# ============================================================
# ОЦЕНИВАНИЕ
# ============================================================
def _norm(s):
    return (s or "").lower().replace("ё", "е")


def _get_groq_key():
    try:
        return st.secrets["GROQ_API_KEY"]
    except Exception:
        return os.environ.get("GROQ_API_KEY", "")


def _evaluate_keywords(text, keywords):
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


def _evaluate_ai(text, question, keywords, reference):
    if not _HAS_GROQ:
        return None, "", "пакет groq не установлен"
    if not (text or "").strip():
        return None, "", "пустой ответ"
    api_key = _get_groq_key()
    if not api_key:
        return None, "", "GROQ_API_KEY не найден в Secrets"
    try:
        client = Groq(api_key=api_key, timeout=25.0)
        prompt = (
            "Ты — экзаменатор в фармацевтическом вузе. Оцени устный ответ студента.\n\n"
            f"Вопрос: {question}\n"
            f"Эталонный ответ: {reference}\n"
            f"Ключевые смыслы: {', '.join(keywords)}\n\n"
            f"Ответ студента: {text}\n\n"
            "Верни JSON строго такого формата:\n"
            '{"score": 0-100, "comment": "..."}\n\n'
            "Правила: 90-100 — полный точный ответ; 75-89 — в целом верно, "
            "есть неточности; 60-74 — основные моменты есть, но неполно; "
            "<60 — существенные пробелы или ошибки. "
            "comment — 1-2 предложения: что верно, что пропущено."
        )
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        data = json.loads(resp.choices[0].message.content)
        raw = data.get("score", 0)
        try:
            raw = float(raw)
        except (ValueError, TypeError):
            raw = 0.0
        score = max(0.0, min(1.0, raw / 100.0))
        return score, data.get("comment", ""), None
    except Exception as e:
        return None, "", f"{type(e).__name__}: {e}"


def grade_of(score):
    pts = round(score * 100)
    for g in ("5", "4", "3", "2"):
        if pts >= GRADING[g]["min"]:
            return g, GRADING[g]["label"], pts
    return "2", GRADING["2"]["label"], pts


# ============================================================
# ВЫБОРКА ВОПРОСОВ
# ============================================================
def _pick_by_topics(count_per_topic=1):
    by_topic = {t: [] for t in TOPICS}
    for q in QUESTIONS:
        if q.get("topic") in by_topic:
            by_topic[q["topic"]].append(q)
    res = []
    for t in TOPICS:
        pool = by_topic[t]
        if pool:
            res.extend(random.sample(pool, min(count_per_topic, len(pool))))
    return res


def pick_ticket():
    return _pick_by_topics(1)


def pick_exam():
    return _pick_by_topics(1)


# ============================================================
# STATE
# ============================================================
def init_state():
    defaults = {
        "mode": None, "queue": [], "idx": 0, "answers": {},
        "deadline": None, "show_answer": False, "exam_active": False,
        "exam_results": None, "test_results": None,
        "exam_idx": 0, "exam_answers": {}, "exam_results_dict": {},
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def _clear_widget_answers():
    for k in list(st.session_state.keys()):
        if k.startswith(("cram_ans_", "test_ans_", "exam_ans_")):
            del st.session_state[k]


def _save_exam_answer(q_id):
    if "exam_answers" not in st.session_state:
        st.session_state.exam_answers = {}
    st.session_state.exam_answers[q_id] = st.session_state.get(f"exam_ans_{q_id}", "") or ""


def go_home():
    for k in ["mode", "queue", "idx", "answers", "deadline", "show_answer",
              "exam_active", "exam_results", "test_results",
              "exam_idx", "exam_answers", "exam_results_dict"]:
        st.session_state.pop(k, None)
    _clear_widget_answers()
    st.rerun()


# ============================================================
# ЗУБРЁЖКА
# ============================================================
def mode_cram():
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
            for k in ["queue", "idx", "answers", "show_answer"]:
                st.session_state.pop(k, None)
            _clear_widget_answers()
            st.rerun()
        return

    q = st.session_state.queue[i]
    st.progress(i / total, text=f"Вопрос {i + 1} из {total}")
    st.markdown(f"### Вопрос {i + 1}")
    st.info(q["question"])

    st.text_area("Ваш ответ:", key=f"cram_ans_{q['id']}", height=120)

    if not st.session_state.show_answer:
        if st.button("✅ Проверить", type="primary", use_container_width=True):
            ans = st.session_state.get(f"cram_ans_{q['id']}", "") or ""
            score, _, _ = _evaluate_keywords(ans, q.get("keywords", []))
            g, gl, pts = grade_of(score)
            st.session_state.answers[q["id"]] = {
                "grade": g, "grade_label": gl, "points": pts,
            }
            st.session_state.show_answer = True
            st.rerun()
    else:
        r = st.session_state.answers.get(q["id"], {})
        st.markdown("---")
        st.markdown(
            f"**Оценка:** {r.get('grade','?')} — {r.get('grade_label','')} "
            f"(**{r.get('points',0)} / 100**)"
        )
        st.info(q.get("answer", "—"))

        if st.button("➡️ Следующий вопрос", type="primary", use_container_width=True):
            st.session_state.idx += 1
            st.session_state.show_answer = False
            st.rerun()


# ============================================================
# ТЕСТ
# ============================================================
def _finalize_test():
    results, total = [], 0.0
    for q in st.session_state.queue:
        ans = st.session_state.get(f"test_ans_{q['id']}", "") or ""
        score, _, _ = _evaluate_keywords(ans, q.get("keywords", []))
        total += score
        g, gl, pts = grade_of(score)
        results.append({"q": q, "answer": ans, "points": pts, "grade": g,
                        "grade_label": gl})
    avg = total / len(results) if results else 0.0
    ga, gla, avg_pts = grade_of(avg)
    st.session_state.test_results = {
        "items": results, "average_points": avg_pts,
        "grade": ga, "grade_label": gla,
    }
    st.rerun()


def _render_test_results():
    r = st.session_state.test_results
    st.header("📊 Результаты теста")
    c1, c2, c3 = st.columns(3)
    c1.metric("Оценка", f"{r['grade']} — {r['grade_label']}")
    c2.metric("Балл", f"{r['average_points']} / 100")
    c3.metric("Вопросов", len(r["items"]))
    for i, it in enumerate(r["items"], 1):
        q = it["q"]
        with st.expander(f"{i}. {it['grade']} — {it['points']}/100"):
            st.markdown(f"**Вопрос:** {q['question']}")
            st.markdown("**Ваш ответ:**")
            st.info(it["answer"] or "_(пусто)_")
            st.success(q.get("answer", "—"))
    if st.button("🔄 Новый билет", type="primary"):
        st.session_state.pop("test_results", None)
        st.session_state.pop("queue", None)
        _clear_widget_answers()
        st.rerun()


def mode_test():
    if st.session_state.get("test_results"):
        _render_test_results()
        return

    if not st.session_state.queue:
        st.session_state.queue = pick_ticket()
        st.rerun()

    qs = st.session_state.queue
    if not qs:
        st.error("Не удалось собрать билет — проверьте поле 'topic' в questions.py.")
        return

    st.header("📝 Тест")
    st.caption("5 вопросов — по одному из каждой дисциплины. Без таймера.")

    for i, q in enumerate(qs, 1):
        st.markdown(f"**{i}. {q['question']}**")
        st.text_area("Ответ:", key=f"test_ans_{q['id']}", height=100)

    c1, c2 = st.columns([2, 1])
    with c1:
        if st.button("📨 Завершить и проверить", type="primary", use_container_width=True):
            _finalize_test()
    with c2:
        if st.button("🔄 Новый билет", use_container_width=True):
            st.session_state.pop("queue", None)
            _clear_widget_answers()
            st.rerun()


# ============================================================
# ЭКЗАМЕН (ИИ, по одному вопросу, фрагмент-таймер, авто-финиш)
# ============================================================
def _finalize_exam(time_expired=False):
    results = []
    for q in st.session_state.queue:
        q_id = q["id"]
        if q_id in st.session_state.exam_results_dict:
            it = st.session_state.exam_results_dict[q_id]
        else:
            ans = st.session_state.exam_answers.get(q_id, "")
            if not ans:
                ans = st.session_state.get(f"exam_ans_{q_id}", "") or ""
                if ans:
                    st.session_state.exam_answers[q_id] = ans
            if (ans or "").strip():
                score, _, _ = _evaluate_keywords(ans, q.get("keywords", []))
                comment = ("⏰ Время вышло — оценка по ключевым словам (ответ сохранён)."
                           if time_expired else "Оценка по ключевым словам.")
            else:
                score = 0.0
                comment = ("⏰ Время вышло, ответ не введён — 0 баллов."
                           if time_expired else "Ответ не введён — 0 баллов.")
            g, gl, pts = grade_of(score)
            it = {"q": q, "answer": ans or "", "points": pts,
                  "grade": g, "grade_label": gl, "comment": comment}
        results.append(it)

    avg_pts = round(sum(it["points"] for it in results) / len(results)) if results else 0
    ga, gla = "2", GRADING["2"]["label"]
    for g in ("5", "4", "3", "2"):
        if avg_pts >= GRADING[g]["min"]:
            ga, gla = g, GRADING[g]["label"]
            break

    st.session_state.exam_active = False
    st.session_state.exam_results = {
        "items": results, "average_points": avg_pts,
        "grade": ga, "grade_label": gla,
        "time_expired": time_expired,
    }
    try:
        st.rerun(scope="app")
    except TypeError:
        st.rerun()


def _render_exam_results():
    r = st.session_state.exam_results
    st.header("📊 Результаты экзамена")
    if r.get("time_expired"):
        st.warning("⏰ Время вышло — экзамен завершён автоматически, введённые ответы сохранены.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Оценка", f"{r['grade']} — {r['grade_label']}")
    c2.metric("Балл", f"{r['average_points']} / 100")
    c3.metric("Вопросов", len(r["items"]))
    for i, it in enumerate(r["items"], 1):
        q = it["q"]
        with st.expander(f"{i}. {it['grade']} — {it['points']}/100"):
            st.markdown(f"**Вопрос:** {q['question']}")
            st.markdown("**Ваш ответ:**")
            st.info(it["answer"] or "_(пусто)_")
            if it.get("comment"):
                st.info(f"💬 {it['comment']}")
    if st.button("🔄 Новый экзамен", type="primary"):
        for k in ["exam_results", "queue", "exam_active", "deadline",
                  "exam_idx", "exam_answers", "exam_results_dict"]:
            st.session_state.pop(k, None)
        _clear_widget_answers()
        st.rerun()


@st.fragment(run_every=1)
def _exam_timer_fragment():
    if not st.session_state.get("exam_active"):
        return
    if st.session_state.get("exam_results"):
        return
    rem = int(st.session_state.deadline - time.time())
    if rem <= 0:
        _finalize_exam(time_expired=True)
        return
    total = len(st.session_state.queue)
    idx = st.session_state.exam_idx
    if idx >= total:
        _finalize_exam(time_expired=False)
        return
    mm, ss = divmod(rem, 60)
    c1, c2 = st.columns([3, 1])
    c1.markdown(f"### ⏱️ Осталось: **{mm:02d}:{ss:02d}**")
    c2.caption(f"Вопрос {idx + 1} из {total}")


def mode_exam():
    if st.session_state.get("exam_results"):
        _render_exam_results()
        return

    if not st.session_state.exam_active:
        st.header("⏱️ Экзамен")
        st.info(
            f"🙏 **Просьба:** не более **{EXAM_DAILY_HINT} попыток в день** — "
            "чтобы хватило лимитов ИИ на всех.\n\n"
            f"5 вопросов, {EXAM_MINUTES} минут, ответы оценивает ИИ.\n\n"
            "**Как проходит:** вопрос → ваш ответ → «Ответить» → ИИ проверяет "
            "(таймер на это время останавливается) → сразу следующий вопрос. "
            "Итоговые результаты — после ответа на все 5 вопросов. "
            "По истечении времени экзамен завершится автоматически, введённые ответы сохранятся."
        )
        if st.button("▶️ Начать экзамен", type="primary", use_container_width=True):
            qs = pick_exam()
            if not qs:
                st.error("Не удалось собрать экзамен — проверьте questions.py.")
                return
            _clear_widget_answers()
            st.session_state.queue = qs
            st.session_state.exam_idx = 0
            st.session_state.exam_answers = {}
            st.session_state.exam_results_dict = {}
            st.session_state.deadline = time.time() + EXAM_MINUTES * 60
            st.session_state.exam_active = True
            st.rerun()
        return

    rem_check = int(st.session_state.deadline - time.time())
    if rem_check <= 0:
        _finalize_exam(time_expired=True)
        return

    total = len(st.session_state.queue)
    idx = st.session_state.exam_idx
    if idx >= total:
        _finalize_exam(time_expired=False)
        return

    q = st.session_state.queue[idx]

    _exam_timer_fragment()

    st.progress(idx / total)
    st.markdown(f"**Вопрос {idx + 1}.** {q['question']}")
    ans = st.text_area("Ваш ответ:", key=f"exam_ans_{q['id']}", height=150,
                       on_change=_save_exam_answer, args=(q["id"],))

    if st.button("📨 Ответить",
                 key=f"exam_submit_{idx}_{q['id']}",
                 type="primary", use_container_width=True):
        remaining = max(0, st.session_state.deadline - time.time())
        st.session_state.exam_answers[q["id"]] = ans or ""
        ans_text = (ans or "").strip()

        if not ans_text:
            score = 0.0
            comment = "Вы не ввели ответ — 0 баллов."
            st.warning(
                f"⚠️ Вы не ввели ответ на вопрос {idx + 1}. "
                "Засчитано 0 баллов."
            )
            time.sleep(0.6)
        else:
            st.markdown("### ⏳ Пожалуйста, ожидайте…")
            st.caption(
                f"ИИ проверяет ваш ответ на вопрос {idx + 1} из {total}. "
                f"Таймер остановлен на отметке "
                f"{int(remaining // 60):02d}:{int(remaining % 60):02d}."
            )
            progress_bar = st.progress(0, text="🤖 Идёт проверка ответа…")
            with st.spinner("Подождите, ИИ думает…"):
                score, comment, err = _evaluate_ai(
                    ans_text, q["question"], q.get("keywords", []),
                    q.get("answer", "")
                )
                if score is None:
                    score, _, _ = _evaluate_keywords(ans_text, q.get("keywords", []))
                    comment = f"⚠️ ИИ недоступен: {err}. Оценка по ключевым словам."
            progress_bar.progress(100, text="✅ Ответ проверен")
            st.success(
                f"✅ Ответ на вопрос {idx + 1} принят! "
                "Переход к следующему…"
            )
            time.sleep(1.0)

        g, gl, pts = grade_of(score)
        st.session_state.exam_results_dict[q["id"]] = {
            "q": q, "answer": ans or "", "points": pts,
            "grade": g, "grade_label": gl, "comment": comment,
        }

        st.session_state.deadline = time.time() + remaining
        st.session_state.exam_idx += 1
        if st.session_state.exam_idx >= total:
            _finalize_exam(time_expired=False)
        else:
            st.rerun()


# ============================================================
# ТОЧКА ВХОДА
# ============================================================
init_state()

if not QUESTIONS:
    st.title("🎓 Тренажёр госэкзамена")
    st.warning("⚠️ В файле questions.py нет вопросов.")
    st.stop()

with st.sidebar:
    st.header("🎯 Режимы")
    if st.button("🎓 Зубрёжка", use_container_width=True):
        for k in ["queue", "idx", "show_answer", "answers"]:
            st.session_state.pop(k, None)
        _clear_widget_answers()
        st.session_state.mode = "cram"
        st.rerun()
    if st.button("📝 Тест (билет)", use_container_width=True):
        for k in ["queue", "test_results"]:
            st.session_state.pop(k, None)
        _clear_widget_answers()
        st.session_state.mode = "test"
        st.rerun()
    if st.button("⏱️ Экзамен", use_container_width=True):
        for k in ["queue", "exam_active", "exam_results", "deadline",
                  "exam_idx", "exam_answers", "exam_results_dict"]:
            st.session_state.pop(k, None)
        _clear_widget_answers()
        st.session_state.mode = "exam"
        st.rerun()
    st.markdown("---")
    if st.button("🏠 Домой", use_container_width=True):
        go_home()

mode = st.session_state.mode
if mode is None:
    st.title("🎓 Тренажёр государственного экзамена")
    st.markdown(
        "Выберите режим в **боковой панели слева**:\n\n"
        "- **🎓 Зубрёжка** — все вопросы вперемешку, ключевые слова\n"
        "- **📝 Тест** — 5 вопросов из разных дисциплин, ключевые слова\n"
        f"- **⏱️ Экзамен** — по одному вопросу, оценка ИИ, таймер {EXAM_MINUTES} минут "
        f"(останавливается на время проверки, по истечении завершается автоматически). "
        f"Просьба: не более {EXAM_DAILY_HINT} попыток в день."
    )
elif mode == "cram":
    mode_cram()
elif mode == "test":
    mode_test()
elif mode == "exam":
    mode_exam()
