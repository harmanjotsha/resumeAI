import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Literal, Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from backend.extractors import MAX_UPLOAD_BYTES, SUPPORTED_TYPES, extract_resume
from backend.llm import generate_insights
from backend.matcher import ROOT, rank_resumes, score_versions
from backend.security import create_token, read_token, verify_password
from backend.storage import read_history, save_history
from backend.text_pipeline import extract_skills, preprocess_text


load_dotenv(ROOT / ".env")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("resumematch")

app = FastAPI(title="ResumeMatch AI", version="1.0.0")
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
bearer = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class JobRequest(BaseModel):
    job_description: str = Field(max_length=12000)


class TextAnalysisRequest(BaseModel):
    resume_text: str = Field(min_length=1, max_length=20000)
    job_description: str = Field(min_length=1, max_length=12000)
    version: Literal["V1", "V2", "V3"] = "V3"


def current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
) -> str:
    secret = os.getenv("TOKEN_SECRET", "")
    if not credentials or not secret:
        raise HTTPException(status_code=401, detail="A valid login is required.")
    try:
        claims = read_token(credentials.credentials, secret)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return str(claims["sub"])


def validate_job_description(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 30:
        raise HTTPException(
            status_code=400,
            detail="Enter a job description with at least 30 non-whitespace characters.",
        )
    if len(cleaned) > 12000:
        raise HTTPException(status_code=400, detail="Job description exceeds the 12,000 character limit.")
    return cleaned


def _match(resume_text: str, job_text: str, filename: str) -> Dict[str, object]:
    try:
        result = score_versions(resume_text, job_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Resume matching failed.")
        raise HTTPException(
            status_code=503,
            detail="The embedding model or matching pipeline is unavailable: {}".format(
                type(exc).__name__
            ),
        ) from exc
    try:
        insights, provider_status, warning = generate_insights(
            resume_text, job_text, result
        )
    except Exception as exc:
        logger.exception("Structured insight generation failed.")
        raise HTTPException(
            status_code=500, detail="Structured insight generation failed."
        ) from exc

    job_title = " ".join(job_text.split())[:72]
    record = {
        "id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "resume_label": "Resume",
        "job_title": job_title,
        "similarity_score": result["scores"]["V3"],
        "scores": result["scores"],
        "v3_weights": result["v3_weights"],
        "matched_skills": result["matched_skills"],
        "missing_skills": result["missing_skills"],
        "strengths": insights.strengths,
        "suggestions": insights.suggestions,
        "interview_questions": insights.interview_questions,
        "llm_status": provider_status,
        "llm_warning": warning,
    }
    try:
        save_history(record)
    except RuntimeError as exc:
        logger.exception("Could not save result.")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        **record,
        "similarity_percent": round(float(result["scores"]["V3"]) * 100, 1),
        "semantic_cosine": result["semantic_cosine"],
        "matching_skills": result["matched_skills"],
        "insights": insights.model_dump(),
        "resume_filename": Path(filename).name,
    }


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "ResumeMatch AI"}


@app.post("/api/auth/login")
def login(request: LoginRequest) -> Dict[str, str]:
    username = os.getenv("ADMIN_USERNAME", "")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    secret = os.getenv("TOKEN_SECRET", "")
    if not username or not password_hash or not secret:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set ADMIN_USERNAME, "
            "ADMIN_PASSWORD_HASH, and TOKEN_SECRET in the project-root .env file.",
        )
    if request.username != username or not verify_password(
        request.password, password_hash
    ):
        raise HTTPException(status_code=401, detail="Incorrect username or password.")
    return {"access_token": create_token(username, secret), "token_type": "bearer"}


@app.get("/api/dashboard")
def dashboard(user: str = Depends(current_user)) -> Dict[str, object]:
    del user
    history = read_history()
    scores = [float(item["similarity_score"]) for item in history]
    return {
        "total_resumes_analyzed": len(history),
        "total_job_descriptions_processed": len({item["job_title"] for item in history}),
        "average_matching_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "recent_matches": history[:5],
    }


