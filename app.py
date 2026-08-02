import os
from datetime import datetime, timedelta
from functools import wraps
from zoneinfo import ZoneInfo

import psycopg2
import psycopg2.extras
from flask import Flask, render_template, request, redirect, url_for, jsonify, g, session
from werkzeug.security import generate_password_hash, check_password_hash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)

IST = ZoneInfo("Asia/Kolkata")


def today_ist():
    return datetime.now(IST).date()

# ---------- Core config ----------
# SECRET_KEY must be set in production (Render: add it as an environment
# variable). Locally it falls back to a dev-only value.
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")
IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"

# Secure session cookies: only sent over HTTPS in production, never
# readable by JavaScript, and not sent cross-site (blocks most CSRF).
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
)

DATABASE_URL = os.environ.get("DATABASE_URL", "")

SHOP_NAME = "MAA Speciality Sweets"
SHOP_TAGLINE = "Modern | Andhra | Abroad"

# ---------- Rate limiting (protects login from brute-force) ----------
limiter = Limiter(app=app, key_func=get_remote_address, default_limits=[])


# ---------- Database helpers ----------

def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables and a default admin user if they don't exist yet.
    Safe to call every startup - CREATE TABLE IF NOT EXISTS is a no-op after
    the first run."""
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    with open("schema.sql") as f:
        cur.execute(f.read())
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            ("admin", generate_password_hash("sweetshop123")),
        )
    cur.execute("SELECT COUNT(*) FROM products")
    if cur.fetchone()[0] == 0:
        sample = [
            ("Kaju Katli", "Mithai", "kg", 800, 0),
            ("Motichoor Ladoo", "Mithai", "kg", 400, 0),
            ("Gulab Jamun", "Mithai", "piece", 15, 0),
            ("Rasgulla", "Mithai", "piece", 15, 0),
            ("Badam Burfi", "Mithai", "kg", 900, 0),
            ("Cham Cham", "Mithai", "piece", 20, 0),
            ("Soan Papdi (box)", "Packaged", "piece", 150, 0),
            ("Mixed Dry Fruits", "Dry Fruits", "kg", 1200, 0),
            ("Cashew Nuts", "Dry Fruits", "kg", 950, 0),
        ]
        cur.executemany(
            """INSERT INTO products (name, category, unit_type, price, gst_percent)
               VALUES (%s, %s, %s, %s, %s)""",
            sample,
        )
    conn.commit()
    cur.close()
    conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def next_bill_number(db):
    today = today_ist().strftime("%Y%m%d")
    cur = db.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM bills WHERE bill_number LIKE %s", (f"{today}-%",))
    seq = cur.fetchone()["c"] + 1
    return f"{today}-{seq:03d}"


# ---------- Auth ----------

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute")  # blocks brute-force password guessing
def login():
    if request.method == "POST":
        db = get_db()
        cur = db.cursor()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cur.fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            next_url = request.args.get("next") or url_for("index")
            return redirect(next_url)
        return render_template("login.html", error="Invalid username or password")
    return render_template("login.html", error=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/change_password", methods=["GET", "POST"])
@login_required
def change_password():
    error = None
    success = None
    if request.method == "POST":
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
        user = cur.fetchone()
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not check_password_hash(user["password_hash"], current):
            error = "Current password is incorrect."
        elif len(new) < 8:
            error = "New password must be at least 8 characters."
        elif new != confirm:
            error = "New password and confirmation don't match."
        else:
            cur.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (generate_password_hash(new), user["id"]),
            )
            db.commit()
            success = "Password updated."
    return render_template("change_password.html", error=error, success=success)

@app.route("/users", methods=["GET", "POST"])
@login_required
def users():
    db = get_db()
    cur = db.cursor()
    error = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or len(password) < 8:
            error = "Username is required and password must be at least 8 characters."
        else:
            cur.execute("SELECT id FROM users WHERE username = %s", (username,))
            if cur.fetchone():
                error = "That username is already taken."
            else:
                cur.execute(
                    "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                    (username, generate_password_hash(password)),
                )
                db.commit()

    cur.execute("SELECT id, username FROM users ORDER BY username")
    all_users = cur.fetchall()
    return render_template("users.html", users=all_users, error=error)


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] <= 1:
        return redirect(url_for("users"))  # never delete the last remaining login
    if user_id == session.get("user_id"):
        return redirect(url_for("users"))  # can't delete the account you're logged in as
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    db.commit()
    return redirect(url_for("users"))


@app.context_processor
def inject_globals():
    return {"shop_name": SHOP_NAME, "shop_tagline": SHOP_TAGLINE}


# ---------- Billing screen ----------

@app.route("/")
@login_required
def index():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM products WHERE active = 1 ORDER BY category, name")
    products = cur.fetchall()
    categories = sorted({p["category"] for p in products if p["category"]})
    return render_template("index.html", products=products, categories=categories)


@app.route("/create_bill", methods=["POST"])
@login_required
def create_bill():
    db = get_db()
    cur = db.cursor()
    data = request.get_json()

    items = data.get("items", [])
    customer_name = data.get("customer_name", "").strip()
    customer_phone = data.get("customer_phone", "").strip()
    discount = float(data.get("discount", 0) or 0)

    if not items:
        return jsonify({"error": "No items in bill"}), 400

    subtotal = 0.0
    tax_amount = 0.0
    prepared_items = []

    for it in items:
        cur.execute("SELECT * FROM products WHERE id = %s", (it["product_id"],))
        product = cur.fetchone()
        if not product:
            continue
        qty = float(it["quantity"])
        price = float(product["price"])
        line_amount = qty * price
        gst = float(product["gst_percent"] or 0)
        line_tax = line_amount * gst / 100
        subtotal += line_amount
        tax_amount += line_tax
        prepared_items.append({
            "product_id": product["id"],
            "product_name": product["name"],
            "unit_type": product["unit_type"],
            "quantity": qty,
            "price": price,
            "gst_percent": gst,
            "item_total": round(line_amount + line_tax, 2),
        })

    total = round(subtotal + tax_amount - discount, 2)
    bill_number = next_bill_number(db)

    cur.execute(
        """INSERT INTO bills (bill_number, customer_name, customer_phone,
                               subtotal, tax_amount, discount, total)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (bill_number, customer_name, customer_phone,
         round(subtotal, 2), round(tax_amount, 2), discount, total),
    )
    bill_id = cur.fetchone()["id"]

    for it in prepared_items:
        cur.execute(
            """INSERT INTO bill_items (bill_id, product_id, product_name, unit_type,
                                        quantity, price, gst_percent, item_total)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (bill_id, it["product_id"], it["product_name"], it["unit_type"],
             it["quantity"], it["price"], it["gst_percent"], it["item_total"]),
        )

    db.commit()
    return jsonify({"bill_id": bill_id})


# ---------- Receipt (print view) ----------

@app.route("/bill/<int:bill_id>")
@login_required
def view_bill(bill_id):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM bills WHERE id = %s", (bill_id,))
    bill = cur.fetchone()
    cur.execute("SELECT * FROM bill_items WHERE bill_id = %s", (bill_id,))
    items = cur.fetchall()
    return render_template("receipt.html", bill=bill, items=items)
@app.route("/bill/<int:bill_id>/delete", methods=["POST"])
@login_required
def delete_bill(bill_id):
    db = get_db()
    cur = db.cursor()
    cur.execute("DELETE FROM bill_items WHERE bill_id = %s", (bill_id,))
    cur.execute("DELETE FROM bills WHERE id = %s", (bill_id,))
    db.commit()
    return redirect(url_for("reports"))

# ---------- Product management ----------

@app.route("/products", methods=["GET", "POST"])
@login_required
def products():
    db = get_db()
    cur = db.cursor()
    if request.method == "POST":
        cur.execute(
            """INSERT INTO products (name, category, unit_type, price, gst_percent, image_url)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (
                request.form["name"].strip(),
                request.form.get("category", "").strip(),
                request.form["unit_type"],
                float(request.form["price"]),
                float(request.form.get("gst_percent", 0) or 0),
                request.form.get("image_url", "").strip() or None,
            ),
        )
        db.commit()
        return redirect(url_for("products"))

    cur.execute("SELECT * FROM products ORDER BY active DESC, category, name")
    all_products = cur.fetchall()
    return render_template("products.html", products=all_products)


