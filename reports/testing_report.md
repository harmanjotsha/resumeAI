# ResumeMatch AI — Testing Record

## Complete verification run — 2026-12-02

- Backend suite: `./.venv/bin/python -m pytest -q` — **22 passed, 0 failed**; six non-blocking dependency warnings (PyMuPDF SWIG deprecations and urllib3/LibreSSL compatibility).
- Additional isolated API verification: **30/30 checks passed** for health, test-admin login, password hash checks, wrong/missing/bad-signature/expired tokens, CORS preflight, missing/invalid/empty/oversized inputs, text PDF and DOCX extraction, job analysis, matching, history/detail/dashboard, V1/V2/V3 insights and ranking, interview questions, and evaluation. Used a temporary history file and Groq disabled.
- Extraction edge cases: a generated image-only PDF with no text layer returned HTTP 400 (“No readable text”). The project requirements do not request OCR; scanned PDFs are unsupported and are now documented as such in the README.
- Browser E2E: using a temporary test-only admin account and the demo DOCX fixture, login success/invalid-login feedback, empty dashboard, analysis upload, visible V1/V2/V3 scores, matched/missing skill panels, structured insights, recommendations, questions, saved history, reopening history results with persisted V3 weights, evaluation page, empty-upload/short-JD validation, and sign-out all passed. The configured production admin password was not available or used.
- Browser issue fixed during this audit: result score cards omitted explicit V1/V2/V3 labels, and saved history omitted the V3 weights shown on result pages. Added version labels, persisted the weights with history, and added a regression assertion.
- Frontend production build: `cd frontend && npm run build` — **passed** with Vite 6.4.1.
- Live Groq: synthetic requests using the locally configured credential and model `llama-3.3-70b-versatile` returned **HTTP 403** with and without JSON response mode; the project's `generate_insights` path returned `local_fallback_after_groq_error`. Provider error details were withheld and did not provide structured fields that identify the exact authorization/model-access cause. No successful live response is claimed. Mocked provider error/success paths and the local fallback remain covered by tests.
- Dataset integrity: 12 resumes, 6 jobs, 72 labels; no missing cells, duplicate IDs/pairs, unknown label IDs, or invalid relevance grades; all 72 resume/job pairs are present. Evaluation artifacts were inspected, not regenerated.
- Evaluation remains a small manually labelled benchmark with two held-out job queries. Classification Accuracy/F1/ROC-AUC/confusion matrix are not reported because the project evaluates graded relevance rankings and has no classification threshold.
- Git/security preparation: the existing root repository's previously approved index contains 45 explicit project files; staged-content scanning covered all 45 files plus extracted DOCX text and model vocabularies, with no high-confidence credential or direct-contact-PII findings. Four test-only dummy credential literals were classified as test fixtures. `.env.example` credential fields are blank; actual root/backend environment files contain configured sensitive settings and are excluded by verified ignore rules. Screenshots, history, environments, caches, and build output are not staged. Fixes and updated audit documentation from this run remain unstaged; no commit or push was made.

## Current verification run — 2026-12-01

### Full Stack skill-taxonomy follow-up

- The saved history contains the reported Full Stack Developer analysis: V1 0.7408 (74%), V2 0.7048 (70%), V3 0.7439 (74%); matched skills were CSS, Git, HTML, JavaScript, React, and REST API; missing skills were empty; provider status was `local_fallback_after_groq_error`. This corroborates the reported UI result. The saved history keeps only a 72-character job-title/description prefix, not the complete original job description.
- Local extraction of the provided PDF succeeded with 3,154 characters. The extracted text contains Node.js, Express.js, MongoDB, and JWT. It also contains responsive web layouts, responsive interfaces, and responsive applications, which are evidence for the job’s “responsive web design” requirement. Resume text was not added to this report.
- Root cause: `SKILLS` did not contain Node.js, Express.js, MongoDB, JWT, or responsive web design. Thus those terms were omitted from both extracted skill sets before `missing_skills = job_skills - resume_skills` ran. This was a **skill-taxonomy coverage bug**, not a PDF extraction failure or a set-comparison failure.
- Added canonical skills and conservative wording aliases for the observed resume terminology. No model fitting, V1/V2/V3 artifacts, or evaluation reports were changed.
- Re-ran the PDF through the matching API with a job description made from the title and required skills supplied by the user. Because the complete original job description is not retained, this rerun is not claimed to be an exact reproduction of the original UI scores.
- Actual rerun: HTTP 200; V1 0.6114, V2 0.6274, V3 0.6383 (63.8% displayed); matched CSS, Express.js, Git, HTML, JavaScript, JWT, MongoDB, Node.js, React, responsive web design, REST API; missing skills empty; local structured fallback returned schema-valid insights.
- Added a regression test that verifies these five required skills match and an absent Docker requirement is reported missing. The updated backend suite passed 22 tests.
- Screenshot evidence for the reported original result is **not available** in the shared browser/session. Existing `screenshots/ai-results.png` predates the saved result, so it is not presented as evidence of this workflow. The shared browser currently has no authenticated token.

