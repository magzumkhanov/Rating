from flask import Flask, render_template, request, redirect
from datetime import datetime
import json
import os

app = Flask(__name__)

DATA_FILE = "players.json"
ADMIN_PASSWORD = "12345"  # поменяй пароль

# ------------------- Класс игрока -------------------
class Player:
    def __init__(self, name, rating=1500):
        self.name = name
        self.rating = rating
        self.games = 0
        self.wins = 0
        self.losses = 0
        self.history = []

    @property
    def winrate(self):
        if self.games == 0:
            return 0
        return round(self.wins / self.games * 100, 1)

    def get_k(self):
        if self.games < 10:
            return 50
        elif self.games < 50:
            return 30
        return 20

    def record_game(self, opponent, result):
        # Калибровка
        if self.games < 10:
            if result == 1:
                self.rating += 50
                opponent.rating -= 10
            else:
                self.rating -= 10
                opponent.rating += 50
        else:
            E_self = 1 / (1 + 10 ** ((opponent.rating - self.rating) / 400))
            E_opp = 1 / (1 + 10 ** ((self.rating - opponent.rating) / 400))

            K_self = self.get_k()
            K_opp = opponent.get_k()

            self.rating += K_self * (result - E_self)
            opponent.rating += K_opp * ((1 - result) - E_opp)

        self.games += 1
        opponent.games += 1

        if result == 1:
            self.wins += 1
            opponent.losses += 1
        else:
            self.losses += 1
            opponent.wins += 1

        # История
        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        self.history.append({
            "opponent": opponent.name,
            "result": "win" if result == 1 else "loss",
            "rating": round(self.rating, 1),
            "date": now
        })

        opponent.history.append({
            "opponent": self.name,
            "result": "win" if result == 0 else "loss",
            "rating": round(opponent.rating, 1),
            "date": now
        })

        self.rating = round(self.rating, 1)
        opponent.rating = round(opponent.rating, 1)

        save_players()

# ------------------- JSON -------------------
players = {}

def save_players():
    data = {}
    for name, p in players.items():
        data[name] = {
            "rating": p.rating,
            "games": p.games,
            "wins": p.wins,
            "losses": p.losses,
            "history": p.history
        }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_players():
    global players
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            for name, p in data.items():
                pl = Player(name, p["rating"])
                pl.games = p["games"]
                pl.wins = p["wins"]
                pl.losses = p["losses"]
                pl.history = p["history"]
                players[name] = pl

def get_player(name):
    if name not in players:
        players[name] = Player(name)
    return players[name]

load_players()

# ------------------- Маршруты -------------------
@app.route("/")
def index():
    sorted_players = sorted(players.values(), key=lambda x: x.rating, reverse=True)
    return render_template("index.html", players=sorted_players)

@app.route("/player/<name>")
def player(name):
    p = players.get(name)
    if not p:
        return "Игрок не найден"
    return render_template("player.html", player=p)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if request.form.get("password") != ADMIN_PASSWORD:
            return "Неверный пароль"

        action = request.form.get("action")

        # Добавить матч
        if action == "add":
            n1 = request.form.get("player1")
            n2 = request.form.get("player2")
            result = int(request.form.get("result"))

            if n1 == n2:
                return "Ошибка"

            p1 = get_player(n1)
            p2 = get_player(n2)
            p1.record_game(p2, result)

        # Удалить игрока
        if action == "delete":
            name = request.form.get("name")
            if name in players:
                del players[name]
                save_players()

        return redirect("/admin")

    sorted_players = sorted(players.values(), key=lambda x: x.rating, reverse=True)
    return render_template("admin.html", players=sorted_players)

# ------------------- Запуск -------------------
if __name__ == "__main__":
    app.run()