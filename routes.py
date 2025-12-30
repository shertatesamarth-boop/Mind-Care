import os
import base64
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, session, flash, url_for, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from database import get_db
from deepface import DeepFace
import requests

# -------------------- Blueprint --------------------
auth_bp = Blueprint('auth', __name__)

# -------------------- Config --------------------
UPLOAD_FOLDER = os.path.join(current_app.root_path if current_app else ".", 'static', 'uploads') if False else 'static/uploads'
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")

EMOTION_TIPS = {
    "happy": "Keep doing what brings you joy! Share your happiness with others.",
    "sad": "Try talking to someone you trust, listen to calm music, or take a short walk.",
    "angry": "Take deep breaths, drink some water, and step away from the stressful situation.",
    "fear": "Practice grounding techniques and remind yourself that you are safe.",
    "surprise": "Take a moment to process the unexpected event calmly.",
    "neutral": "A stable emotional state—great time to plan or focus on tasks.",
    "disgust": "Try to shift attention to something pleasant or practice mindfulness."
}

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# -------------------- Helpers --------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_image(file, prefix="user"):
    """Save uploaded file and return filename + full path (unique by timestamp)."""
    base = secure_filename(file.filename)
    name, ext = os.path.splitext(base)
    timestamp = int(datetime.now().timestamp())
    filename = f"{prefix}_{name}_{timestamp}{ext}"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)
    return filename, filepath


def detect_emotion_from_file(filepath):
    """
    Import DeepFace lazily so TF isn't imported at module load.
    Returns (emotion:str|None, confidence:float|None)
    """
    try:
        # lazy import
        from deepface import DeepFace
    except Exception as e:
        print("DeepFace import error (make sure package installed):", e)
        return None, None

    try:
        analysis = DeepFace.analyze(img_path=filepath, actions=['emotion'], enforce_detection=False)
        if isinstance(analysis, list) and len(analysis) > 0:
            analysis = analysis[0]
        emotion = analysis.get('dominant_emotion', '').lower() if isinstance(analysis, dict) else None
        confidence = None
        if isinstance(analysis, dict) and 'emotion' in analysis:
            try:
                confidence = float(max(analysis['emotion'].values()))
            except Exception:
                confidence = None
        return emotion, confidence
    except Exception as e:
        # DeepFace analysis failed
        print("DeepFace Error analyzing file:", e)
        return None, None


# -------------------- Routes --------------------

@auth_bp.route('/')
def index():
    return render_template('index.html', logged_in=session.get('logged_in', False))


@auth_bp.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email', '').lower()
        password = generate_password_hash(request.form.get('password'))
        conn = get_db()
        try:
            conn.execute("INSERT INTO users (name, email, password) VALUES (?, ?, ?)", (name, email, password))
            conn.commit()
            flash("Account created! Login now.", "success")
            return redirect(url_for('auth.login'))
        except Exception:
            flash("Email already exists.", "warning")
            return redirect(url_for('auth.signup'))
    return render_template('signup.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').lower()
        password = request.form.get('password')

        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = c.fetchone()

        if user and check_password_hash(user['password'], password):
            session['logged_in'] = True
            session['user_id'] = user['id']
            session['user_email'] = user['email']
            flash("Login successful!", "success")
            next_page = request.args.get('next')
            return redirect(next_page or url_for('auth.index'))

        flash("Invalid email or password.", "warning")

    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    flash("Logged out!", "info")
    return redirect(url_for('auth.index'))


@auth_bp.route('/profile')
def profile():
    if not session.get('logged_in'):
        flash("Please login first.", "warning")
        return redirect(url_for('auth.login'))

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],))
    user = c.fetchone()
    return render_template('profile.html', user=user)


