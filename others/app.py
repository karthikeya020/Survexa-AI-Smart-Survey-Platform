from flask import Flask, render_template, request, redirect, session, flash, Response, jsonify
import mysql.connector
import io
import webbrowser
import threading
import csv
import os
import json
import math
from werkzeug.utils import secure_filename
import ai_services

app = Flask(__name__)
app.secret_key = "survexa_super_secret_key_2026"
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "smart_survey")
    )

# ==========================================
# 0. AUTO-HEALING DATABASE SYSTEM
# ==========================================
def upgrade_db():
    """Automatically adds missing columns and creates new tables for AI features."""
    try:
        db = get_db()
        cursor = db.cursor()

        # â”€â”€ Existing columns â”€â”€
        safe_alters = [
            "ALTER TABLE SURVEY ADD COLUMN priority BOOLEAN DEFAULT FALSE",
            "ALTER TABLE QUESTION ADD COLUMN is_mandatory BOOLEAN DEFAULT FALSE",
            "ALTER TABLE USERS ADD COLUMN full_name VARCHAR(100)",
            "ALTER TABLE USERS ADD COLUMN profile_photo VARCHAR(255) DEFAULT 'default_avatar.png'",
            "ALTER TABLE USERS ADD COLUMN dob DATE",
            "ALTER TABLE USERS ADD COLUMN position VARCHAR(100)",
            # â”€â”€ New AI columns â”€â”€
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
        ]
        for stmt in safe_alters:
            try: cursor.execute(stmt)
            except: pass

        # â”€â”€ New tables â”€â”€
        cursor.execute("""CREATE TABLE IF NOT EXISTS survey_insights (
            insight_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            insight_text TEXT,
            recommendations TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS chat_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            survey_id INT,
            query TEXT,
            response_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS theme_analysis (
            theme_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            theme_name VARCHAR(100),
            frequency INT DEFAULT 0
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS survey_drafts (
            draft_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            topic VARCHAR(255),
            draft_json JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS reports (
            report_id INT AUTO_INCREMENT PRIMARY KEY,
            survey_id INT NOT NULL,
            report_html LONGTEXT,
            generated_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS attendance (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL UNIQUE,
            percentage FLOAT DEFAULT 100
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS student_feedback_profile (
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
        )""")

        db.commit()
        db.close()
        print("[OK] Survexa Database verified and upgraded successfully!")
    except Exception as e:
        print("[WARN] DB Check bypassed:", e)

# Run the database fix before the app starts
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
        attendance_pct >= 60 and
        quiz_count >= 1 and
        not disciplinary_record and
        not malpractice_case
    )
    if not eligible:
        return False, 0.0
    base_score = (0.7 * float(attendance_pct)) + (0.3 * float(quiz_avg))
    weight = round(max(0.0, min(1.0, base_score / 100.0)), 2)
    return True, weight


def fetch_feedback_profile(cursor, user_id):
    cursor.execute("""
        SELECT user_id, roll_no, student_name, attendance_percentage, quiz_count,
               quiz_average, disciplinary_record, malpractice_case,
               feedback_weight, is_eligible
        FROM student_feedback_profile
        WHERE user_id=%s
    """, (user_id,))
    profile = cursor.fetchone()
    if not profile:
        return None

    eligible, computed_weight = compute_feedback_weight(
        float(profile.get("attendance_percentage") or 0),
        int(profile.get("quiz_count") or 0),
        float(profile.get("quiz_average") or 0),
        bool(profile.get("disciplinary_record")),
        bool(profile.get("malpractice_case"))
    )
    profile["is_eligible"] = eligible
    profile["feedback_weight"] = computed_weight
    return profile


