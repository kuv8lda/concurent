from pathlib import Path
import os
import random
import sqlite3

from flask import Flask, abort, g, render_template

app = Flask(__name__)
app.config["DATABASE"] = Path(os.environ.get("CATALOG_DATABASE", str(Path(__file__).with_name("products.sqlite3"))))


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS products ("
            "id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
            "price INTEGER NOT NULL CHECK (price > 0), weight TEXT)"
        )
        if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO products (name, price, weight) VALUES (?, ?, ?)",
                [
                    ("Кофе зерновой", 89000, "250 г"),
                    ("Чай чёрный", 32000, "100 г"),
                    ("Шоколад тёмный", 19000, "90 г"),
                    ("Мёд цветочный", 54000, "500 г"),
                    ("Подарочный пакет", 12000, None),
                ],
            )


@app.template_filter("rubles")
def rubles(kopecks):
    return f"{kopecks // 100},{kopecks % 100:02d}"


@app.get("/")
def catalog():
    products = get_db().execute("SELECT * FROM products ORDER BY id").fetchall()
    return render_template("catalog.html", products=products)


@app.post("/change-prices")
def reject_public_change():
    abort(403)


@app.cli.command("change-prices")
def change_prices():
    db = get_db()
    with db:
        products = db.execute("SELECT id, price FROM products").fetchall()
        for product in random.sample(products, k=min(len(products), random.randint(1, 2))):
            percent = random.randint(5, 10) * random.choice((-1, 1))
            price = max(1, (product["price"] * (100 + percent) + 50) // 100)
            db.execute("UPDATE products SET price = ? WHERE id = ?", (price, product["id"]))
    print("Demo prices changed by local operator.")


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(port=5001)
