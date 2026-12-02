import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import joblib
import numpy as np
from fastembed import TextEmbedding
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.text_pipeline import (
    clean_v1,
    extract_skills,
    preprocess_text,
    skill_overlap,
)


EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def embedding_model() -> TextEmbedding:
    cache_dir = os.getenv("MODEL_CACHE_DIR", str(ROOT / "models" / "cache"))
    return TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=cache_dir)


def embed_texts(texts: List[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, 0), dtype=float)
    vectors = list(embedding_model().embed(texts))
    return np.asarray(vectors, dtype=float)


def cosine_score(left: np.ndarray, right: np.ndarray) -> float:
    score = float(cosine_similarity(left.reshape(1, -1), right.reshape(1, -1))[0, 0])
    return float(np.clip(score, 0.0, 1.0))


def tfidf_score(resume_text: str, job_text: str, improved: bool = False) -> float:
    documents = [clean_v1(resume_text), clean_v1(job_text)]
    if improved:
        documents = [preprocess_text(resume_text), preprocess_text(job_text)]
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    else:
        vectorizer = TfidfVectorizer()
    try:
        matrix = vectorizer.fit_transform(documents)
    except ValueError:
        return 0.0
    return float(cosine_similarity(matrix[0], matrix[1])[0, 0])


def load_tfidf_vectorizer(version: str) -> TfidfVectorizer:
    model_dir = Path(os.getenv("MODEL_DIR", str(ROOT / "models")))
    artifact = model_dir / version.lower() / "tfidf_vectorizer.joblib"
    try:
        vectorizer = joblib.load(artifact)
    except (OSError, ValueError, EOFError) as exc:
        raise RuntimeError(
            "{} TF-IDF artifact is missing or unreadable; run python -m backend.evaluate.".format(
                version
            )
        ) from exc
    if not isinstance(vectorizer, TfidfVectorizer):
        raise RuntimeError("{} TF-IDF artifact has an invalid type.".format(version))
    return vectorizer


def fixed_tfidf_score(
    vectorizer: TfidfVectorizer,
    resume_text: str,
    job_text: str,
    improved: bool = False,
) -> float:
    documents = [resume_text, job_text]
    if improved:
        documents = [preprocess_text(text) for text in documents]
    matrix = vectorizer.transform(documents)
    return float(cosine_similarity(matrix[0], matrix[1])[0, 0])


def load_v3_weights() -> Dict[str, float]:
    model_dir = Path(os.getenv("MODEL_DIR", str(ROOT / "models")))
    config_path = model_dir / "v3" / "config.json"
    try:
        with config_path.open("r", encoding="utf-8") as handle:
            config = json.load(handle)
        weights = config["weights"]
        semantic, tfidf, skills = (
            float(weights["semantic"]),
            float(weights["tfidf"]),
            float(weights["skills"]),
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("The V3 model configuration is missing or invalid.") from exc
    if min(semantic, tfidf, skills) < 0 or not np.isclose(semantic + tfidf + skills, 1.0):
        raise RuntimeError("V3 model weights must be non-negative and sum to 1.")
    return {"semantic": semantic, "tfidf": tfidf, "skills": skills}


def score_versions(resume_text: str, job_text: str) -> Dict[str, object]:
    if not resume_text.strip() or not job_text.strip():
        raise ValueError("Resume text and job description must not be empty.")

    resume_clean = preprocess_text(resume_text)
    job_clean = preprocess_text(job_text)
    resume_skills = extract_skills(resume_text)
    job_skills = extract_skills(job_text)
    semantic = cosine_score(*embed_texts([resume_clean, job_clean]))
    baseline_tfidf = fixed_tfidf_score(
        load_tfidf_vectorizer("v1"), resume_text, job_text
    )
    improved_tfidf = fixed_tfidf_score(
        load_tfidf_vectorizer("v3"), resume_text, job_text, improved=True
    )
    skills_score = skill_overlap(resume_skills, job_skills)
    weights = load_v3_weights()
    v3_score = (
        weights["semantic"] * semantic
        + weights["tfidf"] * improved_tfidf
        + weights["skills"] * skills_score
    )
    matched = sorted(set(resume_skills) & set(job_skills))
    missing = sorted(set(job_skills) - set(resume_skills))
    return {
        "scores": {
            "V1": round(baseline_tfidf, 4),
            "V2": round(semantic, 4),
            "V3": round(float(np.clip(v3_score, 0.0, 1.0)), 4),
        },
        "semantic_cosine": round(semantic, 4),
        "matched_skills": matched,
        "missing_skills": missing,
        "resume_skills": resume_skills,
        "job_skills": job_skills,
        "v3_weights": weights,
    }


def rank_resumes(
    resumes: List[Dict[str, str]], job_text: str, version: str = "V3"
) -> List[Dict[str, object]]:
    if version not in {"V1", "V2", "V3"}:
        raise ValueError("Version must be V1, V2, or V3.")
    job_clean = preprocess_text(job_text)
    job_skills = extract_skills(job_text)
    resume_texts = [resume["profile"] for resume in resumes]
    v1_scores = None
    v3_tfidf_scores = None
    if version == "V1":
        vectorizer = load_tfidf_vectorizer("v1")
        matrix = vectorizer.transform(resume_texts + [job_text])
        v1_scores = cosine_similarity(matrix[:-1], matrix[-1]).ravel()
    if version == "V2" or version == "V3":
        semantic_vectors = embed_texts([preprocess_text(text) for text in resume_texts] + [job_clean])
        job_vector = semantic_vectors[-1]
        semantic_scores = [
            cosine_score(vector, job_vector) for vector in semantic_vectors[:-1]
        ]
    else:
        semantic_scores = [0.0] * len(resumes)
    if version == "V3":
        vectorizer = load_tfidf_vectorizer("v3")
        matrix = vectorizer.transform(
            [preprocess_text(text) for text in resume_texts + [job_text]]
        )
        v3_tfidf_scores = cosine_similarity(matrix[:-1], matrix[-1]).ravel()

    weights = load_v3_weights()
    ranked = []
    for index, resume in enumerate(resumes):
        if version == "V1":
            score = float(v1_scores[index])
        elif version == "V2":
            score = semantic_scores[index]
        else:
            score = (
                weights["semantic"] * semantic_scores[index]
                + weights["tfidf"] * float(v3_tfidf_scores[index])
                + weights["skills"]
                * skill_overlap(extract_skills(resume["profile"]), job_skills)
            )
        ranked.append(
            {
                "resume_id": resume.get("resume_id"),
                "name": resume.get("name", "Candidate"),
                "score": round(float(np.clip(score, 0.0, 1.0)), 4),
                "matched_skills": sorted(
                    set(extract_skills(resume["profile"])) & set(job_skills)
                ),
            }
        )
    return sorted(ranked, key=lambda item: item["score"], reverse=True)