def detect_rating_outlier(cursor, survey_id, question_id, rating_value):
    """
    Very basic Z-score outlier detection for rating answers.
    We only run it when there are already enough prior rating responses.
    """
    cursor.execute("""
        SELECT rating_value
        FROM RESPONSE
        WHERE survey_id=%s AND question_id=%s AND rating_value IS NOT NULL
    """, (survey_id, question_id))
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
    """
    Deterministic fallback insights when AI generation is unavailable.
    """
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
        insights.append(f"Collected {total_text} text responses across {len(text_questions)} open-ended questions.")
        recommendations.append("Review repeated concerns in open-ended feedback and map them to action items.")

    if not insights:
        insights.append(f"{survey_title}: no strong signals yet. More responses are needed for deeper analysis.")
        recommendations.append("Collect more responses before making policy changes.")

    if len(recommendations) < 2:
        recommendations.append("Re-run analysis after additional survey submissions.")

    return {"insights": insights[:6], "recommendations": recommendations[:5]}


# ==========================================
# 1. BRANDING & AUTHENTICATION
# ==========================================

@app.route("/")
def intro():
    return render_template("intro.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form["username"]
    password = request.form["password"]

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM USERS WHERE username=%s AND password=%s", (username, password))
    user = cursor.fetchone()
    db.close()

    if user:
        # FIXED: Your database uses 'user_id', not 'id'
        session["user_id"] = user["user_id"] 
        session["username"] = user["username"]
        session["role"] = user["role"]
        session["full_name"] = user.get("full_name") or user["username"]
        session["profile_photo"] = user.get("profile_photo") or "default_avatar.png"

        if user["role"] == "admin":
            return redirect("/admin_dashboard")
        else:
            return redirect("/student_dashboard")
    
    flash("Invalid credentials. Please try again.")
    return redirect("/login")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template("signup.html")
        
    username = request.form["username"]
    password = request.form["password"]
    role = request.form["role"]
    full_name = request.form.get("full_name", "")
    dob = request.form.get("dob", None)
    position = request.form.get("position", "")

    # Convert empty date to None for SQL
    if dob == "":
        dob = None

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO USERS (username, password, role, full_name, dob, position) VALUES (%s, %s, %s, %s, %s, %s)",
            (username, password, role, full_name, dob, position)
        )
        db.commit()
    except Exception as e:
        flash("Username already exists!")
        return redirect("/signup")
    finally:
        db.close()

    return redirect("/login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route("/settings", methods=["GET", "POST"])
def settings():
    if "user_id" not in session: return redirect("/login")
    user_id = session["user_id"]
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    if request.method == "POST":
        full_name = request.form.get("full_name")
        dob = request.form.get("dob")
        if dob == "": dob = None
        position = request.form.get("position")
        password = request.form.get("password")
        
        photo = request.files.get("profile_photo")
        photo_filename = session.get("profile_photo", "default_avatar.png")
        
        if photo and photo.filename:
            filename = secure_filename(f"{user_id}_{photo.filename}")
            photo.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            photo_filename = filename
            session["profile_photo"] = filename
            
        session["full_name"] = full_name or session["username"]
        
        if password:
            cursor.execute("UPDATE USERS SET full_name=%s, dob=%s, position=%s, profile_photo=%s, password=%s WHERE user_id=%s", (full_name, dob, position, photo_filename, password, user_id))
        else:
            cursor.execute("UPDATE USERS SET full_name=%s, dob=%s, position=%s, profile_photo=%s WHERE user_id=%s", (full_name, dob, position, photo_filename, user_id))
        
        db.commit()
        flash("Profile updated successfully!")
        
    cursor.execute("SELECT * FROM USERS WHERE user_id=%s", (user_id,))
    user = cursor.fetchone()
    db.close()
    
    return render_template("settings.html", user=user)

# ==========================================
# 2. ADMIN DASHBOARD & SURVEY MANAGEMENT
# ==========================================

@app.route("/admin_dashboard")
def admin_dashboard():
    if "user_id" not in session or session.get("role") != "admin": return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT COUNT(*) as count FROM SURVEY")
    active_count = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM RESPONSE")
    response_count = cursor.fetchone()["count"]

    # Fetch all registered users with their usernames and roles
    cursor.execute("SELECT user_id, username, role, full_name FROM USERS ORDER BY user_id ASC")
    users = cursor.fetchall()
    total_users = len(users)

    # Fetch total number of survey questions
    cursor.execute("SELECT COUNT(*) as count FROM QUESTION")
    total_questions = cursor.fetchone()["count"]

    # Fetch notifications (recent surveys)
    cursor.execute("SELECT * FROM SURVEY WHERE created_on >= NOW() - INTERVAL 2 DAY")
    notifications = cursor.fetchall()

    db.close()
    return render_template(
        "admin_dashboard.html",
        active_surveys_count=active_count,
        total_responses_count=response_count,
        users=users,
        total_users=total_users,
        total_questions=total_questions,
        notifications=notifications
    )

@app.route("/admin_surveys")
def admin_surveys():
    if "user_id" not in session or session.get("role") != "admin": return redirect("/login")
    
    search_query = request.args.get('q', '')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    # FIXED: Uses 'created_on' matching your schema
    if search_query:
        cursor.execute("SELECT * FROM SURVEY WHERE title LIKE %s ORDER BY created_on DESC", (f"%{search_query}%",))
    else:
        cursor.execute("SELECT * FROM SURVEY ORDER BY created_on DESC")
        
    surveys = cursor.fetchall()
    db.close()

    return render_template("admin_surveys.html", surveys=surveys, search_query=search_query)

@app.route("/create_survey", methods=["GET", "POST"])
def create_survey():
    if "user_id" not in session or session.get("role") != "admin": return redirect("/login")

    if request.method == "GET":
        return render_template("create_survey.html")

    title = request.form["title"]
    description = request.form["description"]
    is_priority = 1 if 'is_priority' in request.form else 0

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO SURVEY(title, description, created_by, priority) VALUES(%s, %s, %s, %s)",
        (title, description, session["user_id"], is_priority)
    )
    db.commit()
    new_survey_id = cursor.lastrowid
    db.close()

    return redirect(f"/add_questions/{new_survey_id}")

