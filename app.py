from flask import Flask, render_template, request, redirect
from datetime import datetime
import os
import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__)

# ------------------- Настройки -------------------
DATABASE_URL = os.environ.get("DATABASE_URL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "12345")

# ------------------- Работа с базой -------------------
def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    # Таблица игроков
    cur.execute("""
    CREATE TABLE IF NOT EXISTS players (
        id SERIAL PRIMARY KEY,
        name TEXT UNIQUE,
        rating REAL,
        games INTEGER,
        wins INTEGER,
        losses INTEGER
    );
    """)
    # Таблица истории матчей
    cur.execute("""
    CREATE TABLE IF NOT EXISTS history (
        id SERIAL PRIMARY KEY,
        player_id INTEGER REFERENCES players(id),
        opponent TEXT,
        result TEXT,
        rating REAL,
        date TIMESTAMP
    );
    """)
    conn.commit()
    cur.close()
    conn.close()

init_db()

# ------------------- Класс игрока -------------------
class Player:
    def __init__(self, name, rating=1500, games=0, wins=0, losses=0):
        self.name = name
        self.rating = rating
        self.games = games
        self.wins = wins
        self.losses = losses

    @property
    def winrate(self):
        return round(self.wins / self.games * 100, 1) if self.games else 0

    def get_k(self):
        if self.games < 10:
            return 50
        elif self.games < 50:
            return 30
        return 20

    def record_game(self, opponent_name, result):
        conn = get_conn()
        cur = conn.cursor()

        # Получаем игроков
        cur.execute("SELECT * FROM players WHERE name=%s", (self.name,))
        p1 = cur.fetchone()
        cur.execute("SELECT * FROM players WHERE name=%s", (opponent_name,))
        p2 = cur.fetchone()

        if not p1:
            cur.execute("INSERT INTO players (name, rating, games, wins, losses) VALUES (%s,%s,0,0,0)", (self.name, self.rating))
            conn.commit()
            cur.execute("SELECT * FROM players WHERE name=%s", (self.name,))
            p1 = cur.fetchone()
        if not p2:
            cur.execute("INSERT INTO players (name, rating, games, wins, losses) VALUES (%s,%s,0,0,0)", (opponent_name, 1500))
            conn.commit()
            cur.execute("SELECT * FROM players WHERE name=%s", (opponent_name,))
            p2 = cur.fetchone()

        # Берем значения
        rating1 = p1['rating']
        rating2 = p2['rating']
        games1 = p1['games']
        games2 = p2['games']
        wins1 = p1['wins']
        wins2 = p2['wins']
        losses1 = p1['losses']
        losses2 = p2['losses']

        # Подсчет Elo
        if games1 < 10:
            if result == 1:
                rating1 += 50
                rating2 -= 10
            else:
                rating1 -= 10
                rating2 += 50
        else:
            E1 = 1 / (1 + 10 ** ((rating2 - rating1) / 400))
            E2 = 1 / (1 + 10 ** ((rating1 - rating2) / 400))
            K1 = self.get_k()
            K2 = 20 if games2 >= 50 else 30 if games2 >=10 else 50
            rating1 += K1 * (result - E1)
            rating2 += K2 * ((1 - result) - E2)

        rating1 = round(rating1,1)
        rating2 = round(rating2,1)
        games1 +=1
        games2 +=1
        if result==1:
            wins1+=1
            losses2+=1
            r1 = "win"
            r2 = "loss"
        else:
            wins2+=1
            losses1+=1
            r1="loss"
            r2="win"

        now = datetime.now()

        # Обновляем игроков
        cur.execute("UPDATE players SET rating=%s, games=%s, wins=%s, losses=%s WHERE name=%s",
                    (rating1, games1, wins1, losses1, self.name))
        cur.execute("UPDATE players SET rating=%s, games=%s, wins=%s, losses=%s WHERE name=%s",
                    (rating2, games2, wins2, losses2, opponent_name))

        # Добавляем историю
        cur.execute("INSERT INTO history (player_id, opponent, result, rating, date) VALUES ((SELECT id FROM players WHERE name=%s),%s,%s,%s,%s)",
                    (self.name, opponent_name, r1, rating1, now))
        cur.execute("INSERT INTO history (player_id, opponent, result, rating, date) VALUES ((SELECT id FROM players WHERE name=%s),%s,%s,%s,%s)",
                    (opponent_name, self.name, r2, rating2, now))

        conn.commit()
        cur.close()
        conn.close()

# ------------------- Функции -------------------
def get_all_players():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM players ORDER BY rating DESC")
    players = [Player(p["name"], p["rating"], p["games"], p["wins"], p["losses"]) for p in cur.fetchall()]
    cur.close()
    conn.close()
    return players

def get_player_by_name(name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM players WHERE name=%s", (name,))
    p = cur.fetchone()
    cur.close()
    conn.close()
    if not p:
        return None
    return Player(p["name"], p["rating"], p["games"], p["wins"], p["losses"])

# ------------------- Маршруты -------------------
@app.route("/")
def index():
    players = get_all_players()
    return render_template("index.html", players=players)

@app.route("/player/<name>")
def player(name):
    p = get_player_by_name(name)
    if not p:
        return "Игрок не найден"
    return render_template("player.html", player=p)

@app.route("/admin", methods=["GET","POST"])
def admin():
    if request.method=="POST":
        password = request.form.get("password")
        if password != ADMIN_PASSWORD:
            return "Неверный пароль"

        action = request.form.get("action")

        if action=="add":
            p1 = request.form.get("player1")
            p2 = request.form.get("player2")
            result = int(request.form.get("result"))
            player_obj = get_player_by_name(p1) or Player(p1)
            player_obj.record_game(p2, result)

        if action=="delete":
            name = request.form.get("delete_name")
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM players WHERE name=%s", (name,))
            conn.commit()
            cur.close()
            conn.close()

        return redirect("/admin")

    players = get_all_players()
    return render_template("admin.html", players=players)

# ------------------- Запуск -------------------
if __name__=="__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)))