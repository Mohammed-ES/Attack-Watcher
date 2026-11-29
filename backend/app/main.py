"""
Application FastAPI principale pour Attack Watcher.
API REST pour la détection DDoS basée sur un modèle Random Forest et SimpleImputer.
"""

from __future__ import annotations

import hmac
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    File,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import (
    ANONYMOUS_ACTOR,
    BEARER_PREFIX,
    BYTES_PER_MB,
    TRAIN_SAMPLE_FILENAME,
    settings,
)
from backend.app.predictor import (
    AttackPredictor,
    FeatureValidationError,
    ModelLoadError,
)
from backend.app.schemas import (
    CsvPredictionResponse,
    FeatureImportanceItem,
    HealthResponse,
    ModelInfoResponse,
    SinglePredictionRequest,
    SinglePredictionResponse,
    TpStatsResponse,
    TpSubmitRequest,
    TpSubmitResponse,
    TpTestFeaturesResponse,
    TpVerifyResponse,
)
from backend.app.tp_service import evaluate_student_submit, load_test_features
from backend.app.tp_store import (
    EVENT_SUBMIT_OK,
    EVENT_TRAIN_DOWNLOAD_OK,
    EVENT_VERIFY_ERROR,
    EVENT_VERIFY_OK,
    SeanceNotConfiguredError,
    compute_fingerprint,
    compute_ids_sha256,
    compute_preds_sha256,
    count_daily_submits,
    get_last_tp_submission,
    get_tp_stats,
    init_tp_db,
    record_tp_event,
    save_tp_submission,
    verify_google_access_token,
    verify_seance_code,
)
from backend.app.tp_train import (
    TrainSampleNotConfiguredError,
    TrainSampleUnavailableError,
    get_train_sample_bytes,
)
from backend.app.tp_verifier import verify_tp_submission

predictor_service: AttackPredictor | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialise le moteur d'inférence et la base de suivi TP au démarrage."""
    global predictor_service
    init_tp_db()
    try:
        predictor_service = AttackPredictor()
    except (ModelLoadError, FileNotFoundError, OSError):
        predictor_service = None
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.PROJECT_VERSION,
    description="API de détection d'attaques DDoS par Machine Learning.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_predictor() -> AttackPredictor:
    """Fournisseur d'accès au service d'inférence avec vérification d'état (503 si indisponible)."""
    global predictor_service
    if predictor_service is None or not predictor_service.est_pret:
        try:
            predictor_service = AttackPredictor(
                model_path=settings.MODEL_PATH,
                features_path=settings.FEATURES_PATH,
            )
        except (ModelLoadError, FileNotFoundError, OSError) as exc:
            predictor_service = None
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le modèle ML n'est pas chargé ou est indisponible.",
            ) from exc

    if not predictor_service.est_pret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le service d'inférence ML n'est pas prêt.",
        )

    return predictor_service


@app.get(f"{settings.API_PREFIX}/health", response_model=HealthResponse, tags=["Système"])
async def health_check() -> HealthResponse:
    """Vérifie l'état opérationnel de l'API et du modèle ML (signale status='degraded' si non chargé)."""
    is_ready = False
    model_name = None
    try:
        pred = get_predictor()
        is_ready = pred.est_pret
        model_name = pred.nom_modele
    except HTTPException:
        is_ready = False

    return HealthResponse(
        status="healthy" if is_ready else "degraded",
        version=settings.PROJECT_VERSION,
        model_loaded=is_ready,
        model_name=model_name,
    )


@app.get(f"{settings.API_PREFIX}/model-info", response_model=ModelInfoResponse, tags=["Modèle ML"])
async def get_model_info() -> ModelInfoResponse:
    """Lit features.json et renvoie les métadonnées, métriques externes et limitations."""
    pred = get_predictor()
    info = pred.model_info
    return ModelInfoResponse(
        version=info.get("version", settings.PROJECT_VERSION),
        date_entrainement=info.get("date_entrainement", ""),
        sklearn_version=info.get("sklearn_version"),
        modele=info.get("modele"),
        features=pred.feature_names,
        classes=info.get("classes"),
        datasets_entrainement=info.get("datasets_entrainement", []),
        dataset_test_externe=info.get("dataset_test_externe", ""),
        metriques_test_externe=info.get("metriques_test_externe", {}),
        metriques_test_externe_normal_2017_seul=info.get(
            "metriques_test_externe_normal_2017_seul", {}
        ),
        limitations=info.get("limitations", []),
    )