@auth_bp.route('/emotion-detect', methods=['GET', 'POST'])
def detect_emotion():
    """
    GET -> render capture_upload.html
    POST -> accepts FormData with key 'photo' (file) and returns JSON {emotion, confidence, suggestion, image_url}
    """
    if not session.get('logged_in'):
        if request.method == 'POST':
            return jsonify({"error": "login_required"}), 401
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        file = request.files.get('photo') or request.files.get('image') or request.files.get('file')
        if not file:
            return jsonify({"error": "no_file_received"}), 400
        if not allowed_file(file.filename):
            return jsonify({"error": "invalid_file_type"}), 400

        prefix = f"user{session['user_id']}"
        filename, filepath = save_image(file, prefix)

        emotion_result, confidence = detect_emotion_from_file(filepath)
        suggestion = EMOTION_TIPS.get(emotion_result, "Stay mindful and take care.") if emotion_result else None

        # Save to DB (best-effort)
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute(
                "INSERT INTO emotions (user_id, image_filename, emotion, confidence, created_at) VALUES (?, ?, ?, ?, ?)",
                (session['user_id'], filename, emotion_result, confidence, datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            print("DB write error (emotions):", e)

        return jsonify({
            "status": "success",
            "emotion": emotion_result,
            "confidence": round(confidence, 2) if confidence is not None else None,
            "suggestion": suggestion,
            "image_url": url_for('static', filename=f'uploads/{filename}')
        })

    # GET -> render page
    return render_template('capture_upload.html')


# -------------------- EMOTION DETECTION (WEBCAM) --------------------
@auth_bp.route('/detect-webcam', methods=['POST'])
def detect_webcam():
    """
    Accepts either:
     - a file upload under request.files['photo'] (Blob sent by JS)
     - or base64 string in form field 'image_data'
    Returns JSON similar to /emotion-detect
    """
    if not session.get('logged_in'):
        return jsonify({"error": "login_required"}), 401

    file = request.files.get('photo')
    filename = None
    filepath = None

    if file:
        # Save uploaded blob
        prefix = f"webcam_{session['user_id']}_{int(datetime.now().timestamp())}"
        filename, filepath = save_image(file, prefix)
    else:
        # Expect base64 string
        raw = request.form.get('image_data', '')
        if not raw:
            return jsonify({"error": "no_image_received"}), 400
        try:
            image_data = raw.split(",")[1] if "," in raw else raw
            image_bytes = base64.b64decode(image_data)
            upload_folder = _ensure_upload_folder()
            filename = f"webcam_{session['user_id']}_{int(datetime.now().timestamp())}.jpg"
            filepath = os.path.join(upload_folder, filename)
            with open(filepath, "wb") as f:
                f.write(image_bytes)
        except Exception as e:
            print("BASE64 decode error:", e)
            return jsonify({"error": "invalid_base64_format"}), 400

    # run detection
    emotion_result, confidence = detect_emotion_from_file(filepath)
    if not emotion_result:
        return jsonify({"error": "no_face_detected"}), 400

    suggestion = EMOTION_TIPS.get(emotion_result, "Stay mindful and take care.")

    # Save to DB (best-effort)
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute(
            "INSERT INTO emotions (user_id, image_filename, emotion, confidence, created_at) VALUES (?, ?, ?, ?, ?)",
            (session['user_id'], filename, emotion_result, confidence, datetime.now().isoformat())
        )
        conn.commit()
    except Exception as e:
        print("DB write error (webcam emotions):", e)

    return jsonify({
        "status": "success",
        "emotion": emotion_result,
        "confidence": round(confidence, 2) if confidence is not None else None,
        "suggestion": suggestion,
        "image_url": url_for('static', filename=f'uploads/{filename}')
    })



# -------------------- RISK PREDICTION --------------------
@auth_bp.route("/risk-prediction", methods=["GET", "POST"])
def risk_prediction():
    db = get_db()
    c = db.cursor()
    user_id = session.get("user_id")
    risk_score = None
    risk_level = None
    suggestions = []
    chart_data = []

    # Define domain-wise questions
    domains = {
        "Anxiety": ["anxiety", "stress"],
        "Mood": ["mood", "irritability"],
        "Sleep": ["sleep", "energy"],
        "Cognitive": ["overthinking", "focus"],
        "Social": ["social", "appetite"]
    }

    domain_suggestions = {
        "Anxiety": ["Practice mindfulness or meditation", "Regular light exercise helps reduce anxiety"],
        "Mood": ["Talk to a friend or counselor", "Maintain a mood journal"],
        "Sleep": ["Maintain a regular sleep schedule", "Avoid screens 1 hour before bed"],
        "Cognitive": ["Take short breaks during work/study", "Try focus exercises like Pomodoro technique"],
        "Social": ["Spend quality time with family/friends", "Engage in social activities gradually"]
    }

    if request.method == "POST":
        total_score = 0
        domain_scores = {}
        for domain, questions in domains.items():
            score = sum(int(request.form.get(q, 0)) for q in questions)
            domain_scores[domain] = score
            total_score += score

        risk_score = total_score
        risk_level = "Low" if risk_score <= 10 else ("Moderate" if risk_score <= 20 else "High")

        # Generate suggestions based on high-scoring domains
        for domain, score in domain_scores.items():
            if score >= 3:
                suggestions.extend(domain_suggestions.get(domain, []))

        if not suggestions:
            suggestions.append("Keep up your healthy habits!")

        # Save to database
        try:
            c.execute("""
                INSERT INTO risk_predictions (user_id, risk_score, prediction, created_at)
                VALUES (?, ?, ?, ?)
            """, (user_id, risk_score, risk_level, datetime.now().isoformat()))
            db.commit()
        except Exception as e:
            print("DB write error (risk_prediction):", e)

    # Fetch chart data for logged-in user
    if user_id:
        c.execute("""
            SELECT risk_score, prediction, created_at 
            FROM risk_predictions 
            WHERE user_id=? 
            ORDER BY created_at ASC
        """, (user_id,))
        rows = c.fetchall()
        chart_data = [{"score": row["risk_score"], "date": row["created_at"]} for row in rows]

    return render_template("risk_prediction.html",
                           risk_score=risk_score,
                           risk_level=risk_level,
                           suggestions=suggestions,
                           chart_data=chart_data)


# -------------------- NEARBY DOCTORS PAGE --------------------
# -------------------- NEARBY DOCTORS PAGE --------------------
@auth_bp.route('/nearby-doctors')
def nearby_doctors():
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))

    keyword = request.args.get('q', '').strip()  # search keyword
    latitude = 20.5937
    longitude = 78.9629
    radius = 5000
    doctors = []

    if keyword and GOOGLE_API_KEY:
        url = (
            f"https://maps.googleapis.com/maps/api/place/nearbysearch/json?"
            f"location={latitude},{longitude}&radius={radius}"
            f"&keyword={keyword}&type=doctor&key={GOOGLE_API_KEY}"
        )
        try:
            response = requests.get(url, timeout=6)
            if response.status_code == 200:
                results = response.json().get("results", [])
                for r in results:
                    doctors.append({
                        "name": r.get("name"),
                        "specialty": keyword.capitalize(),
                        "latitude": r["geometry"]["location"]["lat"],
                        "longitude": r["geometry"]["location"]["lng"],
                        "place_id": r.get("place_id"),
                        "phone": None  # nearbysearch does not provide phone
                    })
        except Exception as e:
            print("Google API Error:", e)

    # Return JSON for AJAX requests
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify(doctors)

    # Otherwise, render full page
    return render_template("nearby_doctors.html", doctors=doctors)


# -------------------- Chat Support --------------------
@auth_bp.route('/chat-support', methods=['GET', 'POST'])
def chat_support():
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))

    conn = get_db()
    c = conn.cursor()
    user_id = session['user_id']

    if request.method == 'POST':
        msg = request.form.get('message', '').strip()
        if msg:
            c.execute("INSERT INTO chat_messages (user_id, message, sender) VALUES (?, ?, ?)",
                      (user_id, msg, 'user'))
            c.execute("INSERT INTO chat_messages (user_id, message, sender) VALUES (?, ?, ?)",
                      (user_id, "Thanks! We will contact you soon.", 'bot'))
            conn.commit()
        return redirect(url_for('auth.chat_support'))

    c.execute("SELECT message, sender, created_at FROM chat_messages WHERE user_id=? ORDER BY created_at ASC",
              (user_id,))
    messages = c.fetchall()
    return render_template('chat_support.html', messages=messages)
