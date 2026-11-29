"""
Tests d'intégration pour l'endpoint POST /api/tp/verify au format tp-ai-cyber-3.0.
Couvre :
- Fichiers valides de référence (exportés sans étiquettes : CSV id,pred + JSON tp-ai-cyber-3.0) acceptés
- Ancien format JSON refusé avec un message clair
- recall_positif / precision_positif / taux_fp modifié refusé
- Nombre de lignes incohérent (partie4_serveur.total_predictions ou partie7_site.lignes/classees_ddos) refusé
- Identifiant id dupliqué dans le CSV refusé
- Colonne manquante dans le CSV -> HTTP 422
- Fichier trop volumineux (> 5 Mo) -> HTTP 413
- Mention explicite que partie4_serveur n'est pas contrôlé contre les étiquettes du serveur.
"""

from __future__ import annotations

import io
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any, Self

import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.tp_store import (
    compute_fingerprint,
    compute_ids_sha256,
    compute_preds_sha256,
    get_last_tp_submission,
    init_tp_db,
    save_tp_submission,
)

client = TestClient(app)

VERIFY_SUB_A = "109876543210333333333"
VERIFY_SUB_NO_SUBMIT = "109876543210444444444"
VERIFY_SEANCE_CODE = "TP-VERIFY-2026"
VERIFY_SEANCE_SALT = "sel-verify-2026"


class _FakeTokenResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status = status_code
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _build_valid_csv(rows: list[tuple[int, int]] | None = None) -> str:
    if rows is None:
        rows = [(10, 0), (25, 1), (42, 1), (108, 0)]
    lines = ["id,pred"]
    for row_id, pred in rows:
        lines.append(f"{row_id},{pred}")
    return "\n".join(lines) + "\n"


def _build_valid_json(
    total_rows: int = 4,
    classees_ddos: int = 2,
    p3_recall: float = 0.9,
    p3_precision: float = 0.9474,
    p3_taux_fp: float = 0.05,
    format_version: str = "tp-ai-cyber-3.0",
    sklearn_version: str = "1.6.1",
) -> dict[str, Any]:
    return {
        "format": format_version,
        "etudiant": "DUPONT",
        "sklearn_version": sklearn_version,
        "partie3_validation_interne": {
            "vp": 90,
            "fp": 5,
            "vn": 95,
            "fn": 10,
            "recall_positif": p3_recall,
            "precision_positif": p3_precision,
            "taux_fp": p3_taux_fp,
        },
        "partie4_serveur": {
            "recall": 0.92,
            "precision": 0.95,
            "f1": 0.9348,
            "taux_fp": 0.04,
            "total_predictions": total_rows,
        },
        "partie5_anomalie": {
            "vp": 40,
            "fp": 2,
            "vn": 98,
            "fn": 10,
            "recall_positif": 0.8,
            "precision_positif": 0.9524,
            "taux_fp": 0.02,
        },
        "partie6_phishing": {
            "vp": 45,
            "fp": 1,
            "vn": 99,
            "fn": 5,
            "recall_positif": 0.9,
            "precision_positif": 0.9783,
            "taux_fp": 0.01,
        },
        "partie7_site": {
            "lignes": total_rows,
            "classees_ddos": classees_ddos,
        },
    }


def _post_tp(
    payload_json: dict[str, Any],
    csv_text: str,
    headers: dict[str, str] | None = None,
):
    json_bytes = json.dumps(payload_json).encode("utf-8")
    csv_bytes = csv_text.encode("utf-8")
    files = {
        "json_file": ("resultats_TP_DUPONT.json", io.BytesIO(json_bytes), "application/json"),
        "csv_file": ("predictions_TP_DUPONT.csv", io.BytesIO(csv_bytes), "text/csv"),
    }
    return client.post("/api/tp/verify", files=files, headers=headers or {})


