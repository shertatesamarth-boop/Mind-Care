# app.py
import sqlite3
import os
from flask import Flask, render_template, request, redirect, session, flash, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from appointment import appointment_bp
from routes import auth_bp
from database import get_db, init_db, close_db
from deepface import DeepFace   # Emotion detection

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
DEFAULT_UPLOAD_FOLDER = 'static/uploads'


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = "dev-secret"
    app.config['UPLOAD_FOLDER'] = DEFAULT_UPLOAD_FOLDER

    # -------------------- Initialize DB --------------------
    with app.app_context():
        init_db()

    # -------------------- Register Blueprints --------------------
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(appointment_bp)

    # -------------------- Teardown --------------------
    app.teardown_appcontext(close_db)

    # -------------------- SIGNUP --------------------
    @app.route('/signup', methods=['GET', 'POST'])
    def signup():
        if request.method == 'POST':
            name = request.form.get('name')
            email = request.form.get('email', '').lower()
            password = generate_password_hash(request.form.get('password'))

            conn = get_db()
            cursor = conn.cursor()

            try:
                cursor.execute(
                    "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                    (name, email, password)
                )
                conn.commit()
                flash("Account created! Please login.", "success")
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash("Email already exists!", "warning")
                return redirect(url_for('signup'))

        return render_template('signup.html')

    # -------------------- LOGIN --------------------
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            email = request.form.get('email', '').lower()
            password = request.form.get('password')

            conn = get_db()
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
            user = cursor.fetchone()

            if user and check_password_hash(user['password'], password):
                session['logged_in'] = True
                session['user_id'] = user['id']
                session['user_email'] = user['email']

                flash("Logged in successfully!", "success")
                next_page = request.args.get('next')
                return redirect(next_page or url_for('index'))
            else:
                flash("Invalid email or password.", "warning")

        return render_template('login.html')

    # -------------------- HOME PAGE --------------------
    @app.route('/')
    def index():
        return render_template(
            'index.html',
            logged_in=session.get("logged_in", False)
        )

    # -------------------- LOGOUT --------------------
    @app.route('/logout')
    def logout():
        session.clear()
        flash("Logged out.", "info")
        return redirect(url_for('index'))

    # -------------------- EMOTION DETECTION PAGE (GET) --------------------
    @app.route('/emotion-detect', methods=['GET'])
    def emotion_detect_page():
        return render_template("capture_upload.html")

    # -------------------- EMOTION DETECTION PROCESS (POST) --------------------
    @app.route('/emotion-detect', methods=['POST'])
    def emotion_detect():
        emotion_result = None
        image_url = None

        file = request.files.get('photo')

        if file and allowed_file(file.filename):

            upload_folder = os.path.join(app.root_path, app.config['UPLOAD_FOLDER'])
            os.makedirs(upload_folder, exist_ok=True)

            filename = secure_filename(file.filename)
            filepath = os.path.join(upload_folder, filename)
            file.save(filepath)

            image_url = url_for('static', filename=f'uploads/{filename}')

            try:
                result = DeepFace.analyze(
                    img_path=filepath,
                    actions=['emotion'],
                    enforce_detection=False
                )

                if isinstance(result, list):
                    result = result[0]

                emotion_result = result.get("dominant_emotion", "Unknown")

            except Exception as e:
                emotion_result = f"Error detecting emotion: {str(e)}"

        else:
            flash("Please upload a valid PNG/JPG image.", "warning")

        return render_template(
            "emotion.html",
            emotion=emotion_result,
            image_url=image_url
        )

    return app


# -------------------- RUN APP --------------------
if __name__ == '__main__':
    app = create_app()
    app.run(debug=True)
