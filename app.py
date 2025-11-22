from flask import Flask, render_template, request, redirect, session, flash, url_for, g
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date
from functools import wraps
import os

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # Use a strong secret key

# -------------------------------------------------
# LOGIN REQUIRED DECORATOR
# -------------------------------------------------
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

# -------------------------------------------------
# DATABASE CONFIG
# -------------------------------------------------
db_path = os.path.join(app.root_path, "instance", "salon.db")
os.makedirs(os.path.dirname(db_path), exist_ok=True)

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(
            db_path,
            timeout=10,
            check_same_thread=False
        )
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# -------------------------------------------------
# INITIALIZE DATABASE
# -------------------------------------------------
def init_db():
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tbl_user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            phone TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tbl_booking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            fullname TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            service TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            notes TEXT,
            payment_method TEXT,
            transaction_id TEXT,
            FOREIGN KEY (user_id) REFERENCES tbl_user(id)
        )
    """)

    conn.commit()
    conn.close()

init_db()

# -------------------------------------------------
# TEMPORARY IN-MEMORY BOOKINGS
# -------------------------------------------------
bookings = {}

# -------------------------------------------------
# ROUTES
# -------------------------------------------------

# ---------- INDEX (LOGIN REQUIRED) ----------
@app.route('/')
@login_required
def index():
    return render_template(
        'index.html',
        user_logged_in=True,
        fullname=session.get('fullname'),
        current_date=date.today().isoformat()
    )

# ---------- REGISTER ----------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fullname = request.form['fullname']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        phone = request.form['phone']

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO tbl_user (fullname, email, password, phone) VALUES (?, ?, ?, ?)",
                (fullname, email, password, phone)
            )
            conn.commit()

            # AUTO LOGIN AFTER REGISTER
            user = conn.execute("SELECT * FROM tbl_user WHERE email = ?", (email,)).fetchone()
            session['user_id'] = user['id']
            session['fullname'] = user['fullname']

            return redirect(url_for('dashboard'))

        except sqlite3.IntegrityError:
            flash("Email already exists!", "danger")

    return render_template('register.html')

# ---------- LOGIN ----------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db()
        user = conn.execute("SELECT * FROM tbl_user WHERE email = ?", (email,)).fetchone()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['fullname'] = user['fullname']
            return redirect(url_for('dashboard'))

        # Login failed → send to register
        return redirect(url_for('register'))

    return render_template('login.html')

# ---------- DASHBOARD (LOGIN REQUIRED) ----------
@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', fullname=session['fullname'])

# ---------- LOGOUT ----------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------- BOOKING FORM (LOGIN REQUIRED) ----------
@app.route('/book_form')
@login_required
def book_form():
    return '''
    <form action="/book" method="POST">
        <input type="text" name="fullName" placeholder="Full Name" required><br>
        <input type="email" name="email" placeholder="Email" required><br>
        <input type="text" name="phone" placeholder="Phone" required><br>
        <input type="text" name="service" placeholder="Service" required><br>
        <input type="date" name="date" required><br>
        <input type="time" name="time" required><br>
        <textarea name="notes" placeholder="Notes"></textarea><br>
        <button type="submit">Book Appointment</button>
    </form>
    '''

# ---------- HANDLE BOOKING ----------
@app.route('/book', methods=['POST'])
@login_required
def submit_booking():
    booking_id = len(bookings) + 1
    bookings[booking_id] = {
        'fullname': request.form['fullName'],
        'email': request.form['email'],
        'phone': request.form['phone'],
        'service': request.form['service'],
        'date': request.form['date'],
        'time': request.form['time'],
        'notes': request.form['notes']
    }
    return redirect(url_for('payment', booking_id=booking_id))

# ---------- PAYMENT ----------
@app.route('/payment/<int:booking_id>', methods=['GET', 'POST'])
@login_required
def payment(booking_id):
    booking = bookings.get(booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for('index'))

    if request.method == 'POST':
        conn = get_db()
        conn.execute("""
            INSERT INTO tbl_booking (
                user_id, fullname, email, phone, service, date, time,
                notes, payment_method, transaction_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session.get('user_id'),
            booking['fullname'],
            booking['email'],
            booking['phone'],
            booking['service'],
            booking['date'],
            booking['time'],
            booking['notes'],
            request.form['payment_method'],
            request.form['transaction_id']
        ))
        conn.commit()

        flash("Payment received! Appointment confirmed.", "success")
        return redirect(url_for('index'))

    return render_template('payment.html', booking=booking)

# -------------------------------------------------
# RUN APP
# -------------------------------------------------
if __name__ == '__main__':
    app.run(debug=True)