def test_tp_verify_reference_valid_files_accepted() -> None:
    """Fichiers valides de référence (sans étiquettes, format tp-ai-cyber-3.0) : acceptés (100%)."""
    res = _post_tp(_build_valid_json(), _build_valid_csv())
    assert res.status_code == 200
    data = res.json()
    assert data["format"] == "tp-ai-cyber-3.0"
    assert data["niveau_verification"] == "coherence"
    assert data["niveau_verification_label"] == "Cohérence seulement"
    assert data["all_numeric_passed"] is True
    assert data["score"] == data["max_score"]
    assert data["percentage"] == 100.0
    assert all(c["passed"] is True for c in data["checks"])
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["status"] == "warning"
    assert "partie4_serveur" in data["partie4_note"]
    assert "étiquettes du serveur" in data["partie4_note"]
    assert data["partie4_note"] not in checks_by_id["coherence_partie4_serveur"]["detail"]
    assert len(data["limitations"]) == 3
    assert data["partie4_note"] not in data["limitations"]


def test_tp_verify_old_format_rejected_with_clear_message() -> None:
    """Ancien format JSON (sans tp-ai-cyber-3.0 ou avec anciennes clés) : refusé avec message clair."""
    old_payload = {
        "etudiant": "DUPONT",
        "sklearn_version": "1.6.1",
        "partie3_modele_etudiant": {"vp": 90, "fp": 5, "vn": 95, "fn": 10, "recall": 0.9, "taux_fp": 0.05},
        "partie4_modele_projet": {"vp": 1, "fp": 0, "vn": 1, "fn": 0, "recall": 1.0, "taux_fp": 0.0},
        "partie5_anomalie": {"vp": 40, "fp": 2, "vn": 98, "fn": 10, "recall": 0.8, "taux_fp": 0.02},
        "partie6_phishing": {"vp": 45, "fp": 1, "vn": 99, "fn": 5, "recall": 0.9, "taux_fp": 0.01},
        "partie7_application": {"verdict_normal": "Normal"},
    }
    res = _post_tp(old_payload, _build_valid_csv())
    assert res.status_code == 200
    data = res.json()
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["schema_json"]["passed"] is False
    assert "tp-ai-cyber-3.0" in checks_by_id["schema_json"]["detail"]


def test_tp_verify_tampered_recall_or_precision_or_zero_matrix_rejected() -> None:
    """recall_positif ou precision_positif modifié ou matrice nulle : refusé."""
    tampered_recall = _build_valid_json(p3_recall=0.5)
    res_rec = _post_tp(tampered_recall, _build_valid_csv())
    assert res_rec.status_code == 200
    assert res_rec.json()["all_numeric_passed"] is False
    checks_rec = {c["id"]: c for c in res_rec.json()["checks"]}
    assert checks_rec["coherence_partie3_validation_interne"]["passed"] is False

    tampered_prec = _build_valid_json(p3_precision=0.5)
    res_prec = _post_tp(tampered_prec, _build_valid_csv())
    assert res_prec.status_code == 200
    assert res_prec.json()["all_numeric_passed"] is False
    checks_prec = {c["id"]: c for c in res_prec.json()["checks"]}
    assert checks_prec["coherence_partie3_validation_interne"]["passed"] is False

    zero_vp_fp_json = _build_valid_json()
    zero_vp_fp_json["partie5_anomalie"] = {
        "vp": 0,
        "fp": 0,
        "vn": 100,
        "fn": 20,
        "recall_positif": 0.0,
        "precision_positif": 0.0,
        "taux_fp": 0.0,
    }
    res_zero_vp_fp = _post_tp(zero_vp_fp_json, _build_valid_csv())
    assert res_zero_vp_fp.status_code == 200
    assert res_zero_vp_fp.json()["all_numeric_passed"] is True

    empty_matrix_json = _build_valid_json()
    empty_matrix_json["partie6_phishing"] = {
        "vp": 0,
        "fp": 0,
        "vn": 0,
        "fn": 0,
        "recall_positif": 0.0,
        "precision_positif": 0.0,
        "taux_fp": 0.0,
    }
    res_empty_mat = _post_tp(empty_matrix_json, _build_valid_csv())
    assert res_empty_mat.status_code == 200
    assert res_empty_mat.json()["all_numeric_passed"] is False
    checks_empty = {c["id"]: c for c in res_empty_mat.json()["checks"]}
    assert checks_empty["coherence_partie6_phishing"]["passed"] is False