### Service and browser checks

- React frontend `http://127.0.0.1:5188/`: HTTP 200.
- FastAPI health endpoint `http://127.0.0.1:8002/api/health`: HTTP 200.
- The shared browser tab was **not authenticated** during this run: the login form was visible and `resumematch-token` was absent. The user had reported signing in, but this browser instance did not show that session. Therefore the authenticated browser workflow below is not claimed as completed.
- Actual browser UI checks: blank username/password were blocked by native required-field validation; synthetic invalid credentials showed “Incorrect username or password.”; browser requests to `/api/dashboard` and `/api/history` without a token returned HTTP 401.
- Fresh screenshots captured from this run: `screenshots/login-live-2026-12-01.png`, `screenshots/ui-empty-login-live-2026-12-01.png`, and `screenshots/ui-invalid-login-live-2026-12-01.png`. `screenshots/ui-login-current-2026-12-01.png` records the interim login screen. These do not show authenticated pages.
- Existing `screenshots/dashboard.png`, `screenshots/resume-upload.png`, and `screenshots/ai-results.png` are older evidence and were not recaptured. Fresh authenticated screenshots for dashboard, upload, extraction, results, insights, and history could not be captured because no authenticated session was available.

### Isolated authenticated API smoke checks (not browser UI tests)

The following checks used FastAPI `TestClient`, a test-only administrator, Groq disabled, and a temporary history file. They did not change `data/history.json` and do not prove the actual browser session works.

| Input | Actual response |
|---|---|
| `tests/fixtures/demo_backend_resume.docx` to `/api/resumes/extract` | HTTP 200; 274 extracted characters; skills included Python, FastAPI, Django, Docker, Git, PostgreSQL, pytest, and REST API. |
| Synthetic Software Developer JD: “We are hiring a Software Developer to build Python backend services and REST APIs with FastAPI or Django, SQL databases, automated testing, Git, and Docker. Cloud deployment experience is a plus.” to `/api/jobs/analyze` | HTTP 200; detected Django, Docker, FastAPI, Git, Python, REST API, and SQL. |
| `tests/fixtures/demo_backend_resume.docx` + the Software Developer JD above | HTTP 200; V1 0.4239, V2 0.8246, V3 0.4935 (49.4% displayed); matched Django, Docker, FastAPI, Git, Python, REST API; SQL missing. Local fallback supplied two suggestions and three interview questions. |
| PDF text “Junior software developer with Python, SQL, REST API development, and unit testing experience.” + JD “Seeking a Software Developer to build Python APIs using FastAPI, PostgreSQL, Docker, Git, automated testing, and cloud deployments. Candidates should collaborate across product teams.” | HTTP 200; V1 0.2948, V2 0.5337, V3 0.3164 (31.6%); Python matched; Docker, FastAPI, Git, PostgreSQL missing; local fallback supplied two suggestions and two questions. |
| DOCX text “Frontend developer experienced with React, JavaScript, HTML, CSS, responsive design, and browser testing.” + JD “Hiring a React Frontend Developer to build accessible interfaces with JavaScript, React, HTML and CSS, integrate REST APIs, test browser behavior, and use Git.” | HTTP 200; V1 0.6711, V2 0.6727, V3 0.6098 (61.0%); CSS, HTML, JavaScript, React matched; Git and REST API missing; local fallback supplied two suggestions and three questions. |
| Unsupported `resume.txt` + non-empty JD | HTTP 400; “Upload a PDF or DOCX resume.” |
| Valid DOCX + whitespace-only JD | HTTP 400; job description minimum-length validation message. |
| V3 benchmark ranking for the backend JD | HTTP 200; 12 candidates, scores descending. Top three: R01 0.4849, R07 0.3693, R09 0.2492. |
| Dashboard/history after three isolated matches | Both HTTP 200; dashboard reported 3 resumes, 3 job descriptions, average score 0.4732; history returned 3 records, all marked `local_fallback`. This was temporary test data, not saved application history. |
| Test-only Admin login / dashboard without token | Login HTTP 200; unauthenticated dashboard HTTP 401. This does not verify the configured production Admin credentials. |

