from __future__ import annotations

import csv
import io
import json
import math
import os
import smtplib
import threading
import webbrowser
from typing import Any, Dict, Optional
from email.message import EmailMessage

import mysql.connector
from fastapi import Depends, FastAPI, File, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from starlette.middleware.sessions import SessionMiddleware
from werkzeug.utils import secure_filename

import ai_services
import schemas

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

app = FastAPI(title="Survexa")
app.add_middleware(SessionMiddleware, secret_key="survexa_super_secret_key_2026")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

UPLOAD_FOLDER = os.path.join("static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


class AuthRedirect(Exception):
    pass


@app.exception_handler(AuthRedirect)
def auth_redirect_handler(request: Request, exc: AuthRedirect) -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


@pass_context
def url_for_compat(context, endpoint: str, **values: Any) -> str:
    request: Request = context["request"]
    if endpoint == "static":
        filename = values.get("filename") or values.get("path") or ""
        return str(request.url_for("static", path=filename))
    return str(request.url_for(endpoint, **values))


@pass_context
def get_flashed_messages(context, with_categories: bool = False):
    request: Request = context["request"]
    messages = request.session.pop("_flashes", [])
    if with_categories:
        return messages
    return [m[1] for m in messages]


templates.env.globals["url_for"] = url_for_compat
templates.env.globals["get_flashed_messages"] = get_flashed_messages


def clamp_score(value: Any, minimum: float = 0.0, maximum: float = 1.0) -> float:
    try:
        numeric = float(value or 0)
    except (TypeError, ValueError):
        numeric = 0.0
    return max(minimum, min(maximum, numeric))


def explain_suspicion(answer: Dict[str, Any]) -> str:
    reasons = []
    text_value = (answer.get("text_value") or "").strip()
    rating_value = answer.get("rating_value")
    ai_flag = answer.get("ai_flag") or "genuine"
    suspicion = clamp_score(answer.get("suspicion_score"))

    if text_value:
        word_count = len(text_value.split())
        if word_count <= 2:
            reasons.append("the text answer is very short")
        if len(set(text_value.lower())) < 5 and len(text_value) > 10:
            reasons.append("the text contains repeated or low-variety characters")
        if text_value.isupper() and len(text_value) > 10:
            reasons.append("the text is written in all caps")

    if rating_value in (1, 5):
        reasons.append("the rating is at an extreme value")

    if answer.get("outlier_flag"):
        zscore = answer.get("outlier_zscore")
        reasons.append(f"the rating is an outlier compared with other responses (Z-score {zscore})")

    if ai_flag and ai_flag not in ("genuine", "review"):
        reasons.append(f"the AI/classifier marked it as {ai_flag}")

    if not reasons:
        if suspicion > 0.3:
            reasons.append("the saved suspicion score crossed the review threshold")
        else:
            reasons.append("no strong suspicious signal was found")

    return "Flagged because " + "; ".join(reasons) + "."


def flash(request: Request, message: str, category: str = "message") -> None:
    flashes = request.session.get("_flashes", [])
    flashes.append((category, message))
    request.session["_flashes"] = flashes


def render_template(request: Request, template_name: str, **context: Any) -> HTMLResponse:
    payload = {"request": request, "session": request.session}
    payload.update(context)
    return templates.TemplateResponse(request, template_name, payload)


def redirect_to(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "smart_survey"),
    )


