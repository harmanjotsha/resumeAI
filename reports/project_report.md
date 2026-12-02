# ResumeMatch AI — BCA 301 Project Report

## 1. Introduction and objective

ResumeMatch AI is a local web application for comparing resume text with a job description. The project demonstrates NLP preprocessing, TF-IDF, pretrained text embeddings, cosine similarity, candidate ranking, structured JSON generation, and evaluation against labelled relevance pairs. Its objective is to support a human reviewer with evidence about textual alignment; it does not decide whether a candidate should be hired.

## 2. Problem statement

Manual resume screening is time-consuming and can make it hard to compare candidate experience consistently with a role description. A transparent text-matching pipeline can surface shared skills, likely gaps, relevant strengths, and questions for a human interviewer. Similarity alone cannot verify claims, measure job performance, or make a fair employment decision.

## 3. System architecture

```mermaid
flowchart LR
  Browser[React UI] -->|Bearer token, PDF/DOCX, job text| API[FastAPI]
  API --> Extract[PyMuPDF / python-docx]
  API --> Prep[NLP preprocessing and skill extraction]
  Prep --> V1[TF-IDF + cosine]
  Prep --> V2[MiniLM embeddings + cosine]
  V1 --> V3[V3 validation-tuned combination]
  V2 --> V3
  Prep --> Insights[Structured insights / optional Groq]
  V3 --> History[Local JSON metadata history]
  Eval[Labelled benchmark] --> Evaluate[Train / validation / test evaluation]
  Evaluate --> Artifacts[Versioned configs, vectorizers and reports]
  API --> Browser
```

The browser sends files to FastAPI. Text is extracted in memory and matched locally. History omits resume text and full job-description text. Groq is opt-in; enabling it sends resume/JD text to the provider.

## 4. Tools and libraries

