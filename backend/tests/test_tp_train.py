"""
Tests unitaires et d'intégration pour l'endpoint GET /api/tp/train-sample.
Couvre : absence de jeton (401), téléchargement simulé (200 + text/csv + attachment),
HF_TOKEN absent (503 sans fuite) et erreur de téléchargement (503 message générique).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import huggingface_hub
import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.tp_store import (
    hash_token,
    init_tp_db,
    register_student_token,
    revoke_student_token,
)
from backend.app.tp_train import clear_train_sample_cache

client = TestClient(app)


@pytest.fixture()
def train_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    clear_train_sample_cache()
    db_path = tmp_path / "tp_train_test.db"
    sample_csv = tmp_path / "echantillon_entrainement_2017.csv"
    sample_csv.write_text(
        "Flow Duration,Total Fwd Packets,Label\n73752313,5,BENIGN\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(settings, "TP_DB_PATH", db_path)
    monkeypatch.setattr(settings, "TP_TRAIN_REPO", "org-fictive/dataset-prive-fictif")
    monkeypatch.setattr(settings, "TP_TRAIN_FILE", "echantillon_entrainement_2017.csv")
    monkeypatch.setattr(settings, "HF_TOKEN", "hf_fake_token_for_unit_test_only")
    monkeypatch.setattr(settings, "STUDENT_TOKENS", "")

    init_tp_db(db_path)
    token = "etu-train-token-01"
    register_student_token(token, db_path)

    return {
        "db_path": db_path,
        "sample_csv": sample_csv,
        "token": token,
    }


def test_train_sample_without_or_revoked_token_401(train_env: dict[str, Any]) -> None:
    """Sans jeton ou avec jeton révoqué : HTTP 401."""
    res_no_token = client.get("/api/tp/train-sample")
    assert res_no_token.status_code == 401

    revoke_student_token(train_env["token"], train_env["db_path"])
    res_revoked = client.get(
        "/api/tp/train-sample",
        headers={"Authorization": f"Bearer {train_env['token']}"},
    )
    assert res_revoked.status_code == 401


def test_train_sample_valid_token_simulated_download_200(
    train_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Jeton valide + téléchargement simulé : 200, text/csv, Content-Disposition attachment."""
    calls: list[dict[str, Any]] = []

    def fake_hf_hub_download(
        repo_id: str,
        filename: str,
        repo_type: str,
        token: str,
    ) -> str:
        calls.append({
            "repo_id": repo_id,
            "filename": filename,
            "repo_type": repo_type,
            "token": token,
        })
        return str(train_env["sample_csv"])

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_hf_hub_download)

    headers = {"Authorization": f"Bearer {train_env['token']}"}
    res = client.get("/api/tp/train-sample", headers=headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert (
        res.headers["content-disposition"]
        == "attachment; filename=echantillon_entrainement_2017.csv"
    )
    assert "Flow Duration,Total Fwd Packets,Label" in res.text
    assert len(calls) == 1
    assert calls[0]["repo_type"] == "dataset"

    # Deuxième appel : doit utiliser le cache local sans rappeler hf_hub_download
    res_cached = client.get("/api/tp/train-sample", headers=headers)
    assert res_cached.status_code == 200
    assert len(calls) == 1

    # Vérifie que l'événement train_download_ok est enregistré avec le hash uniquement
    with sqlite3.connect(str(train_env["db_path"])) as conn:
        rows = conn.execute(
            "SELECT token_hash, type FROM tp_events WHERE type = 'train_download_ok'"
        ).fetchall()
    assert len(rows) == 2
    assert rows[0][0] == hash_token(train_env["token"])
    assert train_env["token"] not in rows[0][0]


def test_train_sample_missing_hf_token_503_without_leak(
    train_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Jeton valide, HF_TOKEN absent : 503 'Fichier d'entraînement non configuré.' sans fuite."""
    monkeypatch.setattr(settings, "HF_TOKEN", "")
    headers = {"Authorization": f"Bearer {train_env['token']}"}

    res = client.get("/api/tp/train-sample", headers=headers)
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert detail == "Fichier d'entraînement non configuré."
    assert "HF_TOKEN" not in detail
    assert "TP_TRAIN_REPO" not in detail
    assert "org-fictive" not in detail


def test_train_sample_download_failure_503_generic_message(
    train_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Téléchargement qui lève une exception : 503 avec message générique, sans fuite d'exception."""
    def failing_download(**_kwargs: Any) -> str:
        raise RuntimeError(
            "401 Unauthorized for org-fictive/dataset-prive-fictif with token hf_fake_token_for_unit_test_only"
        )

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", failing_download)
    headers = {"Authorization": f"Bearer {train_env['token']}"}

    res = client.get("/api/tp/train-sample", headers=headers)
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert detail == "Fichier d'entraînement indisponible, réessayez plus tard."
    assert "org-fictive" not in detail
    assert "hf_fake_token_for_unit_test_only" not in detail
