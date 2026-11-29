"""
Tests unitaires et d'intégration pour le modèle d'accès Google OAuth (sub) + code de séance :
- Vérification tokeninfo simulée (aucun appel réseau réel)
- Code de séance X-Code-Seance et expiration SEANCE_VALID_UNTIL (403)
- Empreinte SHA-256(sub + SEANCE_SALT), sous-échantillon déterministe (150 lignes)
- Limite quotidienne de 5 soumissions par empreinte (429) et compteurs séparés
- Absence totale d'étiquettes et d'identifiants en clair dans les réponses et la base SQLite.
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

from backend.app.config import ANONYMOUS_ACTOR, settings
from backend.app.main import app
from backend.app.tp_store import (
    EVENT_VERIFY_OK,
    SeanceNotConfiguredError,
    compute_fingerprint,
    init_tp_db,
    record_tp_event,
)

client = TestClient(app)

SUB_STUDENT_A = "109876543210111111111"
SUB_STUDENT_B = "109876543210222222222"
TEST_SEANCE_CODE = "TP-DDOS-2026"
TEST_SEANCE_SALT = "sel-secret-seance-2026"
FUTURE_VALID_UNTIL = "2099-12-31T23:59:59Z"
PAST_VALID_UNTIL = "2020-01-01T00:00:00Z"


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status = status_code
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _contains_forbidden_key(obj: Any, forbidden: set[str]) -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in forbidden:
                found.append(k)
            found.extend(_contains_forbidden_key(v, forbidden))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_contains_forbidden_key(item, forbidden))
    return found


@pytest.fixture()
def tp_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    db_path = tmp_path / "tp_seance.db"
    labels_path = tmp_path / "labels_secret.csv"

    header = (
        "id,Flow Duration,Total Fwd Packets,Total Backward Packets,"
        "Total Length of Fwd Packets,Total Length of Bwd Packets,Bwd Packet Length Std,"
        "Flow Packets/s,Flow IAT Mean,ACK Flag Count,Label\n"
    )
    rows: list[str] = []
    for i in range(1, 401):
        if i % 2 == 1:
            rows.append(f"{i},73752313,5,9,11613,62,5.3,0.19,5673254.0,1,BENIGN\n")
        else:
            rows.append(f"{i},248058,2,5,20,11601,3022.5,28.2,41343.0,0,DDoS\n")
    labels_path.write_text(header + "".join(rows), encoding="utf-8")

    monkeypatch.setattr(settings, "TP_DB_PATH", db_path)
    monkeypatch.setattr(settings, "TP_LABELS_PATH", str(labels_path))
    monkeypatch.setattr(settings, "TP_LABELS_JSON", "")
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "secret-admin-token")
    monkeypatch.setattr(settings, "SEANCE_CODE", TEST_SEANCE_CODE)
    monkeypatch.setattr(settings, "SEANCE_VALID_UNTIL", FUTURE_VALID_UNTIL)
    monkeypatch.setattr(settings, "SEANCE_SALT", TEST_SEANCE_SALT)

    token_catalog: dict[str, tuple[int, dict[str, Any]]] = {
        "tok-a-1": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "openid email profile",
            },
        ),
        "tok-a-2": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": True,
                "expires_in": 1800,
                "scope": "openid email",
            },
        ),
        "tok-b-1": (
            200,
            {
                "sub": SUB_STUDENT_B,
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "openid email",
            },
        ),
        "tok-expired": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "true",
                "expires_in": "0",
                "scope": "openid email",
            },
        ),
        "tok-unverified": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "false",
                "expires_in": "3599",
                "scope": "openid email",
            },
        ),
        "tok-bad-scope": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "https://www.googleapis.com/auth/cloud-platform",
            },
        ),
        "tok-substring-scope": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "userinfo.email",
            },
        ),
        "tok-openid-substring-email": (
            200,
            {
                "sub": SUB_STUDENT_A,
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "openid https://www.googleapis.com/auth/userinfo.email",
            },
        ),
        "tok-no-sub": (
            200,
            {
                "email_verified": "true",
                "expires_in": "3599",
                "scope": "openid email",
            },
        ),
    }

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5) -> _FakeHttpResponse:
        _ = timeout
        url = req.full_url
        for tok_key, (status_code, payload) in token_catalog.items():
            if f"access_token={tok_key}" in url:
                return _FakeHttpResponse(status_code, payload)
        return _FakeHttpResponse(400, {"error": "invalid_token"})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    init_tp_db(db_path)

    return {
        "db_path": db_path,
        "tok_a1": "tok-a-1",
        "tok_a2": "tok-a-2",
        "tok_b1": "tok-b-1",
    }


def test_missing_google_token_returns_401(tp_env: dict[str, Any]) -> None:
    """Jeton Google absent : 401 sur test-features et submit (même avec code de séance)."""
    _ = tp_env
    headers = {"X-Code-Seance": TEST_SEANCE_CODE}
    assert client.get("/api/tp/test-features", headers=headers).status_code == 401
    assert (
        client.post(
            "/api/tp/submit",
            headers=headers,
            json={"predictions": [{"id": 1, "pred": 0}]},
        ).status_code
        == 401
    )


@pytest.mark.parametrize(
    "bad_token",
    [
        "tok-unknown",
        "tok-expired",
        "tok-unverified",
        "tok-bad-scope",
        "tok-substring-scope",
        "tok-openid-substring-email",
        "tok-no-sub",
    ],
)
def test_invalid_or_expired_google_token_returns_401(
    tp_env: dict[str, Any],
    bad_token: str,
) -> None:
    """Jeton Google invalide, expiré, non vérifié, sans scope exact ou sans sub : 401."""
    _ = tp_env
    headers = {
        "Authorization": f"Bearer {bad_token}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    assert client.get("/api/tp/test-features", headers=headers).status_code == 401
    assert (
        client.post(
            "/api/tp/submit",
            headers=headers,
            json={"predictions": [{"id": 1, "pred": 0}]},
        ).status_code
        == 401
    )


def test_scope_with_substring_only_returns_401(tp_env: dict[str, Any]) -> None:
    """Un scope contenant seulement une sous-chaîne ('userinfo.email' sans 'openid' ni 'email') renvoie 401."""
    _ = tp_env
    for tok in ("tok-substring-scope", "tok-openid-substring-email"):
        headers = {
            "Authorization": f"Bearer {tok}",
            "X-Code-Seance": TEST_SEANCE_CODE,
        }
        res = client.get("/api/tp/test-features", headers=headers)
        assert res.status_code == 401


def test_empty_seance_salt_returns_503_and_no_fingerprint_computed(
    tp_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEANCE_SALT vide : compute_fingerprint lève une erreur, require_seance_session renvoie 503 et aucune empreinte n'est stockée."""
    monkeypatch.setattr(settings, "SEANCE_SALT", "   ")

    with pytest.raises(SeanceNotConfiguredError):
        compute_fingerprint(SUB_STUDENT_A)

    headers = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    res_features = client.get("/api/tp/test-features", headers=headers)
    assert res_features.status_code == 503
    assert "SEANCE_SALT" not in res_features.json()["detail"]

    res_submit = client.post(
        "/api/tp/submit",
        headers=headers,
        json={"predictions": [{"id": 1, "pred": 0}]},
    )
    assert res_submit.status_code == 503

    with sqlite3.connect(str(tp_env["db_path"])) as conn:
        rows = conn.execute("SELECT token_hash FROM tp_events").fetchall()
    assert rows == []