@app.route("/delete_survey/<int:survey_id>", methods=["POST"])
def delete_survey(survey_id):
    if "user_id" not in session or session.get("role") != "admin": return redirect("/login")
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM RESPONSE WHERE survey_id=%s", (survey_id,))
    cursor.execute("DELETE FROM QUESTION WHERE survey_id=%s", (survey_id,))
    cursor.execute("DELETE FROM SURVEY WHERE survey_id=%s", (survey_id,))
    db.commit()
    db.close()
    
    return redirect("/admin_surveys")

# ==========================================
# 4. STUDENT PORTAL
# ==========================================

@app.route("/student_dashboard")
def student_dashboard():
    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")
    
    search_query = request.args.get('q', '')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    if search_query:
        cursor.execute("SELECT * FROM SURVEY WHERE title LIKE %s ORDER BY priority DESC, created_on DESC", (f"%{search_query}%",))
    else:
        cursor.execute("SELECT * FROM SURVEY ORDER BY priority DESC, created_on DESC")
        
    surveys = cursor.fetchall()
    
    cursor.execute("SELECT * FROM SURVEY WHERE created_on >= NOW() - INTERVAL 2 DAY")
    notifications = cursor.fetchall()
    
    db.close()
    return render_template("student_dashboard.html", surveys=surveys, search_query=search_query, notifications=notifications)

# ==========================================
# 5. EXPORT
# ==========================================


@app.route("/export/<int:survey_id>")
def export_csv(survey_id):
    if "user_id" not in session or session.get("role") != "admin": return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    # Get Survey Info first
    cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()
    survey_title = survey['title'] if survey else f"Survey {survey_id}"
    
    # Get Responses alongside extended Premium User Data
    cursor.execute("""
        SELECT U.username, U.full_name, U.dob, U.position, Q.question_text, R.rating_value, R.text_value 
        FROM RESPONSE R
        JOIN QUESTION Q ON R.question_id = Q.question_id
        JOIN USERS U ON R.user_id = U.user_id 
        WHERE R.survey_id=%s
    """, (survey_id,))
    data = cursor.fetchall()
    db.close()

    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
    
    # High-End Formatting and Spacing
    writer.writerow([f"=================================================="])
    writer.writerow([f"  SURVEXA EXPORT REPORT: {survey_title.upper()}"])
    writer.writerow([f"=================================================="])
    writer.writerow([])
    writer.writerow([])
    
    # Clean Column Headings
    writer.writerow(['Respondent ID', 'Full Name', 'Date of Birth', 'Position/Role', 'Question Text', 'Rating Given', 'Elaborate Feedback'])
    
    if not data:
        writer.writerow(['(No responses recorded for this survey yet)'])
    else:
        for row in data:
            name = row.get('full_name') or ""
            dob = row.get('dob') or "Not Provided"
            position = row.get('position') or "Student/Default"
            writer.writerow([
                row['username'], 
                name, 
                dob, 
                position, 
                row['question_text'], 
                row['rating_value'], 
                row['text_value']
            ])
            # Add an empty row for strict spacing of large text blobs
            writer.writerow([]) 

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-disposition": f"attachment; filename=Survexa_Export_{survey_id}.csv"}
    )

