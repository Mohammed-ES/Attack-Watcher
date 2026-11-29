"""
Service de vérification automatisée des rendus de TP (Attack Watcher) au format tp-ai-cyber-3.0.
Vérifie le format et le schéma JSON, la cohérence des matrices de confusion (parties 3, 5, 6),
les bornes et le nombre de lignes de partie4_serveur, la structure du CSV (id uniques, pred dans {0, 1})
et la cohérence de partie7_site avec le CSV. Ne stocke aucun fichier sur disque.
"""

from __future__ import annotations

import hmac
import io
import json
from typing import Any

import numpy as np
import pandas as pd

from backend.app.config import (
    EXPECTED_SKLEARN_VERSION,
    EXPECTED_TP_FORMAT,
    METRIC_TOLERANCE,
    PERCENT_MULTIPLIER,
    PERCENTAGE_PRECISION_DIGITS,
)
from backend.app.predictor import FeatureValidationError
from backend.app.tp_store import compute_ids_sha256, compute_preds_sha256

TOLERANCE = METRIC_TOLERANCE
EXPECTED_CSV_COLUMNS: tuple[str, str] = ("id", "pred")
VALID_PRED_VALUES: frozenset[int] = frozenset((0, 1))
NIVEAU_CONCORDANCE_SERVEUR = "concordance_serveur"
NIVEAU_COHERENCE = "coherence"
NIVEAU_LABELS: dict[str, str] = {
    NIVEAU_CONCORDANCE_SERVEUR: "Concordance serveur",
    NIVEAU_COHERENCE: "Cohérence seulement",
}

LEGACY_JSON_KEYS: tuple[str, ...] = (
    "partie3_modele_etudiant",
    "partie4_modele_projet",
    "partie7_application",
)

REQUIRED_SECTION_KEYS: tuple[str, ...] = (
    "partie3_validation_interne",
    "partie4_serveur",
    "partie5_anomalie",
    "partie6_phishing",
    "partie7_site",
)

MATRIX_BLOCKS: tuple[tuple[str, str], ...] = (
    ("partie3_validation_interne", "Partie 3 (validation interne)"),
    ("partie5_anomalie", "Partie 5 (anomalie)"),
    ("partie6_phishing", "Partie 6 (phishing)"),
)

MATRIX_COUNT_KEYS: tuple[str, ...] = ("vp", "fp", "vn", "fn")
MATRIX_REQUIRED_RATE_KEYS: tuple[str, ...] = (
    "recall_positif",
    "precision_positif",
    "taux_fp",
)
PARTIE4_COMPARE_RATE_KEYS: tuple[str, ...] = (
    "recall",
    "precision",
    "f1",
    "taux_fp",
)
OPTIONAL_RATE_KEYS: tuple[str, ...] = (
    "accuracy",
    "f1",
    "f1_positif",
    "f1_score",
    "recall",
    "precision",
)

PARTIE4_NOTE = (
    "Le vérificateur ne peut pas contrôler partie4_serveur contre les étiquettes du serveur "
    "(il n'a pas l'identité de l'étudiant)."
)

TP_LIMITATIONS: list[str] = [
    "Sans jeton de séance authentifié lors de l'envoi, la vérification du bloc serveur porte sur les bornes des métriques et la correspondance du nombre de lignes avec le CSV.",
    "La reproductibilité avec le modèle (model.joblib) n'est pas contrôlée à cette étape (le CSV contient uniquement id et pred).",
    "Les parties 3 (validation interne), 5 (anomalie) et 6 (phishing) sont vérifiées uniquement sur la cohérence interne de leur matrice de confusion.",
]


def _is_non_neg_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _is_pos_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val > 0


def _is_rate(val: Any) -> bool:
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and not np.isnan(float(val))
        and not np.isinf(float(val))
        and 0.0 <= float(val) <= 1.0
    )


