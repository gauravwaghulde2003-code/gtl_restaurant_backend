import os
from pathlib import Path
import pyotp
import qrcode
import io
import base64
from flask import Flask, request, redirect, session, url_for, jsonify, make_response
from flask_cors import CORS
from flask_dance.contrib.google import make_google_blueprint, google
from flask_dance.consumer import oauth_authorized
from db_connection import init_db
from dotenv import load_dotenv

# Load credentials from .env so developers can keep configs local.
load_dotenv(dotenv_path=Path(__file__).with_name(".env"))
# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.abspath(os.path.dirname(__file__))
STATIC_DIR   = os.path.join(BASE_DIR, "static")

app = Flask(__name__, static_folder=STATIC_DIR)

app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production")

# ── CORS (for React frontend) ────────────────────────────────────────────────
# Allow the configured frontend origin to call this API and send cookies.
CORS(
    app,
    supports_credentials=True,
    origins=[
        os.environ.get("FRONTEND_URL", "http://localhost:5173"),
        "http://127.0.0.1:5173",
    ],
)

# ── Google OAuth ───────────────────────────────────────────────────────────
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")
os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"  # dev only

google_client_id      = os.environ.get("GOOGLE_CLIENT_ID")
google_client_secret  = os.environ.get("GOOGLE_CLIENT_SECRET")
google_redirect_uri   = os.environ.get(
    "GOOGLE_REDIRECT_URI",
    "http://127.0.0.1:5000/google-login/authorized",
)
google_auth_enabled   = bool(google_client_id and google_client_secret)
google_bp             = None
google_login_url      = None

if google_auth_enabled:
    google_bp = make_google_blueprint(
        client_id      = google_client_id,
        client_secret  = google_client_secret,
        scope          = [
            "openid",
            "https://www.googleapis.com/auth/userinfo.profile",
            "https://www.googleapis.com/auth/userinfo.email",
        ],
        login_url      = "/",
        authorized_url = "/authorized",
        redirect_url   = google_redirect_uri,
    )
    app.register_blueprint(google_bp, url_prefix="/google-login")
    with app.test_request_context():
        google_login_url = url_for("google.login")

app.config["GOOGLE_AUTH_ENABLED"] = google_auth_enabled
app.config["GOOGLE_LOGIN_URL"]    = google_login_url
app.config["GOOGLE_REDIRECT_URI"] = google_redirect_uri

mysql = init_db(app)


# ── Helper ─────────────────────────────────────────────────────────────────
def get_current_user():
    return session.get("user_id")


def json_response(message, success=True, data=None, status=200):
    payload = {"success": success, "message": message}
    if data is not None:
        payload["data"] = data
    return make_response(jsonify(payload), status)


# -- Google OAuth Signal Handler ------------------------------------------------
if google_bp:
    # Fires automatically when Google redirects back to /google-login/authorized

    @oauth_authorized.connect_via(google_bp)
    def google_logged_in(blueprint, token):
        if not token:
            app.logger.error("Google login returned empty token")
            return False

        resp = blueprint.session.get("/oauth2/v2/userinfo")
        if not resp.ok:
            app.logger.error("Google login failed to fetch profile")
            return False

        info      = resp.json()
        email     = info.get("email")
        google_id = info.get("id")

        cur = mysql.connection.cursor()
        cur.execute("SELECT id, user_id, mfa_enabled FROM users WHERE email = %s", (email,))
        user = cur.fetchone()

        if user:
            if user[2]:  # mfa_enabled
                session["mfa_pending_user"] = user[1]
                cur.close()
                return redirect("/verify-mfa")
            # Existing user without MFA – log in and pass user_id back to frontend.
            session["user_id"] = user[1]
            user_id = user[1]
        else:
            user_id = email.split("@")[0]
            try:
                cur.execute(
                    "INSERT INTO users (user_id, email, password, google_id) VALUES (%s, %s, %s, %s)",
                    (user_id, email, "", google_id)
                )
                mysql.connection.commit()
                session["user_id"] = user_id
            except Exception as e:
                app.logger.error("Auto-registration failed: %s", e)
                cur.close()
                return redirect(f"{FRONTEND_URL}/login")

        cur.close()
        # Redirect back to the React app, including the user_id so the SPA
        # can immediately populate its user context even if cookies are blocked.
        return redirect(f"{FRONTEND_URL}/home?user_id={user_id}")

# ── Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
def welcome():
    return json_response(
        "Flask API is running. Point a browser to the React frontend.",
        data={"frontend": FRONTEND_URL},
    )


@app.route("/home")
def home():
    return json_response("Home data", data={"user": get_current_user()})


@app.route("/about")
def about():
    return json_response("About GTL Utsav Dining")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        return json_response("Message sent successfully! We'll get back to you soon.")
    return json_response("Submit a POST to /contact to reach GTL support.")


