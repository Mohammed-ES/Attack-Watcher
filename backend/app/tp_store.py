"""
Vérification OAuth Google (tokeninfo), validation du code de séance temporaire,
calcul de l'empreinte anonymisée SHA-256(sub + SEANCE_SALT) et suivi SQLite (tp_events).
Aucune adresse e-mail ni identifiant en clair n'est stocké, journalisé ou renvoyé.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.app.config import (
    HTTP_STATUS_OK,
    REQUIRED_OAUTH_SCOPES,
    STATS_WINDOW_HOURS,
    settings,
)

_UTC = getattr(_dt, "UTC", None) or timezone(timedelta(0))

EVENT_VERIFY_OK = "verify_ok"
EVENT_VERIFY_ERROR = "verify_error"
EVENT_SUBMIT_OK = "submit_ok"
EVENT_TRAIN_DOWNLOAD_OK = "train_download_ok"
VALID_TP_EVENTS: tuple[str, ...] = (
    EVENT_VERIFY_OK,
    EVENT_VERIFY_ERROR,
    EVENT_SUBMIT_OK,
    EVENT_TRAIN_DOWNLOAD_OK,
)


class SeanceNotConfiguredError(RuntimeError):
    """Erreur levée lorsque le sel de séance SEANCE_SALT n'est pas configuré."""


def compute_fingerprint(stable_id: str, salt: str | None = None) -> str:
    """
    Calcule l'empreinte interne SHA-256 de (identifiant stable + SEANCE_SALT).
    Lève SeanceNotConfiguredError si SEANCE_SALT est vide.
    """
    clean_id = stable_id.strip()
    if not clean_id:
        raise ValueError("Identifiant stable manquant.")
    raw_salt = settings.SEANCE_SALT if salt is None else salt
    clean_salt = raw_salt.strip()
    if not clean_salt:
        raise SeanceNotConfiguredError("Configuration de séance incomplète.")
    payload = f"{clean_id}{clean_salt}".encode()
    return hashlib.sha256(payload).hexdigest()


def compute_ids_sha256(ids: Iterable[int]) -> str:
    """
    Calcule le hachage SHA-256 canonique d'un ensemble d'identifiants triés par ordre croissant.
    Ne stocke jamais les identifiants en clair.
    """
    sorted_ids = sorted(int(row_id) for row_id in ids)
    canonical = ",".join(str(row_id) for row_id in sorted_ids)
    return hashlib.sha256(canonical.encode()).hexdigest()


def compute_preds_sha256(pairs: Iterable[tuple[int, int]]) -> str:
    """
    Calcule le hachage SHA-256 canonique de la chaîne 'id:pred' jointe par des virgules,
    sur les paires triées par id croissant. Ne stocke jamais les paires en clair.
    """
    sorted_pairs = sorted((int(row_id), int(pred)) for row_id, pred in pairs)
    canonical = ",".join(f"{row_id}:{pred}" for row_id, pred in sorted_pairs)
    return hashlib.sha256(canonical.encode()).hexdigest()


def verify_google_access_token(access_token: str) -> str:
    """
    Valide un jeton OAuth Google auprès de l'endpoint tokeninfo configuré.
    Vérifie HTTP 200, non-expiration, email_verified=true, permissions openid et email,
    et extrait l'identifiant stable sub (ou user_id à défaut).
    Retourne uniquement l'identifiant stable (str). Lève ValueError en cas d'échec.
    """
    token_clean = access_token.strip()
    if not token_clean:
        raise ValueError("Jeton OAuth manquant.")

    query = urllib.parse.urlencode({"access_token": token_clean})
    url = f"{settings.GOOGLE_TOKENINFO_URL}?{query}"

    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(
            req, timeout=settings.GOOGLE_TOKENINFO_TIMEOUT_SECONDS
        ) as resp:
            if resp.status != HTTP_STATUS_OK:
                raise ValueError("Jeton OAuth Google invalide.")
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ValueError("Jeton OAuth Google invalide ou expiré.") from exc

    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError("Jeton OAuth Google invalide.")

    expires_in = payload.get("expires_in")
    if expires_in is not None:
        try:
            if int(expires_in) <= 0:
                raise ValueError("Jeton OAuth Google expiré.")
        except (TypeError, ValueError) as exc:
            raise ValueError("Jeton OAuth Google invalide.") from exc

    email_verified = payload.get("email_verified")
    is_verified = email_verified is True or str(email_verified).lower() == "true"
    if not is_verified:
        raise ValueError("Compte Google non vérifié.")

    scopes = set(str(payload.get("scope") or "").lower().split())
    if not REQUIRED_OAUTH_SCOPES.issubset(scopes):
        raise ValueError("Permissions OAuth insuffisantes.")

    stable_id = str(payload.get("sub") or payload.get("user_id") or "").strip()
    if not stable_id:
        raise ValueError("Identifiant stable absent du jeton.")

    return stable_id


