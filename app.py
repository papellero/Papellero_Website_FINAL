from flask import Flask, render_template, request, redirect, session, flash, url_for, g
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date
import os

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # Use a strong secret key

# -------------------------------------------
# DATABASE CONFIG
# -------------------------------------------
db_path = os.path.join(app.root_path, "instance", "salon.db")
os.makedirs(os.path.dirname(db_path), exist_ok=True)

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(
            db_path,
            timeout=10,                 # <-- prevents "database is locked"
            check_same_thread=False     # <-- allows flask threads safely
        )
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# -------------------------------------------
# INITIALIZE DATABASE
# -------------------------------------------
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

# -------------------------------------------
# TEMPORARY BOOKINGS (In-Memory)
# -------------------------------------------
bookings = {}

# -------------------------------------------
# ROUTES
# -------------------------------------------

@app.route('/')
def index():
    return render_template(
        'index.html',
        user_logged_in='user_id' in session,
        fullname=session.get('fullname'),
        current_date=date.today().isoformat()
    )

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
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for('login'))

        except sqlite3.IntegrityError:
            flash("Email already exists!", "danger")

    return render_template('register.html')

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
            flash(f"Welcome back, {user['fullname']}!", "success")
            return redirect(url_for('dashboard'))

        flash("Invalid email or password.", "danger")

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please log in.", "warning")
        return redirect(url_for('login'))
    return render_template('dashboard.html', fullname=session['fullname'])

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for('index'))

@app.route('/book_form')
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

@app.route('/book', methods=['POST'])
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

@app.route('/payment/<int:booking_id>', methods=['GET', 'POST'])
def payment(booking_id):
    booking = bookings.get(booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for('index'))

    if request.method == 'POST':
        conn = get_db()
        conn.execute("""
            INSERT INTO tbl_booking (
                user_id, fullname, email, phone, service, date, time, notes, payment_method, transaction_id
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

if __name__ == '__main__':
    app.run(debug=True)
