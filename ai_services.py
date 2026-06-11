"""
ai_services.py — Centralized AI Service Layer for Survexa (Groq Version)
All AI interactions go through Groq API.
"""

import json
import os
import re
import time
from groq import Groq

# ── Configuration ──────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
MODEL_NAME = "llama-3.3-70b-versatile"
MAX_RETRIES = 2
RETRY_DELAY = 1

client = Groq(api_key=GROQ_API_KEY)


# ── Utility Functions ─────────────────────────────────────

def _safe_json_parse(text):
    text = text.strip()

    # Extract JSON block if it's inside markdown fences
    match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    if match:
        text = match.group(1).strip()

    try:
        return json.loads(text)
    except:
        pass

    # Extract JSON block manually as fallback
    match = re.search(r'(\{.*\}|\[.*\])', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except:
            pass

    return None


def _call_groq(prompt, retries=MAX_RETRIES):
    if not GROQ_API_KEY:
        print("[WARN] GROQ_API_KEY not set")
        return None

    for attempt in range(retries + 1):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are a strict AI. Always return correct format."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            print(f"[WARN] Groq API error: {e}")
            if attempt < retries:
                time.sleep(RETRY_DELAY)

    return None


# ══════════════════════════════════════════════════════════
# 1. AI SURVEY GENERATOR
# ══════════════════════════════════════════════════════════

def generate_survey(topic, num_questions=8):
    prompt = f"""
Generate a survey about "{topic}"

Return ONLY valid JSON array with:
- question_text
- question_type (rating, text, mcq, likert, dropdown)
- is_mandatory
- options (array)
- conditional_logic

NO explanations.
"""

    raw = _call_groq(prompt)

    parsed = _safe_json_parse(raw)
    if parsed:
        return parsed

    return [{"question_text": "Fallback question", "question_type": "text", "is_mandatory": True, "options": [], "conditional_logic": None}]


# ══════════════════════════════════════════════════════════
# 2. SENTIMENT ANALYSIS
# ══════════════════════════════════════════════════════════

def analyze_responses_batch(responses):
    texts = "\n".join([f"{r['response_id']}: {r['text_value']}" for r in responses])

    prompt = f"""
Classify each response as positive, negative, neutral, or mixed.

{texts}

Return JSON:
[{{"response_id":1,"sentiment":"positive"}}]
"""

    raw = _call_groq(prompt)
    parsed = _safe_json_parse(raw)

    return parsed or []


# ══════════════════════════════════════════════════════════
# 3. THEME EXTRACTION
# ══════════════════════════════════════════════════════════

def extract_themes(survey_id, texts):
    combined = "\n".join(texts[:50])

    prompt = f"""
Extract top themes:

{combined}

Return JSON:
[{{"theme_name":"...", "frequency":10}}]
"""

    raw = _call_groq(prompt)
    parsed = _safe_json_parse(raw)

    return parsed or []


# ══════════════════════════════════════════════════════════
# 4. ANOMALY DETECTION
# ══════════════════════════════════════════════════════════

def detect_anomaly(text_value=None, rating_value=None, time_taken_seconds=None):
    score = 0

    if time_taken_seconds and time_taken_seconds < 5:
        score += 0.4

    if text_value and len(text_value.split()) <= 2:
        score += 0.3

    prompt = f"""
Is this response fake?

Text: "{text_value}"

Return JSON:
{{"classification":"genuine/suspicious/spam","confidence":0.0-1.0}}
"""

    raw = _call_groq(prompt)
    parsed = _safe_json_parse(raw)

    if parsed:
        score += parsed.get("confidence", 0)

    score = max(0.0, min(1.0, score))

    return {
        "suspicion_score": round(score, 2),
        "ai_flag": parsed.get("classification", "genuine") if parsed else "genuine"
    }


# ══════════════════════════════════════════════════════════
# 5. INSIGHT GENERATION
# ══════════════════════════════════════════════════════════

def generate_insights(title, data):
    prompt = f"""
Analyze survey:

{data}

Return JSON:
{{"insights":["..."],"recommendations":["..."]}}
"""

    raw = _call_groq(prompt)
    parsed = _safe_json_parse(raw)

    return parsed or {"insights": [], "recommendations": []}


# ══════════════════════════════════════════════════════════
# 6. CHAT ANALYTICS
# ══════════════════════════════════════════════════════════

def chat_with_data(query, context):
    prompt = f"""
Answer ONLY using this data:

{context}

Question: {query}
"""

    return _call_groq(prompt) or "No response"


# ══════════════════════════════════════════════════════════
# 7. REPORT GENERATOR
# ══════════════════════════════════════════════════════════

def generate_report_html(title, stats, insights, theme_data=None, sentiment_summary=None):
    prompt = f"""
Generate HTML report:

Title: {title}
Stats: {stats}
Insights: {insights}
Themes: {theme_data}
Sentiment: {sentiment_summary}

Return HTML only.
"""

    html = _call_groq(prompt)
    return html or "<html><body>Error generating report</body></html>"
