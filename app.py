
import os
import sqlite3
import calendar

from pathlib import Path
from datetime import date, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session
)

from flask_wtf.csrf import CSRFProtect
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SUBTRACK_SECRET_KEY",
    "subtrack-local-development-key-change-before-deployment"
)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

csrf = CSRFProtect(app)

DATABASE = Path(__file__).resolve().parent / "database.db"


# --------------------------------------------------
# PREVENT BROWSER CACHING
# --------------------------------------------------

@app.after_request
def prevent_caching(response):

    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, private"
    )

    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    return response


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_db_connection():

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# --------------------------------------------------
# CALCULATE NEXT RENEWAL DATE
# --------------------------------------------------

def calculate_next_renewal(start_date, billing_cycle):

    today = date.today()
    start = date.fromisoformat(start_date)

    cycle = billing_cycle.lower()

    # Daily billing cycle
    if cycle == "daily":

        days = 1

        while True:

            next_date = start + timedelta(days=days)

            if next_date > today:
                return next_date.isoformat()

            days += 1

    # Weekly billing cycle
    elif cycle == "weekly":

        days = 7

        while True:

            next_date = start + timedelta(days=days)

            if next_date > today:
                return next_date.isoformat()

            days += 7

    # Monthly billing cycle
    elif cycle == "monthly":
        months_per_cycle = 1

    # Quarterly billing cycle
    elif cycle == "quarterly":
        months_per_cycle = 3

    # Yearly billing cycle
    elif cycle == "yearly":
        months_per_cycle = 12

    else:
        raise ValueError("Invalid billing cycle.")

    cycle_number = 1

    while True:

        total_months = (
            (start.year * 12)
            + (start.month - 1)
            + (cycle_number * months_per_cycle)
        )

        year = total_months // 12
        month = (total_months % 12) + 1

        last_day = calendar.monthrange(year, month)[1]

        day = min(start.day, last_day)

        next_date = date(year, month, day)

        if next_date > today:
            return next_date.isoformat()

        cycle_number += 1


# --------------------------------------------------
# CREATE TABLES AND MIGRATE DATABASE
# --------------------------------------------------