def _parse_iso_utc(raw_iso: str) -> datetime:
    cleaned = raw_iso.strip()
    if not cleaned:
        raise ValueError("Date d'expiration absente.")
    if cleaned.endswith(("Z", "z")):
        cleaned = f"{cleaned[:-1]}+00:00"
    dt_val = datetime.fromisoformat(cleaned)
    if dt_val.tzinfo is None:
        return dt_val.replace(tzinfo=_UTC)
    return dt_val.astimezone(_UTC)


def verify_seance_code(provided_code: str | None) -> None:
    """
    Vérifie le code de séance (comparaison à temps constant après strip et majuscules)
    et la date limite SEANCE_VALID_UNTIL (ISO 8601 UTC).
    Lève PermissionError si la séance n'est pas configurée, est expirée ou si le code est faux.
    """
    expected_code = settings.SEANCE_CODE.strip().upper()
    valid_until_raw = settings.SEANCE_VALID_UNTIL.strip()

    if not expected_code or not valid_until_raw:
        raise PermissionError("Séance non configurée.")

    try:
        valid_until_dt = _parse_iso_utc(valid_until_raw)
    except ValueError as exc:
        raise PermissionError("Configuration de séance invalide.") from exc

    if datetime.now(_UTC) > valid_until_dt:
        raise PermissionError("Séance expirée.")

    if not provided_code or not provided_code.strip():
        raise PermissionError("Code de séance manquant.")

    candidate = provided_code.strip().upper()
    if not hmac.compare_digest(candidate, expected_code):
        raise PermissionError("Code de séance invalide.")


