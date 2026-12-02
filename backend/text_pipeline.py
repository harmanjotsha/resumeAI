import re
from typing import Dict, Iterable, List, Set

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS


SKILLS = (
    "access control",
    "aws",
    "ci/cd",
    "css",
    "data cleaning",
    "data analysis",
    "django",
    "docker",
    "excel",
    "express.js",
    "fastapi",
    "git",
    "html",
    "incident response",
    "javascript",
    "jwt",
    "kubernetes",
    "linux",
    "machine learning",
    "model evaluation",
    "mongodb",
    "mysql",
    "natural language processing",
    "network analysis",
    "nlp",
    "node.js",
    "numpy",
    "pandas",
    "postgresql",
    "python",
    "pytest",
    "react",
    "redis",
    "rest api",
    "responsive web design",
    "scikit-learn",
    "selenium",
    "siem",
    "sql",
    "tableau",
    "terraform",
    "text embeddings",
    "vulnerability assessment",
)

SKILL_ALIASES: Dict[str, str] = {
    "api": "rest api",
    "rest apis": "rest api",
    "scikit learn": "scikit-learn",
    "security information and event management": "siem",
    "vulnerabilities": "vulnerability assessment",
    "express js": "express.js",
    "expressjs": "express.js",
    "jwt authentication": "jwt",
    "json web token": "jwt",
    "json web tokens": "jwt",
    "mongo db": "mongodb",
    "node js": "node.js",
    "nodejs": "node.js",
    "responsive application": "responsive web design",
    "responsive applications": "responsive web design",
    "responsive design": "responsive web design",
    "responsive interface": "responsive web design",
    "responsive interfaces": "responsive web design",
    "responsive layout": "responsive web design",
    "responsive layouts": "responsive web design",
    "responsive web layout": "responsive web design",
    "responsive web layouts": "responsive web design",
}


def clean_v1(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def preprocess_text(text: str) -> str:
    normalized = text.lower()
    normalized = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", " ", normalized)
    normalized = re.sub(r"https?://\S+|www\.\S+", " ", normalized)
    normalized = re.sub(r"[^a-z0-9+#./-]+", " ", normalized)
    tokens = [
        token
        for token in normalized.split()
        if token not in ENGLISH_STOP_WORDS and len(token) > 1
    ]
    return " ".join(tokens)


def extract_skills(text: str) -> List[str]:
    normalized = preprocess_text(text)
    normalized = re.sub(r"\bscikit[\s-]learn\b", "scikit-learn", normalized)
    found: Set[str] = set()
    for skill in SKILLS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, normalized):
            found.add(skill)
    for alias, canonical in SKILL_ALIASES.items():
        pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
        if re.search(pattern, normalized):
            found.add(canonical)
    return sorted(found)


def skill_overlap(resume_skills: Iterable[str], job_skills: Iterable[str]) -> float:
    resume_set = set(resume_skills)
    job_set = set(job_skills)
    if not job_set:
        return 0.0
    return len(resume_set & job_set) / len(job_set)
