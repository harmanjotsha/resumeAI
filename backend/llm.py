import json
import os
from typing import List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class StructuredInsights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strengths: List[str] = Field(min_length=1, max_length=8)
    matching_skills: List[str] = Field(max_length=30)
    missing_skills: List[str] = Field(max_length=30)
    suggestions: List[str] = Field(min_length=1, max_length=8)
    interview_questions: List[str] = Field(min_length=1, max_length=8)


SYSTEM_PROMPTS = {
    "V1": (
        "Review the supplied resume against the role. Return a JSON object with "
        "strengths, matching_skills, missing_skills, suggestions, and "
        "interview_questions. Use only evidence in the supplied text."
    ),
    "V2": (
        "Compare resume evidence with the job description. Return exactly five "
        "string-array fields: strengths, matching_skills, missing_skills, "
        "suggestions, interview_questions. Distinguish exact skill evidence from "
        "transferable experience. Do not invent qualifications or infer protected traits."
    ),
    "V3": (
        "Analyze resume fit fairly. Return only a JSON object with exactly these "
        "fields: strengths (non-empty array of strings), matching_skills (array of "
        "strings), missing_skills (array of strings), suggestions (non-empty array "
        "of strings), interview_questions (non-empty array of strings). Do not add "
        "fields, invent qualifications, or infer protected traits. Make suggestions "
        "conditional on the candidate's actual experience."
    ),
}


def fallback_insights(resume_text: str, scores: dict) -> StructuredInsights:
    matches = scores["matched_skills"]
    missing = scores["missing_skills"]
    strengths = (
        ["Demonstrates relevant experience with " + ", ".join(matches[:4]) + "."]
        if matches
        else ["The resume contains transferable experience; review role-specific evidence."]
    )
    suggestions = []
    if missing:
        suggestions.append(
            "Add truthful examples of " + ", ".join(missing[:4]) + " if you have this experience."
        )
    suggestions.append(
        "Quantify the impact of relevant projects with clear scope, tools, and outcomes."
    )
    questions = [
        "Describe a project where you used {} and how you measured its outcome.".format(skill)
        for skill in matches[:2]
    ]
    if missing:
        questions.append(
            "How would you approach developing experience with {}?".format(missing[0])
        )
    if not questions:
        questions.append("Which project best demonstrates your fit for this role?")
    return StructuredInsights(
        strengths=strengths,
        matching_skills=matches,
        missing_skills=missing,
        suggestions=suggestions,
        interview_questions=questions,
    )


def generate_insights(
    resume_text: str, job_text: str, scores: dict, version: str = "V3"
) -> Tuple[StructuredInsights, str, Optional[str]]:
    fallback = fallback_insights(resume_text, scores)
    if version not in SYSTEM_PROMPTS:
        raise ValueError("Prompt version must be V1, V2, or V3.")
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    enabled = os.getenv("ENABLE_GROQ", "false").strip().lower() == "true"
    if not api_key or not enabled:
        return fallback, "local_fallback", (
            "Groq is not enabled. Local structured recommendations were generated; "
            "no resume text was sent to an external service."
        )

    prompt = {
        "resume_text": resume_text[:12000],
        "job_description": job_text[:8000],
        "matching_skills": scores["matched_skills"],
        "missing_skills": scores["missing_skills"],
    }
    request_body = {
        "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        "temperature": 0.3 if version == "V1" else 0.1 if version == "V2" else 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPTS[version]},
            {"role": "user", "content": json.dumps(prompt)},
        ],
    }
    request = Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            response_body = response.read()
    except (HTTPError, URLError, TimeoutError, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        return fallback, "local_fallback_after_groq_error", (
            "Groq response was unavailable ({}). "
            "Local structured recommendations were returned.".format(type(exc).__name__)
        )
    try:
        payload = json.loads(response_body.decode("utf-8"))
        content = payload["choices"][0]["message"]["content"]
        response_data = json.loads(content)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        return fallback, "local_fallback_invalid_json", (
            "Groq returned content that was not valid JSON ({}). "
            "Local structured recommendations were returned.".format(type(exc).__name__)
        )
    try:
        parsed = StructuredInsights.model_validate(response_data)
    except ValidationError as exc:
        return fallback, "local_fallback_invalid_schema", (
            "Groq JSON did not satisfy the required output schema ({}). "
            "Local structured recommendations were returned.".format(type(exc).__name__)
        )
    return parsed, "groq_validated", None


def validate_json_response(raw: str) -> StructuredInsights:
    return StructuredInsights.model_validate(json.loads(raw))