def send_admin_email_notification(subject: str, body: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()
    use_tls = os.getenv("SMTP_USE_TLS", "1").strip() == "1"

    if not (smtp_host and smtp_from):
        print("[WARN] SMTP config missing. Skipping email.")
        return

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT email FROM USERS WHERE role='admin' AND email IS NOT NULL AND email != ''")
    recipients = [row["email"] for row in cursor.fetchall()]
    db.close()

    if not recipients:
        print("[WARN] No admin emails found. Skipping email.")
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            if use_tls:
                server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except Exception as e:
        print("[WARN] Email send failed:", e)


def send_email_to_recipient(subject: str, body: str, recipient: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()
    use_tls = os.getenv("SMTP_USE_TLS", "1").strip() == "1"

    if not (smtp_host and smtp_from and recipient):
        print("[WARN] SMTP config or recipient missing. Skipping email.")
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = recipient
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            if use_tls:
                server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except Exception as e:
        print("[WARN] Email send failed:", e)


def get_current_user(request: Request) -> Dict[str, Any]:
    if "user_id" not in request.session:
        raise AuthRedirect()
    return {
        "user_id": request.session.get("user_id"),
        "username": request.session.get("username"),
        "role": request.session.get("role"),
        "full_name": request.session.get("full_name"),
        "profile_photo": request.session.get("profile_photo"),
    }


def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise AuthRedirect()
    return user


def require_student(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "student":
        raise AuthRedirect()
    return user


async def get_form_data(request: Request):
    return await request.form()


# ==========================================
# 0. AUTO-HEALING DATABASE SYSTEM
# ==========================================
def upgrade_db():
    """Automatically adds missing columns and creates new tables for AI features."""
    try:
        db = get_db()
        cursor = db.cursor()

        safe_alters = [
            "ALTER TABLE SURVEY ADD COLUMN priority BOOLEAN DEFAULT FALSE",
            "ALTER TABLE QUESTION ADD COLUMN is_mandatory BOOLEAN DEFAULT FALSE",
            "ALTER TABLE USERS ADD COLUMN full_name VARCHAR(100)",
            "ALTER TABLE USERS ADD COLUMN profile_photo VARCHAR(255) DEFAULT 'default_avatar.png'",
            "ALTER TABLE USERS ADD COLUMN dob DATE",
            "ALTER TABLE USERS ADD COLUMN position VARCHAR(100)",
            "ALTER TABLE USERS ADD COLUMN email VARCHAR(255)",
            "ALTER TABLE USERS ADD COLUMN is_approved BOOLEAN DEFAULT TRUE",
            "ALTER TABLE QUESTION ADD COLUMN options JSON",
            "ALTER TABLE QUESTION ADD COLUMN conditional_logic JSON",
            "ALTER TABLE RESPONSE ADD COLUMN suspicion_score FLOAT DEFAULT 0",
            "ALTER TABLE RESPONSE ADD COLUMN ai_flag VARCHAR(20) DEFAULT 'genuine'",
            "ALTER TABLE RESPONSE ADD COLUMN sentiment VARCHAR(20)",
            "ALTER TABLE RESPONSE ADD COLUMN weight FLOAT DEFAULT 1.0",
            "ALTER TABLE RESPONSE ADD COLUMN eligibility_weight FLOAT DEFAULT 1.0",
            "ALTER TABLE RESPONSE ADD COLUMN outlier_flag BOOLEAN DEFAULT FALSE",
            "ALTER TABLE RESPONSE ADD COLUMN outlier_zscore FLOAT DEFAULT 0",
            "ALTER TABLE USERS ADD COLUMN trust_score FLOAT DEFAULT 100",
            "ALTER TABLE SURVEY ADD COLUMN response_alert_sent BOOLEAN DEFAULT FALSE",
        ]
        for stmt in safe_alters:
            try:
                cursor.execute(stmt)
            except Exception:
                pass

        cursor.execute(
            """CREATE TABLE IF NOT EXISTS survey_insights (
            insight_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            insight_text TEXT,
            recommendations TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS chat_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            survey_id INT,
            query TEXT,
            response_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS theme_analysis (
            theme_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            theme_name VARCHAR(100),
            frequency INT DEFAULT 0
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS survey_drafts (
            draft_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            topic VARCHAR(255),
            draft_json JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS reports (
            report_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            report_html LONGTEXT,
            generated_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS attendance (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL UNIQUE,
            percentage FLOAT DEFAULT 100
        )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS student_feedback_profile (
            profile_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL UNIQUE,
            roll_no VARCHAR(20) NOT NULL UNIQUE,
            student_name VARCHAR(100) NOT NULL,
            attendance_percentage FLOAT DEFAULT 0,
            quiz_count INT DEFAULT 0,
            quiz_average FLOAT DEFAULT 0,
            disciplinary_record BOOLEAN DEFAULT FALSE,
            malpractice_case BOOLEAN DEFAULT FALSE,
            feedback_weight FLOAT DEFAULT 0,
            is_eligible BOOLEAN DEFAULT FALSE,
            updated_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES USERS(user_id)
        )"""
        )

        db.commit()
        db.close()
        print("[OK] Survexa Database verified and upgraded successfully!")
    except Exception as e:
        print("[WARN] DB Check bypassed:", e)


upgrade_db()


def compute_feedback_weight(attendance_pct, quiz_count, quiz_avg, disciplinary_record, malpractice_case):
    """
    Basic eligibility and weight formula for faculty feedback.
    Eligibility:
    - attendance >= 60
    - at least 1 quiz/internal attempt
    - no disciplinary record
    - no malpractice case

    Academic-behavior base weight:
    - 70% attendance contribution
    - 30% quiz average contribution
    Formula:
      base_score = 0.7 * attendance_pct + 0.3 * quiz_avg
      feedback_weight = base_score / 100
    """
    eligible = (
        attendance_pct >= 60
        and quiz_count >= 1
        and not disciplinary_record
        and not malpractice_case
    )
    if not eligible:
        return False, 0.0
    base_score = (0.7 * float(attendance_pct)) + (0.3 * float(quiz_avg))
    weight = round(max(0.0, min(1.0, base_score / 100.0)), 2)
    return True, weight


def fetch_feedback_profile(cursor, user_id):
    cursor.execute(
        """
        SELECT user_id, roll_no, student_name, attendance_percentage, quiz_count,
               quiz_average, disciplinary_record, malpractice_case,
               feedback_weight, is_eligible
        FROM student_feedback_profile
        WHERE user_id=%s
    """,
        (user_id,),
    )
    profile = cursor.fetchone()
    if not profile:
        return None

    eligible, computed_weight = compute_feedback_weight(
        float(profile.get("attendance_percentage") or 0),
        int(profile.get("quiz_count") or 0),
        float(profile.get("quiz_average") or 0),
        bool(profile.get("disciplinary_record")),
        bool(profile.get("malpractice_case")),
    )
    profile["is_eligible"] = eligible
    profile["feedback_weight"] = computed_weight
    return profile


def detect_rating_outlier(cursor, survey_id, question_id, rating_value):
    cursor.execute(
        """
        SELECT rating_value
        FROM RESPONSE
        WHERE survey_id=%s AND question_id=%s AND rating_value IS NOT NULL
    """,
        (survey_id, question_id),
    )
    rows = cursor.fetchall()
    values = [float(row["rating_value"]) for row in rows if row.get("rating_value") is not None]

    if len(values) < 5:
        return False, 0.0

    mean_val = sum(values) / len(values)
    variance = sum((v - mean_val) ** 2 for v in values) / len(values)
    std_dev = math.sqrt(variance)
    if std_dev == 0:
        return False, 0.0

    z_score = (float(rating_value) - mean_val) / std_dev
    return abs(z_score) >= 2.0, round(z_score, 2)


def generate_basic_insights(survey_title, questions_and_responses):
    rating_questions = [q for q in questions_and_responses if q.get("avg_rating") is not None]
    text_questions = [q for q in questions_and_responses if q.get("responses")]

    insights = []
    recommendations = []

    if rating_questions:
        top = sorted(rating_questions, key=lambda x: x["avg_rating"], reverse=True)[0]
        low = sorted(rating_questions, key=lambda x: x["avg_rating"])[0]
        insights.append(f"Top-rated area: '{top['question_text']}' at {top['avg_rating']}/5.")
        insights.append(f"Lowest-rated area: '{low['question_text']}' at {low['avg_rating']}/5.")
        recommendations.append(f"Prioritize improvement for: '{low['question_text']}'.")

    if text_questions:
        total_text = sum(len(q.get("responses", [])) for q in text_questions)
        insights.append(
            f"Collected {total_text} text responses across {len(text_questions)} open-ended questions."
        )
        recommendations.append(
            "Review repeated concerns in open-ended feedback and map them to action items."
        )

    if not insights:
        insights.append(f"{survey_title}: no strong signals yet. More responses are needed for deeper analysis.")
        recommendations.append("Collect more responses before making policy changes.")

    if len(recommendations) < 2:
        recommendations.append("Re-run analysis after additional survey submissions.")

    return {"insights": insights[:6], "recommendations": recommendations[:5]}


# ==========================================
# 1. BRANDING & AUTHENTICATION
# ==========================================
@app.get("/", response_class=HTMLResponse)
def intro(request: Request):
    return render_template(request, "intro.html")


@app.get("/login", response_class=HTMLResponse)
def login_get(request: Request):
    return render_template(request, "login.html")


@app.post("/login")
def login_post(request: Request, form: schemas.LoginForm = Depends(schemas.LoginForm.as_form)):
    username = form.username
    password = form.password

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM USERS WHERE username=%s AND password=%s", (username, password))
    user = cursor.fetchone()
    db.close()

    if user:
        request.session["user_id"] = user["user_id"]
        request.session["username"] = user["username"]
        request.session["role"] = user["role"]
        request.session["full_name"] = user.get("full_name") or user["username"]
        request.session["profile_photo"] = user.get("profile_photo") or "default_avatar.png"

        if user["role"] == "admin":
            return redirect_to("/admin_dashboard")
        return redirect_to("/student_dashboard")

    flash(request, "Invalid credentials. Please try again.")
    return redirect_to("/login")


@app.get("/signup", response_class=HTMLResponse)
def signup_get(request: Request):
    return render_template(request, "signup.html")


@app.post("/signup")
def signup_post(request: Request, form: schemas.SignupForm = Depends(schemas.SignupForm.as_form)):
    dob = form.dob
    if dob == "":
        dob = None
    if form.role == "admin" and not (form.email or "").strip():
        flash(request, "Admin email is required for alert notifications.")
        return redirect_to("/signup")

    is_approved = 0 if form.role == "student" else 1

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO USERS (username, password, role, full_name, dob, position, email, is_approved) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (form.username, form.password, form.role, form.full_name, dob, form.position, form.email, is_approved),
        )
        db.commit()
    except Exception:
        flash(request, "Username already exists!")
        return redirect_to("/signup")
    finally:
        db.close()

    if form.role == "student":
        send_admin_email_notification(
            subject="Survexa: New student registration pending approval",
            body=(
                f"A new student has registered and is awaiting approval.\n\n"
                f"Username: {form.username}\n"
                f"Name: {form.full_name}\n"
                f"Email: {form.email or 'Not provided'}\n\n"
                "Please approve this student from Admin Dashboard."
            ),
        )
        flash(request, "Registration submitted. Wait for admin approval before attempting surveys.")
    return redirect_to("/login")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return redirect_to("/login")


@app.get("/settings", response_class=HTMLResponse)
def settings_get(request: Request, user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM USERS WHERE user_id=%s", (user["user_id"],))
    db_user = cursor.fetchone()
    db.close()
    return render_template(request, "settings.html", user=db_user)


@app.post("/settings", response_class=HTMLResponse)
def settings_post(
    request: Request,
    form: schemas.SettingsForm = Depends(schemas.SettingsForm.as_form),
    profile_photo: Optional[UploadFile] = File(None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = user["user_id"]
    db = get_db()
    cursor = db.cursor(dictionary=True)

    full_name = form.full_name
    dob = form.dob
    if dob == "":
        dob = None
    position = form.position
    password = form.password
    email = form.email

    photo_filename = request.session.get("profile_photo", "default_avatar.png")
    if profile_photo and profile_photo.filename:
        filename = secure_filename(f"{user_id}_{profile_photo.filename}")
        target = os.path.join(UPLOAD_FOLDER, filename)
        with open(target, "wb") as out_file:
            out_file.write(profile_photo.file.read())
        photo_filename = filename
        request.session["profile_photo"] = filename

    request.session["full_name"] = full_name or request.session.get("username")

    if password:
        cursor.execute(
            "UPDATE USERS SET full_name=%s, dob=%s, position=%s, profile_photo=%s, password=%s, email=%s WHERE user_id=%s",
            (full_name, dob, position, photo_filename, password, email, user_id),
        )
    else:
        cursor.execute(
            "UPDATE USERS SET full_name=%s, dob=%s, position=%s, profile_photo=%s, email=%s WHERE user_id=%s",
            (full_name, dob, position, photo_filename, email, user_id),
        )

    db.commit()
    flash(request, "Profile updated successfully!")
    cursor.execute("SELECT * FROM USERS WHERE user_id=%s", (user_id,))
    db_user = cursor.fetchone()
    db.close()
    return render_template(request, "settings.html", user=db_user)


# ==========================================
# 2. ADMIN DASHBOARD & SURVEY MANAGEMENT
# ==========================================
@app.get("/admin_dashboard", response_class=HTMLResponse)
def admin_dashboard(request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) as count FROM SURVEY")
    active_count = cursor.fetchone()["count"]

    cursor.execute("SELECT COUNT(*) as count FROM RESPONSE")
    response_count = cursor.fetchone()["count"]

    cursor.execute("SELECT user_id, username, role, full_name, COALESCE(is_approved, 1) as is_approved FROM USERS ORDER BY user_id ASC")
    users = cursor.fetchall()
    total_users = len(users)
    cursor.execute(
        "SELECT user_id, username, full_name, email FROM USERS WHERE role='student' AND COALESCE(is_approved, 1)=0 ORDER BY user_id ASC"
    )
    pending_students = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) as count FROM QUESTION")
    total_questions = cursor.fetchone()["count"]

    cursor.execute("SELECT * FROM SURVEY WHERE created_on >= NOW() - INTERVAL 2 DAY")
    notifications = cursor.fetchall()

    db.close()
    return render_template(
        request,
        "admin_dashboard.html",
        active_surveys_count=active_count,
        total_responses_count=response_count,
        users=users,
        total_users=total_users,
        pending_students=pending_students,
        total_questions=total_questions,
        notifications=notifications,
    )


@app.post("/admin/approve_student/{student_user_id}")
def approve_student(student_user_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT username, full_name, email FROM USERS WHERE user_id=%s AND role='student'",
        (student_user_id,),
    )
    student = cursor.fetchone()
    cursor.execute(
        "UPDATE USERS SET is_approved=1 WHERE user_id=%s AND role='student'",
        (student_user_id,),
    )
    db.commit()
    db.close()
    if student and student.get("email"):
        send_email_to_recipient(
            subject="Survexa: Registration approved",
            body=(
                f"Hello {student.get('full_name') or student.get('username')},\n\n"
                "Your Survexa student registration has been approved by admin.\n"
                "You can now log in and attempt surveys."
            ),
            recipient=student["email"],
        )
    flash(request, "Student approved successfully.")
    return redirect_to("/admin_dashboard")


@app.get("/admin_surveys", response_class=HTMLResponse)
def admin_surveys(
    request: Request,
    q: str = Query(default=""),
    user: Dict[str, Any] = Depends(require_admin),
):
    search_query = q
    db = get_db()
    cursor = db.cursor(dictionary=True)

    if search_query:
        cursor.execute(
            "SELECT * FROM SURVEY WHERE title LIKE %s ORDER BY created_on DESC",
            (f"%{search_query}%",),
        )
    else:
        cursor.execute("SELECT * FROM SURVEY ORDER BY created_on DESC")

    surveys = cursor.fetchall()
    db.close()
    return render_template(request, "admin_surveys.html", surveys=surveys, search_query=search_query)


@app.get("/create_survey", response_class=HTMLResponse)
def create_survey_get(request: Request, user: Dict[str, Any] = Depends(require_admin)):
    return render_template(request, "create_survey.html")


@app.post("/create_survey")
def create_survey_post(
    request: Request,
    form: schemas.CreateSurveyForm = Depends(schemas.CreateSurveyForm.as_form),
    user: Dict[str, Any] = Depends(require_admin),
):
    is_priority = 1 if form.is_priority is not None else 0

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO SURVEY(title, description, created_by, priority) VALUES(%s, %s, %s, %s)",
        (form.title, form.description, request.session["user_id"], is_priority),
    )
    db.commit()
    new_survey_id = cursor.lastrowid
    db.close()
    return redirect_to(f"/add_questions/{new_survey_id}")


@app.post("/delete_survey/{survey_id}")
def delete_survey(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM RESPONSE WHERE survey_id=%s", (survey_id,))
    cursor.execute("DELETE FROM QUESTION WHERE survey_id=%s", (survey_id,))
    cursor.execute("DELETE FROM SURVEY WHERE survey_id=%s", (survey_id,))
    db.commit()
    db.close()
    return redirect_to("/admin_surveys")


# ==========================================
# 4. STUDENT PORTAL
# ==========================================
@app.get("/student_dashboard", response_class=HTMLResponse)
def student_dashboard(
    request: Request,
    q: str = Query(default=""),
    user: Dict[str, Any] = Depends(require_student),
):
    search_query = q
    db = get_db()
    cursor = db.cursor(dictionary=True)

    if search_query:
        cursor.execute(
            "SELECT * FROM SURVEY WHERE title LIKE %s ORDER BY priority DESC, created_on DESC",
            (f"%{search_query}%",),
        )
    else:
        cursor.execute("SELECT * FROM SURVEY ORDER BY priority DESC, created_on DESC")

    surveys = cursor.fetchall()
    cursor.execute("SELECT * FROM SURVEY WHERE created_on >= NOW() - INTERVAL 2 DAY")
    notifications = cursor.fetchall()
    db.close()
    return render_template(
        request,
        "student_dashboard.html",
        surveys=surveys,
        search_query=search_query,
        notifications=notifications,
    )


# ==========================================
# 5. EXPORT
# ==========================================
@app.get("/export/{survey_id}")
def export_csv(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()
    survey_title = survey["title"] if survey else f"Survey {survey_id}"

    cursor.execute(
        """
        SELECT U.username, U.full_name, U.dob, U.position, Q.question_text, R.rating_value, R.text_value
        FROM RESPONSE R
        JOIN QUESTION Q ON R.question_id = Q.question_id
        JOIN USERS U ON R.user_id = U.user_id
        WHERE R.survey_id=%s
    """,
        (survey_id,),
    )
    data = cursor.fetchall()
    db.close()

    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    writer.writerow(["=================================================="])
    writer.writerow([f"  SURVEXA EXPORT REPORT: {survey_title.upper()}"])
    writer.writerow(["=================================================="])
    writer.writerow([])
    writer.writerow([])
    writer.writerow(
        [
            "Respondent ID",
            "Full Name",
            "Date of Birth",
            "Position/Role",
            "Question Text",
            "Rating Given",
            "Elaborate Feedback",
        ]
    )

    if not data:
        writer.writerow(["(No responses recorded for this survey yet)"])
    else:
        for row in data:
            name = row.get("full_name") or ""
            dob = row.get("dob") or "Not Provided"
            position = row.get("position") or "Student/Default"
            writer.writerow(
                [
                    row["username"],
                    name,
                    dob,
                    position,
                    row["question_text"],
                    row["rating_value"],
                    row["text_value"],
                ]
            )
            writer.writerow([])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-disposition": f"attachment; filename=Survexa_Export_{survey_id}.csv"},
    )


# ==========================================
# 6. AI SURVEY GENERATOR
# ==========================================
@app.get("/generate_survey", response_class=HTMLResponse)
def ai_generate_survey_get(request: Request, user: Dict[str, Any] = Depends(require_admin)):
    return render_template(request, "create_survey.html")


@app.post("/generate_survey")
def ai_generate_survey_post(
    request: Request,
    form: schemas.GenerateSurveyForm = Depends(schemas.GenerateSurveyForm.as_form),
    user: Dict[str, Any] = Depends(require_admin),
):
    topic = form.ai_topic.strip()
    if not topic:
        flash(request, "Please enter a topic for AI generation.")
        return redirect_to("/create_survey")

    questions = ai_services.generate_survey(topic)

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO survey_drafts (user_id, topic, draft_json) VALUES (%s, %s, %s)",
        (request.session["user_id"], topic, json.dumps(questions)),
    )
    draft_id = cursor.lastrowid
    db.commit()
    db.close()

    return render_template(
        request, "ai_draft_preview.html", questions=questions, topic=topic, draft_id=draft_id
    )


@app.post("/save_ai_draft/{draft_id}")
def save_ai_draft(
    draft_id: int,
    request: Request,
    form: schemas.SaveDraftForm = Depends(schemas.SaveDraftForm.as_form),
    user: Dict[str, Any] = Depends(require_admin),
):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM survey_drafts WHERE draft_id=%s", (draft_id,))
    draft = cursor.fetchone()
    if not draft:
        flash(request, "Draft not found.")
        db.close()
        return redirect_to("/admin_surveys")

    questions = json.loads(draft["draft_json"]) if isinstance(draft["draft_json"], str) else draft["draft_json"]
    title = form.title if form.title is not None else draft["topic"]
    description = (
        form.description
        if form.description is not None
        else f"AI-generated survey about {draft['topic']}"
    )

    cursor.execute(
        "INSERT INTO SURVEY(title, description, created_by, priority) VALUES(%s, %s, %s, 0)",
        (title, description, request.session["user_id"]),
    )
    survey_id = cursor.lastrowid

    for q in questions:
        opts = json.dumps(q.get("options", [])) if q.get("options") else None
        cond = json.dumps(q.get("conditional_logic")) if q.get("conditional_logic") else None
        cursor.execute(
            "INSERT INTO QUESTION(survey_id, question_text, question_type, is_mandatory, options, conditional_logic) VALUES(%s,%s,%s,%s,%s,%s)",
            (survey_id, q["question_text"], q["question_type"], q.get("is_mandatory", False), opts, cond),
        )

    db.commit()
    db.close()
    flash(request, "AI-generated survey saved successfully!")
    return redirect_to("/admin_surveys")


# ==========================================
# 7. UPDATED QUESTION BUILDER (Multi-Type)
# ==========================================
@app.get("/add_questions/{survey_id}", response_class=HTMLResponse)
def add_questions_get(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s ORDER BY question_id ASC", (survey_id,))
    existing_questions = cursor.fetchall()
    db.close()
    return render_template(
        request, "add_questions.html", survey_id=survey_id, existing_questions=existing_questions
    )


@app.post("/add_questions/{survey_id}")
def add_questions_post(
    survey_id: int,
    request: Request,
    form: schemas.AddQuestionForm = Depends(schemas.AddQuestionForm.as_form),
    user: Dict[str, Any] = Depends(require_admin),
):
    is_mandatory = 1 if form.is_mandatory is not None else 0
    action = form.action

    options = None
    if form.question_type in ("mcq", "dropdown"):
        raw_options = form.options_text or ""
        options = json.dumps([o.strip() for o in raw_options.split("\n") if o.strip()])
    elif form.question_type == "likert":
        options = json.dumps(["Strongly Disagree", "Disagree", "Neutral", "Agree", "Strongly Agree"])

    cond_logic = None
    cond_question = form.cond_question_id or ""
    cond_value = form.cond_value or ""
    if cond_question and cond_value:
        cond_logic = json.dumps({"depends_on": int(cond_question), "show_if": cond_value})

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO QUESTION(survey_id, question_text, question_type, is_mandatory, options, conditional_logic) VALUES(%s, %s, %s, %s, %s, %s)",
        (survey_id, form.question_text, form.question_type, is_mandatory, options, cond_logic),
    )
    db.commit()
    db.close()

    if action == "save_next":
        flash(request, "Question saved! Add another.")
        return redirect_to(f"/add_questions/{survey_id}")
    return redirect_to("/admin_surveys")


# ==========================================
# 8. UPDATED SURVEY TAKING (Multi-Type + Conditional)
# ==========================================
@app.get("/survey/{survey_id}", response_class=HTMLResponse)
def take_survey(survey_id: int, request: Request, user: Dict[str, Any] = Depends(get_current_user)):
    user_id = request.session.get("user_id")
    db = get_db()
    cursor = db.cursor(dictionary=True)
    if request.session.get("role") == "student":
        cursor.execute("SELECT COALESCE(is_approved, 1) as is_approved FROM USERS WHERE user_id=%s", (user_id,))
        approval = cursor.fetchone()
        if approval and int(approval.get("is_approved", 1)) == 0:
            db.close()
            flash(request, "Your registration is pending admin approval. You cannot attempt surveys yet.")
            return redirect_to("/student_dashboard")
        cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
        survey_row = cursor.fetchone() or {}
        survey_title = survey_row.get("title") or f"Survey {survey_id}"
        send_admin_email_notification(
            subject=f"Survexa: Student attempted survey {survey_title}",
            body=(
                f"A student attempted/opened a survey.\n\n"
                f"Student username: {request.session.get('username')}\n"
                f"Student name: {request.session.get('full_name') or request.session.get('username')}\n"
                f"Survey: {survey_title}\n"
                f"Survey ID: {survey_id}\n\n"
                "Open Survexa admin dashboard to monitor activity."
            ),
        )

    cursor.execute("SELECT survey_id FROM SURVEY WHERE priority = 1")
    priority_surveys = cursor.fetchall()
    if priority_surveys:
        cursor.execute("SELECT DISTINCT survey_id FROM RESPONSE WHERE user_id = %s", (user_id,))
        completed_ids = {row["survey_id"] for row in cursor.fetchall()}
        pending_priority = [p["survey_id"] for p in priority_surveys if p["survey_id"] not in completed_ids]
        if pending_priority and survey_id not in pending_priority:
            db.close()
            flash(request, "⚠️ You must complete all Required (Priority) surveys first.", "warning")
            return redirect_to("/student_dashboard")

    cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s ORDER BY question_id ASC", (survey_id,))
    questions = cursor.fetchall()

    for q in questions:
        if q.get("options"):
            try:
                q["options_list"] = json.loads(q["options"]) if isinstance(q["options"], str) else q["options"]
            except Exception:
                q["options_list"] = []
        else:
            q["options_list"] = []

        if q.get("conditional_logic"):
            try:
                q["cond"] = (
                    json.loads(q["conditional_logic"])
                    if isinstance(q["conditional_logic"], str)
                    else q["conditional_logic"]
                )
            except Exception:
                q["cond"] = None
        else:
            q["cond"] = None

    db.close()
    return render_template(request, "survey_questions.html", questions=questions, survey_id=survey_id)


# ==========================================
# 9. RESPONSE SUBMISSION + ELIGIBILITY + WEIGHTING
# ==========================================
@app.post("/submit_response/{survey_id}")
def submit_response(
    survey_id: int,
    request: Request,
    form_data=Depends(get_form_data),
    user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = request.session["user_id"]
    db = get_db()
    cursor = db.cursor(dictionary=True)
    if request.session.get("role") == "student":
        cursor.execute("SELECT COALESCE(is_approved, 1) as is_approved FROM USERS WHERE user_id=%s", (user_id,))
        approval = cursor.fetchone()
        if approval and int(approval.get("is_approved", 1)) == 0:
            db.close()
            flash(request, "Your registration is pending admin approval. You cannot submit surveys yet.")
            return redirect_to("/student_dashboard")

    profile = fetch_feedback_profile(cursor, user_id)
    if profile and not profile["is_eligible"]:
        db.close()
        flash(
            request,
            "You are not eligible to submit feedback. Minimum rules: attendance >= 60%, at least 1 quiz, no disciplinary record, and no malpractice case.",
        )
        return redirect_to(f"/survey/{survey_id}")

    eligibility_weight = profile["feedback_weight"] if profile else 1.0

    cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s", (survey_id,))
    questions = cursor.fetchall()

    for q in questions:
        answer = form_data.get(str(q["question_id"]))

        if q["is_mandatory"] and not answer:
            flash(request, f"Question '{q['question_text']}' is mandatory!")
            return redirect_to(f"/survey/{survey_id}")

        if answer:
            rating_val = None
            text_val = None
            if q["question_type"] == "rating":
                rating_val = int(answer)
            else:
                text_val = answer

            anomaly = ai_services.detect_anomaly(text_value=text_val, rating_value=rating_val)
            suspicion = clamp_score(anomaly["suspicion_score"])
            ai_flag = anomaly["ai_flag"]

            weight = eligibility_weight
            if suspicion > 0.6:
                weight *= 0.3

            outlier_flag = False
            outlier_zscore = 0.0
            if rating_val is not None:
                outlier_flag, outlier_zscore = detect_rating_outlier(
                    cursor, survey_id, q["question_id"], rating_val
                )
                if outlier_flag:
                    ai_flag = "outlier"
                    suspicion = clamp_score(max(suspicion, 0.7))
                    weight *= 0.5

            cursor.execute(
                """INSERT INTO RESPONSE (survey_id, question_id, user_id, rating_value, text_value,
                   suspicion_score, ai_flag, weight, eligibility_weight, outlier_flag, outlier_zscore)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    survey_id,
                    q["question_id"],
                    user_id,
                    rating_val,
                    text_val,
                    suspicion,
                    ai_flag,
                    weight,
                    eligibility_weight,
                    outlier_flag,
                    outlier_zscore,
                ),
            )

    cursor.execute("SELECT AVG(suspicion_score) as avg_s FROM RESPONSE WHERE user_id=%s", (user_id,))
    avg_row = cursor.fetchone()
    if avg_row and avg_row["avg_s"] is not None:
        new_trust = max(0, 100 - (clamp_score(avg_row["avg_s"]) * 100))
        cursor.execute("UPDATE USERS SET trust_score=%s WHERE user_id=%s", (round(new_trust, 1), user_id))

    db.commit()

    if request.session.get("role") == "student":
        cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
        survey_row = cursor.fetchone() or {}
        survey_title = survey_row.get("title") or f"Survey {survey_id}"
        send_admin_email_notification(
            subject=f"Survexa: New survey completion by {request.session.get('username')}",
            body=(
                f"A student has completed a survey submission.\n\n"
                f"Student username: {request.session.get('username')}\n"
                f"Student name: {request.session.get('full_name') or request.session.get('username')}\n"
                f"Survey: {survey_title}\n"
                f"Survey ID: {survey_id}\n\n"
                "Open Survexa admin dashboard to review results."
            ),
        )

    db.close()

    if request.session.get("role") == "admin":
        return redirect_to("/admin_surveys")
    return redirect_to("/student_dashboard")


# ==========================================
# 10. AI INSIGHTS, SENTIMENT & THEMES
# ==========================================
@app.post("/analyze/{survey_id}")
def run_analysis(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT R.response_id, Q.question_text, R.rating_value, R.text_value, R.weight
        FROM RESPONSE R JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.survey_id=%s
    """,
        (survey_id,),
    )
    all_responses = cursor.fetchall()

    if not all_responses:
        flash(request, "No responses to analyze.")
        db.close()
        return redirect_to(f"/results/{survey_id}")

    text_responses = [
        {"response_id": r["response_id"], "text_value": r["text_value"]}
        for r in all_responses
        if r.get("text_value")
    ]
    try:
        if text_responses:
            sentiments = ai_services.analyze_responses_batch(text_responses)
            for s in sentiments:
                cursor.execute("UPDATE RESPONSE SET sentiment=%s WHERE response_id=%s", (s["sentiment"], s["response_id"]))
    except Exception as e:
        print("[WARN] Sentiment analysis failed:", e)

    text_list = [r["text_value"] for r in all_responses if r.get("text_value")]
    try:
        if text_list:
            themes = ai_services.extract_themes(survey_id, text_list)
            cursor.execute("DELETE FROM theme_analysis WHERE survey_id=%s", (survey_id,))
            for t in themes:
                cursor.execute(
                    "INSERT INTO theme_analysis (survey_id, theme_name, frequency) VALUES (%s,%s,%s)",
                    (survey_id, t["theme_name"], t["frequency"]),
                )
    except Exception as e:
        print("[WARN] Theme extraction failed:", e)

    cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()
    survey_title = survey["title"] if survey else f"Survey {survey_id}"

    qr_map = {}
    for r in all_responses:
        qt = r["question_text"]
        if qt not in qr_map:
            qr_map[qt] = {"question_text": qt, "responses": [], "ratings": []}
        if r.get("text_value"):
            qr_map[qt]["responses"].append(r["text_value"])
        if r.get("rating_value") is not None:
            qr_map[qt]["ratings"].append({"value": r["rating_value"], "weight": float(r.get("weight") or 1.0)})

    qr_data = []
    for qt, data in qr_map.items():
        if data["ratings"]:
            total_weight = sum(item["weight"] for item in data["ratings"])
            weighted_total = sum(item["value"] * item["weight"] for item in data["ratings"])
            avg_r = round(weighted_total / total_weight, 1) if total_weight else None
        else:
            avg_r = None
        qr_data.append({"question_text": qt, "responses": data["responses"][:5], "avg_rating": avg_r})

    try:
        insights = ai_services.generate_insights(survey_title, qr_data)
    except Exception as e:
        print("[WARN] Insight generation failed:", e)
        insights = None

    if not insights or len(insights.get("insights", [])) <= 1:
        insights = generate_basic_insights(survey_title, qr_data)

    cursor.execute("DELETE FROM survey_insights WHERE survey_id=%s", (survey_id,))
    cursor.execute(
        "INSERT INTO survey_insights (survey_id, insight_text, recommendations) VALUES (%s,%s,%s)",
        (survey_id, json.dumps(insights.get("insights", [])), json.dumps(insights.get("recommendations", []))),
    )

    db.commit()
    db.close()
    flash(request, "Analysis complete.")
    return redirect_to(f"/results/{survey_id}")


# ==========================================
# 11. ENHANCED RESULTS WITH AI DATA
# ==========================================
@app.get("/results/{survey_id}", response_class=HTMLResponse)
def survey_results(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()

    cursor.execute(
        """
        SELECT Q.question_text, Q.question_id, R.rating_value, R.text_value,
               R.suspicion_score, R.ai_flag, R.sentiment, R.weight,
               R.eligibility_weight, R.outlier_flag, R.outlier_zscore
        FROM RESPONSE R JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.survey_id=%s
    """,
        (survey_id,),
    )
    results = cursor.fetchall()

    weighted_ratings = [r for r in results if r["rating_value"] is not None]
    weighted_sum = sum(float(r["rating_value"]) * float(r.get("weight") or 1.0) for r in weighted_ratings)
    total_weight = sum(float(r.get("weight") or 1.0) for r in weighted_ratings)
    avg_rating = round(weighted_sum / total_weight, 1) if total_weight else 0.0

    cursor.execute("SELECT * FROM survey_insights WHERE survey_id=%s ORDER BY created_at DESC LIMIT 1", (survey_id,))
    insight_row = cursor.fetchone()
    insights = None
    if insight_row:
        try:
            insights = {
                "insights": json.loads(insight_row["insight_text"])
                if isinstance(insight_row["insight_text"], str)
                else insight_row["insight_text"],
                "recommendations": json.loads(insight_row["recommendations"])
                if isinstance(insight_row["recommendations"], str)
                else insight_row["recommendations"],
            }
        except Exception:
            insights = None

    cursor.execute("SELECT * FROM theme_analysis WHERE survey_id=%s ORDER BY frequency DESC", (survey_id,))
    themes = cursor.fetchall()

    sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
    for r in results:
        sentiment = r.get("sentiment")
        if sentiment in sentiment_counts:
            sentiment_counts[sentiment] += 1

    db.close()
    return render_template(
        request,
        "results.html",
        results=results,
        avg_rating=avg_rating,
        survey_id=survey_id,
        survey=survey,
        insights=insights,
        themes=themes,
        sentiment_counts=sentiment_counts,
    )


# ==========================================
# 12. CHAT ANALYTICS API
# ==========================================
@app.post("/api/chat", response_model=schemas.ChatResponse)
def api_chat(
    request: Request,
    payload: schemas.ChatRequest,
):
    if "user_id" not in request.session or request.session.get("role") != "admin":
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    query = payload.query
    survey_id = payload.survey_id

    if not query:
        return {"answer": "Please enter a question."}

    db = get_db()
    cursor = db.cursor(dictionary=True)

    context_parts = []
    if survey_id:
        cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
        survey = cursor.fetchone()
        if survey:
            context_parts.append(f"Survey: {survey['title']} — {survey['description']}")

        cursor.execute(
            """SELECT Q.question_text, R.rating_value, R.text_value, R.sentiment, R.ai_flag
            FROM RESPONSE R JOIN QUESTION Q ON R.question_id=Q.question_id
            WHERE R.survey_id=%s LIMIT 100""",
            (survey_id,),
        )
        rows = cursor.fetchall()
        for row in rows:
            line = f"Q: {row['question_text']} | "
            if row["rating_value"] is not None:
                line += f"Rating: {row['rating_value']}/5"
            if row["text_value"]:
                line += f"Answer: {row['text_value']}"
            if row["sentiment"]:
                line += f" [Sentiment: {row['sentiment']}]"
            context_parts.append(line)

    db_context = "\n".join(context_parts) if context_parts else "No data available for this query."
    answer = ai_services.chat_with_data(query, db_context)

    cursor.execute(
        "INSERT INTO chat_logs (user_id, survey_id, query, response_text) VALUES (%s,%s,%s,%s)",
        (request.session["user_id"], survey_id, query, answer),
    )
    db.commit()
    db.close()

    return {"answer": answer}


# ==========================================
# 13. REPORT GENERATOR
# ==========================================
@app.post("/generate_report/{survey_id}")
def generate_report(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()
    title = survey["title"] if survey else f"Survey {survey_id}"

    cursor.execute("SELECT COUNT(*) as cnt FROM RESPONSE WHERE survey_id=%s", (survey_id,))
    resp_count = cursor.fetchone()["cnt"]

    cursor.execute(
        """
        SELECT rating_value, weight
        FROM RESPONSE
        WHERE survey_id=%s AND rating_value IS NOT NULL
    """,
        (survey_id,),
    )
    weighted_rows = cursor.fetchall()
    total_weight = sum(float(row["weight"] or 1.0) for row in weighted_rows)
    weighted_total = sum(float(row["rating_value"]) * float(row["weight"] or 1.0) for row in weighted_rows)
    avg_r = round(weighted_total / total_weight, 1) if total_weight else 0

    stats = {"total_responses": resp_count, "avg_rating": avg_r}

    cursor.execute("SELECT * FROM survey_insights WHERE survey_id=%s ORDER BY created_at DESC LIMIT 1", (survey_id,))
    insight_row = cursor.fetchone()
    insights_data = {"insights": [], "recommendations": []}
    if insight_row:
        try:
            insights_data["insights"] = (
                json.loads(insight_row["insight_text"]) if isinstance(insight_row["insight_text"], str) else []
            )
            insights_data["recommendations"] = (
                json.loads(insight_row["recommendations"])
                if isinstance(insight_row["recommendations"], str)
                else []
            )
        except Exception:
            pass

    cursor.execute("SELECT theme_name, frequency FROM theme_analysis WHERE survey_id=%s ORDER BY frequency DESC", (survey_id,))
    theme_data = cursor.fetchall()

    cursor.execute(
        "SELECT sentiment, COUNT(*) as cnt FROM RESPONSE WHERE survey_id=%s AND sentiment IS NOT NULL GROUP BY sentiment",
        (survey_id,),
    )
    sent_rows = cursor.fetchall()
    sentiment_summary = {r["sentiment"]: r["cnt"] for r in sent_rows}

    try:
        report_html = ai_services.generate_report_html(title, stats, insights_data, theme_data, sentiment_summary)
    except Exception as e:
        print("[WARN] Report generation failed:", e)
        report_html = None

    if not report_html:
        report_html = ai_services.generate_report_html(
            title,
            stats,
            {
                "insights": ["AI report engine unavailable. Generated fallback report."],
                "recommendations": ["Re-run report when AI service is reachable."],
            },
            theme_data,
            sentiment_summary,
        )

    cursor.execute("INSERT INTO reports (survey_id, report_html) VALUES (%s, %s)", (survey_id, report_html))
    db.commit()
    db.close()

    flash(request, "Report generated successfully!")
    return redirect_to(f"/results/{survey_id}")


@app.get("/view_report/{survey_id}")
def view_report(survey_id: int, request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT report_html FROM reports WHERE survey_id=%s ORDER BY generated_on DESC LIMIT 1", (survey_id,))
    row = cursor.fetchone()
    db.close()
    if row:
        return Response(content=row["report_html"], media_type="text/html")
    flash(request, "No report found. Generate one first.")
    return redirect_to(f"/results/{survey_id}")


# ==========================================
# 14. ANOMALY DASHBOARD
# ==========================================
@app.get("/anomaly_dashboard", response_class=HTMLResponse)
def anomaly_dashboard(request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            R.user_id,
            R.survey_id,
            MAX(R.suspicion_score) as suspicion_score,
            CASE
                WHEN SUM(CASE WHEN R.ai_flag='spam' THEN 1 ELSE 0 END) > 0 THEN 'spam'
                WHEN SUM(CASE WHEN R.ai_flag='outlier' THEN 1 ELSE 0 END) > 0 THEN 'outlier'
                WHEN SUM(CASE WHEN R.ai_flag='suspicious' THEN 1 ELSE 0 END) > 0 THEN 'suspicious'
                ELSE 'review'
            END as ai_flag,
            U.username,
            U.full_name,
            U.trust_score,
            S.title as survey_title,
            COUNT(R.response_id) as flagged_answer_count
        FROM RESPONSE R
        JOIN USERS U ON R.user_id = U.user_id
        JOIN SURVEY S ON R.survey_id = S.survey_id
        WHERE R.suspicion_score > 0.3 OR R.ai_flag != 'genuine'
        GROUP BY R.user_id, R.survey_id, U.username, U.full_name, U.trust_score, S.title
        ORDER BY suspicion_score DESC
        LIMIT 100
    """
    )
    flagged = cursor.fetchall()
    for row in flagged:
        row["suspicion_score"] = clamp_score(row.get("suspicion_score"))
        row["suspicion_percent"] = int(row["suspicion_score"] * 100)

    cursor.execute("SELECT user_id, username, trust_score FROM USERS WHERE trust_score < 70 ORDER BY trust_score ASC")
    low_trust_users = cursor.fetchall()

    db.close()
    return render_template(request, "anomaly_dashboard.html", flagged=flagged, low_trust_users=low_trust_users)


@app.get("/admin/view_responses/{user_id}/{survey_id}", response_class=HTMLResponse)
def admin_view_student_responses(
    user_id: int,
    survey_id: int,
    request: Request,
    user: Dict[str, Any] = Depends(require_admin),
):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT username, full_name, trust_score FROM USERS WHERE user_id=%s", (user_id,))
    student = cursor.fetchone()

    cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()

    cursor.execute(
        """
        SELECT Q.question_text, Q.question_type, R.rating_value, R.text_value,
               R.suspicion_score, R.ai_flag, R.sentiment, R.weight,
               R.eligibility_weight, R.outlier_flag, R.outlier_zscore
        FROM RESPONSE R
        JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.user_id=%s AND R.survey_id=%s
        ORDER BY Q.question_id ASC
    """,
        (user_id, survey_id),
    )
    answers = cursor.fetchall()
    for answer in answers:
        answer["suspicion_score"] = clamp_score(answer.get("suspicion_score"))
        answer["suspicion_percent"] = int(answer["suspicion_score"] * 100)
        answer["weight"] = round(float(answer.get("weight") or 1.0), 2)
        answer["eligibility_weight"] = round(float(answer.get("eligibility_weight") or 1.0), 2)
        answer["suspicion_reason"] = explain_suspicion(answer)
    db.close()

    return render_template(
        request,
        "admin_student_responses.html",
        student=student,
        survey=survey,
        answers=answers,
        survey_id=survey_id,
    )


# ==========================================
# 15. ATTENDANCE MANAGEMENT
# ==========================================
@app.get("/manage_attendance", response_class=HTMLResponse)
def manage_attendance_get(request: Request, user: Dict[str, Any] = Depends(require_admin)):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            U.user_id,
            U.username,
            U.full_name,
            COALESCE(P.roll_no, '') as roll_no,
            COALESCE(P.student_name, U.full_name, U.username) as student_name,
            COALESCE(P.attendance_percentage, 0) as attendance_percentage,
            COALESCE(P.quiz_count, 0) as quiz_count,
            COALESCE(P.quiz_average, 0) as quiz_average,
            COALESCE(P.disciplinary_record, 0) as disciplinary_record,
            COALESCE(P.malpractice_case, 0) as malpractice_case,
            COALESCE(P.feedback_weight, 0) as feedback_weight,
            COALESCE(P.is_eligible, 0) as is_eligible
        FROM USERS U
        LEFT JOIN student_feedback_profile P ON U.user_id = P.user_id
        WHERE U.role='student'
        ORDER BY COALESCE(P.roll_no, U.username)
    """
    )
    students = cursor.fetchall()

    for s in students:
        eligible, weight = compute_feedback_weight(
            float(s["attendance_percentage"] or 0),
            int(s["quiz_count"] or 0),
            float(s["quiz_average"] or 0),
            bool(s["disciplinary_record"]),
            bool(s["malpractice_case"]),
        )
        s["is_eligible"] = 1 if eligible else 0
        s["feedback_weight"] = weight

    total_students = len(students)
    eligible_students = sum(1 for s in students if s["is_eligible"])
    avg_attendance = (
        round(sum(float(s["attendance_percentage"]) for s in students) / total_students, 1)
        if total_students
        else 0
    )
    avg_quiz = (
        round(sum(float(s["quiz_average"]) for s in students) / total_students, 1) if total_students else 0
    )
    discipline_flags = sum(1 for s in students if s["disciplinary_record"] or s["malpractice_case"])

    db.close()
    return render_template(
        request,
        "manage_attendance.html",
        students=students,
        total_students=total_students,
        eligible_students=eligible_students,
        avg_attendance=avg_attendance,
        avg_quiz=avg_quiz,
        discipline_flags=discipline_flags,
    )


@app.post("/manage_attendance")
def manage_attendance_post(
    request: Request,
    form: schemas.ManageAttendanceForm = Depends(schemas.ManageAttendanceForm.as_form),
    user: Dict[str, Any] = Depends(require_admin),
):
    user_id = int(form.user_id)
    roll_no = (form.roll_no or "").strip()
    student_name = (form.student_name or "").strip()
    attendance_percentage = float(form.attendance_percentage or 0)
    quiz_count = int(form.quiz_count or 0)
    quiz_average = float(form.quiz_average or 0)
    disciplinary_record = 1 if form.disciplinary_record == "on" else 0
    malpractice_case = 1 if form.malpractice_case == "on" else 0

    eligible, feedback_weight = compute_feedback_weight(
        attendance_percentage,
        quiz_count,
        quiz_average,
        bool(disciplinary_record),
        bool(malpractice_case),
    )

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        """
            INSERT INTO student_feedback_profile
            (user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average,
             disciplinary_record, malpractice_case, feedback_weight, is_eligible)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON DUPLICATE KEY UPDATE
                roll_no=VALUES(roll_no),
                student_name=VALUES(student_name),
                attendance_percentage=VALUES(attendance_percentage),
                quiz_count=VALUES(quiz_count),
                quiz_average=VALUES(quiz_average),
                disciplinary_record=VALUES(disciplinary_record),
                malpractice_case=VALUES(malpractice_case),
                feedback_weight=VALUES(feedback_weight),
                is_eligible=VALUES(is_eligible)
        """,
        (
            user_id,
            roll_no,
            student_name,
            attendance_percentage,
            quiz_count,
            quiz_average,
            disciplinary_record,
            malpractice_case,
            feedback_weight,
            1 if eligible else 0,
        ),
    )

    cursor.execute(
        "INSERT INTO attendance (user_id, percentage) VALUES (%s, %s) ON DUPLICATE KEY UPDATE percentage=%s",
        (user_id, attendance_percentage, attendance_percentage),
    )
    db.commit()
    db.close()
    flash(request, "Student metrics updated.")
    return redirect_to("/manage_attendance")


def open_browser():
    webbrowser.open_new("http://127.0.0.1:5000/")


if __name__ == "__main__":
    import uvicorn

    if os.environ.get("RUN_MAIN") == "true":
        threading.Timer(1, open_browser).start()

    uvicorn.run("fastapi_app:app", host="127.0.0.1", port=5000, reload=False)