@app.route("/events")
def events():
    return json_response("Events list is maintained inside the React frontend.")


@app.route("/book-table", methods=["GET", "POST"])
def book_table():
    if request.method == "POST":
        user_id = get_current_user() or "guest"
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        date = request.form.get("date", "").strip()
        time = request.form.get("time", "").strip()
        guests = request.form.get("guests", 2)
        message = request.form.get("message", "").strip()

        cur = mysql.connection.cursor()
        try:
            cur.execute(
                "INSERT INTO bookings (user_id, name, email, phone, date, time, guests, message) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (user_id, name, email, phone, date, time, guests, message),
            )
            mysql.connection.commit()
            return json_response("Table booked successfully! We'll confirm via email.")
        except Exception as e:
            app.logger.error("Booking failed: %s", e)
            return json_response(f"Booking failed: {e}", success=False, status=500)
        finally:
            cur.close()
    return json_response("Submit a POST to /book-table with reservation data.")


@app.route("/order-online")
def order_online():
    return json_response("Order online view is handled through the React frontend.")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_id = request.form.get("user_id", "").strip()
        password = request.form.get("password", "").strip()

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT id, mfa_enabled FROM users WHERE user_id = %s AND password = %s",
            (user_id, password),
        )
        user = cur.fetchone()
        cur.close()

        if user:
            if user[1]:  # mfa_enabled
                session["mfa_pending_user"] = user_id
                return json_response(
                    "MFA verification required", data={"mfa_required": True}
                )
            session["user_id"] = user_id
            return json_response("Logged in", data={"user": user_id})
        return json_response("Invalid credentials. Please try again.", success=False, status=401)

    return json_response(
        "POST to this endpoint with credentials.",
        data={
            "google_login_url": app.config.get("GOOGLE_LOGIN_URL"),
            "google_auth_enabled": app.config.get("GOOGLE_AUTH_ENABLED", False),
        },
    )


@app.route("/register", methods=["POST"])
def register():
    user_id  = request.form.get("user_id",  "").strip()
    email    = request.form.get("email",    "").strip()
    password = request.form.get("password", "").strip()

    cur = mysql.connection.cursor()
    try:
        cur.execute(
            "INSERT INTO users (user_id, email, password) VALUES (%s, %s, %s)",
            (user_id, email, password),
        )
        mysql.connection.commit()
        return json_response("Registered successfully! Please log in.")
    except Exception as e:
        app.logger.error("Registration failed: %s", e)
        return json_response(f"Registration failed: {e}", success=False, status=500)
    finally:
        cur.close()


# ── MFA Routes ─────────────────────────────────────────────────────────────

@app.route("/setup-mfa")
def setup_mfa():
    user_id = get_current_user()
    if not user_id:
        return redirect("/login")

    cur = mysql.connection.cursor()
    cur.execute("SELECT email, mfa_secret FROM users WHERE user_id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()

    if not row:
        return json_response("User not found.", success=False, status=404)

    email, mfa_secret = row

    if not mfa_secret:
        mfa_secret = pyotp.random_base32()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET mfa_secret = %s WHERE user_id = %s", (mfa_secret, user_id))
        mysql.connection.commit()
        cur.close()

    totp_uri = pyotp.totp.TOTP(mfa_secret).provisioning_uri(
        name=email, issuer_name="GTL Utsav Dining"
    )

    img = qrcode.make(totp_uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_code = base64.b64encode(buf.getvalue()).decode()

    return json_response(
        "Scan this QR code using your authenticator app.",
        data={"qr_code": qr_code, "mfa_secret": mfa_secret},
    )


@app.route("/activate-mfa")
def activate_mfa():
    user_id = get_current_user()
    if not user_id:
        return redirect("/login")
    cur = mysql.connection.cursor()
    cur.execute("UPDATE users SET mfa_enabled = 1 WHERE user_id = %s", (user_id,))
    mysql.connection.commit()
    cur.close()
    return json_response("MFA activated successfully! Your account is now secured.")


@app.route("/verify-mfa", methods=["GET", "POST"])
def verify_mfa():
    pending = session.get("mfa_pending_user")
    if not pending:
        return json_response("No MFA session pending.", success=False, status=400)

    if request.method == "POST":
        otp = request.form.get("otp", "").strip()
        cur = mysql.connection.cursor()
        cur.execute("SELECT mfa_secret FROM users WHERE user_id = %s", (pending,))
        row = cur.fetchone()
        cur.close()

        if row and pyotp.TOTP(row[0]).verify(otp):
            session.pop("mfa_pending_user", None)
            session["user_id"] = pending
            return json_response("MFA verified. Logged in.", data={"user": pending})
        return json_response("Invalid or expired code. Please try again.", success=False, status=400)

    return json_response("Post a 6-digit otp to this endpoint.")


@app.route("/logout")
def logout():
    session.clear()
    return json_response("Logged out.")


# ── Dev server ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