def create_table():

    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            billing_cycle TEXT NOT NULL,
            start_date TEXT NOT NULL,
            renewal_date TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            status TEXT DEFAULT 'Active',
            user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    columns = [
        column["name"]
        for column in conn.execute(
            "PRAGMA table_info(subscriptions)"
        ).fetchall()
    ]

    if "user_id" not in columns:
        conn.execute("""
            ALTER TABLE subscriptions
            ADD COLUMN user_id INTEGER
        """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_subscriptions_user
        ON subscriptions(user_id)
    """)

    conn.commit()
    conn.close()


# --------------------------------------------------
# LOGIN REQUIRED
# --------------------------------------------------

def login_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))

        return route_function(*args, **kwargs)

    return wrapper


# --------------------------------------------------
# GET CURRENT USER'S SUBSCRIPTIONS
# --------------------------------------------------

def get_user_subscriptions():

    conn = get_db_connection()

    subscriptions = conn.execute("""
        SELECT *
        FROM subscriptions
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    conn.close()

    return subscriptions


# --------------------------------------------------
# EXPENSE CALCULATIONS
# --------------------------------------------------

def calculate_expenses(subscriptions):

    yearly_total = 0

    for sub in subscriptions:

        if sub["status"] != "Active":
            continue

        amount = float(sub["amount"])
        cycle = sub["billing_cycle"].lower()

        if cycle == "monthly":
            yearly_total += amount * 12

        elif cycle == "quarterly":
            yearly_total += amount * 4

        elif cycle == "yearly":
            yearly_total += amount

        elif cycle == "weekly":
            yearly_total += amount * 52

        elif cycle == "daily":
            yearly_total += amount * 365

    monthly_total = yearly_total / 12

    return monthly_total, yearly_total


# --------------------------------------------------
# GET UPCOMING RENEWALS
# --------------------------------------------------

def get_upcoming_renewals(subscriptions):

    today = date.today()
    upcoming = []

    for sub in subscriptions:

        if sub["status"] != "Active":
            continue

        try:
            renewal_date = date.fromisoformat(sub["renewal_date"])
        except (ValueError, TypeError):
            continue

        days_left = (renewal_date - today).days

        if 0 <= days_left <= 30:

            item = dict(sub)
            item["days_left"] = days_left
            upcoming.append(item)

    upcoming.sort(key=lambda item: item["renewal_date"])

    return upcoming


# --------------------------------------------------
# GET NOTIFICATIONS
# --------------------------------------------------

def get_notifications(subscriptions):

    today = date.today()
    notifications = []

    for sub in subscriptions:

        if sub["status"] != "Active":
            continue

        try:
            renewal_date = date.fromisoformat(sub["renewal_date"])
        except (ValueError, TypeError):
            continue

        days_left = (renewal_date - today).days

        if days_left < 0 or 0 <= days_left <= 7:

            item = dict(sub)
            item["days_left"] = days_left
            notifications.append(item)

    notifications.sort(key=lambda item: item["renewal_date"])

    return notifications


# --------------------------------------------------
# GLOBAL TEMPLATE DATA
# --------------------------------------------------

@app.context_processor
def inject_sidebar_data():

    if "user_id" not in session:
        return {}

    subscriptions = get_user_subscriptions()

    notifications = get_notifications(subscriptions)

    return {
        "sidebar_notification_count": len(notifications)
    }


# --------------------------------------------------
# REGISTRATION
# --------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not email or not password or not confirm_password:

            flash("Please complete all fields.", "error")

            return redirect(url_for("register"))

        if len(password) < 8:

            flash("Password must contain at least 8 characters.", "error")

            return redirect(url_for("register"))

        if password != confirm_password:

            flash("Passwords do not match. Please try again.", "error")

            return redirect(url_for("register"))

        password_hash = generate_password_hash(password)

        conn = get_db_connection()

        try:

            conn.execute("BEGIN IMMEDIATE")

            existing_users = conn.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            cursor = conn.execute("""
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
            """, (username, email, password_hash))

            new_user_id = cursor.lastrowid

            if existing_users == 0:

                conn.execute("""
                    UPDATE subscriptions
                    SET user_id = ?
                    WHERE user_id IS NULL
                """, (new_user_id,))

            conn.commit()

            flash(
                "Account created successfully. Please log in.",
                "success"
            )

            return redirect(url_for("login"))

        except sqlite3.IntegrityError:

            conn.rollback()

            flash(
                "Username or email is already registered.",
                "error"
            )

        finally:
            conn.close()

    return render_template("register.html")


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username_or_email = request.form.get(
            "username_or_email", ""
        ).strip()

        password = request.form.get("password", "")

        conn = get_db_connection()

        user = conn.execute("""
            SELECT *
            FROM users
            WHERE username = ? OR email = ?
        """, (
            username_or_email,
            username_or_email.lower()
        )).fetchone()

        conn.close()

        if user and check_password_hash(
            user["password_hash"], password
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["username"] = user["username"]

            flash("Welcome back!", "success")

            return redirect(url_for("home"))

        flash(
            "Invalid username/email or password.",
            "error"
        )

    return render_template("login.html")


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    session.clear()

    flash("You have been logged out.", "success")

    return redirect(url_for("login"))


# --------------------------------------------------
# DASHBOARD PAGE
# --------------------------------------------------

@app.route("/")
@login_required
def home():

    subscriptions = get_user_subscriptions()

    monthly_total, yearly_total = calculate_expenses(subscriptions)

    upcoming = get_upcoming_renewals(subscriptions)

    notifications = get_notifications(subscriptions)

    active_count = sum(
        1 for sub in subscriptions
        if sub["status"] == "Active"
    )

    return render_template(
        "dashboard.html",
        total_count=len(subscriptions),
        active_count=active_count,
        monthly_total=monthly_total,
        yearly_total=yearly_total,
        upcoming=upcoming[:5],
        notification_count=len(notifications)
    )


# --------------------------------------------------
# MY SUBSCRIPTIONS PAGE
# --------------------------------------------------

@app.route("/subscriptions")
@login_required
def my_subscriptions():

    all_subscriptions = get_user_subscriptions()

    search = request.args.get("search", "").strip()
    category = request.args.get("category", "")
    status = request.args.get("status", "")

    subscriptions = list(all_subscriptions)

    if search:

        subscriptions = [
            sub for sub in subscriptions
            if search.lower() in sub["name"].lower()
        ]

    if category:

        subscriptions = [
            sub for sub in subscriptions
            if sub["category"] == category
        ]

    if status:

        subscriptions = [
            sub for sub in subscriptions
            if sub["status"] == status
        ]

    categories = sorted({
        sub["category"] for sub in all_subscriptions
    })

    return render_template(
        "subscriptions.html",
        subscriptions=subscriptions,
        categories=categories,
        search=search,
        selected_category=category,
        selected_status=status
    )


# --------------------------------------------------
# RENEWAL TRACKER PAGE
# --------------------------------------------------

@app.route("/renewals")
@login_required
def renewals():

    subscriptions = get_user_subscriptions()

    upcoming = get_upcoming_renewals(subscriptions)

    return render_template(
        "renewals.html",
        upcoming=upcoming
    )


# --------------------------------------------------
# EXPENSES PAGE
# --------------------------------------------------

@app.route("/expenses")
@login_required
def expenses():

    subscriptions = get_user_subscriptions()

    monthly_total, yearly_total = calculate_expenses(subscriptions)

    category_totals = {}

    for sub in subscriptions:

        if sub["status"] != "Active":
            continue

        amount = float(sub["amount"])
        cycle = sub["billing_cycle"].lower()

        if cycle == "monthly":
            monthly_amount = amount

        elif cycle == "quarterly":
            monthly_amount = amount / 3

        elif cycle == "yearly":
            monthly_amount = amount / 12

        elif cycle == "weekly":
            monthly_amount = amount * 52 / 12

        elif cycle == "daily":
            monthly_amount = amount * 365 / 12

        else:
            monthly_amount = 0

        category = sub["category"]

        category_totals[category] = (
            category_totals.get(category, 0) + monthly_amount
        )

    return render_template(
        "expenses.html",
        monthly_total=monthly_total,
        yearly_total=yearly_total,
        category_totals=category_totals
    )


# --------------------------------------------------
# NOTIFICATIONS PAGE
# --------------------------------------------------

@app.route("/notifications")
@login_required
def notifications_page():

    subscriptions = get_user_subscriptions()

    notifications = get_notifications(subscriptions)

    return render_template(
        "notifications.html",
        notifications=notifications,
        notification_count=len(notifications)
    )


# --------------------------------------------------
# ADD SUBSCRIPTION
# --------------------------------------------------

@app.route("/add", methods=["GET", "POST"])
@login_required
def add():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        amount = request.form.get("amount", "")
        billing_cycle = request.form.get("billing_cycle", "")
        start_date = request.form.get("start_date", "")
        payment_method = request.form.get("payment_method", "")
        status = request.form.get("status", "Active")

        try:

            amount = float(amount)

            if amount <= 0:
                raise ValueError

            date.fromisoformat(start_date)

            if billing_cycle not in [
                "Daily", "Weekly", "Monthly", "Quarterly", "Yearly"
            ]:
                raise ValueError

            renewal_date = calculate_next_renewal(
                start_date,
                billing_cycle
            )

        except (ValueError, TypeError):

            flash(
                "Please enter valid amount, date and billing cycle.",
                "error"
            )

            return redirect(url_for("add"))

        if not all([
            name, category, billing_cycle, payment_method
        ]):

            flash("Please complete all fields.", "error")

            return redirect(url_for("add"))

        if status not in ["Active", "Inactive"]:

            flash("Invalid subscription status.", "error")

            return redirect(url_for("add"))

        conn = get_db_connection()

        conn.execute("""
            INSERT INTO subscriptions (
                name, category, amount, billing_cycle,
                start_date, renewal_date, payment_method,
                status, user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            name, category, amount, billing_cycle,
            start_date, renewal_date, payment_method,
            status, session["user_id"]
        ))

        conn.commit()
        conn.close()

        flash("Subscription added successfully!", "success")

        return redirect(url_for("my_subscriptions"))

    return render_template("add_subscription.html")


# --------------------------------------------------
# EDIT SUBSCRIPTION
# --------------------------------------------------

@app.route("/edit/<int:subscription_id>", methods=["GET", "POST"])
@login_required
def edit(subscription_id):

    user_id = session["user_id"]

    conn = get_db_connection()

    subscription = conn.execute("""
        SELECT *
        FROM subscriptions
        WHERE id = ? AND user_id = ?
    """, (subscription_id, user_id)).fetchone()

    if subscription is None:

        conn.close()

        flash("Subscription not found.", "error")

        return redirect(url_for("my_subscriptions"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        amount = request.form.get("amount", "")
        billing_cycle = request.form.get("billing_cycle", "")
        start_date = request.form.get("start_date", "")
        payment_method = request.form.get("payment_method", "")
        status = request.form.get("status", "Active")

        try:

            amount = float(amount)

            if amount <= 0:
                raise ValueError

            date.fromisoformat(start_date)

            if billing_cycle not in [
                "Daily", "Weekly", "Monthly", "Quarterly", "Yearly"
            ]:
                raise ValueError

            renewal_date = calculate_next_renewal(
                start_date,
                billing_cycle
            )

        except (ValueError, TypeError):

            conn.close()

            flash(
                "Please enter valid amount, date and billing cycle.",
                "error"
            )

            return redirect(
                url_for("edit", subscription_id=subscription_id)
            )

        if not all([
            name, category, billing_cycle, payment_method
        ]) or status not in ["Active", "Inactive"]:

            conn.close()

            flash(
                "Please check all the entered details.",
                "error"
            )

            return redirect(
                url_for("edit", subscription_id=subscription_id)
            )

        conn.execute("""
            UPDATE subscriptions
            SET name = ?,
                category = ?,
                amount = ?,
                billing_cycle = ?,
                start_date = ?,
                renewal_date = ?,
                payment_method = ?,
                status = ?
            WHERE id = ? AND user_id = ?
        """, (
            name, category, amount, billing_cycle,
            start_date, renewal_date, payment_method,
            status, subscription_id, user_id
        ))

        conn.commit()
        conn.close()

        flash("Subscription updated successfully!", "success")

        return redirect(url_for("my_subscriptions"))

    conn.close()

    return render_template(
        "edit_subscription.html",
        subscription=subscription
    )


# --------------------------------------------------
# DELETE SUBSCRIPTION
# --------------------------------------------------

@app.route("/delete/<int:subscription_id>", methods=["POST"])
@login_required
def delete(subscription_id):

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM subscriptions
        WHERE id = ? AND user_id = ?
    """, (subscription_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Subscription deleted successfully!", "success")

    return redirect(url_for("my_subscriptions"))


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

create_table()


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    app.run(debug=True)