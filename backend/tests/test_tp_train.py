"""
Tests unitaires et d'intégration pour l'endpoint protégé GET /api/tp/train-sample.
Couvre : absence de jeton Google (401), code de séance absent/faux (403),
téléchargement simulé valide (200 + text/csv + attachment + empreinte dans tp_events),
HF_TOKEN absent (503 sans fuite) et erreur de téléchargement (503 message générique).
"""

from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any, Self

import huggingface_hub
import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.tp_store import (
    EVENT_TRAIN_DOWNLOAD_OK,
    compute_fingerprint,
    init_tp_db,
)
from backend.app.tp_train import clear_train_sample_cache

client = TestClient(app)

SUB_TRAIN_USER = "109876543210999999999"
TRAIN_SEANCE_CODE = "TP-TRAIN-2026"
TRAIN_SEANCE_SALT = "sel-train-2026"


class _FakeTokenInfoResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status = status_code
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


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
    monkeypatch.setattr(settings, "SEANCE_CODE", TRAIN_SEANCE_CODE)
    monkeypatch.setattr(settings, "SEANCE_VALID_UNTIL", "2099-12-31T23:59:59Z")
    monkeypatch.setattr(settings, "SEANCE_SALT", TRAIN_SEANCE_SALT)

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5) -> _FakeTokenInfoResponse:
        _ = timeout
        if "access_token=valid-google-train-tok" in req.full_url:
            return _FakeTokenInfoResponse(
                200,
                {
                    "sub": SUB_TRAIN_USER,
                    "email_verified": "true",
                    "expires_in": "3599",
                    "scope": "openid email",
                },
            )
        return _FakeTokenInfoResponse(400, {"error": "invalid_token"})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    init_tp_db(db_path)

    return {
        "db_path": db_path,
        "sample_csv": sample_csv,
        "headers": {
            "Authorization": "Bearer valid-google-train-tok",
            "X-Code-Seance": TRAIN_SEANCE_CODE,
        },
    }


def test_train_sample_auth_and_seance_code_required(train_env: dict[str, Any]) -> None:
    """Sans jeton Google : 401. Sans code de séance ou code faux : 403."""
    _ = train_env
    assert client.get("/api/tp/train-sample").status_code == 401
    assert (
        client.get(
            "/api/tp/train-sample",
            headers={"Authorization": "Bearer invalid", "X-Code-Seance": TRAIN_SEANCE_CODE},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/tp/train-sample",
            headers={"Authorization": "Bearer valid-google-train-tok"},
        ).status_code
        == 403
    )


def test_train_sample_valid_auth_simulated_download_200(
    train_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Jeton Google valide + code séance valide : 200, text/csv, attachment et empreinte stockée."""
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

    res = client.get("/api/tp/train-sample", headers=train_env["headers"])
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert (
        res.headers["content-disposition"]
        == "attachment; filename=echantillon_entrainement_2017.csv"
    )
    assert "Flow Duration,Total Fwd Packets,Label" in res.text
    assert len(calls) == 1
    assert calls[0]["repo_type"] == "dataset"

    res_cached = client.get("/api/tp/train-sample", headers=train_env["headers"])
    assert res_cached.status_code == 200
    assert len(calls) == 1

    expected_fp = compute_fingerprint(SUB_TRAIN_USER, TRAIN_SEANCE_SALT)
    with sqlite3.connect(str(train_env["db_path"])) as conn:
        rows = conn.execute(
            "SELECT token_hash, type FROM tp_events WHERE type = ?",
            (EVENT_TRAIN_DOWNLOAD_OK,),
        ).fetchall()
    assert len(rows) == 2
    assert rows[0][0] == expected_fp
    assert SUB_TRAIN_USER not in rows[0][0]


def test_train_sample_missing_hf_token_503_without_leak(
    train_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HF_TOKEN absent : 503 'Fichier d'entraînement non configuré.' sans fuite."""
    monkeypatch.setattr(settings, "HF_TOKEN", "")

    res = client.get("/api/tp/train-sample", headers=train_env["headers"])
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
    """Téléchargement qui lève une exception : 503 avec message générique, sans fuite."""
    def failing_download(**_kwargs: Any) -> str:
        raise RuntimeError(
            "401 Unauthorized for org-fictive/dataset-prive-fictif with token hf_fake_token_for_unit_test_only"
        )

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", failing_download)

    res = client.get("/api/tp/train-sample", headers=train_env["headers"])
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert detail == "Fichier d'entraînement indisponible, réessayez plus tard."
    assert "org-fictive" not in detail
    assert "hf_fake_token_for_unit_test_only" not in detail