def _parse_strict_int_series(series: pd.Series) -> tuple[list[int] | None, str | None]:
    """Convertit une série pandas en liste d'entiers stricts (refuse NaN, booléens et décimales)."""
    values: list[int] = []
    for idx, val in enumerate(series):
        if pd.isna(val) or isinstance(val, bool):
            return None, f"valeur manquante ou invalide à la ligne {idx + 1}"
        if isinstance(val, (int, np.integer)):
            values.append(int(val))
            continue
        if isinstance(val, (float, np.floating)):
            if np.isnan(val) or np.isinf(val) or float(val) != float(int(val)):
                return None, f"valeur non entière ({val!r}) à la ligne {idx + 1}"
            values.append(int(val))
            continue
        raw_str = str(val).strip()
        if not raw_str:
            return None, f"valeur vide à la ligne {idx + 1}"
        try:
            values.append(int(raw_str))
        except ValueError:
            return None, f"valeur non entière ({val!r}) à la ligne {idx + 1}"
    return values, None


def verify_tp_submission(
    json_bytes: bytes,
    csv_bytes: bytes,
    stored_submission: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Vérifie un rendu de TP étudiant au format tp-ai-cyber-3.0 :
    1. Format JSON == 'tp-ai-cyber-3.0', sklearn_version == '1.6.1' et présence des 5 sections.
    2. Cohérence des matrices (parties 3, 5, 6) : vp+fn+fp+vn > 0, recall_positif, taux_fp, precision_positif à 0,0001 près.
    3. Partie 4 : toutes les valeurs de métriques dans [0, 1], total_predictions == nombre de lignes du CSV,
       et comparaison avec la dernière soumission serveur si disponible (sinon avertissement).
    4. CSV : colonnes exactement ['id', 'pred'], id uniques, pred dans {0, 1}, nombre de lignes == partie4_serveur.total_predictions,
       et ids_sha256 égal à la soumission enregistrée si disponible.
    5. Partie 7 : partie7_site.lignes == nombre de lignes du CSV et partie7_site.classees_ddos == nombre de pred == 1.
    """
    try:
        data = json.loads(json_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise FeatureValidationError("Fichier JSON invalide ou illisible.") from exc

    if not isinstance(data, dict):
        raise FeatureValidationError("Le fichier JSON doit contenir un objet à la racine.")

    try:
        df = pd.read_csv(io.BytesIO(csv_bytes), low_memory=False)
    except (OSError, ValueError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise FeatureValidationError("Impossible de lire le fichier CSV fourni.") from exc

    if df.empty:
        raise FeatureValidationError("Le fichier CSV fourni est vide.")

    df.columns = df.columns.str.strip()
    missing_cols = [col for col in EXPECTED_CSV_COLUMNS if col not in df.columns]
    if missing_cols:
        raise FeatureValidationError(
            f"Colonnes requises manquantes dans le fichier CSV : {missing_cols}. "
            f"Colonnes attendues : {list(EXPECTED_CSV_COLUMNS)}"
        )

    total_rows = len(df)
    checks: list[dict[str, Any]] = []
    schema_errors: list[str] = []

    declared_format = data.get("format")
    legacy_present = [k for k in LEGACY_JSON_KEYS if k in data]
    if declared_format != EXPECTED_TP_FORMAT or legacy_present:
        if legacy_present:
            schema_errors.append(
                f"Ancien format de TP détecté ({', '.join(legacy_present)}). "
                f"Veuillez exporter vos fichiers au format '{EXPECTED_TP_FORMAT}'."
            )
        else:
            schema_errors.append(
                f"Format JSON refusé : format={declared_format!r} "
                f"(attendu : '{EXPECTED_TP_FORMAT}'). Les anciens formats ne sont plus acceptés."
            )

    declared_sklearn = (
        str(data.get("sklearn_version", "")).strip()
        if isinstance(data.get("sklearn_version"), str)
        else ""
    )
    if data.get("sklearn_version") != EXPECTED_SKLEARN_VERSION:
        schema_errors.append(
            f"'sklearn_version' doit valoir '{EXPECTED_SKLEARN_VERSION}' "
            f"(reçu : {data.get('sklearn_version')!r})"
        )

    for section_key in REQUIRED_SECTION_KEYS:
        if section_key not in data:
            schema_errors.append(f"Clé obligatoire manquante : '{section_key}'")
        elif not isinstance(data[section_key], dict):
            schema_errors.append(f"'{section_key}' doit être un objet JSON")

    for block_key, _ in MATRIX_BLOCKS:
        block = data.get(block_key)
        if not isinstance(block, dict):
            continue
        for count_key in MATRIX_COUNT_KEYS:
            if count_key not in block or not _is_non_neg_int(block[count_key]):
                schema_errors.append(f"'{block_key}.{count_key}' doit être un entier >= 0")
        for rate_key in MATRIX_REQUIRED_RATE_KEYS:
            if rate_key not in block or not _is_rate(block[rate_key]):
                schema_errors.append(
                    f"'{block_key}.{rate_key}' doit être un nombre entre 0 et 1"
                )
        for opt_rate in OPTIONAL_RATE_KEYS:
            if opt_rate in block and not _is_rate(block[opt_rate]):
                schema_errors.append(
                    f"'{block_key}.{opt_rate}' doit être un nombre entre 0 et 1"
                )

    p4 = data.get("partie4_serveur")
    if isinstance(p4, dict):
        if "total_predictions" not in p4 or not _is_pos_int(p4["total_predictions"]):
            schema_errors.append(
                "'partie4_serveur.total_predictions' doit être un entier > 0"
            )
        p4_rate_keys = [k for k in p4 if k != "total_predictions"]
        if not p4_rate_keys:
            schema_errors.append(
                "'partie4_serveur' doit contenir les métriques renvoyées par le serveur"
            )
        for k in p4_rate_keys:
            if not _is_rate(p4[k]):
                schema_errors.append(
                    f"'partie4_serveur.{k}' doit être un nombre entre 0 et 1"
                )

    p7 = data.get("partie7_site")
    if isinstance(p7, dict):
        for p7_key in ("lignes", "classees_ddos"):
            if p7_key not in p7 or not _is_non_neg_int(p7[p7_key]):
                schema_errors.append(f"'partie7_site.{p7_key}' doit être un entier >= 0")

    schema_passed = len(schema_errors) == 0
    checks.append({
        "id": "schema_json",
        "label": "1. Format et schéma du JSON (tp-ai-cyber-3.0)",
        "passed": schema_passed,
        "status": "pass" if schema_passed else "fail",
        "numeric": True,
        "detail": (
            f"Format '{EXPECTED_TP_FORMAT}', sklearn '{EXPECTED_SKLEARN_VERSION}' et clés obligatoires conformes."
            if schema_passed
            else "Erreurs de schéma : " + " ; ".join(schema_errors)
        ),
    })

    for block_key, block_label in MATRIX_BLOCKS:
        block = data.get(block_key)
        if (
            not isinstance(block, dict)
            or not all(
                k in block and _is_non_neg_int(block[k]) for k in MATRIX_COUNT_KEYS
            )
            or not all(
                k in block and _is_rate(block[k]) for k in MATRIX_REQUIRED_RATE_KEYS
            )
        ):
            checks.append({
                "id": f"coherence_{block_key}",
                "label": f"2. Cohérence de la matrice — {block_label}",
                "passed": False,
                "status": "fail",
                "numeric": True,
                "detail": f"Bloc '{block_key}' absent ou incomplet pour le calcul de cohérence.",
            })
            continue

        vp = int(block["vp"])
        fp = int(block["fp"])
        vn = int(block["vn"])
        fn = int(block["fn"])
        recall_val = float(block["recall_positif"])
        precision_val = float(block["precision_positif"])
        taux_fp_val = float(block["taux_fp"])

        block_issues: list[str] = []
        total_matrix = vp + fn + fp + vn
        if total_matrix <= 0:
            block_issues.append("vp + fn + fp + vn doit être > 0")

        if vp + fn == 0:
            block_issues.append("vp + fn = 0 (impossible de vérifier recall_positif)")
        else:
            expected_recall = vp / (vp + fn)
            if abs(recall_val - expected_recall) > TOLERANCE:
                block_issues.append(
                    f"recall_positif déclaré={recall_val:.4f} vs attendu={expected_recall:.4f} (écart > {TOLERANCE})"
                )

        if fp + vn == 0:
            block_issues.append("fp + vn = 0 (impossible de vérifier taux_fp)")
        else:
            expected_taux_fp = fp / (fp + vn)
            if abs(taux_fp_val - expected_taux_fp) > TOLERANCE:
                block_issues.append(
                    f"taux_fp déclaré={taux_fp_val:.4f} vs attendu={expected_taux_fp:.4f} (écart > {TOLERANCE})"
                )

        expected_precision = (vp / (vp + fp)) if (vp + fp) > 0 else 0.0
        if abs(precision_val - expected_precision) > TOLERANCE:
            block_issues.append(
                f"precision_positif déclaré={precision_val:.4f} vs attendu={expected_precision:.4f} (écart > {TOLERANCE})"
            )

        ok = len(block_issues) == 0
        checks.append({
            "id": f"coherence_{block_key}",
            "label": f"2. Cohérence de la matrice — {block_label}",
            "passed": ok,
            "status": "pass" if ok else "fail",
            "numeric": True,
            "detail": (
                f"recall_positif={recall_val:.4f}, precision_positif={precision_val:.4f} "
                f"et taux_fp={taux_fp_val:.4f} cohérents à {TOLERANCE} près."
                if ok
                else "Incohérence : " + " ; ".join(block_issues)
            ),
        })

    csv_issues: list[str] = []
    if list(df.columns) != list(EXPECTED_CSV_COLUMNS):
        csv_issues.append(
            f"les colonnes du CSV doivent être exactement {list(EXPECTED_CSV_COLUMNS)} "
            f"(reçu : {list(df.columns)})"
        )

    ids_list, id_err = _parse_strict_int_series(df["id"])
    csv_ids_sha256: str | None = None
    if id_err is not None or ids_list is None:
        csv_issues.append(f"colonne 'id' invalide ({id_err})")
    elif len(set(ids_list)) != len(ids_list):
        csv_issues.append("la colonne 'id' contient des identifiants dupliqués")
    else:
        csv_ids_sha256 = compute_ids_sha256(ids_list)

    preds_list, pred_err = _parse_strict_int_series(df["pred"])
    ddos_pred_count: int | None = None
    csv_preds_sha256: str | None = None
    if pred_err is not None or preds_list is None:
        csv_issues.append(f"colonne 'pred' invalide ({pred_err})")
    else:
        invalid_preds = [v for v in preds_list if v not in VALID_PRED_VALUES]
        if invalid_preds:
            csv_issues.append(
                f"la colonne 'pred' doit contenir uniquement 0 ou 1 (valeur invalide : {invalid_preds[0]!r})"
            )
        else:
            ddos_pred_count = sum(1 for v in preds_list if v == 1)
            if csv_ids_sha256 is not None and ids_list is not None:
                csv_preds_sha256 = compute_preds_sha256(
                    zip(ids_list, preds_list, strict=True)
                )

    p4_issues: list[str] = []
    if not isinstance(p4, dict):
        p4_issues.append("bloc 'partie4_serveur' absent ou invalide")
    else:
        p4_total = p4.get("total_predictions")
        if not _is_pos_int(p4_total):
            p4_issues.append("'total_predictions' doit être un entier > 0")
        elif int(p4_total) != total_rows:
            p4_issues.append(
                f"total_predictions ({p4_total}) != nombre de lignes du CSV ({total_rows})"
            )
            csv_issues.append(
                f"nombre de lignes du CSV ({total_rows}) != partie4_serveur.total_predictions ({p4_total})"
            )

        p4_rate_keys = [k for k in p4 if k != "total_predictions"]
        if not p4_rate_keys:
            p4_issues.append("aucune métrique entre 0 et 1 présente dans 'partie4_serveur'")
        for k in p4_rate_keys:
            if not _is_rate(p4[k]):
                p4_issues.append(f"'{k}' ({p4[k]!r}) doit être compris entre 0 et 1")

        if stored_submission is not None:
            stored_total = int(stored_submission["total_predictions"])
            if _is_pos_int(p4_total) and int(p4_total) != stored_total:
                p4_issues.append(
                    f"total_predictions déclaré ({p4_total}) != soumission enregistrée ({stored_total})"
                )
            for metric_key in PARTIE4_COMPARE_RATE_KEYS:
                if metric_key not in p4 or not _is_rate(p4[metric_key]):
                    p4_issues.append(
                        f"métrique '{metric_key}' manquante ou invalide dans 'partie4_serveur'"
                    )
                else:
                    declared_val = float(p4[metric_key])
                    expected_val = float(stored_submission[metric_key])
                    if abs(declared_val - expected_val) > TOLERANCE:
                        p4_issues.append(
                            f"{metric_key} déclaré={declared_val:.4f} vs enregistré={expected_val:.4f} (écart > {TOLERANCE})"
                        )

    if stored_submission is not None and csv_ids_sha256 is not None:
        expected_ids_sha = str(stored_submission["ids_sha256"])
        if not hmac.compare_digest(csv_ids_sha256, expected_ids_sha):
            csv_issues.append(
                "les identifiants 'id' du CSV ne correspondent pas au sous-échantillon de la soumission enregistrée"
            )
            p4_issues.append(
                "le hachage des 'id' du CSV ne correspond pas à la soumission enregistrée sur le serveur"
            )

    if stored_submission is not None and csv_preds_sha256 is not None:
        expected_preds_sha = str(stored_submission.get("preds_sha256") or "")
        if not hmac.compare_digest(csv_preds_sha256, expected_preds_sha):
            p4_issues.append(
                "les prédictions (id, pred) du CSV ont été modifiées par rapport à la soumission enregistrée sur le serveur (preds_sha256 différent)"
            )

    p4_ok = len(p4_issues) == 0
    if not p4_ok:
        p4_status = "fail"
        p4_detail = "Incohérence Partie 4 : " + " ; ".join(p4_issues)
    elif stored_submission is not None:
        p4_status = "pass"
        p4_detail = (
            f"Concordance vérifiée avec la dernière soumission serveur "
            f"(total_predictions={total_rows}, ids_sha256 et preds_sha256 identiques)."
        )
    else:
        p4_status = "warning"
        p4_detail = (
            f"Métriques dans [0, 1] et total_predictions={total_rows} cohérent avec le CSV. "
            f"Avertissement : aucune soumission serveur enregistrée pour vérification directe."
        )

    checks.append({
        "id": "coherence_partie4_serveur",
        "label": "3. Partie 4 (serveur) — Métriques et nombre de prédictions",
        "passed": p4_ok,
        "status": p4_status,
        "numeric": True,
        "detail": p4_detail,
    })

    csv_ok = len(csv_issues) == 0
    checks.append({
        "id": "coherence_csv",
        "label": "4. Fichier CSV — Colonnes id/pred, unicité et valeurs",
        "passed": csv_ok,
        "status": "pass" if csv_ok else "fail",
        "numeric": True,
        "detail": (
            f"{total_rows} lignes valides, colonnes ['id', 'pred'], id uniques et pred dans {{0, 1}}."
            if csv_ok
            else "Incohérence CSV : " + " ; ".join(csv_issues)
        ),
    })

    p7_issues: list[str] = []
    if not isinstance(p7, dict):
        p7_issues.append("bloc 'partie7_site' absent ou invalide")
    else:
        p7_lignes = p7.get("lignes")
        p7_ddos = p7.get("classees_ddos")
        if not _is_non_neg_int(p7_lignes):
            p7_issues.append("'partie7_site.lignes' doit être un entier >= 0")
        elif int(p7_lignes) != total_rows:
            p7_issues.append(
                f"partie7_site.lignes ({p7_lignes}) != nombre de lignes du CSV ({total_rows})"
            )

        if not _is_non_neg_int(p7_ddos):
            p7_issues.append("'partie7_site.classees_ddos' doit être un entier >= 0")
        elif ddos_pred_count is None:
            p7_issues.append("impossible de comparer classees_ddos car la colonne 'pred' est invalide")
        elif int(p7_ddos) != ddos_pred_count:
            p7_issues.append(
                f"partie7_site.classees_ddos ({p7_ddos}) != nombre de lignes où pred == 1 ({ddos_pred_count})"
            )

    p7_ok = len(p7_issues) == 0
    checks.append({
        "id": "coherence_partie7_site",
        "label": "5. Partie 7 (site) — Cohérence avec le CSV (lignes et classees_ddos)",
        "passed": p7_ok,
        "status": "pass" if p7_ok else "fail",
        "numeric": True,
        "detail": (
            f"lignes={total_rows} et classees_ddos={ddos_pred_count} cohérents avec le CSV."
            if p7_ok
            else "Incohérence Partie 7 : " + " ; ".join(p7_issues)
        ),
    })

    numeric_checks = [c for c in checks if c["numeric"]]
    score = sum(1 for c in numeric_checks if c["passed"])
    max_score = len(numeric_checks)
    percentage = (
        round((score / max_score) * PERCENT_MULTIPLIER, PERCENTAGE_PRECISION_DIGITS)
        if max_score > 0
        else 0.0
    )

    metrics_by_part: list[dict[str, Any]] = []
    for block_key, block_label in MATRIX_BLOCKS:
        block = data.get(block_key)
        if isinstance(block, dict):
            metrics_by_part.append({
                "key": block_key,
                "label": block_label,
                "vp": block.get("vp") if _is_non_neg_int(block.get("vp")) else None,
                "fp": block.get("fp") if _is_non_neg_int(block.get("fp")) else None,
                "vn": block.get("vn") if _is_non_neg_int(block.get("vn")) else None,
                "fn": block.get("fn") if _is_non_neg_int(block.get("fn")) else None,
                "recall": (
                    float(block["recall_positif"])
                    if _is_rate(block.get("recall_positif"))
                    else None
                ),
                "taux_fp": (
                    float(block["taux_fp"]) if _is_rate(block.get("taux_fp")) else None
                ),
                "accuracy": (
                    float(block["accuracy"]) if _is_rate(block.get("accuracy")) else None
                ),
                "precision": (
                    float(block["precision_positif"])
                    if _is_rate(block.get("precision_positif"))
                    else None
                ),
                "f1": (
                    float(block["f1_positif"])
                    if _is_rate(block.get("f1_positif"))
                    else (float(block["f1"]) if _is_rate(block.get("f1")) else None)
                ),
                "total_predictions": None,
                "lignes": None,
                "classees_ddos": None,
            })

    if isinstance(p4, dict):
        p4_recall = p4.get("recall", p4.get("recall_positif"))
        p4_precision = p4.get("precision", p4.get("precision_positif"))
        p4_f1 = p4.get("f1", p4.get("f1_positif", p4.get("f1_score")))
        p4_total_val = p4.get("total_predictions")
        metrics_by_part.insert(
            1,
            {
                "key": "partie4_serveur",
                "label": "Partie 4 (serveur)",
                "vp": None,
                "fp": None,
                "vn": None,
                "fn": None,
                "recall": float(p4_recall) if _is_rate(p4_recall) else None,
                "taux_fp": float(p4["taux_fp"]) if _is_rate(p4.get("taux_fp")) else None,
                "accuracy": float(p4["accuracy"]) if _is_rate(p4.get("accuracy")) else None,
                "precision": float(p4_precision) if _is_rate(p4_precision) else None,
                "f1": float(p4_f1) if _is_rate(p4_f1) else None,
                "total_predictions": int(p4_total_val) if _is_pos_int(p4_total_val) else None,
                "lignes": None,
                "classees_ddos": None,
            },
        )

    if isinstance(p7, dict):
        metrics_by_part.append({
            "key": "partie7_site",
            "label": "Partie 7 (site)",
            "vp": None,
            "fp": None,
            "vn": None,
            "fn": None,
            "recall": None,
            "taux_fp": None,
            "accuracy": None,
            "precision": None,
            "f1": None,
            "total_predictions": None,
            "lignes": int(p7["lignes"]) if _is_non_neg_int(p7.get("lignes")) else None,
            "classees_ddos": (
                int(p7["classees_ddos"]) if _is_non_neg_int(p7.get("classees_ddos")) else None
            ),
        })

    empty_p7_fields: list[str] = []
    if isinstance(p7, dict):
        for k, v in p7.items():
            if (
                v is None
                or (isinstance(v, str) and v.strip() == "")
                or (isinstance(v, (list, dict)) and len(v) == 0)
            ):
                empty_p7_fields.append(k)

    niveau_verification = (
        NIVEAU_CONCORDANCE_SERVEUR
        if stored_submission is not None
        else NIVEAU_COHERENCE
    )

    return {
        "format": str(declared_format) if isinstance(declared_format, str) else None,
        "etudiant": str(data.get("etudiant") or data.get("nom") or "").strip() or None,
        "sklearn_version": declared_sklearn or None,
        "niveau_verification": niveau_verification,
        "niveau_verification_label": NIVEAU_LABELS[niveau_verification],
        "score": score,
        "max_score": max_score,
        "percentage": percentage,
        "all_numeric_passed": score == max_score,
        "total_csv_rows": total_rows,
        "partie4_note": PARTIE4_NOTE,
        "checks": checks,
        "metrics_by_part": metrics_by_part,
        "empty_partie7_fields": empty_p7_fields,
        "limitations": TP_LIMITATIONS,
    }