@app.post("/api/resumes/extract")
async def extract_uploaded_resume(
    file: UploadFile = File(...),
    user: str = Depends(current_user),
) -> Dict[str, object]:
    del user
    extension = Path(file.filename or "").suffix.lower()
    if extension not in SUPPORTED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a PDF or DOCX resume.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Resume file exceeds the 8 MB limit.")
    try:
        text = extract_resume(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "filename": Path(file.filename or "resume").name,
        "text": text,
        "character_count": len(text),
        "preprocessed_text": preprocess_text(text),
        "skills": extract_skills(text),
    }


@app.post("/api/jobs/analyze")
def analyze_job(
    request: JobRequest, user: str = Depends(current_user)
) -> Dict[str, object]:
    del user
    job_text = validate_job_description(request.job_description)
    return {
        "job_description": job_text,
        "preprocessed_text": preprocess_text(job_text),
        "skills": extract_skills(job_text),
    }


@app.post("/api/match")
async def match_resume(
    file: UploadFile = File(...),
    job_description: str = Form(...),
    user: str = Depends(current_user),
) -> Dict[str, object]:
    del user
    job_text = validate_job_description(job_description)
    extension = Path(file.filename or "").suffix.lower()
    if extension not in SUPPORTED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a PDF or DOCX resume.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Resume file exceeds the 8 MB limit.")
    try:
        resume_text = extract_resume(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _match(resume_text, job_text, file.filename or "resume")


@app.post("/api/insights")
def insights(
    request: TextAnalysisRequest, user: str = Depends(current_user)
) -> Dict[str, object]:
    del user
    job_text = validate_job_description(request.job_description)
    try:
        scores = score_versions(request.resume_text, job_text)
        structured, provider_status, warning = generate_insights(
            request.resume_text, job_text, scores, version=request.version
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Insights endpoint failed.")
        raise HTTPException(
            status_code=503,
            detail="The matching or insight pipeline is unavailable: {}".format(
                type(exc).__name__
            ),
        ) from exc
    return {
        "insights": structured.model_dump(),
        "provider_status": provider_status,
        "warning": warning,
    }


@app.post("/api/interview-questions")
def interview_questions(
    request: TextAnalysisRequest, user: str = Depends(current_user)
) -> Dict[str, object]:
    result = insights(request, user)
    return {
        "interview_questions": result["insights"]["interview_questions"],
        "provider_status": result["provider_status"],
        "warning": result["warning"],
    }


@app.get("/api/history")
def history(user: str = Depends(current_user)) -> Dict[str, object]:
    del user
    return {"items": read_history()}


@app.get("/api/history/{record_id}")
def history_item(
    record_id: str, user: str = Depends(current_user)
) -> Dict[str, object]:
    del user
    record = next(
        (item for item in read_history() if item.get("id") == record_id), None
    )
    if not record:
        raise HTTPException(status_code=404, detail="Matching history item was not found.")
    return record


@app.post("/api/rank-benchmark")
def rank_benchmark(
    request: JobRequest,
    version: str = "V3",
    user: str = Depends(current_user),
) -> Dict[str, object]:
    del user
    job_text = validate_job_description(request.job_description)
    if version not in {"V1", "V2", "V3"}:
        raise HTTPException(status_code=400, detail="Version must be V1, V2, or V3.")
    try:
        resumes = pd.read_csv(ROOT / "data" / "resumes.csv").fillna("").to_dict("records")
        results = rank_resumes(resumes, job_text, version)
    except Exception as exc:
        logger.exception("Benchmark ranking failed.")
        raise HTTPException(
            status_code=503,
            detail="Benchmark ranking failed: {}".format(type(exc).__name__),
        ) from exc
    return {"version": version, "candidates": results}


@app.get("/api/evaluation")
def evaluation(user: str = Depends(current_user)) -> Dict[str, object]:
    del user
    report_path = ROOT / "reports" / "evaluation_comparison.json"
    if not report_path.exists():
        raise HTTPException(
            status_code=503,
            detail="Evaluation report has not been generated. Run python -m backend.evaluate.",
        )
    try:
        with report_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        logger.exception("Evaluation report could not be read.")
        raise HTTPException(status_code=500, detail="Evaluation report could not be read.") from exc
