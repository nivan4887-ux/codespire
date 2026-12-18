"""Resume validation, text extraction (PDF/DOCX), and keyword skill extraction."""

from __future__ import annotations

import io
import re
from pathlib import Path

from fastapi import HTTPException, status

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".pdf": {"application/pdf", "application/x-pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",  # some browsers/clients send generic MIME for docx
    },
}

# Curated technical and professional skills for deterministic extraction.
# Ordered display names; matching handles aliases and word boundaries carefully.
SKILL_CATALOG: dict[str, list[str]] = {
    "Python": ["python", "py"],
    "FastAPI": ["fastapi"],
    "Django": ["django"],
    "Flask": ["flask"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "React": ["react", "reactjs", "react.js"],
    "Next.js": ["next.js", "nextjs"],
    "Node.js": ["node.js", "nodejs"],
    "Vue.js": ["vue.js", "vuejs", "vue"],
    "Angular": ["angular"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "Tailwind CSS": ["tailwind", "tailwindcss", "tailwind css"],
    "Java": ["java"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp"],
    "Go": ["golang"],
    "Rust": ["rust"],
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "SQLite": ["sqlite"],
    "PyMongo": ["pymongo"],
    "REST APIs": ["rest api", "rest apis", "restful", "rest"],
    "GraphQL": ["graphql"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Git": ["git", "github", "gitlab"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "jenkins"],
    "Linux": ["linux", "unix"],
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"],
    "NLP": ["nlp", "natural language processing"],
    "LLMs": ["llm", "llms", "large language models", "generative ai", "genai"],
    "PyTorch": ["pytorch"],
    "TensorFlow": ["tensorflow"],
    "scikit-learn": ["scikit-learn", "sklearn"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Data Analysis": ["data analysis", "data analytics"],
    "Power BI": ["power bi"],
    "Tableau": ["tableau"],
    "Airflow": ["airflow", "apache airflow"],
    "Spark": ["apache spark", "pyspark"],
    "Testing": ["pytest", "unit testing", "unittest", "automated testing", "jest", "playwright"],
    "Agile": ["agile", "scrum"],
    "System Design": ["system design", "microservices", "distributed systems"],
    "UI/UX": ["ui/ux", "figma", "user experience"],
    "Terraform": ["terraform"],
    "OpenAPI": ["openapi", "swagger"],
    "Pydantic": ["pydantic"],
    "Celery": ["celery"],
    "Kafka": ["kafka", "apache kafka"],
    "Elasticsearch": ["elasticsearch"],
    "Firebase": ["firebase"],
    "Supabase": ["supabase"],
    "Communication": ["communication skills", "stakeholder management", "cross-functional"],
}


def sanitize_filename(filename: str) -> str:
    """Return a safe display filename without directory traversal characters."""
    base = Path(filename or "resume").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or "resume"


def validate_resume_file(
    filename: str,
    content_type: str | None,
    file_bytes: bytes,
    max_size_bytes: int,
) -> tuple[str, str]:
    """
    Validate uploaded resume extension, MIME type, non-empty content, and size.
    Returns (safe_filename, extension).
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only PDF (.pdf) and DOCX (.docx) resumes are allowed.",
        )

    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    allowed_mimes = ALLOWED_EXTENSIONS[ext]
    if normalized_mime and normalized_mime not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid MIME type '{normalized_mime}' for a {ext} file. "
                "Please upload a valid PDF or DOCX document."
            ),
        )

    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(file_bytes) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the maximum allowed size of {max_mb} MB.",
        )

    # Basic magic-byte sanity checks to catch renamed non-documents.
    if ext == ".pdf" and not file_bytes.lstrip().startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file does not appear to be a valid PDF document.",
        )
    if ext == ".docx" and not file_bytes.startswith(b"PK"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file does not appear to be a valid DOCX document.",
        )

    return safe_name, ext


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract readable text from PDF bytes using PyMuPDF."""
    try:
        import pymupdf  # PyMuPDF >= 1.24
    except ImportError:
        import fitz as pymupdf  # pragma: no cover

    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to parse PDF resume. Ensure the file is not corrupted or encrypted.",
        ) from exc

    try:
        pages = [page.get_text("text") for page in doc]
    finally:
        doc.close()

    return _normalize_whitespace("\n".join(pages))


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract readable text from DOCX bytes using python-docx."""
    from docx import Document

    try:
        doc = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to parse DOCX resume. Ensure the file is a valid Word document.",
        ) from exc

    parts: list[str] = []
    for paragraph in doc.paragraphs:
        if paragraph.text and paragraph.text.strip():
            parts.append(paragraph.text.strip())

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(
                cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()
            )
            if row_text:
                parts.append(row_text)

    return _normalize_whitespace("\n".join(parts))


def extract_resume_text(file_bytes: bytes, ext: str) -> str:
    """Dispatch text extraction based on validated file extension."""
    if ext == ".pdf":
        text = extract_text_from_pdf(file_bytes)
    elif ext == ".docx":
        text = extract_text_from_docx(file_bytes)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported resume file extension.",
        )

    if not text or len(text.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract readable text from the uploaded resume.",
        )
    return text


def extract_skills_from_text(text: str) -> list[str]:
    """Deterministically extract known skills from free text using boundary-safe regex."""
    if not text:
        return []
    lowered = text.lower()
    found: list[str] = []

    for canonical_name, aliases in SKILL_CATALOG.items():
        for alias in aliases:
            if alias in {"c++", "c#", "node.js", "next.js", "vue.js", "react.js", "ci/cd", "ui/ux"}:
                pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
            elif alias in {"py", "js", "ts", "ml"}:
                # Keep short abbreviations strict to avoid false positives.
                pattern = rf"(?<![a-z0-9/.\-]){re.escape(alias)}(?![a-z0-9/.\-])"
                if alias == "py":
                    continue  # skip bare "py" unless paired; "python" covers it reliably
            else:
                pattern = rf"\b{re.escape(alias)}\b"
            if re.search(pattern, lowered):
                found.append(canonical_name)
                break

    # Special case for Go programming language (avoid matching English verb "go").
    if "Go" not in found and re.search(r"(?:^|[\s,;/(\[])Go(?:[\s,;/)}\]]|$)", text):
        # Require at least one tech context hint so normal sentences don't falsely match.
        if re.search(r"\b(golang|python|java|docker|kubernetes|backend|api|microservice)\b", lowered):
            found.append("Go")

    return found


def merge_unique_skills(*skill_lists: list[str]) -> list[str]:
    """Merge multiple skill lists preserving first-seen casing and order."""
    seen: set[str] = set()
    merged: list[str] = []
    for skills in skill_lists:
        for skill in skills or []:
            cleaned = str(skill).strip()
            key = cleaned.lower()
            if cleaned and key not in seen:
                seen.add(key)
                merged.append(cleaned)
    return merged


def _normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
