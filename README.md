# Survexa - AI Smart Survey Platform

## Overview
Survexa is an AI-powered smart survey and analytics platform. Built with a FastAPI backend and MySQL database, it integrates Groq LLM services (Llama 3) to enable features such as automatic AI survey generation, real-time sentiment analysis, theme extraction, anomaly detection, responder trust scoring, academic eligibility verification, and a conversational chat interface for interactive survey queries.

## Problem Statement
Traditional survey platforms suffer from several critical shortcomings:
1. **Spam & AI-generated text**: Users writing low-quality, automated, or bot-generated text answers.
2. **Extreme Outliers**: Straight-line rating behaviors or malicious reviews that skew statistics.
3. **Unqualified Feedback**: Feedback submitted by participants who do not meet baseline participation requirements.
4. **Analysis Bottleneck**: Manually processing hundreds of open-ended text answers to locate actionable insights.

Survexa solves these problems by validating responses in real-time, calculating anomaly/suspicion scores, applying dynamic response weights based on participant metrics, and utilizing LLMs to synthesize comments instantly.

## Features
- **AI Survey Question Generator**: Automatically generate relevant questions based on survey topics.
- **Spam & Character Anomaly Checker**: Flags responses with low character variety, extremely short text, or suspicious phrasing.
- **Outlier Rating Detector**: Computes rating Z-scores compared to overall response patterns to flag rating skewness.
- **Responder Trust Scoring**: Tracks user credibility and dynamically degrades or restores response weights.
- **Academic Eligibility Engine**: Uses student attendance rates, quiz history, and disciplinary records to adjust feedback eligibility and weighting.
- **Theme & Sentiment Summarizer**: Aggregates textual comments into key themes and sentiment metrics.
- **AI Conversational Analytics**: Ask questions about survey responses in plain text.
- **Role-Based Portals**: Secure logins for Admins and Students.

## Technologies Used
- **Languages**: Python, Javascript, HTML, CSS
- **Frameworks**: FastAPI (Uvicorn, Jinja2)
- **Database**: MySQL
- **AI Engine**: Groq API (Llama-3 models)
- **Packages**: `mysql-connector-python`, `groq`, `python-dotenv`, `python-multipart`, `Werkzeug`, `pydantic`

## System Architecture
1. **Registration & Approval**: Users register as Admin or Student. Student accounts require Admin dashboard approval.
2. **Eligibility & Dashboard Logic**:
   - Students must meet academic thresholds ($\ge$ 60% attendance, $\ge$ 1 quiz, no disciplinary flags) to fill eligible surveys.
   - Admins can manage student attendance metrics and create survey questionnaires.
3. **Submission & Analytics Pipeline**:
   - When a survey is submitted, the backend calculates the suspicion score.
   - Response validation updates the responder trust score and down-weights feedback if anomalies are detected.
   - Text responses are sent to the AI processing layer to identify sentiments and extract core themes.
   - Admins use the Anomaly Dashboard to audit flagged responses and run interactive query chats against the survey data.

## Project Structure
smart_survey_ai/
├── fastapi_app.py
├── ai_services.py
├── schemas.py
├── feedback_eligibility_setup.sql
├── requirements.txt
├── .env
├── .gitignore
├── README.md
├── static/
│   ├── css/
│   │   ├── style.css
│   │   └── survexa-premium.css
│   ├── images/
│   │   ├── survexa_logo.svg
│   │   └── survexa_logo.png
│   └── js/
│       └── script.js
└── templates/
    ├── admin_dashboard.html
    ├── student_dashboard.html
    ├── take_survey.html
    ├── anomaly_dashboard.html
    └── ...

## Installation
Steps to set up the project:
1. **Clone the Repository**:
   ```bash
   git clone https://github.com/karthikeya020/Survexa-AI-Smart-Survey-Platform.git
   cd Survexa-AI-Smart-Survey-Platform
   ```
2. **Create & Activate Virtual Environment**:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   ```
3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Set Up Database**:
   - Initialize MySQL server locally.
   - Create a database called `smart_survey`.
   - Run the initial SQL script:
     ```bash
     mysql -u root -p smart_survey < feedback_eligibility_setup.sql
     ```
5. **Configure Environment Variables**:
   - Update values in the `.env` file, specifically the `GROQ_API_KEY` and SMTP credentials.

## How to Run
Step-by-step instructions to execute the project:
1. **Activate the Virtual Environment**:
   ```bash
   .\venv\Scripts\activate
   ```
2. **Launch the FastAPI Server**:
   ```bash
   $env:RUN_MAIN="true"
   python fastapi_app.py
   ```
3. **Open the Web Browser**:
   - Navigate to **http://127.0.0.1:5000/** (if it doesn't open automatically).
4. **Default Logins**:
   - **Admin**: Register a new admin account or login.
   - **Student**: Login using default users from the seed SQL (e.g. Username: `student01` / Password: `123`).

## Results
- **Responsive Dashboard UI**: Glassmorphic layout for modern, cross-device compatibility.
- **Anomaly Detection Logging**: High-fidelity logs of flagged answers with suspicion percentage.
- **AI-driven Recommendations**: Summarized positive/negative sentiments and direct action items for survey reviews.

## Future Enhancements
- **Multi-institution isolation**: Support multi-department configurations.
- **Advanced Visual Analytics**: Conversational generation of charts and graphical summaries.

## Contributors
- **Karthikeya** (Team Lead & Core Developer)

## License
MIT License
