import json
import os
from itertools import product
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import numpy as np
import pandas as pd
import joblib
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LinearRegression
from sklearn.metrics.pairwise import cosine_similarity

from backend.llm import StructuredInsights, generate_insights
from backend.matcher import EMBEDDING_MODEL, embed_texts
from backend.text_pipeline import extract_skills, preprocess_text, skill_overlap


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
MODEL_DIR = Path(os.getenv("MODEL_DIR", str(ROOT / "models")))
REPORT_DIR = Path(os.getenv("REPORT_DIR", str(ROOT / "reports")))
K = 3


def ndcg_at_k(relevance: Iterable[int], order: Iterable[int], k: int) -> float:
    labels = list(relevance)
    ranked = [labels[index] for index in list(order)[:k]]
    ideal = sorted(labels, reverse=True)[:k]

    def dcg(values: List[int]) -> float:
        return sum((2 ** value - 1) / np.log2(position + 2) for position, value in enumerate(values))

    ideal_dcg = dcg(ideal)
    return dcg(ranked) / ideal_dcg if ideal_dcg else 0.0


def ranking_metrics(labels: List[int], scores: List[float], k: int = K) -> Dict[str, float]:
    order = sorted(range(len(scores)), key=lambda index: (-scores[index], index))
    relevant = {index for index, value in enumerate(labels) if value >= 2}
    top = order[:k]
    retrieved = [index for index in top if index in relevant]
    reciprocal_rank = next(
        (1.0 / (position + 1) for position, index in enumerate(order) if index in relevant),
        0.0,
    )
    return {
        "precision_at_3": len(retrieved) / float(k),
        "recall_at_3": len(retrieved) / float(len(relevant)) if relevant else 0.0,
        "mrr": reciprocal_rank,
        "ndcg_at_3": ndcg_at_k(labels, order, k),
    }


def _weight_candidates() -> List[Dict[str, float]]:
    weights = []
    for semantic, tfidf, skills in product(range(11), repeat=3):
        if semantic + tfidf + skills == 10:
            weights.append(
                {
                    "semantic": semantic / 10.0,
                    "tfidf": tfidf / 10.0,
                    "skills": skills / 10.0,
                }
            )
    return weights


def _score_v3(
    semantic: np.ndarray,
    tfidf: np.ndarray,
    skills: np.ndarray,
    weights: Dict[str, float],
) -> np.ndarray:
    return (
        weights["semantic"] * semantic
        + weights["tfidf"] * tfidf
        + weights["skills"] * skills
    )


def _mean_ndcg(
    labels: pd.DataFrame,
    scores: np.ndarray,
    job_ids: List[str],
) -> float:
    values = []
    for job_id in job_ids:
        rows = labels[labels["job_id"] == job_id].sort_values("resume_id")
        resume_ids = rows["resume_id"].tolist()
        positions = [labels.attrs["resume_position"][resume_id] for resume_id in resume_ids]
        query_scores = scores[positions, labels.attrs["job_position"][job_id]]
        values.append(ndcg_at_k(rows["relevance"].astype(int).tolist(),
                                sorted(range(len(query_scores)), key=lambda i: (-query_scores[i], i)), K))
    return float(np.mean(values)) if values else 0.0