# ==========================================
# 6. AI SURVEY GENERATOR
# ==========================================

@app.route("/generate_survey", methods=["GET", "POST"])
def ai_generate_survey():
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    if request.method == "GET":
        return render_template("create_survey.html")

    topic = request.form.get("ai_topic", "").strip()
    if not topic:
        flash("Please enter a topic for AI generation.")
        return redirect("/create_survey")

    questions = ai_services.generate_survey(topic)

    # Save draft
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO survey_drafts (user_id, topic, draft_json) VALUES (%s, %s, %s)",
        (session["user_id"], topic, json.dumps(questions))
    )
    draft_id = cursor.lastrowid
    db.commit()
    db.close()

    return render_template("ai_draft_preview.html", questions=questions, topic=topic, draft_id=draft_id)


@app.route("/save_ai_draft/<int:draft_id>", methods=["POST"])
def save_ai_draft(draft_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM survey_drafts WHERE draft_id=%s", (draft_id,))
    draft = cursor.fetchone()
    if not draft:
        flash("Draft not found.")
        db.close()
        return redirect("/admin_surveys")

    questions = json.loads(draft["draft_json"]) if isinstance(draft["draft_json"], str) else draft["draft_json"]
    title = request.form.get("title", draft["topic"])
    description = request.form.get("description", f"AI-generated survey about {draft['topic']}")

    cursor.execute(
        "INSERT INTO SURVEY(title, description, created_by, priority) VALUES(%s, %s, %s, 0)",
        (title, description, session["user_id"])
    )
    survey_id = cursor.lastrowid

    for q in questions:
        opts = json.dumps(q.get("options", [])) if q.get("options") else None
        cond = json.dumps(q.get("conditional_logic")) if q.get("conditional_logic") else None
        cursor.execute(
            "INSERT INTO QUESTION(survey_id, question_text, question_type, is_mandatory, options, conditional_logic) VALUES(%s,%s,%s,%s,%s,%s)",
            (survey_id, q["question_text"], q["question_type"], q.get("is_mandatory", False), opts, cond)
        )

    db.commit()
    db.close()
    flash("AI-generated survey saved successfully!")
    return redirect("/admin_surveys")


# ==========================================
# 7. UPDATED QUESTION BUILDER (Multi-Type)
# ==========================================

@app.route("/add_questions/<int:survey_id>", methods=["GET", "POST"])
def add_questions(survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    if request.method == "GET":
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s ORDER BY question_id ASC", (survey_id,))
        existing_questions = cursor.fetchall()
        db.close()
        return render_template("add_questions.html", survey_id=survey_id, existing_questions=existing_questions)

    question_text = request.form["question_text"]
    question_type = request.form["question_type"]
    is_mandatory = 1 if 'is_mandatory' in request.form else 0
    action = request.form["action"]

    # Handle options for mcq, dropdown, likert
    options = None
    if question_type in ("mcq", "dropdown"):
        raw_options = request.form.get("options_text", "")
        options = json.dumps([o.strip() for o in raw_options.split("\n") if o.strip()])
    elif question_type == "likert":
        options = json.dumps(["Strongly Disagree", "Disagree", "Neutral", "Agree", "Strongly Agree"])

    # Conditional logic
    cond_logic = None
    cond_question = request.form.get("cond_question_id", "")
    cond_value = request.form.get("cond_value", "")
    if cond_question and cond_value:
        cond_logic = json.dumps({"depends_on": int(cond_question), "show_if": cond_value})

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO QUESTION(survey_id, question_text, question_type, is_mandatory, options, conditional_logic) VALUES(%s, %s, %s, %s, %s, %s)",
        (survey_id, question_text, question_type, is_mandatory, options, cond_logic)
    )
    db.commit()
    db.close()

    if action == "save_next":
        flash("Question saved! Add another.")
        return redirect(f"/add_questions/{survey_id}")
    else:
        return redirect("/admin_surveys")


# ==========================================
# 8. UPDATED SURVEY TAKING (Multi-Type + Conditional)
# ==========================================

@app.route("/survey/<int:survey_id>")
def take_survey(survey_id):
    if "user_id" not in session:
        return redirect("/login")

    user_id = session.get("user_id")
    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Priority enforcement
    cursor.execute("SELECT survey_id FROM SURVEY WHERE priority = 1")
    priority_surveys = cursor.fetchall()
    if priority_surveys:
        cursor.execute("SELECT DISTINCT survey_id FROM RESPONSE WHERE user_id = %s", (user_id,))
        completed_ids = {row["survey_id"] for row in cursor.fetchall()}
        pending_priority = [p["survey_id"] for p in priority_surveys if p["survey_id"] not in completed_ids]
        if pending_priority and survey_id not in pending_priority:
            db.close()
            flash("âš ï¸ You must complete all Required (Priority) surveys first.", "warning")
            return redirect("/student_dashboard")

    cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s ORDER BY question_id ASC", (survey_id,))
    questions = cursor.fetchall()

    # Parse JSON fields for template
    for q in questions:
        if q.get("options"):
            try:
                q["options_list"] = json.loads(q["options"]) if isinstance(q["options"], str) else q["options"]
            except:
                q["options_list"] = []
        else:
            q["options_list"] = []
        if q.get("conditional_logic"):
            try:
                q["cond"] = json.loads(q["conditional_logic"]) if isinstance(q["conditional_logic"], str) else q["conditional_logic"]
            except:
                q["cond"] = None
        else:
            q["cond"] = None

    db.close()
    return render_template("survey_questions.html", questions=questions, survey_id=survey_id)


# ==========================================
# 9. RESPONSE SUBMISSION + ELIGIBILITY + WEIGHTING
# ==========================================

@app.route("/submit_response/<int:survey_id>", methods=["POST"])
def submit_response(survey_id):
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]
    db = get_db()
    cursor = db.cursor(dictionary=True)

    profile = fetch_feedback_profile(cursor, user_id)
    if profile and not profile["is_eligible"]:
        db.close()
        flash(
            f"You are not eligible to submit feedback. Minimum rules: attendance >= 60%, at least 1 quiz, no disciplinary record, and no malpractice case."
        )
        return redirect(f"/survey/{survey_id}")

    eligibility_weight = profile["feedback_weight"] if profile else 1.0

    cursor.execute("SELECT * FROM QUESTION WHERE survey_id=%s", (survey_id,))
    questions = cursor.fetchall()

    for q in questions:
        answer = request.form.get(str(q["question_id"]))

        if q["is_mandatory"] and not answer:
            flash(f"Question '{q['question_text']}' is mandatory!")
            return redirect(f"/survey/{survey_id}")

        if answer:
            rating_val = None
            text_val = None
            if q["question_type"] == "rating":
                rating_val = int(answer)
            else:
                text_val = answer

            # Anomaly detection
            anomaly = ai_services.detect_anomaly(text_value=text_val, rating_value=rating_val)
            suspicion = anomaly["suspicion_score"]
            ai_flag = anomaly["ai_flag"]

            weight = eligibility_weight
            if suspicion > 0.6:
                weight *= 0.3

            outlier_flag = False
            outlier_zscore = 0.0
            if rating_val is not None:
                outlier_flag, outlier_zscore = detect_rating_outlier(cursor, survey_id, q["question_id"], rating_val)
                if outlier_flag:
                    ai_flag = "outlier"
                    suspicion = max(suspicion, 0.7)
                    weight *= 0.5

            cursor.execute(
                """INSERT INTO RESPONSE (survey_id, question_id, user_id, rating_value, text_value,
                   suspicion_score, ai_flag, weight, eligibility_weight, outlier_flag, outlier_zscore)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (survey_id, q["question_id"], user_id, rating_val, text_val,
                 suspicion, ai_flag, weight, eligibility_weight, outlier_flag, outlier_zscore)
            )

    # Update trust score
    cursor.execute("SELECT AVG(suspicion_score) as avg_s FROM RESPONSE WHERE user_id=%s", (user_id,))
    avg_row = cursor.fetchone()
    if avg_row and avg_row["avg_s"] is not None:
        new_trust = max(0, 100 - (avg_row["avg_s"] * 100))
        cursor.execute("UPDATE USERS SET trust_score=%s WHERE user_id=%s", (round(new_trust, 1), user_id))

    db.commit()
    db.close()

    if session.get("role") == "admin":
        return redirect("/admin_surveys")
    return redirect("/student_dashboard")


# ==========================================
# 10. AI INSIGHTS, SENTIMENT & THEMES
# ==========================================

@app.route("/analyze/<int:survey_id>", methods=["POST"])
def run_analysis(survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT R.response_id, Q.question_text, R.rating_value, R.text_value, R.weight
        FROM RESPONSE R JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.survey_id=%s
    """, (survey_id,))
    all_responses = cursor.fetchall()

    if not all_responses:
        flash("No responses to analyze.")
        db.close()
        return redirect(f"/results/{survey_id}")

    text_responses = [
        {"response_id": r["response_id"], "text_value": r["text_value"]}
        for r in all_responses if r.get("text_value")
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
                    (survey_id, t["theme_name"], t["frequency"])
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
            qr_map[qt]["ratings"].append({
                "value": r["rating_value"],
                "weight": float(r.get("weight") or 1.0)
            })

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
        (survey_id, json.dumps(insights.get("insights", [])), json.dumps(insights.get("recommendations", [])))
    )

    db.commit()
    db.close()
    flash("Analysis complete.")
    return redirect(f"/results/{survey_id}")


