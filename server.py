import json
import os
import secrets
import time
from contextlib import contextmanager

from flask import abort, redirect, render_template, request, session, url_for

from catalog import catalogue, configure, load_scenes, manifest, transaction
from portal import PORTAL_URL, PortalError, valid_session_id

rng = secrets.SystemRandom()


def new_game(mid, mission):
    pool = mission["tasks"]
    order = rng.sample(pool, len(pool))
    rounds = []
    for index, target in enumerate(order):
        others = [i for i in pool if i != target]
        # Nearby entries share a topic. Prefer plausible alternatives.
        group_size = 10 if mission["scene"] == 3 else 15
        group = [i for i in others if i // group_size == target // group_size]
        wrong = rng.sample(group if len(group) >= 3 else others, 3)
        options = wrong + [target]
        rng.shuffle(options)
        rounds.append(dict(target=target, options=options, source=index % 2,
                           hidden=[], selected=None))
    return dict(id=secrets.token_hex(12), mission=mid, rounds=rounds, index=0,
                started=None, seconds=None, correct=0, hints=0, sync=None)


def score(g):
    if not g["correct"]:
        return 0
    # Each missed word reveals its translation, equivalent to a full hint.
    assisted = sum(bool(r["hidden"]) or r["selected"] != r["target"] for r in g["rounds"])
    return 3 if assisted == 0 else 2 if assisted <= 2 else 1


def create_app(test_config=None, portal_client=None):
    app, portal, path = configure("game", test_config, portal_client)
    scenes = load_scenes()

    @contextmanager
    def state(write=False):
        with transaction(path) as db:
            missions = catalogue(db, scenes)
            row = db.execute("SELECT data FROM sessions WHERE id=? AND updated >= unixepoch()-86400", (session.get("sid"),)).fetchone()
            if row:
                s = json.loads(row[0])
            else:
                session["sid"] = secrets.token_urlsafe(32)
                db.execute("DELETE FROM sessions WHERE updated < unixepoch()-86400")
                s = dict(csrf=secrets.token_urlsafe(), player=None, portal=None, best={}, games={}, lang="ru",
                         active=1, warning="", revision=0)
            if write:
                token = request.form.get("csrf", "")
                if not token.isascii() or not secrets.compare_digest(token, s["csrf"]):
                    abort(400)
            key = str(s["active"])
            if key not in s["games"]:
                s["games"][key] = new_game(s["active"], missions[s["active"]])
            yield s, missions, s["games"][key]
            db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,unixepoch())",
                       (session["sid"], json.dumps(s, ensure_ascii=False)))

    def sync():
        with state() as (s, _, g):
            if not s["player"] or not s["portal"] or g["sync"] != "pending":
                return
            g["sync"] = "sending"
            token, key, gid = s["portal"], str(g["mission"]), g["id"]
        try:
            portal.points(token, g["mission"], score(g), g["seconds"])
        except PortalError:
            status = "unknown"
        else:
            status = "saved"
        profile = None
        if status == "saved":
            try:
                profile = portal.player(token)
            except PortalError:
                pass
        with state() as (s, _, _):
            saved = s["games"].get(key)
            if saved and saved["id"] == gid:
                saved["sync"] = status
            if profile and s["portal"] == token and s["player"] and profile["user_id"] == s["player"]["user_id"]:
                s["player"] = profile

    @app.get("/missions.json")
    def listing():
        with transaction(path) as db:
            return manifest(catalogue(db, scenes))

    @app.get("/start")
    def launch():
        token = request.args.get("sessionId", "")
        if not valid_session_id(token):
            abort(400)
        try:
            player = portal.player(token)
            warning = False
        except PortalError:
            player, warning = None, True
        if player:
            token = player.pop("session_id", token)
        with state() as (s, missions, _):
            previous = s["player"]
            if token != s["portal"] or (previous and (not player or previous["user_id"] != player["user_id"])):
                s.update(games={}, best={}, active=1, csrf=secrets.token_urlsafe())
            s.update(portal=token, player=player, warning=warning)
            if "missionId" in request.args:
                mid = request.args.get("missionId", type=int)
                if mid not in missions:
                    abort(404)
                s["active"] = mid
            s["revision"] += 1
        sync()
        return redirect(url_for("index"), 303)

    def current(g):
        if g["started"] is None:
            return "index"
        if g["index"] == len(g["rounds"]):
            return "result"
        return "feedback" if g["rounds"][g["index"]]["selected"] is not None else "play"

    def page():
        with state() as (s, missions, g):
            if request.args.get("lang") in ("ru", "os"):
                s["lang"] = request.args["lang"]
            view = request.endpoint
            route = request.args.get("route", type=int)
            if view == "index" and route in missions and route != s["active"]:
                s["active"] = route
                s["revision"] += 1
                return redirect(url_for("index"), 303)
            if view != "index" and view != current(g):
                return redirect(url_for(current(g)), 303)
            lang = s["lang"]
            def tr(ru, os):
                return ru if lang == "ru" else os
            names = {k: tr(v["name"], scenes[k-1]["os"]) if k <= len(scenes)
                     else v["name"] for k, v in missions.items()}
            items = scenes[missions[g["mission"]]["scene"]-1]["items"]
            total = len(g["rounds"])
            return render_template(view + ".html", s=s, g=g, missions=missions, names=names,
                                   lang=lang, tr=tr, items=items, total=total,
                                   q=g["rounds"][g["index"]] if g["index"] < total else None,
                                   points=score(g) if g["seconds"] is not None else None,
                                   register=PORTAL_URL + "/Account/Register")

    for endpoint in ("index", "play", "feedback", "result"):
        app.add_url_rule("/" if endpoint == "index" else "/" + endpoint, endpoint, page)

    @app.post("/start", endpoint="start")
    @app.post("/restart", endpoint="restart")
    def begin():
        with state(True) as (s, missions, g):
            if request.form.get("revision") != str(s["revision"]):
                return redirect(url_for(current(g)), 303)
            mid = request.form.get("mid", type=int)
            if mid not in missions:
                abort(400)
            key = str(mid)
            game = s["games"].get(key)
            if request.endpoint == "restart":
                if mid != g["mission"] or current(g) != "result":
                    abort(409)
                game = None
            if not game:
                game = s["games"][key] = new_game(mid, missions[mid])
            if game["started"] is None:
                game["started"] = time.time()
            s["active"] = mid
            s["revision"] += 1
        sync()
        return redirect(url_for(current(game)), 303)

    @app.post("/answer", endpoint="answer")
    @app.post("/next", endpoint="next_question")
    @app.post("/hint", endpoint="hint")
    def step():
        finish = False
        with state(True) as (s, _, g):
            view = current(g)
            if request.form.get("revision") != str(s["revision"]):
                return redirect(url_for(view), 303)
            if request.endpoint == "next_question":
                if view != "feedback":
                    abort(409)
                g["index"] += 1
            elif view != "play":
                abort(409)
            else:
                q = g["rounds"][g["index"]]
                if request.endpoint == "hint":
                    if not q["hidden"]:
                        q["hidden"] = rng.sample([i for i in q["options"] if i != q["target"]], 2)
                        g["hints"] += 1
                else:
                    choice = request.form.get("option", type=int)
                    if choice != -1 and (choice not in range(4) or q["options"][choice] in q["hidden"]):
                        abort(400)
                    q["selected"] = -1 if choice == -1 else q["options"][choice]
                    g["correct"] += int(q["selected"] == q["target"])
                    if g["index"] + 1 == len(g["rounds"]):
                        g["seconds"] = max(1, round(time.time() - g["started"]))
                        g["sync"] = "pending" if s["portal"] else None
                        key = str(g["mission"])
                        s["best"][key] = max(s["best"].get(key, 0), g["correct"] * 10)
                        finish = True
            s["revision"] += 1
            dest = current(g)
        if finish:
            sync()
        return redirect(url_for(dest), 303)

    @app.post("/login")
    def login():
        with state(True) as (s, _, g):
            sid = s["portal"]
            if (not sid or s["player"] or g["sync"] != "pending" or current(g) != "result"
                    or request.form.get("revision") != str(s["revision"])):
                return redirect(url_for(current(g)), 303)
            s["revision"] += 1
        username = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        if not (0 < len(username) <= 256 and 0 < len(password) <= 1024):
            abort(400)
        try:
            player = portal.login(sid, username, password)
        except PortalError:
            return redirect(url_for("result", failed="network"), 303)
        if not player:
            return redirect(url_for("result", failed="login"), 303)
        with state(True) as (s, _, active):
            if s["portal"] != sid or active["id"] != g["id"]:
                abort(409)
            s.update(portal=player.pop("session_id", sid), player=player, warning=False)
        sync()
        return redirect(url_for("result"), 303)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", 8095)))