@app.get(
    f"{settings.API_PREFIX}/feature-importance",
    response_model=list[FeatureImportanceItem],
    tags=["Modèle ML"],
)
async def get_feature_importance() -> list[FeatureImportanceItem]:
    """Retourne les 9 features et leurs importances triées par ordre décroissant."""
    pred = get_predictor()
    try:
        items = pred.obtenir_importances()
        return [FeatureImportanceItem(**item) for item in items]
    except (RuntimeError, ValueError, AttributeError) as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Impossible d'extraire l'importance des variables.",
        ) from err


@app.post(f"{settings.API_PREFIX}/predict", response_model=SinglePredictionResponse, tags=["Inférence"])
async def predict_single(payload: SinglePredictionRequest) -> SinglePredictionResponse:
    """Prédiction unitaire sur les 9 features réseau requises."""
    pred = get_predictor()
    try:
        resultat = pred.predire_unitaire(payload.to_features_dict())
        return SinglePredictionResponse(**resultat)
    except FeatureValidationError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except (RuntimeError, ValueError) as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur interne lors de l'inférence.",
        ) from err


@app.post(f"{settings.API_PREFIX}/predict-csv", response_model=CsvPredictionResponse, tags=["Inférence"])
async def predict_csv(
    file: Annotated[UploadFile, File(description="Fichier CSV de flux réseau")]
) -> CsvPredictionResponse:
    """Analyse un fichier CSV par lot (taille max: 50 Mo, réponse 413 si dépassée)."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Format de fichier invalide. Seuls les fichiers .csv sont acceptés.",
        )

    contenu = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(contenu) > settings.MAX_UPLOAD_SIZE:
        max_mb = settings.MAX_UPLOAD_SIZE // BYTES_PER_MB
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier trop volumineux. La taille maximale autorisée est de {max_mb} Mo.",
        )

    pred = get_predictor()

    try:
        summary, rows, top_suspicious, score_histogram, _ = pred.predire_csv(contenu)
        return CsvPredictionResponse(
            summary=summary,
            rows=rows,
            filename=file.filename,
            top_suspicious=top_suspicious,
            score_histogram=score_histogram,
        )
    except FeatureValidationError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except (RuntimeError, ValueError) as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du traitement du fichier CSV.",
        ) from err


@app.post(f"{settings.API_PREFIX}/download-annotated-csv", tags=["Inférence"])
async def download_annotated_csv(
    file: Annotated[UploadFile, File(description="Fichier CSV de flux réseau")]
) -> Response:
    """Traite le CSV et retourne le fichier enrichi en téléchargement (limite : 50 Mo)."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Seuls les fichiers .csv sont acceptés pour le téléchargement enrichi.",
        )

    contenu = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(contenu) > settings.MAX_UPLOAD_SIZE:
        max_mb = settings.MAX_UPLOAD_SIZE // BYTES_PER_MB
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier trop volumineux. La taille maximale autorisée est de {max_mb} Mo.",
        )

    pred = get_predictor()

    try:
        _, _, _, _, csv_str = pred.predire_csv(contenu)
        nom_sortie = f"resultats_{file.filename}"
        return Response(
            content=csv_str,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{nom_sortie}"'},
        )
    except FeatureValidationError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except (RuntimeError, ValueError) as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la génération du fichier annoté.",
        ) from err


def _extract_bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith(BEARER_PREFIX):
        tok = authorization[len(BEARER_PREFIX) :].strip()
        if tok:
            return tok
    return None


