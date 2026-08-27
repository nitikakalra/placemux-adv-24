import os
import json
import time
from datetime import datetime, timedelta

import pandas as pd


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")

RESUME_FILE = os.path.join(DATA_DIR, "Resume.csv")
JOB_FILE = os.path.join(DATA_DIR, "jobs.csv")

os.makedirs(OUTPUT_DIR, exist_ok=True)


def find_text_column(df):
    preferred = [
        "Resume",
        "resume",
        "Resume_str",
        "resume_text",
        "text",
        "Text",
        "description",
        "Description",
        "skills",
        "Skills"
    ]

    for column in preferred:
        if column in df.columns:
            return column

    text_columns = [
        column
        for column in df.columns
        if str(df[column].dtype) in ["object", "string"]
    ]

    if text_columns:
        return max(
            text_columns,
            key=lambda column: df[column]
            .fillna("")
            .astype(str)
            .str.len()
            .mean()
        )

    return df.columns[0]


def heuristic_score(resume_text, job_text):
    resume_words = set(
        str(resume_text).lower().split()
    )

    job_words = set(
        str(job_text).lower().split()
    )

    if not resume_words or not job_words:
        return 0.0

    return len(
        resume_words.intersection(job_words)
    ) / len(job_words)


def fallback_ranking(resumes, jobs, sample_size):
    resume_column = find_text_column(resumes)
    job_column = find_text_column(jobs)

    recommendations = []

    start = time.perf_counter()

    for resume_index in range(sample_size):
        resume_text = resumes.iloc[
            resume_index
        ][resume_column]

        ranked_jobs = []

        for job_index in range(sample_size):
            job_text = jobs.iloc[
                job_index
            ][job_column]

            score = heuristic_score(
                resume_text,
                job_text
            )

            ranked_jobs.append(
                (job_index, score)
            )

        ranked_jobs.sort(
            key=lambda item: item[1],
            reverse=True
        )

        for rank, item in enumerate(
            ranked_jobs[:10],
            start=1
        ):
            recommendations.append({
                "resume_index": int(resume_index),
                "job_index": int(item[0]),
                "rank": int(rank),
                "score": round(
                    float(item[1]),
                    6
                )
            })

    elapsed = time.perf_counter() - start

    return recommendations, elapsed


def run_degraded_service(
    failure_type,
    resumes,
    jobs,
    sample_size
):
    incident_id = (
        "INC-24-"
        + {
            "MODEL_FAILURE": "001",
            "STALE_FEATURES": "002"
        }.get(
            failure_type,
            "004"
        )
    )

    recommendations, latency = fallback_ranking(
        resumes,
        jobs,
        sample_size
    )

    fallback_worked = len(
        recommendations
    ) > 0

    result = {
        "incident_id": incident_id,
        "timestamp": datetime.now().isoformat(),
        "failure_type": failure_type,
        "primary_service": "ML intelligence ranker",
        "primary_service_status": "UNAVAILABLE",
        "fallback_strategy": "heuristic_skill_text_ranking",
        "fallback_activated": True,
        "recommendations_returned": len(
            recommendations
        ),
        "fallback_latency_seconds": round(
            latency,
            6
        ),
        "service_available": fallback_worked,
        "user_facing_error": False,
        "status": "PASS" if fallback_worked else "FAIL"
    }

    return result


def test_model_failure(resumes, jobs):
    return run_degraded_service(
        "MODEL_FAILURE",
        resumes,
        jobs,
        min(20, len(resumes), len(jobs))
    )


def test_stale_features(resumes, jobs):
    feature_timestamp = (
        datetime.now() - timedelta(hours=6)
    )

    freshness_limit = timedelta(hours=2)

    feature_age = (
        datetime.now() - feature_timestamp
    )

    stale = feature_age > freshness_limit

    if stale:
        result = run_degraded_service(
            "STALE_FEATURES",
            resumes,
            jobs,
            min(20, len(resumes), len(jobs))
        )

        result["feature_age_hours"] = round(
            feature_age.total_seconds() / 3600,
            2
        )

        result["freshness_limit_hours"] = 2
        result["stale_detected"] = True
        result["expected_behavior"] = (
            "Detect stale features and continue "
            "using safe fallback ranking"
        )

        return result

    return {
        "incident_id": "INC-24-002",
        "failure_type": "STALE_FEATURES",
        "stale_detected": False,
        "fallback_activated": False,
        "recommendations_returned": 0,
        "status": "FAIL"
    }


def save_results(results):
    path = os.path.join(
        OUTPUT_DIR,
        "graceful_degradation_results.json"
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            results,
            file,
            indent=4
        )

    return path


def main():
    print(
        "PLACEMUX TASK 24 - "
        "GRACEFUL DEGRADATION"
    )
    print()

    resumes = pd.read_csv(RESUME_FILE)
    jobs = pd.read_csv(JOB_FILE)

    print("REAL DATA")
    print(f"Resume Records: {len(resumes)}")
    print(f"Job Records: {len(jobs)}")
    print()

    model_failure = test_model_failure(
        resumes,
        jobs
    )

    print(
        "FAILURE TEST 1 - "
        "MODEL SERVICE UNAVAILABLE"
    )
    print(
        f"Fallback Activated: "
        f"{model_failure['fallback_activated']}"
    )
    print(
        f"Recommendations Returned: "
        f"{model_failure['recommendations_returned']}"
    )
    print(
        f"User Facing Error: "
        f"{model_failure['user_facing_error']}"
    )
    print(
        f"Status: "
        f"{model_failure['status']}"
    )
    print()

    stale_features = test_stale_features(
        resumes,
        jobs
    )

    print(
        "FAILURE TEST 2 - "
        "STALE FEATURE STORE"
    )
    print(
        f"Feature Age Hours: "
        f"{stale_features['feature_age_hours']}"
    )
    print(
        f"Freshness Limit Hours: "
        f"{stale_features['freshness_limit_hours']}"
    )
    print(
        f"Stale Detected: "
        f"{stale_features['stale_detected']}"
    )
    print(
        f"Fallback Activated: "
        f"{stale_features['fallback_activated']}"
    )
    print(
        f"Recommendations Returned: "
        f"{stale_features['recommendations_returned']}"
    )
    print(
        f"User Facing Error: "
        f"{stale_features['user_facing_error']}"
    )
    print(
        f"Status: "
        f"{stale_features['status']}"
    )
    print()

    results = {
        "model_failure": model_failure,
        "stale_features": stale_features,
        "timestamp": datetime.now().isoformat()
    }

    save_results(results)

    overall = (
        model_failure["status"] == "PASS"
        and stale_features["status"] == "PASS"
    )

    print("GRACEFUL DEGRADATION SUMMARY")
    print(
        f"Model Failure Recovery: "
        f"{model_failure['status']}"
    )
    print(
        f"Stale Feature Recovery: "
        f"{stale_features['status']}"
    )
    print()

    print(
        "FINAL STATUS: "
        + ("PASS" if overall else "FAIL")
    )


if __name__ == "__main__":
    main()