def run_evaluation() -> Dict[str, object]:
    resumes = pd.read_csv(DATA_DIR / "resumes.csv").fillna("")
    jobs = pd.read_csv(DATA_DIR / "job_descriptions.csv").fillna("")
    labels = pd.read_csv(DATA_DIR / "relevance_labels.csv").fillna("")
    if resumes["resume_id"].duplicated().any() or jobs["job_id"].duplicated().any():
        raise ValueError("Dataset identifiers must be unique.")
    if len(labels) != len(resumes) * len(jobs):
        raise ValueError("The relevance file must contain one label per resume/job pair.")
    if labels[["job_id", "resume_id"]].duplicated().any():
        raise ValueError("The relevance file contains duplicate pairs.")
    if not labels["relevance"].isin([0, 1, 2, 3]).all():
        raise ValueError("Relevance grades must be integers from 0 to 3.")
    if set(labels["job_id"]) != set(jobs["job_id"]) or set(labels["resume_id"]) != set(resumes["resume_id"]):
        raise ValueError("The relevance file references unknown resume or job IDs.")
    split_by_job = jobs.set_index("job_id")["split"].to_dict()
    labels["split"] = labels["job_id"].map(split_by_job)
    if set(labels["split"]) != {"train", "validation", "test"}:
        raise ValueError("Train, validation, and test splits must all be represented.")

    resume_ids = resumes["resume_id"].tolist()
    job_ids = jobs["job_id"].tolist()
    resume_position = {item: index for index, item in enumerate(resume_ids)}
    job_position = {item: index for index, item in enumerate(job_ids)}
    labels.attrs["resume_position"] = resume_position
    labels.attrs["job_position"] = job_position
    profile_by_id = resumes.set_index("resume_id")["profile"].to_dict()
    job_by_id = jobs.set_index("job_id")["description"].to_dict()

    train_job_ids = jobs[jobs["split"] == "train"]["job_id"].tolist()
    validation_job_ids = jobs[jobs["split"] == "validation"]["job_id"].tolist()
    test_job_ids = jobs[jobs["split"] == "test"]["job_id"].tolist()

    v1_vectorizer = TfidfVectorizer()
    v1_fit_docs = resumes["profile"].tolist() + [job_by_id[key] for key in train_job_ids]
    v1_vectorizer.fit(v1_fit_docs)
    (MODEL_DIR / "v1").mkdir(parents=True, exist_ok=True)
    joblib.dump(v1_vectorizer, MODEL_DIR / "v1" / "tfidf_vectorizer.joblib")
    v1_resumes = v1_vectorizer.transform(resumes["profile"].tolist())
    v1_jobs = v1_vectorizer.transform([job_by_id[key] for key in job_ids])
    v1_scores = cosine_similarity(v1_resumes, v1_jobs)

    v3_vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    v3_fit_docs = [preprocess_text(text) for text in resumes["profile"].tolist()]
    v3_fit_docs += [preprocess_text(job_by_id[key]) for key in train_job_ids]
    v3_vectorizer.fit(v3_fit_docs)
    (MODEL_DIR / "v3").mkdir(parents=True, exist_ok=True)
    joblib.dump(v3_vectorizer, MODEL_DIR / "v3" / "tfidf_vectorizer.joblib")
    v3_resumes = v3_vectorizer.transform(
        [preprocess_text(text) for text in resumes["profile"].tolist()]
    )
    v3_jobs = v3_vectorizer.transform([preprocess_text(job_by_id[key]) for key in job_ids])
    tfidf_scores = cosine_similarity(v3_resumes, v3_jobs)

    embedding_texts = [preprocess_text(text) for text in resumes["profile"].tolist()]
    embedding_texts.extend(preprocess_text(job_by_id[key]) for key in job_ids)
    vectors = embed_texts(embedding_texts)
    semantic_scores = cosine_similarity(vectors[: len(resumes)], vectors[len(resumes) :])
    semantic_scores = np.clip(semantic_scores, 0.0, 1.0)

    skill_scores = np.zeros_like(semantic_scores)
    for row, resume in enumerate(resumes.to_dict("records")):
        resume_skills = extract_skills(resume["profile"])
        for column, job_id in enumerate(job_ids):
            skill_scores[row, column] = skill_overlap(
                resume_skills, extract_skills(job_by_id[job_id])
            )

    best_weights = None
    best_validation_ndcg = -1.0
    for weights in _weight_candidates():
        combined = _score_v3(semantic_scores, tfidf_scores, skill_scores, weights)
        validation_ndcg = _mean_ndcg(labels, combined, validation_job_ids)
        candidate_key = (
            validation_ndcg,
            weights["semantic"],
            weights["tfidf"],
        )
        current_key = (
            best_validation_ndcg,
            best_weights["semantic"] if best_weights else -1.0,
            best_weights["tfidf"] if best_weights else -1.0,
        )
        if candidate_key > current_key:
            best_validation_ndcg = validation_ndcg
            best_weights = weights

    v3_scores = _score_v3(semantic_scores, tfidf_scores, skill_scores, best_weights)
    v3_config = {
        "version": "V3",
        "embedding_model": EMBEDDING_MODEL,
        "prompt_strategy": "Strict JSON-only prompt with exact keys and validation.",
        "weights": best_weights,
        "weight_search": "0.1 grid, weights sum to 1; maximized mean validation NDCG@3",
        "validation_mean_ndcg_at_3": round(best_validation_ndcg, 6),
        "train_queries": train_job_ids,
        "validation_queries": validation_job_ids,
        "test_queries": test_job_ids,
    }
    v3_path = MODEL_DIR / "v3" / "config.json"
    v3_path.parent.mkdir(parents=True, exist_ok=True)
    v3_path.write_text(json.dumps(v3_config, indent=2) + "\n", encoding="utf-8")

    score_matrices = {"V1": v1_scores, "V2": semantic_scores, "V3": v3_scores}
    metric_names = ("precision_at_3", "recall_at_3", "mrr", "ndcg_at_3")
    comparison: Dict[str, object] = {}
    rows = []
    prediction_rows = []
    calibration_models = {}
    for version, matrix in score_matrices.items():
        split_metrics = {}
        for split, query_ids in (
            ("train", jobs[jobs["split"] == "train"]["job_id"].tolist()),
            ("validation", validation_job_ids),
            ("test", test_job_ids),
        ):
            per_query = []
            for job_id in query_ids:
                query_labels = (
                    labels[labels["job_id"] == job_id]
                    .set_index("resume_id")
                    .loc[resume_ids]["relevance"]
                    .astype(int)
                    .tolist()
                )
                query_scores = matrix[:, job_position[job_id]].tolist()
                per_query.append(ranking_metrics(query_labels, query_scores))
                for index, resume_id in enumerate(resume_ids):
                    prediction_rows.append(
                        {
                            "version": version,
                            "split": split,
                            "job_id": job_id,
                            "resume_id": resume_id,
                            "relevance": query_labels[index],
                            "similarity": round(float(query_scores[index]), 6),
                        }
                    )
            split_metrics[split] = {
                name: round(float(np.mean([metric[name] for metric in per_query])), 6)
                for name in metric_names
            }
        validation_pairs = labels[labels["split"] == "validation"]
        validation_y = validation_pairs["relevance"].astype(float).to_numpy() / 3.0
        validation_x = np.asarray(
            [
                matrix[
                    resume_position[row.resume_id],
                    job_position[row.job_id],
                ]
                for row in validation_pairs.itertuples()
            ]
        ).reshape(-1, 1)
        calibration = LinearRegression().fit(validation_x, validation_y)
        calibration_models[version] = calibration
        test_pairs = labels[labels["split"] == "test"]
        test_y = test_pairs["relevance"].astype(float).to_numpy() / 3.0
        test_x = np.asarray(
            [
                matrix[
                    resume_position[row.resume_id],
                    job_position[row.job_id],
                ]
                for row in test_pairs.itertuples()
            ]
        ).reshape(-1, 1)
        calibrated = np.clip(calibration.predict(test_x), 0.0, 1.0)
        correlation = spearmanr(test_x.ravel(), test_y)
        calibration_report = {
            "validation_fitted_mapping": {
                "slope": round(float(calibration.coef_[0]), 6),
                "intercept": round(float(calibration.intercept_), 6),
            },
            "test_mae_after_validation_calibration": round(
                float(np.mean(np.abs(calibrated - test_y))), 6
            ),
            "test_spearman_vs_relevance": (
                round(float(correlation.statistic), 6)
                if np.isfinite(correlation.statistic)
                else None
            ),
            "interpretation": (
                "Cosine-derived similarity is a ranking signal, not a probability or "
                "prediction accuracy. The linear calibration is fitted on validation labels only."
            ),
        }
        comparison[version] = {
            "ranking": split_metrics,
            "cosine_calibration": calibration_report,
        }
        rows.append(
            {
                "version": version,
                "test_precision_at_3": split_metrics["test"]["precision_at_3"],
                "test_recall_at_3": split_metrics["test"]["recall_at_3"],
                "test_mrr": split_metrics["test"]["mrr"],
                "test_ndcg_at_3": split_metrics["test"]["ndcg_at_3"],
                "test_calibrated_mae": calibration_report[
                    "test_mae_after_validation_calibration"
                ],
            }
        )

    structured_samples = []
    for job_id in test_job_ids:
        row = labels[labels["job_id"] == job_id].sort_values(
            ["relevance", "resume_id"], ascending=[False, True]
        ).iloc[0]
        scores = {
            "matched_skills": sorted(
                set(extract_skills(profile_by_id[row["resume_id"]]))
                & set(extract_skills(job_by_id[job_id]))
            ),
            "missing_skills": sorted(
                set(extract_skills(job_by_id[job_id]))
                - set(extract_skills(profile_by_id[row["resume_id"]]))
            ),
        }
        for version in ("V1", "V2", "V3"):
            insights, provider_status, warning = generate_insights(
                profile_by_id[row["resume_id"]],
                job_by_id[job_id],
                scores,
                version=version,
            )
            StructuredInsights.model_validate(insights.model_dump())
            structured_samples.append(
                {
                    "job_id": job_id,
                    "version": version,
                    "provider_status": provider_status,
                    "schema_valid": True,
                    "groq_response_received": provider_status
                    in {
                        "groq_validated",
                        "local_fallback_invalid_json",
                        "local_fallback_invalid_schema",
                    },
                    "groq_json_parsed": provider_status
                    in {"groq_validated", "local_fallback_invalid_schema"},
                    "groq_schema_valid": provider_status == "groq_validated",
                    "warning": warning,
                }
            )
    groq_responses = sum(
        sample["provider_status"] == "groq_validated" for sample in structured_samples
    )
    provider_configured = bool(
        os.getenv("GROQ_API_KEY") and os.getenv("ENABLE_GROQ", "").lower() == "true"
    )
    attempts = len(structured_samples) if provider_configured else 0
    groq_response_count = sum(
        sample["groq_response_received"] for sample in structured_samples
    )
    groq_json_count = sum(sample["groq_json_parsed"] for sample in structured_samples)
    groq_schema_count = sum(sample["groq_schema_valid"] for sample in structured_samples)
    fallback_samples = [
        sample
        for sample in structured_samples
        if sample["provider_status"] != "groq_validated"
    ]
    local_schema_count = sum(sample["schema_valid"] for sample in fallback_samples)
    prompt_metrics = {}
    for version in ("V1", "V2", "V3"):
        version_samples = [
            sample for sample in structured_samples if sample["version"] == version
        ]
        prompt_metrics[version] = {
            "sample_count": len(version_samples),
            "local_fallback_required_field_validation_rate": (
                round(
                    sum(
                        sample["schema_valid"]
                        for sample in version_samples
                        if sample["provider_status"] != "groq_validated"
                    )
                    / sum(
                        sample["provider_status"] != "groq_validated"
                        for sample in version_samples
                    ),
                    6,
                )
                if any(
                    sample["provider_status"] != "groq_validated"
                    for sample in version_samples
                )
                else None
            ),
            "groq_json_parsing_success_rate": (
                round(
                    sum(sample["groq_json_parsed"] for sample in version_samples)
                    / len(version_samples),
                    6,
                )
                if provider_configured and version_samples
                else None
            ),
            "groq_required_field_validation_rate": (
                round(
                    sum(sample["groq_schema_valid"] for sample in version_samples)
                    / len(version_samples),
                    6,
                )
                if provider_configured and version_samples
                else None
            ),
            "groq_successful_structured_response_rate": (
                round(
                    sum(
                        sample["provider_status"] == "groq_validated"
                        for sample in version_samples
                    )
                    / len(version_samples),
                    6,
                )
                if provider_configured and version_samples
                else None
            ),
        }
    structured = {
        "sample_count": len(structured_samples),
        "local_fallback_required_field_validation_rate": (
            round(local_schema_count / len(fallback_samples), 6)
            if fallback_samples
            else None
        ),
        "groq_attempt_count": attempts,
        "groq_json_parsing_success_rate": (
            round(groq_json_count / attempts, 6) if attempts else None
        ),
        "groq_required_field_validation_rate": (
            round(groq_schema_count / attempts, 6) if attempts else None
        ),
        "groq_successful_structured_response_rate": (
            round(groq_responses / attempts, 6) if attempts else None
        ),
        "groq_response_received_count": groq_response_count,
        "groq_json_parsed_count": groq_json_count,
        "actual_groq_responses": groq_responses,
        "provider_configured": provider_configured,
        "by_prompt_version": prompt_metrics,
        "samples": structured_samples,
    }
    report = {
        "dataset": {
            "source": "Manually authored and relevance-labelled course benchmark; no public dataset was present in the workspace.",
            "resumes": int(len(resumes)),
            "job_descriptions": int(len(jobs)),
            "labelled_pairs": int(len(labels)),
            "label_scale": {
                "0": "not relevant",
                "1": "partially relevant / transferable",
                "2": "strong adjacent fit",
                "3": "direct role fit",
            },
            "split_by_job": {
                split: jobs[jobs["split"] == split]["job_id"].tolist()
                for split in ("train", "validation", "test")
            },
            "limitations": [
                "The benchmark is small and manually authored; metrics are educational evidence, not hiring validation.",
                "Relevance labels were assigned using the documented role/skill alignment rubric and are not public ground truth.",
            ],
        },
        "ranking_at_3": comparison,
        "v3_tuning": v3_config,
        "structured_output_reliability": structured,
        "metrics_explanation": {
            "precision_at_3": "Fraction of the top three candidates with relevance grade at least 2.",
            "recall_at_3": "Fraction of all candidates labelled relevant (grade at least 2) retrieved in the top three.",
            "mrr": "Reciprocal rank of the first candidate with relevance grade at least 2.",
            "ndcg_at_3": "Top-three ranking quality using graded relevance labels 0-3.",
            "calibration_mae": "MAE against relevance/3 after a linear score mapping fitted only on validation labels; not accuracy.",
            "groq_rates": "Null means no Groq key was enabled, so no LLM responses were tested. Local fallback schema validation is reported separately.",
        },
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "evaluation_comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    pd.DataFrame(rows).to_csv(REPORT_DIR / "evaluation_comparison.csv", index=False)
    prediction_frame = pd.DataFrame(prediction_rows)
    prediction_frame.to_csv(REPORT_DIR / "all_version_predictions.csv", index=False)
    for version in ("V1", "V2", "V3"):
        version_dir = MODEL_DIR / version.lower()
        version_dir.mkdir(parents=True, exist_ok=True)
        version_rows = prediction_frame[prediction_frame["version"] == version]
        version_rows.to_csv(version_dir / "evaluation_results.csv", index=False)
        (version_dir / "evaluation.json").write_text(
            json.dumps(
                {
                    "version": version,
                    "test_metrics": comparison[version]["ranking"]["test"],
                    "calibration": comparison[version]["cosine_calibration"],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return report


if __name__ == "__main__":
    print(json.dumps(run_evaluation(), indent=2))
