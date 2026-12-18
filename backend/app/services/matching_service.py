"""Job matching service combining deterministic scoring, eligibility gates, and optional Gemini.

Optimized to avoid N+1 MongoDB Atlas round-trips:
- Pre-computes user resume skills once per request.
- Persists all match documents in a single batched bulk_write() call instead of
  per-job update_one() + find_one() queries.
"""

from __future__ import annotations

from typing import Any

from pymongo import DESCENDING, UpdateOne
from pymongo.database import Database

from app.services.ai_service import enhance_match_with_ai
from app.services.job_service import serialize_job
from app.services.resume_service import get_latest_user_resume
from app.utils.file_parser import extract_skills_from_text, merge_unique_skills
from app.utils.scoring import compute_deterministic_match
from app.utils.security import utc_now


def get_matched_jobs_for_user(
    db: Database,
    user_id: str,
    min_score: float = 0.0,
    limit: int = 50,
    use_ai: bool = True,
    priority_tier: str | None = None,
) -> list[dict[str, Any]]:
    """
    Score all active jobs against the authenticated user's profile and latest resume,
    persist results in job_matches using a single bulk_write(), and return ranked recommendations.
    """
    profile = db.profiles.find_one({"user_id": user_id})
    latest_resume = get_latest_user_resume(db, user_id)
    raw_resume_skills = list((latest_resume or {}).get("skills_extracted") or [])
    resume_text = str((latest_resume or {}).get("extracted_text") or "")

    # Extract resume skills once rather than re-running regex over resume_text for every job.
    pre_extracted_skills = merge_unique_skills(
        raw_resume_skills,
        extract_skills_from_text(resume_text) if resume_text else [],
    )

    jobs = list(
        db.jobs.find({"is_active": {"$ne": False}}).sort("posted_at", DESCENDING).limit(200)
    )
    if not jobs:
        return []

    # Fetch existing match _ids in a single query to avoid N find_one() calls.
    existing_ids: dict[str, str] = {
        doc["job_id"]: str(doc["_id"])
        for doc in db.job_matches.find({"user_id": user_id}, {"job_id": 1})
    }

    results: list[dict[str, Any]] = []
    bulk_ops: list[UpdateOne] = []
    now = utc_now()

    for job in jobs:
        job_id = str(job["_id"])
        match_data = compute_deterministic_match(
            profile=profile,
            resume_skills=pre_extracted_skills,
            resume_text="",
            job=job,
        )
        if use_ai:
            match_data = enhance_match_with_ai(
                profile=profile,
                resume_skills=pre_extracted_skills,
                job=job,
                deterministic_result=match_data,
            )

        match_doc = {
            "user_id": user_id,
            "job_id": job_id,
            "match_score": match_data["match_score"],
            "matched_skills": match_data["matched_skills"],
            "missing_skills": match_data["missing_skills"],
            "experience_compatibility": match_data["experience_compatibility"],
            "explanation": match_data["explanation"],
            "eligibility_warnings": match_data["eligibility_warnings"],
            "hard_eligibility_passed": match_data.get("hard_eligibility_passed", True),
            "disqualifiers": match_data.get("disqualifiers", []),
            "priority_score": match_data.get("priority_score", match_data["match_score"]),
            "priority_tier": match_data.get("priority_tier", "Good Match"),
            "score_breakdown": match_data["score_breakdown"],
            "matching_mode": match_data["matching_mode"],
            "created_at": now,
        }

        bulk_ops.append(
            UpdateOne(
                {"user_id": user_id, "job_id": job_id},
                {"$set": match_doc},
                upsert=True,
            )
        )

        if match_doc["match_score"] < min_score:
            continue
        if priority_tier and match_doc["priority_tier"].lower() != priority_tier.strip().lower():
            continue

        results.append(
            {
                "id": existing_ids.get(job_id, ""),
                "user_id": user_id,
                "job_id": job_id,
                "job": serialize_job(job),
                "match_score": match_doc["match_score"],
                "matched_skills": match_doc["matched_skills"],
                "missing_skills": match_doc["missing_skills"],
                "experience_compatibility": match_doc["experience_compatibility"],
                "explanation": match_doc["explanation"],
                "eligibility_warnings": match_doc["eligibility_warnings"],
                "hard_eligibility_passed": match_doc["hard_eligibility_passed"],
                "disqualifiers": match_doc["disqualifiers"],
                "priority_score": match_doc["priority_score"],
                "priority_tier": match_doc["priority_tier"],
                "score_breakdown": match_doc["score_breakdown"],
                "matching_mode": match_doc["matching_mode"],
                "created_at": now,
            }
        )

    if bulk_ops:
        db.job_matches.bulk_write(bulk_ops, ordered=False)

    results.sort(key=lambda item: (item["priority_score"], item["match_score"]), reverse=True)
    return results[:limit]