def test_tp_verify_inconsistent_row_count_rejected() -> None:
    """Nombre de lignes du CSV incohérent avec partie4_serveur.total_predictions ou partie7_site : refusé."""
    bad_p4_json = _build_valid_json(total_rows=150)
    res = _post_tp(bad_p4_json, _build_valid_csv())
    assert res.status_code == 200
    data = res.json()
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is False
    assert checks_by_id["coherence_csv"]["passed"] is False
    assert checks_by_id["coherence_partie7_site"]["passed"] is False

    bad_p7_ddos_json = _build_valid_json(total_rows=4, classees_ddos=3)
    res_p7 = _post_tp(bad_p7_ddos_json, _build_valid_csv())
    assert res_p7.status_code == 200
    data_p7 = res_p7.json()
    assert data_p7["all_numeric_passed"] is False
    checks_p7 = {c["id"]: c for c in data_p7["checks"]}
    assert checks_p7["coherence_partie7_site"]["passed"] is False


def test_tp_verify_duplicate_id_or_invalid_pred_or_extra_column_rejected() -> None:
    """Identifiant id dupliqué, pred hors {0, 1} ou colonne supplémentaire dans le CSV : refusé."""
    dup_csv = _build_valid_csv(rows=[(10, 0), (10, 1), (42, 1), (108, 0)])
    res = _post_tp(_build_valid_json(total_rows=4, classees_ddos=2), dup_csv)
    assert res.status_code == 200
    data = res.json()
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_csv"]["passed"] is False
    assert "dupliqués" in checks_by_id["coherence_csv"]["detail"]

    bad_pred_csv = _build_valid_csv(rows=[(10, 0), (25, 2), (42, 1), (108, 0)])
    res_pred = _post_tp(_build_valid_json(total_rows=4, classees_ddos=1), bad_pred_csv)
    assert res_pred.status_code == 200
    assert res_pred.json()["all_numeric_passed"] is False
    checks_pred = {c["id"]: c for c in res_pred.json()["checks"]}
    assert checks_pred["coherence_csv"]["passed"] is False

    extra_col_csv = "id,pred,Label\n10,0,BENIGN\n25,1,DDoS\n42,1,DDoS\n108,0,BENIGN\n"
    res_extra = _post_tp(_build_valid_json(total_rows=4, classees_ddos=2), extra_col_csv)
    assert res_extra.status_code == 200
    assert res_extra.json()["all_numeric_passed"] is False
    checks_extra = {c["id"]: c for c in res_extra.json()["checks"]}
    assert checks_extra["coherence_csv"]["passed"] is False


def test_tp_verify_missing_column_422() -> None:
    """Colonne manquante dans le CSV (id ou pred absent) : renvoie HTTP 422."""
    incomplete_csv = "id\n10\n25\n"
    res = _post_tp(_build_valid_json(), incomplete_csv)
    assert res.status_code == 422
    assert "Colonnes requises manquantes" in res.json()["detail"]


def test_tp_verify_file_too_large_413() -> None:
    """Fichier > 5 Mo (TP_MAX_UPLOAD_SIZE) : doit retourner HTTP 413."""
    assert settings.TP_MAX_UPLOAD_SIZE == 5 * 1024 * 1024
    oversized_csv = b"a" * (settings.TP_MAX_UPLOAD_SIZE + 1)
    json_bytes = json.dumps(_build_valid_json()).encode("utf-8")
    files = {
        "json_file": ("resultats_TP_DUPONT.json", io.BytesIO(json_bytes), "application/json"),
        "csv_file": ("predictions_TP_DUPONT.csv", io.BytesIO(oversized_csv), "text/csv"),
    }
    res = client.post("/api/tp/verify", files=files)
    assert res.status_code == 413
    assert "trop volumineux" in res.json()["detail"]