def _get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or settings.TP_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_tp_db(db_path: Path | None = None) -> None:
    """Initialise la table tp_events contenant uniquement l'empreinte, le type et la date."""
    allowed_events_sql = ", ".join(f"'{evt}'" for evt in VALID_TP_EVENTS)
    with _get_connection(db_path) as conn:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS tp_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_hash TEXT NOT NULL,
                type TEXT NOT NULL CHECK(type IN ({allowed_events_sql})),
                created_at TEXT NOT NULL
            )
            """
        )
        schema_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'tp_events'"
        ).fetchone()
        if (
            schema_row
            and schema_row["sql"]
            and EVENT_TRAIN_DOWNLOAD_OK not in schema_row["sql"]
        ):
            conn.execute(
                f"""
                CREATE TABLE tp_events_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token_hash TEXT NOT NULL,
                    type TEXT NOT NULL CHECK(type IN ({allowed_events_sql})),
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT INTO tp_events_new (id, token_hash, type, created_at) SELECT id, token_hash, type, created_at FROM tp_events"
            )
            conn.execute("DROP TABLE tp_events")
            conn.execute("ALTER TABLE tp_events_new RENAME TO tp_events")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tp_events_type_date ON tp_events(type, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tp_events_token_date ON tp_events(token_hash, created_at)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tp_submissions (
                fingerprint TEXT PRIMARY KEY,
                recall REAL NOT NULL,
                precision REAL NOT NULL,
                f1 REAL NOT NULL,
                taux_fp REAL NOT NULL,
                total_predictions INTEGER NOT NULL,
                ids_sha256 TEXT NOT NULL,
                preds_sha256 TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        submission_cols = {
            str(col_row["name"])
            for col_row in conn.execute("PRAGMA table_info(tp_submissions)").fetchall()
        }
        if "preds_sha256" not in submission_cols:
            conn.execute(
                "ALTER TABLE tp_submissions ADD COLUMN preds_sha256 TEXT NOT NULL DEFAULT ''"
            )
        conn.commit()


def save_tp_submission(
    fingerprint: str,
    metrics: dict[str, Any],
    ids_sha256: str,
    preds_sha256: str = "",
    db_path: Path | None = None,
) -> None:
    """
    Enregistre ou met à jour le dernier résultat de /api/tp/submit pour une empreinte.
    Stocke uniquement l'empreinte, les métriques agrégées et les hash SHA-256 des ids et paires id:pred triés.
    """
    init_tp_db(db_path)
    now = datetime.now(_UTC).isoformat()
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO tp_submissions (
                fingerprint, recall, precision, f1, taux_fp, total_predictions, ids_sha256, preds_sha256, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fingerprint) DO UPDATE SET
                recall = excluded.recall,
                precision = excluded.precision,
                f1 = excluded.f1,
                taux_fp = excluded.taux_fp,
                total_predictions = excluded.total_predictions,
                ids_sha256 = excluded.ids_sha256,
                preds_sha256 = excluded.preds_sha256,
                created_at = excluded.created_at
            """,
            (
                fingerprint,
                float(metrics["recall"]),
                float(metrics["precision"]),
                float(metrics["f1"]),
                float(metrics["taux_fp"]),
                int(metrics["total_predictions"]),
                ids_sha256,
                preds_sha256,
                now,
            ),
        )
        conn.commit()


def get_last_tp_submission(
    fingerprint: str,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Récupère la dernière soumission enregistrée pour une empreinte, ou None."""
    init_tp_db(db_path)
    with _get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT fingerprint, recall, precision, f1, taux_fp, total_predictions, ids_sha256, preds_sha256, created_at
            FROM tp_submissions
            WHERE fingerprint = ?
            """,
            (fingerprint,),
        ).fetchone()
    if row is None:
        return None
    return {
        "fingerprint": str(row["fingerprint"]),
        "recall": float(row["recall"]),
        "precision": float(row["precision"]),
        "f1": float(row["f1"]),
        "taux_fp": float(row["taux_fp"]),
        "total_predictions": int(row["total_predictions"]),
        "ids_sha256": str(row["ids_sha256"]),
        "preds_sha256": str(row["preds_sha256"] or ""),
        "created_at": str(row["created_at"]),
    }


def count_daily_submits(fingerprint: str, db_path: Path | None = None) -> int:
    """Compte les soumissions du jour UTC courant pour une empreinte."""
    init_tp_db(db_path)
    today_prefix = datetime.now(_UTC).strftime("%Y-%m-%d")
    with _get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM tp_events
            WHERE token_hash = ? AND type = ? AND created_at LIKE ?
            """,
            (fingerprint, EVENT_SUBMIT_OK, f"{today_prefix}%"),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def record_tp_event(
    fingerprint: str,
    event_type: str,
    db_path: Path | None = None,
) -> None:
    """Enregistre un événement anonymisé dans tp_events."""
    init_tp_db(db_path)
    now = datetime.now(_UTC).isoformat()
    with _get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO tp_events (token_hash, type, created_at) VALUES (?, ?, ?)",
            (fingerprint, event_type, now),
        )
        conn.commit()


def get_tp_stats(db_path: Path | None = None) -> dict[str, Any]:
    """Calcule les statistiques agrégées des événements TP pour /api/admin/tp-stats."""
    init_tp_db(db_path)
    since_24h = (datetime.now(_UTC) - timedelta(hours=STATS_WINDOW_HOURS)).isoformat()
    with _get_connection(db_path) as conn:
        distinct_row = conn.execute(
            "SELECT COUNT(DISTINCT token_hash) AS cnt FROM tp_events WHERE type = ?",
            (EVENT_VERIFY_OK,),
        ).fetchone()
        verify_ok_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tp_events WHERE type = ?",
            (EVENT_VERIFY_OK,),
        ).fetchone()
        verify_err_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tp_events WHERE type = ?",
            (EVENT_VERIFY_ERROR,),
        ).fetchone()
        submit_ok_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tp_events WHERE type = ?",
            (EVENT_SUBMIT_OK,),
        ).fetchone()
        last_24h_rows = conn.execute(
            """
            SELECT type, COUNT(*) AS cnt
            FROM tp_events
            WHERE created_at >= ?
            GROUP BY type
            """,
            (since_24h,),
        ).fetchall()

    last_24h_map = {
        EVENT_VERIFY_OK: 0,
        EVENT_VERIFY_ERROR: 0,
        EVENT_SUBMIT_OK: 0,
    }
    for row in last_24h_rows:
        if row["type"] in last_24h_map:
            last_24h_map[row["type"]] = int(row["cnt"])

    total_verify_ok = int(verify_ok_row["cnt"]) if verify_ok_row else 0
    total_verify_error = int(verify_err_row["cnt"]) if verify_err_row else 0
    total_submit_ok = int(submit_ok_row["cnt"]) if submit_ok_row else 0

    return {
        "distinct_students": int(distinct_row["cnt"]) if distinct_row else 0,
        "total_imports": total_verify_ok,
        "total_errors": total_verify_error,
        "total_submits": total_submit_ok,
        "last_24h": {
            EVENT_VERIFY_OK: last_24h_map[EVENT_VERIFY_OK],
            EVENT_VERIFY_ERROR: last_24h_map[EVENT_VERIFY_ERROR],
            EVENT_SUBMIT_OK: last_24h_map[EVENT_SUBMIT_OK],
            "total": sum(last_24h_map.values()),
        },
    }