# ==========================================
# 11. ENHANCED RESULTS WITH AI DATA
# ==========================================

@app.route("/results/<int:survey_id>")
def survey_results(survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()

    cursor.execute("""
        SELECT Q.question_text, Q.question_id, R.rating_value, R.text_value,
               R.suspicion_score, R.ai_flag, R.sentiment, R.weight,
               R.eligibility_weight, R.outlier_flag, R.outlier_zscore
        FROM RESPONSE R JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.survey_id=%s
    """, (survey_id,))
    results = cursor.fetchall()

    weighted_ratings = [r for r in results if r["rating_value"] is not None]
    weighted_sum = sum(float(r["rating_value"]) * float(r.get("weight") or 1.0) for r in weighted_ratings)
    total_weight = sum(float(r.get("weight") or 1.0) for r in weighted_ratings)
    avg_rating = round(weighted_sum / total_weight, 1) if total_weight else 0.0

    # AI data
    cursor.execute("SELECT * FROM survey_insights WHERE survey_id=%s ORDER BY created_at DESC LIMIT 1", (survey_id,))
    insight_row = cursor.fetchone()
    insights = None
    if insight_row:
        try:
            insights = {
                "insights": json.loads(insight_row["insight_text"]) if isinstance(insight_row["insight_text"], str) else insight_row["insight_text"],
                "recommendations": json.loads(insight_row["recommendations"]) if isinstance(insight_row["recommendations"], str) else insight_row["recommendations"]
            }
        except:
            insights = None

    cursor.execute("SELECT * FROM theme_analysis WHERE survey_id=%s ORDER BY frequency DESC", (survey_id,))
    themes = cursor.fetchall()

    # Sentiment counts
    sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
    for r in results:
        s = r.get("sentiment")
        if s in sentiment_counts:
            sentiment_counts[s] += 1

    db.close()
    return render_template("results.html",
        results=results, avg_rating=avg_rating, survey_id=survey_id,
        survey=survey, insights=insights, themes=themes,
        sentiment_counts=sentiment_counts)


# ==========================================
# 12. CHAT ANALYTICS API
# ==========================================

@app.route("/api/chat", methods=["POST"])
def api_chat():
    if "user_id" not in session or session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json()
    query = data.get("query", "")
    survey_id = data.get("survey_id")

    if not query:
        return jsonify({"answer": "Please enter a question."})

    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Build context from DB
    context_parts = []
    if survey_id:
        cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
        s = cursor.fetchone()
        if s:
            context_parts.append(f"Survey: {s['title']} â€” {s['description']}")

        cursor.execute("""SELECT Q.question_text, R.rating_value, R.text_value, R.sentiment, R.ai_flag
            FROM RESPONSE R JOIN QUESTION Q ON R.question_id=Q.question_id
            WHERE R.survey_id=%s LIMIT 100""", (survey_id,))
        rows = cursor.fetchall()
        for row in rows:
            line = f"Q: {row['question_text']} | "
            if row['rating_value'] is not None:
                line += f"Rating: {row['rating_value']}/5"
            if row['text_value']:
                line += f"Answer: {row['text_value']}"
            if row['sentiment']:
                line += f" [Sentiment: {row['sentiment']}]"
            context_parts.append(line)

    db_context = "\n".join(context_parts) if context_parts else "No data available for this query."

    answer = ai_services.chat_with_data(query, db_context)

    # Store chat log
    cursor.execute("INSERT INTO chat_logs (user_id, survey_id, query, response_text) VALUES (%s,%s,%s,%s)",
                   (session["user_id"], survey_id, query, answer))
    db.commit()
    db.close()

    return jsonify({"answer": answer})


# ==========================================
# 13. REPORT GENERATOR
# ==========================================

@app.route("/generate_report/<int:survey_id>", methods=["POST"])
def generate_report(survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT title FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()
    title = survey["title"] if survey else f"Survey {survey_id}"

    cursor.execute("SELECT COUNT(*) as cnt FROM RESPONSE WHERE survey_id=%s", (survey_id,))
    resp_count = cursor.fetchone()["cnt"]

    cursor.execute("""
        SELECT rating_value, weight
        FROM RESPONSE
        WHERE survey_id=%s AND rating_value IS NOT NULL
    """, (survey_id,))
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
            insights_data["insights"] = json.loads(insight_row["insight_text"]) if isinstance(insight_row["insight_text"], str) else []
            insights_data["recommendations"] = json.loads(insight_row["recommendations"]) if isinstance(insight_row["recommendations"], str) else []
        except Exception:
            pass

    cursor.execute("SELECT theme_name, frequency FROM theme_analysis WHERE survey_id=%s ORDER BY frequency DESC", (survey_id,))
    theme_data = cursor.fetchall()

    cursor.execute("SELECT sentiment, COUNT(*) as cnt FROM RESPONSE WHERE survey_id=%s AND sentiment IS NOT NULL GROUP BY sentiment", (survey_id,))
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
                "recommendations": ["Re-run report when AI service is reachable."]
            },
            theme_data,
            sentiment_summary
        )

    cursor.execute("INSERT INTO reports (survey_id, report_html) VALUES (%s, %s)", (survey_id, report_html))
    db.commit()
    db.close()

    flash("Report generated successfully!")
    return redirect(f"/results/{survey_id}")