def test_seance_code_missing_wrong_unconfigured_or_expired_returns_403(
    tp_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Code de séance absent, faux, non configuré ou expiré : 403."""
    auth_only = {"Authorization": f"Bearer {tp_env['tok_a1']}"}
    assert client.get("/api/tp/test-features", headers=auth_only).status_code == 403

    wrong_code = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": "MAUVAIS-CODE",
    }
    assert client.get("/api/tp/test-features", headers=wrong_code).status_code == 403

    valid_headers = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    monkeypatch.setattr(settings, "SEANCE_VALID_UNTIL", PAST_VALID_UNTIL)
    assert client.get("/api/tp/test-features", headers=valid_headers).status_code == 403

    monkeypatch.setattr(settings, "SEANCE_VALID_UNTIL", FUTURE_VALID_UNTIL)
    monkeypatch.setattr(settings, "SEANCE_CODE", "")
    assert client.get("/api/tp/test-features", headers=valid_headers).status_code == 403


def test_same_sub_two_tokens_yield_same_subsample_and_no_sensitive_leak(
    tp_env: dict[str, Any],
) -> None:
    """
    Même identifiant stable (sub) avec deux jetons distincts : même sous-échantillon (150 lignes).
    Deux sub distincts : sous-échantillons différents.
    Aucune étiquette ni identifiant en clair dans la réponse.
    """
    h_a1 = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": f"  {TEST_SEANCE_CODE.lower()}  ",
    }
    h_a2 = {
        "Authorization": f"Bearer {tp_env['tok_a2']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    h_b1 = {
        "Authorization": f"Bearer {tp_env['tok_b1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }

    res_a1 = client.get("/api/tp/test-features", headers=h_a1)
    res_a2 = client.get("/api/tp/test-features", headers=h_a2)
    res_b1 = client.get("/api/tp/test-features", headers=h_b1)

    assert res_a1.status_code == 200
    assert res_a2.status_code == 200
    assert res_b1.status_code == 200

    data_a1 = res_a1.json()
    data_a2 = res_a2.json()
    data_b1 = res_b1.json()

    assert data_a1["count"] == 150
    assert len(data_a1["rows"]) == 150

    ids_a1 = [r["id"] for r in data_a1["rows"]]
    ids_a2 = [r["id"] for r in data_a2["rows"]]
    ids_b1 = [r["id"] for r in data_b1["rows"]]

    assert ids_a1 == ids_a2
    assert ids_a1 != ids_b1

    forbidden = _contains_forbidden_key(
        data_a1, {"Label", "Target", "Destination Port", "label", "target", "sub", "email"}
    )
    assert forbidden == []
    raw_text = res_a1.text
    assert SUB_STUDENT_A not in raw_text
    assert TEST_SEANCE_SALT not in raw_text


def test_two_distinct_fingerprints_get_different_subsamples_with_400_rows(
    tp_env: dict[str, Any],
) -> None:
    """
    Vérifie sur un jeu de test de 400 lignes (configuration de production) que
    deux empreintes distinctes obtiennent deux sous-échantillons de 150 lignes différents.
    """
    h_a = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    h_b = {
        "Authorization": f"Bearer {tp_env['tok_b1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }

    res_a = client.get("/api/tp/test-features", headers=h_a)
    res_b = client.get("/api/tp/test-features", headers=h_b)
    assert res_a.status_code == 200
    assert res_b.status_code == 200

    rows_a = res_a.json()["rows"]
    rows_b = res_b.json()["rows"]
    assert len(rows_a) == 150
    assert len(rows_b) == 150

    ids_a = [r["id"] for r in rows_a]
    ids_b = [r["id"] for r in rows_b]
    assert all(1 <= row_id <= 400 for row_id in ids_a)
    assert all(1 <= row_id <= 400 for row_id in ids_b)
    assert ids_a != ids_b


def test_submit_rate_limit_6th_429_and_separate_counters_per_sub(
    tp_env: dict[str, Any],
) -> None:
    """
    Sixième soumission du jour pour un même sub : 429.
    Un second sub conserve son propre compteur et réussit (200).
    """
    h_a = {
        "Authorization": f"Bearer {tp_env['tok_a1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    h_b = {
        "Authorization": f"Bearer {tp_env['tok_b1']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }

    rows_a = client.get("/api/tp/test-features", headers=h_a).json()["rows"]
    preds_a = [
        {"id": r["id"], "pred": 0 if (r["id"] % 2 == 1) else 1}
        for r in rows_a[:10]
    ]

    for _ in range(5):
        res = client.post("/api/tp/submit", headers=h_a, json={"predictions": preds_a})
        assert res.status_code == 200
        body = res.json()
        assert set(body.keys()) == {
            "recall",
            "precision",
            "f1",
            "taux_fp",
            "total_predictions",
        }
        assert body["recall"] == 1.0
        assert body["taux_fp"] == 0.0

    # 6e soumission pour l'étudiant A (même avec son second jeton tok_a2) -> 429
    h_a2 = {
        "Authorization": f"Bearer {tp_env['tok_a2']}",
        "X-Code-Seance": TEST_SEANCE_CODE,
    }
    assert (
        client.post("/api/tp/submit", headers=h_a2, json={"predictions": preds_a}).status_code
        == 429
    )

    # L'étudiant B a un compteur indépendant -> 200
    rows_b = client.get("/api/tp/test-features", headers=h_b).json()["rows"]
    preds_b = [
        {"id": r["id"], "pred": 0 if (r["id"] % 2 == 1) else 1}
        for r in rows_b[:10]
    ]
    res_b = client.post("/api/tp/submit", headers=h_b, json={"predictions": preds_b})
    assert res_b.status_code == 200

    # Vérifie que seule l'empreinte SHA-256(sub + salt) est stockée en base
    fp_a = compute_fingerprint(SUB_STUDENT_A, TEST_SEANCE_SALT)
    with sqlite3.connect(str(tp_env["db_path"])) as conn:
        stored = [
            r[0]
            for r in conn.execute("SELECT token_hash FROM tp_events").fetchall()
        ]
    assert fp_a in stored
    assert all(SUB_STUDENT_A not in val and SUB_STUDENT_B not in val for val in stored)


def test_admin_tp_stats_requires_admin_token_401(tp_env: dict[str, Any]) -> None:
    """tp-stats sans ADMIN_TOKEN ou mauvais jeton : 401."""
    _ = tp_env
    assert client.get("/api/admin/tp-stats").status_code == 401
    assert (
        client.get(
            "/api/admin/tp-stats", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )


def test_admin_tp_stats_counts_distinct_students(tp_env: dict[str, Any]) -> None:
    """Deux empreintes distinctes, trois imports verify_ok -> 2 étudiants distincts."""
    db_path = tp_env["db_path"]
    fp1 = compute_fingerprint(SUB_STUDENT_A, TEST_SEANCE_SALT)
    fp2 = compute_fingerprint(SUB_STUDENT_B, TEST_SEANCE_SALT)

    record_tp_event(fp1, EVENT_VERIFY_OK, db_path)
    record_tp_event(fp1, EVENT_VERIFY_OK, db_path)
    record_tp_event(fp2, EVENT_VERIFY_OK, db_path)

    res = client.get(
        "/api/admin/tp-stats",
        headers={"Authorization": "Bearer secret-admin-token"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["distinct_students"] == 2
    assert data["total_imports"] == 3
    assert data["last_24h"][EVENT_VERIFY_OK] == 3


def test_verify_records_event_in_tp_events(tp_env: dict[str, Any]) -> None:
    """
    Vérifie que /api/tp/verify n'utilise jamais le hash d'un jeton brut :
    - Sans jeton ou avec un jeton non vérifié : stocke ANONYMOUS_ACTOR.
    - Avec un jeton Google vérifié : stocke l'empreinte SHA-256(sub + SEANCE_SALT).
    """
    csv_content = (
        "Flow Duration,Total Fwd Packets,Total Backward Packets,"
        "Total Length of Fwd Packets,Total Length of Bwd Packets,Bwd Packet Length Std,"
        "Flow Packets/s,Flow IAT Mean,ACK Flag Count,Label,pred_projet\n"
        "73752313,5,9,11613,62,5.3,0.19,5673254.0,1,BENIGN,0\n"
        "248058,2,5,20,11601,3022.5,28.2,41343.0,0,DDoS,1\n"
    )
    json_payload = {
        "etudiant": "TEST",
        "sklearn_version": "1.6.1",
        "partie3_modele_etudiant": {
            "vp": 10,
            "fp": 0,
            "vn": 10,
            "fn": 0,
            "recall": 1.0,
            "taux_fp": 0.0,
        },
        "partie4_modele_projet": {
            "vp": 1,
            "fp": 0,
            "vn": 1,
            "fn": 0,
            "recall": 1.0,
            "taux_fp": 0.0,
        },
        "partie5_anomalie": {
            "vp": 5,
            "fp": 0,
            "vn": 5,
            "fn": 0,
            "recall": 1.0,
            "taux_fp": 0.0,
        },
        "partie6_phishing": {
            "vp": 5,
            "fp": 0,
            "vn": 5,
            "fn": 0,
            "recall": 1.0,
            "taux_fp": 0.0,
        },
        "partie7_application": {"verdict_normal": "Normal"},
    }

    def make_files() -> dict[str, tuple[str, io.BytesIO, str]]:
        return {
            "json_file": (
                "resultats_TP_TEST.json",
                io.BytesIO(json.dumps(json_payload).encode("utf-8")),
                "application/json",
            ),
            "csv_file": (
                "predictions_TP_TEST.csv",
                io.BytesIO(csv_content.encode("utf-8")),
                "text/csv",
            ),
        }

    res_unverified = client.post(
        "/api/tp/verify",
        files=make_files(),
        headers={"Authorization": "Bearer raw-unverified-token-value"},
    )
    assert res_unverified.status_code == 200

    res_verified = client.post(
        "/api/tp/verify",
        files=make_files(),
        headers={"Authorization": f"Bearer {tp_env['tok_a1']}"},
    )
    assert res_verified.status_code == 200

    expected_fp = compute_fingerprint(SUB_STUDENT_A, TEST_SEANCE_SALT)
    with sqlite3.connect(str(tp_env["db_path"])) as conn:
        actors = [
            r[0]
            for r in conn.execute("SELECT token_hash FROM tp_events ORDER BY id").fetchall()
        ]
    assert actors == [ANONYMOUS_ACTOR, expected_fp]