### Five requested UI cases

The status below is specifically for the **UI**. API equivalents were exercised separately above, but are not represented as browser UI passes.

| ID | Actual UI input | Expected result | Actual observed result | UI status |
|---|---|---|---|---|
| UI-01 | User-reported Full Stack Developer UI run with the provided PDF and job requirements | Extract, score, show skills/gaps/recommendations, and save history | User reported V1 74%, V2 70%, V3 74%, six known matched skills, zero missing, and local fallback. Saved history corroborates the scores, skill list, empty gaps, and fallback status. The original complete JD and a contemporaneous screenshot are unavailable. | PASS — history corroborated; screenshot NOT VERIFIED |
| UI-02 | Filename `resume.txt`, text payload `not a resume`, and non-empty Software Developer JD | Show a clear unsupported-file error | Not submitted in the UI; upload page was inaccessible while logged out. API equivalent returned HTTP 400. | NOT VERIFIED |
| UI-03 | Fixture DOCX + job description consisting of three spaces | Show empty/too-short JD validation | Not submitted in the UI; upload page was inaccessible while logged out. API equivalent returned HTTP 400. | NOT VERIFIED |
| UI-04 | PDF text “Junior software developer with Python, SQL, REST API development, and unit testing experience.” + partial backend JD quoted above | Show partial score, matching Python, and missing requirements | Not submitted in the UI. API equivalent returned HTTP 200 with V3 0.3164, Python matched, and four missing skills. | NOT VERIFIED |
| UI-05 | DOCX text “Frontend developer experienced with React, JavaScript, HTML, CSS, responsive design, and browser testing.” + Frontend JD quoted above; inspect benchmark ranking | Show a second match and correctly ordered benchmark results | Not submitted in the UI. API equivalents returned HTTP 200; the 12-item benchmark ranking was descending. | NOT VERIFIED |

### Automated tests and Groq

- The shared API-test fixture now sets `ENABLE_GROQ=false` before importing the application, so routine tests do not make a live provider request. Provider behavior remains covered with mocked Groq responses.
- Final run: `./.venv/bin/python -m pytest -q` — **22 passed, 0 failed**, with 6 non-blocking dependency warnings.
- Frontend production build: `cd frontend && npm run build` — **passed** with Vite 6.4.1.
- Final service checks: frontend `http://127.0.0.1:5188/` — HTTP 200; backend `http://127.0.0.1:8002/api/health` — HTTP 200.
- Groq live API is **not working in the verified environment**: previous synthetic requests returned HTTP 403. No Groq request was made for this run. Local fallback was exercised and returned validated structured insights in all three isolated matches.
- Evaluation artifacts `evaluation_comparison.json`, `evaluation_comparison.csv`, and `all_version_predictions.csv` retained their pre-test SHA-256 hashes; V1/V2/V3 evaluation outputs were not regenerated.

### Secret and submission checks

- Root `.env` and the unused `backend/.env` both exist with mode 0600. The backend loads the project-root `.env`; no secret values were read into this report.
- `.gitignore` contains the `.env` rule and excludes screenshot PNG/JPG files. Screenshots are saved locally but are currently ignored by that rule.
- The workspace has no `.git` directory. Consequently, branch/status, tracked-file state, and Git history (including any previously committed secrets) could not be checked. The project is not yet verified as ready to upload. No repository was initialized and nothing was pushed.

## Previously recorded results (historical)

The entries below were present before the current verification run; they are retained as historical evidence and were not repeated as UI tests here.