@app.route("/view_report/<int:survey_id>")
def view_report(survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT report_html FROM reports WHERE survey_id=%s ORDER BY generated_on DESC LIMIT 1", (survey_id,))
    row = cursor.fetchone()
    db.close()
    if row:
        return Response(row["report_html"], mimetype="text/html")
    flash("No report found. Generate one first.")
    return redirect(f"/results/{survey_id}")


# ==========================================
# 14. ANOMALY DASHBOARD
# ==========================================

@app.route("/anomaly_dashboard")
def anomaly_dashboard():
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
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
    """)
    flagged = cursor.fetchall()

    cursor.execute("SELECT user_id, username, trust_score FROM USERS WHERE trust_score < 70 ORDER BY trust_score ASC")
    low_trust_users = cursor.fetchall()

    db.close()
    return render_template("anomaly_dashboard.html", flagged=flagged, low_trust_users=low_trust_users)


@app.route("/admin/view_responses/<int:user_id>/<int:survey_id>")
def admin_view_student_responses(user_id, survey_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT username, full_name, trust_score FROM USERS WHERE user_id=%s", (user_id,))
    student = cursor.fetchone()

    cursor.execute("SELECT title, description FROM SURVEY WHERE survey_id=%s", (survey_id,))
    survey = cursor.fetchone()

    cursor.execute("""
        SELECT Q.question_text, Q.question_type, R.rating_value, R.text_value,
               R.suspicion_score, R.ai_flag, R.sentiment
        FROM RESPONSE R
        JOIN QUESTION Q ON R.question_id = Q.question_id
        WHERE R.user_id=%s AND R.survey_id=%s
        ORDER BY Q.question_id ASC
    """, (user_id, survey_id))
    answers = cursor.fetchall()

    db.close()
    return render_template(
        "admin_student_responses.html",
        student=student,
        survey=survey,
        answers=answers,
        survey_id=survey_id
    )


# ==========================================
# 15. ATTENDANCE MANAGEMENT
# ==========================================

@app.route("/manage_attendance", methods=["GET", "POST"])
def manage_attendance():
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    if request.method == "POST":
        user_id = int(request.form.get("user_id"))
        roll_no = (request.form.get("roll_no") or "").strip()
        student_name = (request.form.get("student_name") or "").strip()
        attendance_percentage = float(request.form.get("attendance_percentage") or 0)
        quiz_count = int(request.form.get("quiz_count") or 0)
        quiz_average = float(request.form.get("quiz_average") or 0)
        disciplinary_record = 1 if request.form.get("disciplinary_record") == "on" else 0
        malpractice_case = 1 if request.form.get("malpractice_case") == "on" else 0

        eligible, feedback_weight = compute_feedback_weight(
            attendance_percentage, quiz_count, quiz_average, bool(disciplinary_record), bool(malpractice_case)
        )

        cursor.execute("""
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
        """, (
            user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average,
            disciplinary_record, malpractice_case, feedback_weight, 1 if eligible else 0
        ))

        cursor.execute(
            "INSERT INTO attendance (user_id, percentage) VALUES (%s, %s) ON DUPLICATE KEY UPDATE percentage=%s",
            (user_id, attendance_percentage, attendance_percentage)
        )

        db.commit()
        flash("Student metrics updated.")

    cursor.execute("""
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
    """)
    students = cursor.fetchall()

    for s in students:
        eligible, weight = compute_feedback_weight(
            float(s["attendance_percentage"] or 0),
            int(s["quiz_count"] or 0),
            float(s["quiz_average"] or 0),
            bool(s["disciplinary_record"]),
            bool(s["malpractice_case"])
        )
        s["is_eligible"] = 1 if eligible else 0
        s["feedback_weight"] = weight

    total_students = len(students)
    eligible_students = sum(1 for s in students if s["is_eligible"])
    avg_attendance = round(sum(float(s["attendance_percentage"]) for s in students) / total_students, 1) if total_students else 0
    avg_quiz = round(sum(float(s["quiz_average"]) for s in students) / total_students, 1) if total_students else 0
    discipline_flags = sum(1 for s in students if s["disciplinary_record"] or s["malpractice_case"])

    db.close()
    return render_template(
        "manage_attendance.html",
        students=students,
        total_students=total_students,
        eligible_students=eligible_students,
        avg_attendance=avg_attendance,
        avg_quiz=avg_quiz,
        discipline_flags=discipline_flags
    )


# ==========================================
# LAUNCHER
# ==========================================

def open_browser():
    import webbrowser
    webbrowser.open_new("http://127.0.0.1:5000/")

if __name__ == "__main__":
    import os, threading
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Timer(1, open_browser).start()

    app.run(debug=True)

