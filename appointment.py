from flask import Blueprint, render_template, request, session, redirect, url_for, flash
from database import get_db
import sqlite3

appointment_bp = Blueprint('appointment', __name__, url_prefix='/appointment')

@appointment_bp.route('/')
def appointment():
    # Page loads normally
    return render_template('appointment.html')

@appointment_bp.route('/book', methods=['POST'])
def book_appointment():
    # 🔒 Check login when booking
    if 'user_id' not in session:
        flash("Please login to book an appointment.", "warning")
        return redirect(url_for('login', next=url_for('appointment.appointment')))

    name = request.form.get('name')
    email = request.form.get('email')
    doctor = request.form.get('doctor')
    date = request.form.get('date')
    time = request.form.get('time')
    reason = request.form.get('reason')

    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("""
            INSERT INTO appointments (user_id, name, email, doctor, date, time, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (session['user_id'], name, email, doctor, date, time, reason))
        conn.commit()
    except sqlite3.Error as e:
        flash(f"Error booking appointment: {e}", "danger")
        return redirect(url_for('appointment.appointment'))

    flash("Appointment booked successfully!", "success")
    return render_template('appointment_success.html',
                           name=name,
                           doctor=doctor,
                           date=date,
                           time=time)
