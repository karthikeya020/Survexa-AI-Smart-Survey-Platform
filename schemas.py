from __future__ import annotations

from typing import Optional

from fastapi import Form
from pydantic import BaseModel


class LoginForm(BaseModel):
    username: str
    password: str

    @classmethod
    def as_form(
        cls,
        username: str = Form(...),
        password: str = Form(...),
    ) -> "LoginForm":
        return cls(username=username, password=password)


class SignupForm(BaseModel):
    username: str
    password: str
    role: str
    full_name: str = ""
    dob: Optional[str] = None
    position: str = ""
    email: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        username: str = Form(...),
        password: str = Form(...),
        role: str = Form(...),
        full_name: str = Form(""),
        dob: Optional[str] = Form(None),
        position: str = Form(""),
        email: Optional[str] = Form(None),
    ) -> "SignupForm":
        return cls(
            username=username,
            password=password,
            role=role,
            full_name=full_name,
            dob=dob,
            position=position,
            email=email,
        )


class SettingsForm(BaseModel):
    full_name: Optional[str] = None
    dob: Optional[str] = None
    position: Optional[str] = None
    password: Optional[str] = None
    email: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        full_name: Optional[str] = Form(None),
        dob: Optional[str] = Form(None),
        position: Optional[str] = Form(None),
        password: Optional[str] = Form(None),
        email: Optional[str] = Form(None),
    ) -> "SettingsForm":
        return cls(full_name=full_name, dob=dob, position=position, password=password, email=email)


class CreateSurveyForm(BaseModel):
    title: str
    description: str
    is_priority: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        title: str = Form(...),
        description: str = Form(...),
        is_priority: Optional[str] = Form(None),
    ) -> "CreateSurveyForm":
        return cls(title=title, description=description, is_priority=is_priority)


class GenerateSurveyForm(BaseModel):
    ai_topic: str

    @classmethod
    def as_form(
        cls,
        ai_topic: str = Form(""),
    ) -> "GenerateSurveyForm":
        return cls(ai_topic=ai_topic)


class SaveDraftForm(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        title: Optional[str] = Form(None),
        description: Optional[str] = Form(None),
    ) -> "SaveDraftForm":
        return cls(title=title, description=description)


class AddQuestionForm(BaseModel):
    question_text: str
    question_type: str
    is_mandatory: Optional[str] = None
    action: str
    options_text: Optional[str] = None
    cond_question_id: Optional[str] = None
    cond_value: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        question_text: str = Form(...),
        question_type: str = Form(...),
        is_mandatory: Optional[str] = Form(None),
        action: str = Form(...),
        options_text: Optional[str] = Form(None),
        cond_question_id: Optional[str] = Form(None),
        cond_value: Optional[str] = Form(None),
    ) -> "AddQuestionForm":
        return cls(
            question_text=question_text,
            question_type=question_type,
            is_mandatory=is_mandatory,
            action=action,
            options_text=options_text,
            cond_question_id=cond_question_id,
            cond_value=cond_value,
        )


class ChatRequest(BaseModel):
    query: str = ""
    survey_id: Optional[int] = None


class ChatResponse(BaseModel):
    answer: str


class ManageAttendanceForm(BaseModel):
    user_id: int
    roll_no: Optional[str] = ""
    student_name: Optional[str] = ""
    attendance_percentage: float = 0.0
    quiz_count: int = 0
    quiz_average: float = 0.0
    disciplinary_record: Optional[str] = None
    malpractice_case: Optional[str] = None

    @classmethod
    def as_form(
        cls,
        user_id: int = Form(...),
        roll_no: Optional[str] = Form(""),
        student_name: Optional[str] = Form(""),
        attendance_percentage: float = Form(0.0),
        quiz_count: int = Form(0),
        quiz_average: float = Form(0.0),
        disciplinary_record: Optional[str] = Form(None),
        malpractice_case: Optional[str] = Form(None),
    ) -> "ManageAttendanceForm":
        return cls(
            user_id=user_id,
            roll_no=roll_no,
            student_name=student_name,
            attendance_percentage=attendance_percentage,
            quiz_count=quiz_count,
            quiz_average=quiz_average,
            disciplinary_record=disciplinary_record,
            malpractice_case=malpractice_case,
        )