@pytest.fixture()
def verify_auth_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    db_path = tmp_path / "tp_verify_submissions.db"
    monkeypatch.setattr(settings, "TP_DB_PATH", db_path)
    monkeypatch.setattr(settings, "SEANCE_CODE", VERIFY_SEANCE_CODE)
    monkeypatch.setattr(settings, "SEANCE_VALID_UNTIL", "2099-12-31T23:59:59Z")
    monkeypatch.setattr(settings, "SEANCE_SALT", VERIFY_SEANCE_SALT)

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5) -> _FakeTokenResponse:
        _ = timeout
        if "access_token=tok-with-sub" in req.full_url:
            return _FakeTokenResponse(
                200,
                {
                    "sub": VERIFY_SUB_A,
                    "email_verified": "true",
                    "expires_in": "3599",
                    "scope": "openid email",
                },
            )
        if "access_token=tok-without-submit" in req.full_url:
            return _FakeTokenResponse(
                200,
                {
                    "sub": VERIFY_SUB_NO_SUBMIT,
                    "email_verified": "true",
                    "expires_in": "3599",
                    "scope": "openid email",
                },
            )
        return _FakeTokenResponse(400, {"error": "invalid_token"})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    init_tp_db(db_path)

    fp_a = compute_fingerprint(VERIFY_SUB_A, VERIFY_SEANCE_SALT)
    ref_pairs = [(10, 0), (25, 1), (42, 1), (108, 0)]
    save_tp_submission(
        fingerprint=fp_a,
        metrics={
            "recall": 0.92,
            "precision": 0.95,
            "f1": 0.9348,
            "taux_fp": 0.04,
            "total_predictions": 4,
        },
        ids_sha256=compute_ids_sha256([row_id for row_id, _ in ref_pairs]),
        preds_sha256=compute_preds_sha256(ref_pairs),
        db_path=db_path,
    )

    return {
        "headers_with_submit": {
            "Authorization": "Bearer tok-with-sub",
            "X-Code-Seance": VERIFY_SEANCE_CODE,
        },
        "headers_without_submit": {
            "Authorization": "Bearer tok-without-submit",
            "X-Code-Seance": VERIFY_SEANCE_CODE,
        },
    }


