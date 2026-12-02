# ResumeMatch AI

ResumeMatch AI is a BCA 301 NLP project that compares resume text with a job description. It shows TF-IDF and pretrained embedding cosine similarities, a validation-tuned V3 ranking score, skill matches and gaps, and structured recommendations. Scores are relevance signals, not hiring decisions or probabilities.

## Requirements and verified environment

- Python 3.9.6; Node.js 26.13.1; npm 11.20.0.
- FastAPI, Pandas, NumPy, scikit-learn, FastEmbed, PyMuPDF and python-docx.
- React 19 and Vite 6.
- The first embedding request downloads the 90 MB ONNX version of `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, English). The model is not trained by this project.
- MongoDB is not required: this single-admin local prototype stores minimal analysis history in `data/history.json`.
- PDF extraction reads embedded text only. Scanned/image-only PDFs are not OCR-processed and are rejected when no readable text is found.

## Setup

From the project root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements.txt
cp .env.example .env
```

Set a local username, a PBKDF2 password hash, and a long random token secret in `.env`:

```bash
.venv/bin/python -c "from backend.security import hash_password; print(hash_password('choose-a-private-password'))"
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the outputs into `ADMIN_PASSWORD_HASH` and `TOKEN_SECRET`. Do not commit `.env`. The hash command example is a template; choose your own password.

Start the backend in one terminal:

```bash
.venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in another:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. If you change ports, set `FRONTEND_ORIGINS` in `.env` to the exact frontend origin and set `VITE_API_URL` in `frontend/.env` to the backend `/api` URL. Login uses the configured `ADMIN_USERNAME` and password.

## Dataset and evaluation

No dataset existed in the starting workspace. The included benchmark is explicitly **manually authored**, not a public dataset: 12 sample resumes, 6 job descriptions and 72 pairwise relevance labels (0–3), with written label notes. Jobs are split by ID into train (J01–J02), validation (J03–J04) and test (J05–J06). TF-IDF vocabularies use the candidate retrieval corpus and training-query text; V3 weights and score calibration use validation labels only.

A larger public dataset was identified for future work: [Hugging Face `nonameee12233/job-resume-matching`](https://huggingface.co/datasets/nonameee12233/job-resume-matching). Its README describes 9,544 resume rows, 1,167 job rows, and 122,560 positive compatibility records. It was not downloaded or used: its card says the compatibility scores are modeling signals, provides no negative pairs, leaves embedding provenance unspecified, and contains a license caveat. The measured report therefore uses only the manually labelled local benchmark.

Generate the separate V1/V2/V3 outputs and report:

```bash
.venv/bin/python -m backend.evaluate
```

The report includes Precision@3, Recall@3, MRR, NDCG@3, validation-fitted calibration MAE, and test-set Spearman correlation. See [the full report](reports/project_report.md) and [the generated comparison](reports/evaluation_comparison.json). Small manually written test data cannot support general hiring claims.

## Testing

```bash
.venv/bin/python -m pytest -q
cd frontend && npm run build
```

The API tests cover login, PDF/DOCX extraction, validation, matching, benchmark ranking, job analysis, history, evaluation, interview questions, and valid/invalid structured LLM responses. The observed test record is in [reports/testing_report.md](reports/testing_report.md).

## Optional Groq integration and privacy

Groq is disabled by default. Local structured recommendations keep resume text on the machine. To opt in, set `ENABLE_GROQ=true` and `GROQ_API_KEY` in `.env`. When enabled, the application sends the resume text (up to 12,000 characters) and job description (up to 8,000 characters) to Groq; configure this only with appropriate consent. Returned JSON is validated against a strict schema. Timeouts, malformed JSON and schema errors are surfaced in the response while a clearly labelled local fallback is used.

Prompt versions follow the matching iterations: V1 requests evidence-based JSON fields, V2 adds explicit array types and skill-evidence guidance, and V3 requests strict exact-key JSON with non-empty required arrays and anti-invention instructions. `/api/insights` accepts a `version` field (V1/V2/V3); normal resume matching uses V3.

History stores scores, skill lists, recommendations and a truncated job-description label, but not raw resume text or the full job description. The demo authentication is a single environment-configured administrator, not a multi-user identity system.

## API

All endpoints except `/api/health` and `/api/auth/login` require a bearer token from login.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Authenticate administrator |
| POST | `/api/resumes/extract` | Extract and preprocess PDF/DOCX |
| POST | `/api/jobs/analyze` | Validate and analyze a job description |
| POST | `/api/match` | Extract, compare, generate insights and save minimal history |
| POST | `/api/insights` | Generate validated structured insights |
| POST | `/api/interview-questions` | Return tailored interview questions |
| POST | `/api/rank-benchmark?version=V1\|V2\|V3` | Rank included benchmark resumes |
| GET | `/api/dashboard`, `/api/history`, `/api/history/{id}` | Actual saved-result dashboard and history |
| GET | `/api/evaluation` | Read generated model evaluation |

## Project layout

```text
backend/       FastAPI, extraction, security, matching, evaluation
data/          Manually written resume/job benchmark and relevance labels
frontend/      React UI and API integration
models/        Versioned config, TF-IDF artifacts, results, local model cache
notebooks/     Beginner-friendly BCA practical notebook
reports/       Evaluation, report, screenshots and test evidence
tests/         Backend end-to-end tests and a non-personal DOCX fixture
```
