"""
Service de chargement du jeu de test sans étiquettes (/api/tp/test-features)
et d'évaluation des prédictions étudiantes (/api/tp/submit).
Sélectionne un sous-échantillon déterministe dérivé de l'empreinte interne de l'étudiant.
Les étiquettes sont lues uniquement depuis la configuration serveur et jamais journalisées.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.app.config import (
    DEFAULT_STUDENT_SAMPLE_SIZE,
    HEX_BASE,
    METRIC_PRECISION_DIGITS,
    SEED_HEX_PREFIX_LENGTH,
    settings,
)
from backend.app.predictor import FeatureValidationError

FORBIDDEN_FEATURE_KEYS = {"Label", "Target", "Destination Port", "label", "target"}
STUDENT_SAMPLE_SIZE: int = DEFAULT_STUDENT_SAMPLE_SIZE


def _resolve_labels_path() -> Path:
    raw = settings.TP_LABELS_PATH.strip()
    if not raw:
        raise FileNotFoundError("Le jeu de test TP n'est pas configuré.")
    path = Path(raw)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError("Le fichier du jeu de test TP est introuvable.")
    return path


def _read_labels_dataframe() -> pd.DataFrame:
    raw_inline = settings.TP_LABELS_JSON.strip()
    if raw_inline:
        if raw_inline.startswith(("[", "{")):
            df = pd.read_json(io.StringIO(raw_inline))
        else:
            df = pd.read_csv(io.StringIO(raw_inline), low_memory=False)
    else:
        path = _resolve_labels_path()
        if path.suffix.lower() == ".json":
            df = pd.read_json(path)
        else:
            df = pd.read_csv(path, low_memory=False)
    df.columns = df.columns.str.strip()
    if df.empty:
        raise FeatureValidationError("Le fichier de jeu de test TP est vide.")

    df = df.copy()
    if "id" not in df.columns:
        df.insert(0, "id", list(range(1, len(df) + 1)))
    else:
        df["id"] = pd.to_numeric(df["id"], errors="raise").astype(int)
    return df


def _derive_fingerprint_seed(fingerprint: str) -> int:
    """Dérive une graine 32 bits déterministe à partir de l'empreinte SHA-256."""
    digest = hashlib.sha256(fingerprint.strip().encode("utf-8")).hexdigest()
    return int(digest[:SEED_HEX_PREFIX_LENGTH], HEX_BASE)


def _select_student_subset(
    df: pd.DataFrame,
    fingerprint: str,
    sample_size: int = STUDENT_SAMPLE_SIZE,
) -> pd.DataFrame:
    """
    Sélectionne un sous-échantillon déterministe pour l'empreinte fournie.
    Les lignes sont triées par id croissant après tirage sans remise.
    """
    n_rows = min(sample_size, len(df))
    seed = _derive_fingerprint_seed(fingerprint)
    sampled = df.sample(n=n_rows, random_state=seed)
    return sampled.sort_values("id").reset_index(drop=True)


def load_test_features(
    feature_names: list[str],
    fingerprint: str,
    limit: int = STUDENT_SAMPLE_SIZE,
) -> list[dict[str, Any]]:
    """
    Charge le sous-échantillon déterministe associé à `fingerprint` (jusqu'à `limit` lignes)
    et retourne uniquement `id` et les 9 features requises. Aucune étiquette ni Destination Port.
    """
    df_all = _read_labels_dataframe()
    missing = [f for f in feature_names if f not in df_all.columns]
    if missing:
        raise FeatureValidationError(
            f"Colonnes manquantes dans le fichier de test : {missing}"
        )

    df = _select_student_subset(df_all, fingerprint=fingerprint, sample_size=limit)
    ids = df["id"].astype(int).tolist()

    X = df[feature_names].copy()
    for col in feature_names:
        X[col] = pd.to_numeric(X[col], errors="coerce").replace([np.inf, -np.inf], np.nan)

    rows: list[dict[str, Any]] = []
    for idx, row_id in enumerate(ids):
        item: dict[str, Any] = {"id": int(row_id)}
        for col in feature_names:
            if col in FORBIDDEN_FEATURE_KEYS:
                continue
            val = X.iloc[idx][col]
            item[col] = None if pd.isna(val) else float(val)
        rows.append(item)
    return rows


def _extract_ground_truth(df: pd.DataFrame) -> dict[int, int]:
    label_col = None
    for candidate in ("Label", "label", "Target", "target"):
        if candidate in df.columns:
            label_col = candidate
            break
    if label_col is None:
        raise FeatureValidationError("Colonne d'étiquette introuvable dans le jeu de test.")

    ids = df["id"].astype(int).tolist()
    truth: dict[int, int] = {}
    for idx, row_id in enumerate(ids):
        raw = df.iloc[idx][label_col]
        if isinstance(raw, (int, float, np.integer, np.floating)) and not isinstance(raw, bool):
            truth[int(row_id)] = 0 if int(raw) == 0 else 1
        else:
            s = str(raw).strip().upper()
            truth[int(row_id)] = 0 if s in ("BENIGN", "NORMAL", "0") else 1
    return truth


def evaluate_student_submit(
    predictions: list[dict[str, int]],
    fingerprint: str,
    sample_size: int = STUDENT_SAMPLE_SIZE,
) -> dict[str, Any]:
    """
    Calcule uniquement recall, précision, F1 et taux de faux positifs
    sur le sous-échantillon déterministe propre à `fingerprint`.
    Ne renvoie jamais de matrice de confusion ni d'étiquette.
    """
    df_all = _read_labels_dataframe()
    df_student = _select_student_subset(
        df_all, fingerprint=fingerprint, sample_size=sample_size
    )
    truth_map = _extract_ground_truth(df_student)

    seen_ids: set[int] = set()
    vp = fp = vn = fn = 0

    for item in predictions:
        row_id = int(item["id"])
        pred = int(item["pred"])
        if row_id in seen_ids:
            raise FeatureValidationError(f"Identifiant dupliqué dans predictions : {row_id}")
        if row_id not in truth_map:
            raise FeatureValidationError(
                f"Identifiant inconnu ou hors de votre sous-échantillon : {row_id}"
            )
        seen_ids.add(row_id)

        y_true = truth_map[row_id]
        if y_true == 1 and pred == 1:
            vp += 1
        elif y_true == 0 and pred == 1:
            fp += 1
        elif y_true == 0 and pred == 0:
            vn += 1
        elif y_true == 1 and pred == 0:
            fn += 1

    recall = vp / (vp + fn) if (vp + fn) > 0 else 0.0
    precision = vp / (vp + fp) if (vp + fp) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    taux_fp = fp / (fp + vn) if (fp + vn) > 0 else 0.0

    return {
        "recall": round(recall, METRIC_PRECISION_DIGITS),
        "precision": round(precision, METRIC_PRECISION_DIGITS),
        "f1": round(f1, METRIC_PRECISION_DIGITS),
        "taux_fp": round(taux_fp, METRIC_PRECISION_DIGITS),
        "total_predictions": len(predictions),
    }