@app.route("/products/<int:product_id>/toggle", methods=["POST"])
@login_required
def toggle_product(product_id):
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE products SET active = 1 - active WHERE id = %s", (product_id,))
    db.commit()
    return redirect(url_for("products"))


@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    db = get_db()
    cur = db.cursor()

    if request.method == "POST":
        cur.execute(
            """UPDATE products
               SET name = %s, category = %s, unit_type = %s, price = %s,
                   gst_percent = %s, image_url = %s
               WHERE id = %s""",
            (
                request.form["name"].strip(),
                request.form.get("category", "").strip(),
                request.form["unit_type"],
                float(request.form["price"]),
                float(request.form.get("gst_percent", 0) or 0),
                request.form.get("image_url", "").strip() or None,
                product_id,
            ),
        )
        db.commit()
        return redirect(url_for("products"))

    cur.execute("SELECT * FROM products WHERE id = %s", (product_id,))
    product = cur.fetchone()
    if not product:
        return redirect(url_for("products"))
    return render_template("edit_product.html", product=product)


# ---------- Reports & sales insights ----------

def period_bounds(period, ref_date):
    """Return (start_date, end_date) for 'day' | 'week' | 'month'."""
    if period == "week":
        start = ref_date - timedelta(days=6)
        return start, ref_date
    if period == "month":
        start = ref_date.replace(day=1)
        return start, ref_date
    return ref_date, ref_date  # day


@app.route("/reports")
@login_required
def reports():
    db = get_db()
    cur = db.cursor()

    period = request.args.get("period", "day")
    if period not in ("day", "week", "month"):
        period = "day"
    date_str = request.args.get("date", today_ist().strftime("%Y-%m-%d"))
    ref_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    start_date, end_date = period_bounds(period, ref_date)

    cur.execute(
        """SELECT COUNT(*) AS bill_count, COALESCE(SUM(total), 0) AS period_total
           FROM bills WHERE created_at::date BETWEEN %s AND %s""",
        (start_date, end_date),
    )
    totals = cur.fetchone()

    cur.execute(
        """SELECT bi.product_name, SUM(bi.quantity) AS qty, SUM(bi.item_total) AS revenue
           FROM bill_items bi
           JOIN bills b ON b.id = bi.bill_id
           WHERE b.created_at::date BETWEEN %s AND %s
           GROUP BY bi.product_name
           ORDER BY revenue DESC
           LIMIT 5""",
        (start_date, end_date),
    )
    top_products = cur.fetchall()

    bills = []
    if period == "day":
        cur.execute(
            "SELECT * FROM bills WHERE created_at::date = %s ORDER BY created_at DESC",
            (ref_date,),
        )
        bills = cur.fetchall()

    return render_template(
        "reports.html",
        bills=bills,
        totals=totals,
        top_products=top_products,
        date=date_str,
        period=period,
        start_date=start_date,
        end_date=end_date,
    )


if __name__ == "__main__":
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set. See README for local setup.")
    init_db()
    debug_mode = not IS_PRODUCTION
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=debug_mode)