| Layer | Tools |
|---|---|
| Frontend | React 19, JavaScript, HTML, CSS, Vite 6 |
| Backend | Python 3.9.6, FastAPI, Uvicorn |
| Data and features | Pandas, NumPy, scikit-learn |
| Resume extraction | PyMuPDF (PDF), python-docx (DOCX) |
| Embeddings | FastEmbed ONNX, `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions |
| Similarity | scikit-learn cosine similarity |
| Structured output | Optional Groq chat API; Pydantic schema validation; local fallback |
| Persistence | Local JSON for metadata-only history; no MongoDB needed |

The pretrained embedding model is downloaded on first use and cached under `models/cache/`. No LLM is trained from scratch.

## 5. Dataset description and source

No dataset or prior project files were present in the starting workspace. The evaluation uses the explicitly **manually authored local benchmark** in `data/`:

- 12 short sample candidate profiles and 6 role descriptions.
- 72 unique resume/job pairs, each labelled 0–3 and accompanied by a written rationale.
- 0 = not relevant; 1 = partially relevant/transferable; 2 = strong adjacent fit; 3 = direct role fit.
- Query split: train J01–J02; validation J03–J04; held-out test J05–J06. Splitting by job avoids putting the same query role in multiple splits.
- Labels are manually assigned rubric judgements, not public ground truth. These profiles are teaching examples, not real applicant records.

The public [Hugging Face Resume–Job Matching dataset](https://huggingface.co/datasets/nonameee12233/job-resume-matching) was identified as a future larger-scale source. Its repository card describes 9,544 resume records, 1,167 jobs and 122,560 positive compatibility records. It was not downloaded or used in these results: the card describes labels/scores as modeling signals, has no negative pairs, does not identify the embedding model that produced stored vectors, and includes a license caveat asking maintainers to update the dataset license before publishing. The current report does not imply results on that public dataset.

## 6. Preprocessing and features

1. Accept `.pdf` and `.docx` only; reject corrupt files, empty extracted text, files over 8 MB, and job descriptions shorter than 30 characters. PDF extraction reads embedded text only; scanned/image-only PDFs are not OCR-processed.
2. Extract PDF text with PyMuPDF and DOCX paragraphs/tables with python-docx.
3. V1 collapses whitespace but otherwise retains the baseline text.
4. V2/V3 lowercase text, remove email addresses and URLs, normalize punctuation, remove English stop words and one-character tokens, and extract skills from a fixed, documented vocabulary with aliases such as “scikit learn” → “scikit-learn”. The vocabulary includes Node.js, Express.js, MongoDB, JWT, and responsive web design; wording such as “responsive web layouts,” “responsive interfaces,” and “responsive applications” maps to the responsive-design skill.
5. Skill features are explicit overlap between resume skills and skills found in the JD. No education, years-of-experience, or protected-trait classifier is claimed.
6. TF-IDF vocabulary is fit on all candidate documents (the retrieval corpus) plus training-query job descriptions only. Test labels are never used for fit or tuning.

## 7. Text extraction, embeddings, and cosine similarity

V2/V3 use the pretrained English `sentence-transformers/all-MiniLM-L6-v2` ONNX model through FastEmbed. The model returns 384-dimensional dense vectors and truncates long input to its supported 256-token limit. Cosine similarity is:

`cosine(A, B) = (A · B) / (||A|| × ||B||)`

The app clamps the display score to [0, 1] and shows it as a percentage for readability. It remains a similarity signal, not a probability, classification accuracy, or guarantee of candidate quality. Separate `V1`, `V2`, and `V3` result values are shown.

## 8. Structured prompt engineering

Three prompt iterations mirror the model versions. V1 asks for the five basic JSON fields using evidence from the supplied text. V2 specifies string-array field types and distinguishes direct skill evidence from transferable experience. V3 requires exactly the five fields, non-empty strengths/suggestions/questions, JSON-only output, and no added fields. The V3 prompt also prohibits invented qualifications and protected-trait inference. Each response is parsed and validated with a strict Pydantic schema; timeout, provider, parsing, and schema failures are identified and produce a clearly labelled local fallback.

Groq was not enabled during this evaluation. Therefore **actual Groq JSON parsing, required-field reliability, and successful-response rates are not measured** in the evaluation report. In a separate live smoke check on 2026-12-02, the configured model `llama-3.3-70b-versatile` returned HTTP 403 to a synthetic request; the provider response did not expose safe structured fields sufficient to determine whether key/account authorization or another provider permission caused it. No live success is claimed. The report separately records local fallback schema validation, and automated tests simulate valid JSON, malformed JSON, missing fields, and a timeout. Simulations are not represented as real LLM calls.

## 9. V1, V2, and V3 pipelines

| Version | Pipeline and structured prompt |
|---|---|
| V1 — baseline | Raw-ish extracted text → training-fitted unigram TF-IDF → cosine similarity. Basic evidence-based five-field JSON prompt. |
| V2 — improved | Cleaned text → pretrained MiniLM embeddings → cosine similarity; skills are separately extracted for the explanation. Prompt adds explicit array types and evidence/transferable-skill instructions. |
| V3 — optimized | Weighted semantic cosine + improved unigram/bigram TF-IDF cosine + required-skill overlap. Weights are searched on a 0.1 grid using validation NDCG@3 only. Final weights: semantic 0.2, TF-IDF 0.6, skills 0.2. Prompt requires strict JSON keys/types and anti-invention instructions. |

V1/V3 TF-IDF vectorizers and versioned evaluation results are saved separately under `models/v1/`, `models/v2/`, and `models/v3/`. V3 is not assumed to outperform earlier versions.

## 10. Evaluation design and actual results

The same six queries, candidate corpus, relevance labels, and job-based train/validation/test split are used for each version. The final test has two job queries and 24 labelled candidate/job pairs; it is deliberately described as a small educational benchmark, not a reliable estimate of hiring performance.

| Version | Precision@3 | Recall@3 | MRR | NDCG@3 | Test calibrated MAE ↓ | Test Spearman |
|---|---:|---:|---:|---:|---:|---:|
| V1 | 0.833 | 1.000 | 1.000 | 1.000 | 0.095 | 0.877 |
| V2 | 0.500 | 0.667 | 1.000 | 0.865 | 0.135 | 0.754 |
| V3 | 0.667 | 0.833 | 1.000 | 0.939 | 0.092 | 0.907 |

Precision@3 treats relevance grades 2–3 as relevant. Recall@3 is the share of all such candidates retrieved in the top three. MRR is the reciprocal rank of the first relevant candidate. NDCG@3 uses all four relevance grades. These are averages across the two held-out job queries.

For calibration analysis, a separate linear mapping from similarity score to relevance/3 was fit on the 24 validation pairs, then evaluated on the 24 test pairs. The resulting MAE is not accuracy and is not a probability calibration guarantee. Test Spearman is rank correlation between raw similarity and the manually assigned relevance grade.

**Trade-off:** V1 has the highest test NDCG@3 and recall@3 in this small benchmark. V3 has lower test MAE and higher Spearman than V1 here, but lower precision@3, recall@3, and NDCG@3. V3 improves over V2 on these test aggregates, but cannot be claimed better than V1 overall. Two validation queries make weight selection fragile.

## 11. Retrieval/ranking relevance

The report calculates Precision@3, Recall@3, MRR, and NDCG@3 for train, validation, and test. Labels are graded pair judgements; no unsupported classification accuracy, precision/recall/F1 classification score, or threshold claim is presented. Ranking is tested both offline on the benchmark and through `/api/rank-benchmark`.

## 12. Cosine similarity calibration

Raw V1/V2 cosine and V3 combined relevance score are compared with test labels. Validation-fitted score-to-label regression, test MAE, and Spearman correlation are reported. This describes alignment on the small manually labelled set only. The percentage shown in the UI is **not** a probability of job success.

## 13. Structured-output reliability

Two held-out benchmark examples are evaluated with each of the three prompt versions. All six local fallback objects passed Pydantic required-field validation (6/6; 100%). Actual Groq response rates are `null`/“not run”, not zero-score estimates, because no provider calls were made. Tests separately simulate timeout, invalid JSON, missing fields, and valid JSON schema compliance. If Groq is enabled, evaluation records JSON parsing, required-field validation, and successful structured response rates by prompt version.

## 14. Testing and debugging evidence

Latest backend verification (2026-12-02): **22 passed, 0 failed** via `python -m pytest -q`; six non-blocking dependency warnings were reported. React production build: **passed** with Vite 6.4.1. Browser integration: the current audit completed an isolated login, dashboard, DOCX upload, matching, results, history, and evaluation journey using test-only credentials. Detailed input/expected/actual/pass records and verification limitations are in [testing_report.md](testing_report.md).

Debugging evidence:

1. **CSV parser failure:** first evaluation failed because commas in unquoted `label_note` text created extra CSV columns. Quoted affected notes, reloaded all 72 pairs, verified no duplicate pairs, and reran all three evaluations successfully.
2. **Port conflicts:** ports 8000/5173 were already serving another project; the first health check reached a different API and returned 404. Did not stop or modify those servers. Started this project on 8011/5188 and verified both health endpoints and browser-to-API requests.
3. **CORS mismatch during integration:** the browser origin was 5188 while the API initially allowed 5174. Updated runtime `FRONTEND_ORIGINS` to the exact active origin, restarted only this project’s API, and verified login and matching from the browser.

Non-blocking warnings observed: PyMuPDF SWIG deprecation notices and urllib3’s LibreSSL compatibility warning on this machine. The pretrained model download, extraction, tests, and live matching all completed successfully.

## 15. Screenshots

Login:

![Login page](screenshots/login.png)

Dashboard with the actual browser-test result:

![Dashboard](screenshots/dashboard.png)

Resume upload and job-description form:

![Resume upload form](screenshots/resume-upload.png)

AI matching results from the uploaded DOCX and pasted job description:

![AI matching results](screenshots/ai-results.png)

## 16. Conclusion and future scope

The delivered prototype performs local PDF/DOCX extraction, job-description processing, three cosine-based matching iterations, explicit skill-gap reporting, structured recommendations, login, dashboard, ranking, history, evaluation and browser integration. The measured results show pipeline trade-offs rather than a universal winner. Future work could validate on a larger documented dataset with reliable negative pairs and independently reviewed labels, evaluate subgroup fairness only with appropriate consent/data, improve long-document chunking, and enable Groq only with clear data-processing consent.
