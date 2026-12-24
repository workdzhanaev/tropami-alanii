from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = "change-this-secret-key-for-production"

# Учебная база вопросов. Осетинские слова приведены на иронском диалекте.
QUESTIONS = [
    {
        "place": {"ru": "У подножия гор", "os": "Хохты фæдыл"},
        "question": {"ru": "Как по-осетински будет «вода»?", "os": "Цы уырыссагæй «вода» у осетинæгæй?"},
        "options": [
            {"ru": "дон", "os": "дон"},
            {"ru": "хур", "os": "хур"},
            {"ru": "дур", "os": "дур"},
            {"ru": "бон", "os": "бон"},
        ],
        "answer": 0,
        "explanation": {"ru": "Дон — вода.", "os": "Дон — дон."}
    },
    {
        "place": {"ru": "Дорога к солнцу", "os": "Хуры фæндаг"},
        "question": {"ru": "Что означает осетинское слово «хур»?", "os": "Осетион дзырд «хур» цы зонын кæны?"},
        "options": [
            {"ru": "Луна", "os": "мæй"},
            {"ru": "Солнце", "os": "хур"},
            {"ru": "Ветер", "os": "уад"},
            {"ru": "Земля", "os": "зæхх"},
        ],
        "answer": 1,
        "explanation": {"ru": "Хур — солнце.", "os": "Хур — хур."}
    },
    {
        "place": {"ru": "Каменная тропа", "os": "Дурон фæндаг"},
        "question": {"ru": "Как переводится слово «дур»?", "os": "«Дур» дзырд цы зонын кæны?"},
        "options": [
            {"ru": "Камень", "os": "дур"},
            {"ru": "Дом", "os": "хæдзар"},
            {"ru": "День", "os": "бон"},
            {"ru": "Гора", "os": "хох"},
        ],
        "answer": 0,
        "explanation": {"ru": "Дур — камень.", "os": "Дур — дур."}
    },
    {
        "place": {"ru": "Старинное селение", "os": "Зæронд хъæу"},
        "question": {"ru": "Как по-осетински будет «дом»?", "os": "Цы уырыссагæй «дом» у осетинæгæй?"},
        "options": [
            {"ru": "хæдзар", "os": "хæдзар"},
            {"ru": "хур", "os": "хур"},
            {"ru": "дон", "os": "дон"},
            {"ru": "зæхх", "os": "зæхх"},
        ],
        "answer": 0,
        "explanation": {"ru": "Хæдзар — дом.", "os": "Хæдзар — хæдзар."}
    },
    {
        "place": {"ru": "Финальная вершина", "os": "Фæстаг сæр"},
        "question": {"ru": "Что означает слово «бон»?", "os": "«Бон» дзырд цы зонын кæны?"},
        "options": [
            {"ru": "Ночь", "os": "æхсæв"},
            {"ru": "День", "os": "бон"},
            {"ru": "Вода", "os": "дон"},
            {"ru": "Сердце", "os": "зæрдæ"},
        ],
        "answer": 1,
        "explanation": {"ru": "Бон — день.", "os": "Бон — бон."}
    },
]