def require_seance_session(
    authorization: str | None = Header(default=None),
    x_code_seance: str | None = Header(default=None, alias="X-Code-Seance"),
) -> str:
    """
    Dépendance unique d'authentification étudiante :
    1. Vérifie le jeton OAuth Google (401 si absent, invalide ou expiré).
    2. Vérifie le code de séance X-Code-Seance et sa date limite (403 si absent, faux ou expiré).
    3. Calcule l'empreinte interne SHA-256(sub + SEANCE_SALT) (503 si SEANCE_SALT est vide).
    """
    raw_token = _extract_bearer_token(authorization)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton OAuth Google requis dans l'en-tête Authorization.",
        )

    try:
        stable_id = verify_google_access_token(raw_token)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton OAuth Google invalide ou expiré.",
        ) from None

    try:
        verify_seance_code(x_code_seance)
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Code de séance invalide ou séance fermée.",
        ) from None

    try:
        return compute_fingerprint(stable_id)
    except SeanceNotConfiguredError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service de séance non configuré.",
        ) from None


def _resolve_verify_session(
    authorization: str | None,
    x_code_seance: str | None,
) -> tuple[str, dict[str, int | float | str] | None]:
    """
    Résout l'identifiant anonymisé et la dernière soumission enregistrée pour /api/tp/verify :
    - Si le jeton OAuth Google est valide et que SEANCE_SALT est configuré, calcule l'empreinte.
    - Si en plus X-Code-Seance est valide, récupère la dernière soumission de tp_submissions.
    - Ne hache ni ne stocke jamais le jeton Bearer brut.
    """
    raw_token = _extract_bearer_token(authorization)
    if not raw_token:
        return ANONYMOUS_ACTOR, None
    try:
        stable_id = verify_google_access_token(raw_token)
        fingerprint = compute_fingerprint(stable_id)
    except (ValueError, SeanceNotConfiguredError):
        return ANONYMOUS_ACTOR, None

    try:
        verify_seance_code(x_code_seance)
    except PermissionError:
        return fingerprint, None

    return fingerprint, get_last_tp_submission(fingerprint)


def require_admin_token(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> None:
    """Vérifie le jeton d'administration ADMIN_TOKEN."""
    expected = settings.ADMIN_TOKEN.strip()
    provided = None
    if x_admin_token and x_admin_token.strip():
        provided = x_admin_token.strip()
    else:
        provided = _extract_bearer_token(authorization)

    if not expected or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Accès administrateur refusé.",
        )


@app.post(f"{settings.API_PREFIX}/tp/verify", response_model=TpVerifyResponse, tags=["Vérification TP"])
async def verify_tp(
    json_file: Annotated[UploadFile, File(description="Fichier JSON resultats_TP_NOM.json")],
    csv_file: Annotated[UploadFile, File(description="Fichier CSV predictions_TP_NOM.csv")],
    authorization: str | None = Header(default=None),
    x_code_seance: str | None = Header(default=None, alias="X-Code-Seance"),
) -> TpVerifyResponse:
    """Vérifie un rendu de TP étudiant (resultats_TP_NOM.json + predictions_TP_NOM.csv)."""
    actor_id, stored_submission = _resolve_verify_session(authorization, x_code_seance)

    if not json_file.filename or not json_file.filename.lower().endswith(".json"):
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Format invalide pour json_file. Un fichier .json est attendu.",
        )
    if not csv_file.filename or not csv_file.filename.lower().endswith(".csv"):
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Format invalide pour csv_file. Un fichier .csv est attendu.",
        )

    max_tp_mb = settings.TP_MAX_UPLOAD_SIZE // BYTES_PER_MB

    json_bytes = await json_file.read(settings.TP_MAX_UPLOAD_SIZE + 1)
    if len(json_bytes) > settings.TP_MAX_UPLOAD_SIZE:
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier JSON trop volumineux. La taille maximale autorisée pour le TP est de {max_tp_mb} Mo.",
        )

    csv_bytes = await csv_file.read(settings.TP_MAX_UPLOAD_SIZE + 1)
    if len(csv_bytes) > settings.TP_MAX_UPLOAD_SIZE:
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier CSV trop volumineux. La taille maximale autorisée pour le TP est de {max_tp_mb} Mo.",
        )

    try:
        report = verify_tp_submission(
            json_bytes,
            csv_bytes,
            stored_submission=stored_submission,
        )
        record_tp_event(actor_id, EVENT_VERIFY_OK)
        return TpVerifyResponse(**report)
    except FeatureValidationError as err:
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except (RuntimeError, ValueError) as err:
        record_tp_event(actor_id, EVENT_VERIFY_ERROR)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la vérification du TP.",
        ) from err


