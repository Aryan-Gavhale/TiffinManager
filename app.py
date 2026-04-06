import sqlite3
import os
from datetime import datetime, date, timedelta
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
import calendar
import json

app = Flask(__name__)
app.secret_key = "tiffin-manager-secret-key-2026"


@app.template_filter("dayname")
def dayname_filter(date_str):
    d = date.fromisoformat(date_str)
    return d.strftime("%a")

DB_PATH = os.path.join(os.path.dirname(__file__), "tiffin.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT,
            joining_date TEXT NOT NULL,
            rate_per_tiffin REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );

        CREATE TABLE IF NOT EXISTS tiffin_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            entry_date TEXT NOT NULL,
            morning INTEGER NOT NULL DEFAULT 0,
            night INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id),
            UNIQUE(customer_id, entry_date)
        );

        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            payment_date TEXT NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );
    """)
    conn.commit()
    conn.close()


# ─── Dashboard ───────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    conn = get_db()
    today = date.today()
    month_start = today.replace(day=1).isoformat()
    month_end = today.isoformat()

    total_customers = conn.execute(
        "SELECT COUNT(*) FROM customers WHERE is_active=1"
    ).fetchone()[0]

    month_tiffins = conn.execute("""
        SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries
        WHERE entry_date BETWEEN ? AND ?
    """, (month_start, month_end)).fetchone()[0]

    month_revenue = conn.execute("""
        SELECT COALESCE(SUM(
            (te.morning + te.night) * c.rate_per_tiffin
        ), 0)
        FROM tiffin_entries te
        JOIN customers c ON te.customer_id = c.id
        WHERE te.entry_date BETWEEN ? AND ?
    """, (month_start, month_end)).fetchone()[0]

    month_collected = conn.execute("""
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE payment_date BETWEEN ? AND ?
    """, (month_start, month_end)).fetchone()[0]

    today_tiffins = conn.execute("""
        SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries
        WHERE entry_date = ?
    """, (today.isoformat(),)).fetchone()[0]

    today_morning = conn.execute("""
        SELECT COALESCE(SUM(morning), 0) FROM tiffin_entries
        WHERE entry_date = ?
    """, (today.isoformat(),)).fetchone()[0]

    today_night = conn.execute("""
        SELECT COALESCE(SUM(night), 0) FROM tiffin_entries
        WHERE entry_date = ?
    """, (today.isoformat(),)).fetchone()[0]

    # All-time stats
    total_tiffins_alltime = conn.execute(
        "SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries"
    ).fetchone()[0]

    total_revenue_alltime = conn.execute("""
        SELECT COALESCE(SUM(
            (te.morning + te.night) * c.rate_per_tiffin
        ), 0)
        FROM tiffin_entries te
        JOIN customers c ON te.customer_id = c.id
    """).fetchone()[0]

    total_collected_alltime = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM payments"
    ).fetchone()[0]

    # Monthly breakdown (last 6 months)
    monthly_data = []
    for i in range(5, -1, -1):
        d = today - timedelta(days=i * 30)
        ms = d.replace(day=1).isoformat()
        last_day = calendar.monthrange(d.year, d.month)[1]
        me = d.replace(day=last_day).isoformat()
        label = d.strftime("%b %Y")

        rev = conn.execute("""
            SELECT COALESCE(SUM(
                (te.morning + te.night) * c.rate_per_tiffin
            ), 0)
            FROM tiffin_entries te
            JOIN customers c ON te.customer_id = c.id
            WHERE te.entry_date BETWEEN ? AND ?
        """, (ms, me)).fetchone()[0]

        tcount = conn.execute("""
            SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries
            WHERE entry_date BETWEEN ? AND ?
        """, (ms, me)).fetchone()[0]

        monthly_data.append({"label": label, "revenue": rev, "tiffins": tcount})

    # Recent customers with pending amounts
    customers_summary = conn.execute("""
        SELECT c.id, c.name, c.location, c.rate_per_tiffin,
            COALESCE((SELECT SUM(te.morning + te.night) FROM tiffin_entries te WHERE te.customer_id = c.id), 0) as total_tiffins,
            COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = c.id), 0) as total_paid
        FROM customers c
        WHERE c.is_active = 1
        ORDER BY c.name
    """).fetchall()

    conn.close()

    return render_template("dashboard.html",
                           total_customers=total_customers,
                           month_tiffins=month_tiffins,
                           month_revenue=month_revenue,
                           month_collected=month_collected,
                           month_pending=month_revenue - month_collected,
                           today_tiffins=today_tiffins,
                           today_morning=today_morning,
                           today_night=today_night,
                           total_tiffins_alltime=total_tiffins_alltime,
                           total_revenue_alltime=total_revenue_alltime,
                           total_collected_alltime=total_collected_alltime,
                           total_pending_alltime=total_revenue_alltime - total_collected_alltime,
                           monthly_data=json.dumps(monthly_data),
                           customers_summary=customers_summary,
                           today=today)


# ─── Customers ───────────────────────────────────────────────────────────

@app.route("/customers")
def customers_list():
    conn = get_db()
    customers = conn.execute("""
        SELECT c.*,
            COALESCE((SELECT SUM(te.morning + te.night) FROM tiffin_entries te WHERE te.customer_id = c.id), 0) as total_tiffins,
            COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = c.id), 0) as total_paid
        FROM customers c
        WHERE c.is_active = 1
        ORDER BY c.name
    """).fetchall()
    conn.close()
    return render_template("customers.html", customers=customers)


@app.route("/customers/add", methods=["POST"])
def add_customer():
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    joining_date = request.form.get("joining_date", date.today().isoformat())
    rate = request.form.get("rate_per_tiffin", 0)

    if not name:
        flash("Customer name is required!", "error")
        return redirect(url_for("customers_list"))

    if not joining_date:
        joining_date = date.today().isoformat()

    conn = get_db()
    conn.execute(
        "INSERT INTO customers (name, location, joining_date, rate_per_tiffin) VALUES (?, ?, ?, ?)",
        (name, location, joining_date, float(rate or 0))
    )
    conn.commit()
    conn.close()
    flash(f"Customer '{name}' added successfully!", "success")
    return redirect(url_for("customers_list"))


@app.route("/customers/<int:customer_id>")
def customer_detail(customer_id):
    conn = get_db()
    customer = conn.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not customer:
        flash("Customer not found!", "error")
        conn.close()
        return redirect(url_for("customers_list"))

    # Get selected month/year or default to current
    sel_month = request.args.get("month", date.today().month, type=int)
    sel_year = request.args.get("year", date.today().year, type=int)

    month_start = date(sel_year, sel_month, 1).isoformat()
    last_day = calendar.monthrange(sel_year, sel_month)[1]
    month_end = date(sel_year, sel_month, last_day).isoformat()

    entries = conn.execute("""
        SELECT * FROM tiffin_entries
        WHERE customer_id = ? AND entry_date BETWEEN ? AND ?
        ORDER BY entry_date
    """, (customer_id, month_start, month_end)).fetchall()

    entries_dict = {e["entry_date"]: dict(e) for e in entries}

    # Build calendar days
    cal_days = []
    for day in range(1, last_day + 1):
        d = date(sel_year, sel_month, day)
        entry = entries_dict.get(d.isoformat(), {})
        cal_days.append({
            "date": d.isoformat(),
            "day": day,
            "weekday": d.strftime("%a"),
            "morning": entry.get("morning", 0),
            "night": entry.get("night", 0),
            "is_today": d == date.today(),
            "is_future": d > date.today()
        })

    month_tiffins = sum(d["morning"] + d["night"] for d in cal_days)
    month_bill = month_tiffins * customer["rate_per_tiffin"]

    # Payment history
    payments = conn.execute("""
        SELECT * FROM payments WHERE customer_id = ? ORDER BY payment_date DESC
    """, (customer_id,)).fetchall()

    total_tiffins = conn.execute("""
        SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries WHERE customer_id = ?
    """, (customer_id,)).fetchone()[0]

    total_bill = total_tiffins * customer["rate_per_tiffin"]
    total_paid = conn.execute("""
        SELECT COALESCE(SUM(amount), 0) FROM payments WHERE customer_id = ?
    """, (customer_id,)).fetchone()[0]

    # Month payments
    month_paid = conn.execute("""
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE customer_id = ? AND payment_date BETWEEN ? AND ?
    """, (customer_id, month_start, month_end)).fetchone()[0]

    conn.close()

    month_name = date(sel_year, sel_month, 1).strftime("%B %Y")

    # Previous/Next month
    if sel_month == 1:
        prev_month, prev_year = 12, sel_year - 1
    else:
        prev_month, prev_year = sel_month - 1, sel_year

    if sel_month == 12:
        next_month, next_year = 1, sel_year + 1
    else:
        next_month, next_year = sel_month + 1, sel_year

    return render_template("customer_detail.html",
                           customer=customer,
                           cal_days=cal_days,
                           month_tiffins=month_tiffins,
                           month_bill=month_bill,
                           month_paid=month_paid,
                           month_pending=month_bill - month_paid,
                           payments=payments,
                           total_tiffins=total_tiffins,
                           total_bill=total_bill,
                           total_paid=total_paid,
                           total_pending=total_bill - total_paid,
                           sel_month=sel_month,
                           sel_year=sel_year,
                           month_name=month_name,
                           prev_month=prev_month,
                           prev_year=prev_year,
                           next_month=next_month,
                           next_year=next_year,
                           today=date.today())


@app.route("/customers/<int:customer_id>/update", methods=["POST"])
def update_customer(customer_id):
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    rate = request.form.get("rate_per_tiffin", 0)

    conn = get_db()
    conn.execute("""
        UPDATE customers SET name=?, location=?, rate_per_tiffin=? WHERE id=?
    """, (name, location, float(rate or 0), customer_id))
    conn.commit()
    conn.close()
    flash("Customer updated!", "success")
    return redirect(url_for("customer_detail", customer_id=customer_id))


@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def delete_customer(customer_id):
    conn = get_db()
    conn.execute("UPDATE customers SET is_active=0 WHERE id=?", (customer_id,))
    conn.commit()
    conn.close()
    flash("Customer removed!", "success")
    return redirect(url_for("customers_list"))


# ─── Tiffin Entries ──────────────────────────────────────────────────────

@app.route("/api/tiffin/toggle", methods=["POST"])
def toggle_tiffin():
    data = request.get_json()
    customer_id = data["customer_id"]
    entry_date = data["date"]
    shift = data["shift"]
    value = max(0, int(data["value"]))

    if shift not in ("morning", "night"):
        return jsonify({"ok": False, "error": "Invalid shift"}), 400

    conn = get_db()
    existing = conn.execute(
        "SELECT * FROM tiffin_entries WHERE customer_id=? AND entry_date=?",
        (customer_id, entry_date)
    ).fetchone()

    if existing:
        conn.execute(
            f"UPDATE tiffin_entries SET {shift}=? WHERE customer_id=? AND entry_date=?",
            (value, customer_id, entry_date)
        )
    else:
        morning = value if shift == "morning" else 0
        night = value if shift == "night" else 0
        conn.execute(
            "INSERT INTO tiffin_entries (customer_id, entry_date, morning, night) VALUES (?,?,?,?)",
            (customer_id, entry_date, morning, night)
        )
    conn.commit()

    # Return updated month totals
    d = date.fromisoformat(entry_date)
    month_start = d.replace(day=1).isoformat()
    last_day = calendar.monthrange(d.year, d.month)[1]
    month_end = d.replace(day=last_day).isoformat()

    rate = conn.execute("SELECT rate_per_tiffin FROM customers WHERE id=?", (customer_id,)).fetchone()[0]
    month_tiffins = conn.execute("""
        SELECT COALESCE(SUM(morning + night), 0) FROM tiffin_entries
        WHERE customer_id=? AND entry_date BETWEEN ? AND ?
    """, (customer_id, month_start, month_end)).fetchone()[0]

    conn.close()

    return jsonify({
        "ok": True,
        "month_tiffins": month_tiffins,
        "month_bill": month_tiffins * rate
    })


@app.route("/api/tiffin/bulk", methods=["POST"])
def bulk_tiffin():
    """Set tiffin entries for multiple dates at once."""
    data = request.get_json()
    customer_id = data["customer_id"]
    dates = data["dates"]  # list of date strings
    morning = data.get("morning", 0)
    night = data.get("night", 0)

    conn = get_db()
    for entry_date in dates:
        existing = conn.execute(
            "SELECT * FROM tiffin_entries WHERE customer_id=? AND entry_date=?",
            (customer_id, entry_date)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE tiffin_entries SET morning=?, night=? WHERE customer_id=? AND entry_date=?",
                (morning, night, customer_id, entry_date)
            )
        else:
            conn.execute(
                "INSERT INTO tiffin_entries (customer_id, entry_date, morning, night) VALUES (?,?,?,?)",
                (customer_id, entry_date, morning, night)
            )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ─── Payments ────────────────────────────────────────────────────────────

@app.route("/customers/<int:customer_id>/pay", methods=["POST"])
def add_payment(customer_id):
    amount = float(request.form.get("amount", 0))
    payment_date = request.form.get("payment_date", date.today().isoformat())
    note = request.form.get("note", "").strip()

    if amount <= 0:
        flash("Payment amount must be positive!", "error")
        return redirect(url_for("customer_detail", customer_id=customer_id))

    conn = get_db()
    conn.execute(
        "INSERT INTO payments (customer_id, amount, payment_date, note) VALUES (?,?,?,?)",
        (customer_id, amount, payment_date, note)
    )
    conn.commit()
    conn.close()
    flash(f"Payment of ₹{amount:.0f} recorded!", "success")
    return redirect(url_for("customer_detail", customer_id=customer_id))


@app.route("/payments/<int:payment_id>/delete", methods=["POST"])
def delete_payment(payment_id):
    conn = get_db()
    payment = conn.execute("SELECT customer_id FROM payments WHERE id=?", (payment_id,)).fetchone()
    if payment:
        conn.execute("DELETE FROM payments WHERE id=?", (payment_id,))
        conn.commit()
        flash("Payment deleted!", "success")
        customer_id = payment["customer_id"]
    else:
        flash("Payment not found!", "error")
        customer_id = None
    conn.close()
    if customer_id:
        return redirect(url_for("customer_detail", customer_id=customer_id))
    return redirect(url_for("customers_list"))


# ─── Billing / WhatsApp Share ────────────────────────────────────────────

@app.route("/customers/<int:customer_id>/bill")
def customer_bill(customer_id):
    conn = get_db()
    customer = conn.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not customer:
        flash("Customer not found!", "error")
        conn.close()
        return redirect(url_for("customers_list"))

    sel_month = request.args.get("month", date.today().month, type=int)
    sel_year = request.args.get("year", date.today().year, type=int)

    month_start = date(sel_year, sel_month, 1).isoformat()
    last_day = calendar.monthrange(sel_year, sel_month)[1]
    month_end = date(sel_year, sel_month, last_day).isoformat()

    entries = conn.execute("""
        SELECT * FROM tiffin_entries
        WHERE customer_id=? AND entry_date BETWEEN ? AND ?
        AND (morning > 0 OR night > 0)
        ORDER BY entry_date
    """, (customer_id, month_start, month_end)).fetchall()

    total_morning = sum(e["morning"] for e in entries)
    total_night = sum(e["night"] for e in entries)
    total_tiffins = total_morning + total_night
    total_bill = total_tiffins * customer["rate_per_tiffin"]

    month_paid = conn.execute("""
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE customer_id=? AND payment_date BETWEEN ? AND ?
    """, (customer_id, month_start, month_end)).fetchone()[0]

    month_name = date(sel_year, sel_month, 1).strftime("%B %Y")
    conn.close()

    return render_template("billing.html",
                           customer=customer,
                           entries=entries,
                           total_morning=total_morning,
                           total_night=total_night,
                           total_tiffins=total_tiffins,
                           total_bill=total_bill,
                           month_paid=month_paid,
                           balance=total_bill - month_paid,
                           month_name=month_name,
                           sel_month=sel_month,
                           sel_year=sel_year)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