The earlier record used Python 3.9.6 in the project virtual environment and reported `python -m pytest -q`: **20 passed, 0 failed**. Earlier browser checks were recorded against the local React app and FastAPI server.

| # | Input | Expected | Actual | Result |
|---|---|---|---|---|
| 1 | `tests/fixtures/demo_backend_resume.docx` + Python/FastAPI backend JD | Extract text; return V1/V2/V3 scores and shared skills | HTTP 200; live UI showed V1 39%, V2 80%, V3 46%; 6 shared skills; structured fallback returned | PASS |
| 2 | PDF with Python/SQL analyst text + backend JD | Partial overlap; Python shared and FastAPI gap | HTTP 200; Python matched; FastAPI missing | PASS |
| 3 | React/HTML/CSS resume + AWS/Kubernetes operations JD | No shared skills and a valid bounded score | HTTP 200; no matching skills; missing skills returned; score stayed within 0–100 | PASS |
| 4 | `.txt` upload | Reject unsupported format | HTTP 400, “Upload a PDF or DOCX resume.” | PASS |
| 5 | Valid DOCX + whitespace-only JD | Reject empty job text before matching | HTTP 400, minimum non-whitespace length message | PASS |
| 6 | Corrupt bytes named `.pdf` | Reject invalid PDF | HTTP 400, invalid-PDF message | PASS |
| 7 | PDF payload larger than 8 MB | Reject before extraction | HTTP 413, 8 MB limit message | PASS |
| 8 | Groq timeout simulated in `/api/insights` | Return explicit fallback warning and valid schema | HTTP 200; `local_fallback_after_groq_error`; warning present; required fields validated | PASS |
| 9 | Groq message content `not-json` simulated | Reject malformed provider JSON and use validated fallback | HTTP 200; `local_fallback_invalid_json`; warning present; required fields validated | PASS |
| 10 | Groq response envelope `not-json` simulated | Reject malformed provider response and use validated fallback | HTTP 200; `local_fallback_invalid_json`; warning present; required fields validated | PASS |
| 11 | Provider JSON missing required fields simulated | Reject schema and use fallback | HTTP 200; `local_fallback_invalid_schema`; warning present; required fields validated | PASS |
| 12 | Valid Groq-style JSON simulated | Parse and validate required fields | HTTP 200; `groq_validated`; returned all five required fields | PASS |
| 13 | Valid DOCX sent to `/api/resumes/extract` | Return non-empty extracted/preprocessed text and skills | HTTP 200; character count positive; Python detected | PASS |
| 14 | Valid backend JD sent to `/api/jobs/analyze` | Return cleaned text and role skills | HTTP 200; non-empty normalized text; Python and FastAPI detected | PASS |
| 15 | V3 benchmark ranking request | Rank all 12 candidates in non-increasing score order | HTTP 200; 12 candidates sorted by score | PASS |
| 16 | Interview-question endpoint and evaluation endpoint | Return questions and V1/V2/V3 comparison | HTTP 200 for both; question list non-empty; all versions present | PASS |
| 17 | Save a matching result, request dashboard/history | Counts reflect saved result; raw resume is absent from history | Dashboard count 1; history record found by ID; no `resume_text` field | PASS |
| 18 | Incorrect administrator password | Reject authentication | HTTP 401 | PASS |
| 19 | Protected dashboard request without token | Reject unauthenticated access | HTTP 401 | PASS |
| 20 | Inspect V1/V2/V3 prompt definitions | Ensure three distinct prompt iterations | Three unique prompt templates; strict V3 constraints present | PASS |

## Frontend integration observations

- Login accepted the configured test administrator and loaded actual dashboard data.
- The upload form accepted the real DOCX fixture and posted to FastAPI.
- The results page showed model scores, skill overlap/gap, fallback notice, recommendations and questions.
- History displayed the saved matching metadata; evaluation displayed generated test metrics.
- Screenshots: `screenshots/login.png`, `screenshots/dashboard.png`, `screenshots/resume-upload.png`, `screenshots/ai-results.png`.

## Scope and limitations

The Groq cases above are mocked integration tests of response handling, not live LLM measurements. Groq was disabled; actual provider JSON parse/schema reliability remains not verified. The ranking dataset has only two held-out job queries. See `evaluation_comparison.json` for actual numerical metrics and split details.