@app.get(
    f"{settings.API_PREFIX}/tp/test-features",
    response_model=TpTestFeaturesResponse,
    tags=["Vérification TP"],
)
async def get_tp_test_features(
    fingerprint: Annotated[str, Depends(require_seance_session)],
) -> TpTestFeaturesResponse:
    """
    Renvoie le sous-échantillon déterministe (150 lignes) associé à l'empreinte de l'étudiant
    avec un id et les 9 features uniquement. Aucune étiquette, aucun Label, aucun Target.
    """
    pred = get_predictor()
    try:
        rows = load_test_features(
            pred.feature_names,
            fingerprint=fingerprint,
            limit=settings.TP_STUDENT_SAMPLE_SIZE,
        )
        return TpTestFeaturesResponse(
            count=len(rows),
            features=pred.feature_names,
            rows=rows,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Jeu de test non configuré.",
        ) from None
    except FeatureValidationError as err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(err),
        ) from err


@app.get(
    f"{settings.API_PREFIX}/tp/train-sample",
    tags=["Vérification TP"],
)
async def get_tp_train_sample(
    fingerprint: Annotated[str, Depends(require_seance_session)],
) -> Response:
    """
    Télécharge l'échantillon d'entraînement CSV depuis le dataset privé Hugging Face.
    Protégé par l'authentification Google OAuth et le code de séance.
    """
    try:
        csv_bytes = get_train_sample_bytes()
    except (TrainSampleNotConfiguredError, TrainSampleUnavailableError) as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(err),
        ) from None

    record_tp_event(fingerprint, EVENT_TRAIN_DOWNLOAD_OK)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={TRAIN_SAMPLE_FILENAME}"
        },
    )


@app.post(
    f"{settings.API_PREFIX}/tp/submit",
    response_model=TpSubmitResponse,
    tags=["Vérification TP"],
)
async def submit_tp_predictions(
    payload: TpSubmitRequest,
    fingerprint: Annotated[str, Depends(require_seance_session)],
) -> TpSubmitResponse:
    """
    Évalue les prédictions étudiantes ({id, pred}) sur le sous-échantillon de l'étudiant.
    Limite : 5 soumissions par jour UTC et par empreinte (429 au-delà).
    Renvoie uniquement recall, précision, F1 et taux de faux positifs.
    """
    if count_daily_submits(fingerprint) >= settings.TP_DAILY_SUBMIT_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Limite quotidienne de soumissions atteinte pour aujourd'hui.",
        )

    try:
        metrics = evaluate_student_submit(
            [{"id": item.id, "pred": item.pred} for item in payload.predictions],
            fingerprint=fingerprint,
            sample_size=settings.TP_STUDENT_SAMPLE_SIZE,
        )
        ids_sha256 = compute_ids_sha256(item.id for item in payload.predictions)
        preds_sha256 = compute_preds_sha256(
            (item.id, item.pred) for item in payload.predictions
        )
        save_tp_submission(
            fingerprint=fingerprint,
            metrics=metrics,
            ids_sha256=ids_sha256,
            preds_sha256=preds_sha256,
        )
        record_tp_event(fingerprint, EVENT_SUBMIT_OK)
        return TpSubmitResponse(**metrics)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Jeu de test non configuré.",
        ) from None
    except FeatureValidationError as err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(err),
        ) from err


@app.get(
    f"{settings.API_PREFIX}/admin/tp-stats",
    response_model=TpStatsResponse,
    tags=["Administration"],
)
async def admin_tp_stats(
    _: Annotated[None, Depends(require_admin_token)],
) -> TpStatsResponse:
    """Statistiques anonymisées de suivi des TP (protégé par ADMIN_TOKEN)."""
    stats = get_tp_stats()
    return TpStatsResponse(**stats)
