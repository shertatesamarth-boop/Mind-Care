from flask import Flask, redirect, url_for
from MIND_CARE.routes import auth_bp  # import blueprint from mindcare/routes.py
# from mindcare.appointment_routes import appointment_bp  # if you have appointment blueprint

app = Flask(
    __name__,
    static_folder="static",      # global static folder
    template_folder="templates"  # global templates folder
)

app.secret_key = "supersecretkey"  # required for session and flash

# Register blueprints
app.register_blueprint(auth_bp, url_prefix='/')  # make auth routes accessible at root
# app.register_blueprint(appointment_bp, url_prefix='/appointment')  # if needed

# Home route redirecting to index
@app.route('/')
def home():
    return redirect(url_for('auth.index'))

# 404 handler
@app.errorhandler(404)
def not_found(e):
    return "Page not found", 404

if __name__ == "__main__":
    app.run(debug=True)