TEXT = {
    "ru": {
        "title": "Тропами Алании",
        "subtitle": "Небольшое путешествие по Осетии и её словам",
        "start": "Начать путешествие",
        "rules_title": "Твоя цель",
        "rules": "Пройди пять остановок, отвечай на вопросы об осетинских словах и набери как можно больше очков. За каждый правильный ответ начисляется 10 баллов.",
        "progress": "Остановка",
        "of": "из",
        "points": "Очки",
        "answer": "Ответить",
        "next": "Следующая остановка",
        "correct": "Верно! Отличная работа.",
        "wrong": "Пока неверно. Запомни правильный ответ:",
        "finish": "Путешествие завершено!",
        "result": "Твой результат",
        "restart": "Пройти ещё раз",
        "home": "На главную",
        "language": "Язык",
        "footer": "Учебная игра на Flask · Русский и осетинский языки"
    },
    "os": {
        "title": "Ирыстоны фæндагыл",
        "subtitle": "Осетийы æмæ йæ дзырдты фæдыл къуыри",
        "start": "Сæрмагонд фæндагмæ",
        "rules_title": "Дæ хъуыддаг",
        "rules": "Фæстагмæ фæстæмæ цæу, æмæ осетион дзырдты тыххæй æмбырд кæн. Хорз дзуаппæн 10 баллы.",
        "progress": "Фæндаг",
        "of": "æмæ",
        "points": "Баллы",
        "answer": "Дзуапп дæтт",
        "next": "Иннæ фæндагмæ",
        "correct": "Раст! Хорз!",
        "wrong": "Нæ раст. Раст дзуапп:",
        "finish": "Фæндаг фæцæй!",
        "result": "Дæ результат",
        "restart": "Нæуæгæй хъаз",
        "home": "Сæйраг фæндагмæ",
        "language": "Æвзаг",
        "footer": "Flask-мæ гæсгæ ахуыргæнæн хъазт · Уырыссаг æмæ ирон æвзæгтæ"
    }
}

def current_language():
    lang = request.args.get("lang") or session.get("lang", "ru")
    if lang not in ("ru", "os"):
        lang = "ru"
    session["lang"] = lang
    return lang

@app.route("/")
def index():
    lang = current_language()
    return render_template("index.html", lang=lang, t=TEXT[lang])

@app.route("/start", methods=["POST"])
def start():
    lang = request.form.get("lang", "ru")
    if lang not in ("ru", "os"):
        lang = "ru"
    session["lang"] = lang
    session["question_index"] = 0
    session["score"] = 0
    session.pop("last_result", None)
    return redirect(url_for("play"))

@app.route("/play")
def play():
    lang = current_language()
    index = session.get("question_index")
    if index is None:
        return redirect(url_for("index"))
    if index >= len(QUESTIONS):
        return redirect(url_for("result"))

    question = QUESTIONS[index]
    return render_template(
        "play.html", lang=lang, t=TEXT[lang], question=question,
        question_index=index, total=len(QUESTIONS),
        score=session.get("score", 0)
    )

@app.route("/answer", methods=["POST"])
def answer():
    index = session.get("question_index")
    if index is None or index >= len(QUESTIONS):
        return redirect(url_for("index"))

    try:
        selected = int(request.form.get("option", "-1"))
    except ValueError:
        selected = -1

    question = QUESTIONS[index]
    is_correct = selected == question["answer"]
    if is_correct:
        session["score"] = session.get("score", 0) + 10

    session["last_result"] = {
        "correct": is_correct,
        "correct_option": question["answer"],
        "explanation": question["explanation"]
    }
    return redirect(url_for("feedback"))

@app.route("/feedback")
def feedback():
    lang = current_language()
    index = session.get("question_index")
    result = session.get("last_result")
    if index is None or result is None:
        return redirect(url_for("index"))
    return render_template("feedback.html", lang=lang, t=TEXT[lang],
                           result=result, score=session.get("score", 0),
                           question_index=index, total=len(QUESTIONS))

@app.route("/next", methods=["POST"])
def next_question():
    if "question_index" not in session:
        return redirect(url_for("index"))
    session["question_index"] += 1
    session.pop("last_result", None)
    if session["question_index"] >= len(QUESTIONS):
        return redirect(url_for("result"))
    return redirect(url_for("play"))

@app.route("/result")
def result():
    lang = current_language()
    if session.get("question_index") is None:
        return redirect(url_for("index"))
    return render_template("result.html", lang=lang, t=TEXT[lang],
                           score=session.get("score", 0), total=len(QUESTIONS) * 10)

@app.route("/restart", methods=["POST"])
def restart():
    session.pop("question_index", None)
    session.pop("score", None)
    session.pop("last_result", None)
    return redirect(url_for("index", lang=session.get("lang", "ru")))

if __name__ == "__main__":
    app.run(debug=True)