def test_tp_verify_authenticated_identical_metrics_passes(
    verify_auth_env: dict[str, Any],
) -> None:
    """Soumission enregistrée, CSV identique : niveau_verification == 'concordance_serveur', réussi."""
    res = _post_tp(
        _build_valid_json(),
        _build_valid_csv(),
        headers=verify_auth_env["headers_with_submit"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["niveau_verification"] == "concordance_serveur"
    assert data["niveau_verification_label"] == "Concordance serveur"
    assert data["all_numeric_passed"] is True
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is True
    assert checks_by_id["coherence_partie4_serveur"]["status"] == "pass"
    assert checks_by_id["coherence_csv"]["passed"] is True


def test_tp_verify_authenticated_single_pred_modified_fails(
    verify_auth_env: dict[str, Any],
) -> None:
    """
    Soumission enregistrée, un seul pred modifié (mêmes id, mêmes métriques partie4_serveur,
    partie7_site.classees_ddos ajusté) : échoue sur coherence_partie4_serveur.
    """
    modified_pred_csv = _build_valid_csv(rows=[(10, 1), (25, 1), (42, 1), (108, 0)])
    adjusted_json = _build_valid_json(total_rows=4, classees_ddos=3)
    res = _post_tp(
        adjusted_json,
        modified_pred_csv,
        headers=verify_auth_env["headers_with_submit"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["niveau_verification"] == "concordance_serveur"
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is False
    assert checks_by_id["coherence_partie4_serveur"]["status"] == "fail"
    assert "preds_sha256" in checks_by_id["coherence_partie4_serveur"]["detail"]


def test_tp_verify_authenticated_modified_metrics_fails(
    verify_auth_env: dict[str, Any],
) -> None:
    """Métriques de partie4_serveur modifiées par rapport à la soumission enregistrée : échec."""
    tampered = _build_valid_json()
    tampered["partie4_serveur"]["recall"] = 0.99
    res = _post_tp(
        tampered,
        _build_valid_csv(),
        headers=verify_auth_env["headers_with_submit"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["niveau_verification"] == "concordance_serveur"
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is False
    assert checks_by_id["coherence_partie4_serveur"]["status"] == "fail"


def test_tp_verify_authenticated_foreign_ids_fails(
    verify_auth_env: dict[str, Any],
) -> None:
    """CSV contenant d'autres identifiants id que ceux soumis à /api/tp/submit : refusé (échec)."""
    foreign_csv = _build_valid_csv(rows=[(11, 0), (25, 1), (42, 1), (108, 0)])
    res = _post_tp(
        _build_valid_json(),
        foreign_csv,
        headers=verify_auth_env["headers_with_submit"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["niveau_verification"] == "concordance_serveur"
    assert data["all_numeric_passed"] is False
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_csv"]["passed"] is False
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is False


def test_tp_verify_without_recorded_submission_warns_without_failing(
    verify_auth_env: dict[str, Any],
) -> None:
    """Sans soumission enregistrée : niveau_verification == 'coherence', status == 'warning'."""
    res = _post_tp(
        _build_valid_json(),
        _build_valid_csv(),
        headers=verify_auth_env["headers_without_submit"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["niveau_verification"] == "coherence"
    assert data["niveau_verification_label"] == "Cohérence seulement"
    assert data["all_numeric_passed"] is True
    checks_by_id = {c["id"]: c for c in data["checks"]}
    assert checks_by_id["coherence_partie4_serveur"]["passed"] is True
    assert checks_by_id["coherence_partie4_serveur"]["status"] == "warning"
    assert "Avertissement" in checks_by_id["coherence_partie4_serveur"]["detail"]


def test_tp_submissions_soft_migration_adds_preds_sha256_column(tmp_path: Path) -> None:
    """Une base créée sans la colonne preds_sha256 est migrée en douceur par init_tp_db sans planter."""
    legacy_db = tmp_path / "legacy_tp.db"
    with sqlite3.connect(str(legacy_db)) as conn:
        conn.execute(
            """
            CREATE TABLE tp_submissions (
                fingerprint TEXT PRIMARY KEY,
                recall REAL NOT NULL,
                precision REAL NOT NULL,
                f1 REAL NOT NULL,
                taux_fp REAL NOT NULL,
                total_predictions INTEGER NOT NULL,
                ids_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO tp_submissions (
                fingerprint, recall, precision, f1, taux_fp, total_predictions, ids_sha256, created_at
            )
            VALUES ('fp_legacy', 0.9, 0.91, 0.905, 0.05, 4, 'ids_hash_legacy', '2026-01-01T00:00:00+00:00')
            """
        )
        conn.commit()

    init_tp_db(legacy_db)

    legacy_row = get_last_tp_submission("fp_legacy", db_path=legacy_db)
    assert legacy_row is not None
    assert legacy_row["ids_sha256"] == "ids_hash_legacy"
    assert legacy_row["preds_sha256"] == ""

    new_pairs = [(1, 0), (2, 1)]
    expected_preds_hash = compute_preds_sha256(new_pairs)
    save_tp_submission(
        fingerprint="fp_legacy",
        metrics={
            "recall": 0.95,
            "precision": 0.96,
            "f1": 0.955,
            "taux_fp": 0.02,
            "total_predictions": 2,
        },
        ids_sha256=compute_ids_sha256([1, 2]),
        preds_sha256=expected_preds_hash,
        db_path=legacy_db,
    )
    updated_row = get_last_tp_submission("fp_legacy", db_path=legacy_db)
    assert updated_row is not None
    assert updated_row["preds_sha256"] == expected_preds_hash
