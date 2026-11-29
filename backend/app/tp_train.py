"""
Service de téléchargement sécurisé de l'échantillon d'entraînement TP
depuis un dataset Hugging Face privé avec mise en cache locale.
Aucune valeur de secret ni nom de dépôt n'est exposé dans les erreurs ou les logs.
"""

from __future__ import annotations

from pathlib import Path

import huggingface_hub

from backend.app.config import settings

_cached_train_sample_path: Path | None = None
_cached_key: tuple[str, str] | None = None


class TrainSampleNotConfiguredError(RuntimeError):
    """Erreur levée lorsque la configuration du fichier d'entraînement est incomplète."""


class TrainSampleUnavailableError(RuntimeError):
    """Erreur levée lorsque le téléchargement ou la lecture du fichier d'entraînement échoue."""


def clear_train_sample_cache() -> None:
    """Réinitialise le cache du chemin local (utilisé notamment par les tests)."""
    global _cached_train_sample_path, _cached_key
    _cached_train_sample_path = None
    _cached_key = None


def get_train_sample_bytes() -> bytes:
    """
    Télécharge (ou lit depuis le cache local) le fichier CSV d'entraînement TP.
    Ne divulgue jamais TP_TRAIN_REPO, TP_TRAIN_FILE ni HF_TOKEN en cas d'erreur.
    """
    global _cached_train_sample_path, _cached_key

    repo_id = settings.TP_TRAIN_REPO.strip()
    filename = settings.TP_TRAIN_FILE.strip()
    token = settings.HF_TOKEN.strip()

    if not repo_id or not filename or not token:
        raise TrainSampleNotConfiguredError("Fichier d'entraînement non configuré.")

    current_key = (repo_id, filename)
    if (
        _cached_train_sample_path is not None
        and _cached_key == current_key
        and _cached_train_sample_path.is_file()
    ):
        try:
            return _cached_train_sample_path.read_bytes()
        except OSError:
            _cached_train_sample_path = None
            _cached_key = None

    try:
        local_path_str = huggingface_hub.hf_hub_download(
            repo_id=repo_id,
            filename=filename,
            repo_type="dataset",
            token=token,
        )
        local_path = Path(local_path_str)
        content = local_path.read_bytes()
    except (OSError, RuntimeError, ValueError):
        raise TrainSampleUnavailableError(
            "Fichier d'entraînement indisponible, réessayez plus tard."
        ) from None

    _cached_train_sample_path = local_path
    _cached_key = current_key
    return content
