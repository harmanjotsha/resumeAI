# BCA 301 Requirement Audit

Status definitions: **PASS** = implemented and verified; **NOT VERIFIED** = requires an external credential/provider or evidence not available in this run; **FAIL** = known unmet requirement.

| Requirement | Status | Evidence / qualification |
|---|---|---|
| Upload resume and provide a job description | PASS | React form and `/api/match` verified with a DOCX browser upload. |
| Extract and clean PDF/DOCX resume text | PASS — text-based files | PyMuPDF and python-docx; text PDF and DOCX are verified. Scanned/image-only PDFs have no OCR support and are rejected when no text layer is present. |
| Process job description text | PASS | `/api/jobs/analyze` plus preprocessing; endpoint test passes. |
| Text embeddings using a practical pretrained model | PASS | FastEmbed ONNX `sentence-transformers/all-MiniLM-L6-v2`, 384-dimensional vectors tested on Python 3.9.6. |
| Calculate cosine similarity | PASS | V1/V2 and final scores generated; exact score interpretation is documented. |
| V1 TF-IDF baseline | PASS | Separate config, fitted vectorizer, result CSV and evaluation JSON under `models/v1/`. |
| V2 improved preprocessing, skills, embeddings and prompt | PASS | Separate config/results; evidence-guided V2 JSON prompt; output tested. |
| V3 optimized matching and structured prompt | PASS | Validation-only weight grid; separate config/artifacts/results; strict V3 schema prompt. |
| Same dataset and split for comparisons; test data not used for tuning | PASS | Job-based train/validation/test IDs; V3 tuned on validation NDCG@3 only. |
| Retrieval/ranking evaluation | PASS | Precision@3, Recall@3, MRR and NDCG@3 calculated and saved for all versions. |
| Cosine similarity calibration analysis | PASS | Validation-fit score-to-grade mapping, test MAE and Spearman correlation. Values are not labelled as accuracy/probability. |
| Structured JSON output and field validation | PASS | Strict Pydantic schema; valid/malformed/missing-field/timeout paths tested with simulations. |
| Actual Groq API response and reliability rates | FAIL — live call rejected | Synthetic requests using the locally configured key/model returned HTTP 403 both with and without JSON response mode. Provider error details were withheld; safe error fields did not identify whether key/account or model permissions caused it. No successful live response is claimed; local fallback remains tested. |
| Matching skills, gaps, strengths, suggestions and interview questions | PASS | Returned and displayed from real extracted text; local structured fallback explicitly labelled. |
| Login and protected application APIs | PASS | PBKDF2 password hash, signed expiring bearer token, environment-only credentials; correct/incorrect/missing-token tests pass. |
| Dashboard counts, average and recent history | PASS | Derived from actual saved matching results; browser verified. |
| History page and prior result viewing | PASS | Browser verified; persisted records omit raw resume and full JD. |
| Evaluation/comparison page | PASS | Browser verified with actual generated report and V1/V2/V3 metrics. |
| API endpoints for extraction, job analysis, matching, insights, interviews, history, ranking and evaluation | PASS | Registered in OpenAPI and covered by API tests. |
| Invalid/empty inputs and file-size checks | PASS | Unsupported type, corrupt/empty/textless PDF, empty JD, missing fields, and >8 MB upload rejected with explicit HTTP errors. |
| Five or more completed end-to-end cases | PASS | Current run: 22 automated tests passed; 30 additional API smoke checks passed; authenticated browser journey passed using a test-only account. |
| Project report and beginner-friendly practical notebook | PASS | `reports/project_report.md`; all seven notebook code cells executed. |
| Debugging evidence | PASS | CSV quoting issue and local port/CORS integration issues documented with resolutions. |
| Required screenshots | PASS | Login, dashboard, upload form and AI results saved under `reports/screenshots/`. |
| Identify and cite a suitable public dataset if no local dataset exists | PASS | The Hugging Face Resume–Job Matching source is documented with its repository URL and described size. |
| Evaluate on a genuine public dataset | NOT VERIFIED | The identified repository was not downloaded or evaluated: its card leaves embedding/label provenance unclear and contains a license caveat. Current reported metrics use only the disclosed manual benchmark. |
| MongoDB, authentication/history persistence | PASS | MongoDB was not needed for this single-admin local prototype; history uses a local JSON file and is created on first result. |
| Python/Node compatibility | PASS | Verified Python 3.9.6 and Node 26.13.1; dependencies are pinned and builds/tests pass. |

## Measured result summary

Test-set NDCG@3: V1 **1.000**, V2 **0.865**, V3 **0.939**. V1 had higher test Precision@3/Recall@3 than V3 in this small benchmark; V3 had lower calibrated MAE and higher Spearman than V1. Only two test job queries are available, so no broad generalization claim is justified.
