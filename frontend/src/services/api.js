/**
 * Service de communication avec l'API Attack Watcher.
 * Se connecte exclusivement au backend FastAPI sans aucune donnée simulée.
 */

const DEFAULT_PROD_API = 'https://mohammed-es-attack-watcher-api.hf.space/api';

const API_BASE = import.meta.env.VITE_API_BASE_URL
  ? import.meta.env.VITE_API_BASE_URL.trim().replace(/\/$/, '')
  : import.meta.env.PROD
    ? DEFAULT_PROD_API
    : '/api';

/**
 * Détecte si la réponse brute est une page d'erreur HTML (ex: Vercel 404).
 */
function isHtmlOrProxyError(text, contentType = '') {
  if (contentType.toLowerCase().includes('text/html')) return true;
  const trimmed = text.trim().slice(0, 200).toLowerCase();
  return trimmed.startsWith('<!doctype') || trimmed.startsWith('<html');
}

/**
 * Exécute un appel fetch avec un délai d'expiration (timeout).
 */
async function fetchWithTimeout(url, options = {}, timeoutMs = 15000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { ...options, signal: controller.signal });
    if (!res.ok) {
      console.warn(`[API] Échec HTTP sur ${url} (code: ${res.status})`);
    }
    return res;
  } catch (err) {
    if (err?.name === 'AbortError') {
      console.warn(`[API] Timeout sur ${url} (code: 504)`);
      const timeoutErr = new Error(
        'Délai de connexion dépassé. Le serveur API ne répond pas. Réessayez dans quelques instants.'
      );
      timeoutErr.status = 504;
      throw timeoutErr;
    }
    console.warn(`[API] Erreur réseau sur ${url} (code: 0)`);
    const netErr = new Error(
      'Service indisponible, impossible de joindre le serveur API.'
    );
    netErr.status = 0;
    throw netErr;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Traite la réponse HTTP et extrait les messages d'erreur du backend.
 */
async function parseResponse(res) {
  const contentType = res.headers?.get?.('content-type') || '';
  const text = await res.text();
  let data = null;

  if (text && text.trim().length > 0 && !isHtmlOrProxyError(text, contentType)) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    let errorMsg = typeof data?.detail === 'string' ? data.detail : null;
    if (!errorMsg) {
      if (isHtmlOrProxyError(text, contentType)) {
        errorMsg = 'Service inaccessible, réessayez plus tard.';
      } else if (res.status === 401) {
        errorMsg = 'Authentification requise ou jeton invalide (401).';
      } else if (res.status === 413) {
        errorMsg = 'Fichier trop volumineux. La taille maximale autorisée est dépassée (413).';
      } else if (res.status === 422) {
        errorMsg = 'Données non conformes ou colonnes requises manquantes (422).';
      } else if (res.status === 429) {
        errorMsg = 'Limite quotidienne de soumissions atteinte (429).';
      } else if (res.status === 503) {
        errorMsg = 'Le service d’inférence ML est indisponible sur le serveur (503).';
      } else {
        errorMsg = `Service inaccessible, réessayez plus tard (${res.status}).`;
      }
    }
    const err = new Error(errorMsg);
    err.status = res.status;
    throw err;
  }

  if (data === null && isHtmlOrProxyError(text, contentType)) {
    const err = new Error('Service inaccessible, réessayez plus tard.');
    err.status = 502;
    throw err;
  }

  return data;
}

/**
 * Vérifie l'état de l'API et du modèle (timeout 15 secondes, 1 relance après 2 secondes).
 */
export async function getHealth() {
  const url = `${API_BASE}/health`;
  try {
    const res = await fetchWithTimeout(url, {}, 15000);
    return await parseResponse(res);
  } catch (firstErr) {
    console.warn(
      `[API] Première tentative échouée sur ${url} (code: ${firstErr?.status ?? 0}), nouvelle tentative dans 2 s...`
    );
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const resRetry = await fetchWithTimeout(url, {}, 15000);
    return await parseResponse(resRetry);
  }
}

/**
 * Récupère les métadonnées et métriques réelles de features.json via /api/model-info.
 */
export async function getModelInfo(timeoutMs = 8000) {
  const res = await fetchWithTimeout(`${API_BASE}/model-info`, {}, timeoutMs);
  return parseResponse(res);
}

/**
 * Récupère l'importance des 9 variables calculée par le RandomForest.
 */
export async function getFeatureImportance(timeoutMs = 8000) {
  const res = await fetchWithTimeout(`${API_BASE}/feature-importance`, {}, timeoutMs);
  return parseResponse(res);
}

/**
 * Exécute une inférence unitaire sur les 9 features.
 */
export async function predictSingle(featureDict) {
  const res = await fetchWithTimeout(
    `${API_BASE}/predict`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(featureDict),
    },
    15000
  );
  return parseResponse(res);
}

/**
 * Téléverse un fichier CSV et renvoie les prédictions par lot.
 */
export async function predictCsv(file) {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetchWithTimeout(
    `${API_BASE}/predict-csv`,
    {
      method: 'POST',
      body: formData,
    },
    60000
  );
  return parseResponse(res);
}

/**
 * Télécharge le fichier CSV enrichi des prédictions (Attack_Watcher_Prediction, DDoS_Probability).
 */
export async function downloadAnnotatedCsv(file) {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetchWithTimeout(
    `${API_BASE}/download-annotated-csv`,
    {
      method: 'POST',
      body: formData,
    },
    60000
  );

  if (!res.ok) {
    await parseResponse(res);
  }

  const blob = await res.blob();
  const downloadUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = downloadUrl;
  link.download = `resultats_${file.name}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(downloadUrl);
}

/**
 * Vérifie un rendu de TP étudiant au format tp-ai-cyber-3.0
 * (resultats_TP_NOM.json + predictions_TP_NOM.csv, 5 Mo max par fichier).
 */
export async function verifyTp(jsonFile, csvFile, options = {}) {
  const formData = new FormData();
  formData.append('json_file', jsonFile);
  formData.append('csv_file', csvFile);

  const headers = {};
  if (options?.token && options.token.trim()) {
    headers.Authorization = `Bearer ${options.token.trim()}`;
  }
  if (options?.seanceCode && options.seanceCode.trim()) {
    headers['X-Code-Seance'] = options.seanceCode.trim();
  }

  const res = await fetchWithTimeout(
    `${API_BASE}/tp/verify`,
    {
      method: 'POST',
      headers,
      body: formData,
    },
    30000
  );
  return parseResponse(res);
}
