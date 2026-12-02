from io import BytesIO
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

from backend.extractors import MAX_UPLOAD_BYTES
from backend.security import hash_password


JOB_BACKEND = (
    "Build Python backend services and REST APIs with FastAPI, SQL databases, "
    "pytest testing, Git, and Docker."
)
RESUME_BACKEND = (
    "Backend engineer using Python, FastAPI, PostgreSQL, pytest, Git, and Docker "
    "to deliver REST APIs."
)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_GROQ", "false")
    from backend.main import app

    monkeypatch.setenv("ADMIN_USERNAME", "tester")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password("test-password"))
    monkeypatch.setenv("TOKEN_SECRET", "test-token-secret-not-for-production")
    monkeypatch.setenv("HISTORY_PATH", str(tmp_path / "history.json"))
    monkeypatch.setenv("MODEL_DIR", str(Path(__file__).resolve().parents[1] / "models"))
    client = TestClient(app)
    login_response = client.post(
        "/api/auth/login",
        json={"username": "tester", "password": "test-password"},
    )
    assert login_response.status_code == 200
    client.headers.update(
        {"Authorization": "Bearer " + login_response.json()["access_token"]}
    )
    yield client
    client.close()


def docx_bytes(text):
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def pdf_bytes(text):
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def test_valid_resume_and_job_match(client):
    response = client.post(
        "/api/match",
        files={
            "file": (
                "candidate.docx",
                docx_bytes(RESUME_BACKEND),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"job_description": JOB_BACKEND},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scores"]["V1"] >= 0
    assert result["scores"]["V2"] > 0
    assert result["scores"]["V3"] > 0
    assert {"python", "fastapi"}.issubset(result["matched_skills"])
    assert result["insights"]["interview_questions"]
    assert result["llm_status"] in {"local_fallback", "groq_validated"}


def test_full_stack_required_skills_are_matched_and_gaps_reported(client, monkeypatch):
    monkeypatch.setenv("ENABLE_GROQ", "false")
    resume_text = (
        "Full-stack developer with Node.js, Express.js, MongoDB, JWT authentication, "
        "responsive web layouts, responsive interfaces, and responsive applications."
    )
    job_description = (
        "Full Stack Developer. Required: Node.js, Express.js, MongoDB, JWT "
        "authentication, responsive web design, and Docker."
    )
    response = client.post(
        "/api/match",
        files={
            "file": (
                "full_stack_candidate.docx",
                docx_bytes(resume_text),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"job_description": job_description},
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert {
        "node.js",
        "express.js",
        "mongodb",
        "jwt",
        "responsive web design",
    }.issubset(result["matched_skills"])
    assert result["missing_skills"] == ["docker"]
    assert result["llm_status"] == "local_fallback"


def test_partially_matching_resume_reports_gaps(client):
    response = client.post(
        "/api/match",
        files={
            "file": (
                "partial.pdf",
                pdf_bytes("Analyst with Python and SQL reporting experience."),
                "application/pdf",
            )
        },
        data={"job_description": JOB_BACKEND},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert "python" in result["matched_skills"]
    assert "fastapi" in result["missing_skills"]
    assert result["scores"]["V3"] >= 0


def test_unrelated_resume_has_no_matching_skills(client):
    response = client.post(
        "/api/match",
        files={
            "file": (
                "frontend.docx",
                docx_bytes("Frontend developer experienced in React, JavaScript, HTML, and CSS."),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={
            "job_description": (
                "Operate AWS cloud infrastructure with Kubernetes, Docker, Linux, "
                "CI/CD pipelines, Terraform, and Python automation."
            )
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["matched_skills"] == []
    assert result["missing_skills"]
    assert 0 <= result["similarity_percent"] <= 100


def test_invalid_resume_upload_is_rejected(client):
    response = client.post(
        "/api/match",
        files={"file": ("resume.txt", b"not a resume document", "text/plain")},
        data={"job_description": JOB_BACKEND},
    )
    assert response.status_code == 400
    assert "PDF or DOCX" in response.json()["detail"]


def test_empty_job_description_is_rejected(client):
    response = client.post(
        "/api/match",
        files={
            "file": (
                "candidate.docx",
                docx_bytes(RESUME_BACKEND),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"job_description": "   "},
    )
    assert response.status_code == 400
    assert "at least 30" in response.json()["detail"]


@pytest.mark.parametrize(
    "failure,expected_status",
    [
        ("timeout", "local_fallback_after_groq_error"),
        ("invalid_json", "local_fallback_invalid_json"),
        ("invalid_envelope", "local_fallback_invalid_json"),
        ("invalid_schema", "local_fallback_invalid_schema"),
        ("valid_json", "groq_validated"),
    ],
)
def test_groq_timeout_and_invalid_json_return_valid_fallback(
    client, monkeypatch, failure, expected_status
):
    import backend.llm as llm

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("ENABLE_GROQ", "true")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            if failure == "invalid_envelope":
                return b"not-json"
            if failure == "invalid_schema":
                content = '{"matching_skills":[]}'
            elif failure == "valid_json":
                import json

                content = json.dumps(
                    {
                        "strengths": ["Python service delivery"],
                        "matching_skills": ["python"],
                        "missing_skills": ["fastapi"],
                        "suggestions": ["Add project outcomes."],
                        "interview_questions": ["How did you test the API?"],
                    }
                )
            else:
                content = "not-json"
            payload = {"choices": [{"message": {"content": content}}]}
            import json

            return json.dumps(payload).encode("utf-8")

    def fake_urlopen(*args, **kwargs):
        if failure == "timeout":
            raise TimeoutError("simulated timeout")
        return FakeResponse()

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    response = client.post(
        "/api/insights",
        json={
            "resume_text": RESUME_BACKEND,
            "job_description": JOB_BACKEND,
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    insights = result["insights"]
    provider_status = result["provider_status"]
    warning = result["warning"]
    assert provider_status == expected_status
    if failure == "valid_json":
        assert warning is None
    else:
        assert warning
    assert insights["interview_questions"]
    assert set(insights) == {
        "strengths",
        "matching_skills",
        "missing_skills",
        "suggestions",
        "interview_questions",
    }


def test_corrupt_pdf_is_rejected(client):
    response = client.post(
        "/api/resumes/extract",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )
    assert response.status_code == 400
    assert "valid PDF" in response.json()["detail"]


def test_oversized_resume_is_rejected(client):
    response = client.post(
        "/api/resumes/extract",
        files={
            "file": (
                "oversized.pdf",
                b"x" * (MAX_UPLOAD_BYTES + 1),
                "application/pdf",
            )
        },
    )
    assert response.status_code == 413
    assert "8 MB" in response.json()["detail"]


def test_history_and_dashboard_use_saved_results(client):
    response = client.post(
        "/api/match",
        files={
            "file": (
                "candidate.docx",
                docx_bytes(RESUME_BACKEND),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"job_description": JOB_BACKEND},
    )
    assert response.status_code == 200, response.text
    record_id = response.json()["id"]
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["total_resumes_analyzed"] == 1
    history = client.get("/api/history")
    assert history.status_code == 200
    assert history.json()["items"][0]["id"] == record_id
    assert history.json()["items"][0]["v3_weights"] == response.json()["v3_weights"]
    assert "resume_text" not in history.json()["items"][0]


def test_extract_endpoint_returns_clean_text_and_skills(client):
    response = client.post(
        "/api/resumes/extract",
        files={
            "file": (
                "candidate.docx",
                docx_bytes(RESUME_BACKEND),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["character_count"] > 0
    assert "python" in response.json()["skills"]


def test_job_analysis_endpoint_extracts_skills(client):
    response = client.post("/api/jobs/analyze", json={"job_description": JOB_BACKEND})
    assert response.status_code == 200
    assert {"python", "fastapi"}.issubset(response.json()["skills"])
    assert response.json()["preprocessed_text"]


def test_rank_endpoint_returns_ordered_candidates(client):
    response = client.post(
        "/api/rank-benchmark?version=V3",
        json={"job_description": JOB_BACKEND},
    )
    assert response.status_code == 200, response.text
    candidates = response.json()["candidates"]
    scores = [item["score"] for item in candidates]
    assert len(candidates) == 12
    assert scores == sorted(scores, reverse=True)


def test_interview_question_and_evaluation_endpoints(client):
    response = client.post(
        "/api/interview-questions",
        json={"resume_text": RESUME_BACKEND, "job_description": JOB_BACKEND},
    )
    assert response.status_code == 200, response.text
    assert response.json()["interview_questions"]
    evaluation = client.get("/api/evaluation")
    assert evaluation.status_code == 200
    assert set(evaluation.json()["ranking_at_3"]) == {"V1", "V2", "V3"}


def test_invalid_login_is_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={"username": "tester", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_login_reports_missing_root_env_configuration(client, monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME")
    monkeypatch.delenv("ADMIN_PASSWORD_HASH")
    monkeypatch.delenv("TOKEN_SECRET")
    response = client.post(
        "/api/auth/login",
        json={"username": "tester", "password": "test-password"},
    )
    assert response.status_code == 503
    assert "project-root .env" in response.json()["detail"]


def test_protected_dashboard_rejects_missing_token(client):
    client.headers.pop("Authorization", None)
    response = client.get("/api/dashboard")
    assert response.status_code == 401


def test_prompt_versions_are_distinct():
    from backend.llm import SYSTEM_PROMPTS

    assert set(SYSTEM_PROMPTS) == {"V1", "V2", "V3"}
    assert len(set(SYSTEM_PROMPTS.values())) == 3
    assert "exactly" in SYSTEM_PROMPTS["V3"]
