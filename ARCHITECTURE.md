# Architecture Technique - Attack Watcher

Ce document détaille l'architecture globale, le déploiement, la sécurité, le pipeline Machine Learning et les flux de données réels du système **Attack Watcher**.

---

## 1. Vue d'Ensemble du Système

Attack Watcher repose sur une architecture distribuée composée de sept briques complémentaires :
1. **Navigateur client** : exécute l'interface web React 19 / Vite 8 et émet les requêtes HTTP vers le backend.
2. **Vercel (Frontend statique)** : héberge le build de production (`dist/`) généré par Vite et configuré via `vercel.json` et `package.json`.
3. **Hugging Face Space (`Mohammed-ES/attack-watcher-api`)** : héberge l'API FastAPI encapsulée dans Gradio via `app.py` (Python 3.13, port `7860`, visibilité publique).
4. **Google Colab & Google OAuth (`tokeninfo`)** : utilisé par les étudiants pour authentifier leurs appels TP avec un jeton Google OAuth (`sub`) et un code de séance temporaire.
5. **Dataset privé Hugging Face (`TP_TRAIN_REPO`)** : stocke l'échantillon d'entraînement téléchargé à la volée par le backend via `HF_TOKEN`.
6. **Base SQLite locale (`TP_DB_PATH`)** : persiste les événements anonymisés (`tp_events`) et les dernières soumissions (`tp_submissions`) sur disque éphémère.
7. **GitHub Actions (`.github/workflows/ci.yml`)** : exécute le lint Ruff, les 47 tests Pytest, le lint ESLint et le build Vite sur chaque push et pull request.

```mermaid
flowchart TD
    Browser["Navigateur Web"] -->|"Charge le frontend statique"| Vercel["Vercel Frontend dist"]
    Browser -->|"Appels REST /api/*"| HFSpace["Hugging Face Space app.py port 7860"]
    HFSpace -->|"Monte FastAPI sur /"| FastAPI["Backend FastAPI backend.app.main"]
    FastAPI -->|"Charge au demarrage"| Artifacts["Artefacts ML ml/artifacts"]
    Colab["Notebook Google Colab"] -->|"Obtient jeton OAuth"| GoogleOAuth["Google OAuth tokeninfo"]
    Colab -->|"GET /api/tp/train-sample, test-features et POST submit"| FastAPI
    FastAPI -->|"Valide access_token et lit sub"| GoogleOAuth
    FastAPI -->|"Telecharge via HF_TOKEN"| HFDataset["Dataset prive Hugging Face"]
    FastAPI -->|"Lit et ecrit tp_events et tp_submissions"| SQLite["SQLite TP_DB_PATH sur disque ephemere"]
    GitHub["GitHub Push et PR"] -->|"Declenche"| CI["GitHub Actions Ruff, Pytest, ESLint, Vite build"]
```

### 1.1 Taxonomie des attaques DDoS

Les attaques par déni de service distribué (DDoS) présentées ci-dessous se répartissent en deux grandes catégories : les attaques par réflexion et les attaques par exploitation. Dans une attaque par réflexion, l'attaquant usurpe l'adresse IP de la victime et sollicite des serveurs tiers afin qu'ils renvoient leurs réponses vers la cible, ce qui amplifie le volume de trafic tout en masquant la source réelle. Dans une attaque par exploitation, l'attaquant abuse directement d'une faiblesse d'un protocole réseau ou d'un service exposé sur la cible pour épuiser ses ressources. Ces deux familles s'appuient principalement sur les protocoles de transport TCP et UDP.

```mermaid
flowchart TD
    root["DDoS Attacks"] --> refl["Reflection Attacks"]
    root --> expl["Exploitation Attacks"]

    refl --> reflTcp["TCP based attacks"]
    refl --> reflTcpUdp["TCP/UDP based attacks"]
    refl --> reflUdp["UDP based attacks"]

    reflTcp --> mssql["MSSQL"]
    reflTcp --> ssdp["SSDP"]

    reflTcpUdp --> dns["DNS"]
    reflTcpUdp --> ldap["LDAP"]
    reflTcpUdp --> netbios["NETBIOS"]
    reflTcpUdp --> snmp["SNMP"]
    reflTcpUdp --> portmap["PORTMAP"]

    reflUdp --> chargen["CharGen"]
    reflUdp --> ntp["NTP"]
    reflUdp --> tftp["TFTP"]

    expl --> explTcp["TCP based attacks"]
    expl --> explUdp["UDP based attacks"]

    explTcp --> synflood["SYN Flood"]

    explUdp --> udpflood["UDP Flood"]
    explUdp --> udplag["UDP-Lag"]
```

Taxonomie reproduite à titre d'illustration ; source à compléter : [référence de l'article ou du document d'origine].

#### Correspondance avec le projet (`ml/artifacts/features.json`)

| Famille / Type d'attaque | Nom dans le schéma | Rôle dans le projet |
| :--- | :--- | :--- |
| `TFTP` | `TFTP` | Test externe réservé (`dataset_test_externe`) |
| `UDPLag` | `UDP-Lag` | Test externe réservé (`dataset_test_externe`) |
| `DrDoS_LDAP` | `LDAP` | Test externe réservé (`dataset_test_externe`) |
| `MSSQL`, `SSDP`, `DNS`, `NETBIOS`, `SNMP`, `PORTMAP`, `CharGen`, `NTP`, `SYN Flood`, `UDP Flood` | `MSSQL`, `SSDP`, `DNS`, `NETBIOS`, `SNMP`, `PORTMAP`, `CharGen`, `NTP`, `SYN Flood`, `UDP Flood` | Non précisé dans les artefacts |
| `PortScan`, `Bot`, `Web Attack`, `FTP-Patator`, `Slowloris` | — (hors schéma ci-dessus) | Hors périmètre (`limitations` : exclus) |

---

## 2. Déploiement

### 2.1. Frontend sur Vercel
- **Build & répertoire de sortie** : `vercel.json` définit `"outputDirectory": "dist"` et les réécritures SPA vers `/index.html` (hors `/api/`). Le script `build` du `package.json` racine compile `frontend/` puis copie `frontend/dist` vers `dist/`.
- **Variable d'environnement** : `VITE_API_BASE_URL` doit être définie dans les environnements **Production** et **Preview** sur Vercel (à défaut, `frontend/src/services/api.js` utilise `DEFAULT_PROD_API` en production).
- **Redéploiement** : comme Vite injecte les variables `VITE_*` au moment du build, tout changement de `VITE_API_BASE_URL` exige un redéploiement Vercel. Aucun secret backend n'est présent côté frontend.

### 2.2. Backend sur Hugging Face Spaces
- **Space cible** : `Mohammed-ES/attack-watcher-api` (SDK **Gradio**, point d'entrée `app.py`, Python **3.13**, port **7860**, visibilité publique).
- **Entrée `app.py`** : importe `backend.app.main:app`, crée une page d'accueil Gradio minimale avec liens vers `/docs` et `/api/health`, et monte FastAPI sur `/` via `gr.mount_gradio_app(fastapi_app, demo, path="/")`.
- **Synchronisation manuelle** : la copie de `app.py`, `backend/app`, `ml/artifacts` et `requirements.txt` vers le dépôt du Space est une **étape manuelle** (il n'existe pas de synchronisation automatique depuis GitHub).
- **Secrets du Space** : configurés exclusivement dans les paramètres (*Settings → Variables and secrets*) du Space : `SEANCE_CODE`, `SEANCE_VALID_UNTIL`, `SEANCE_SALT`, `ADMIN_TOKEN`, `HF_TOKEN`, `TP_TRAIN_REPO`, `TP_TRAIN_FILE`, `TP_LABELS_JSON`, `CORS_ORIGINS` (et optionnellement `TP_DB_PATH`, `TP_LABELS_PATH`, `GOOGLE_TOKENINFO_URL`).

---

## 3. Pipeline Machine Learning

L'entraînement du modèle a été réalisé dans un notebook externe. Les artefacts résultants sont conservés tels quels dans `ml/artifacts/`.

### 3.1. Sélection des 9 Caractéristiques (Sans Destination Port)
La variable `Destination Port` a été retirée pour éviter tout surapprentissage dépendant d'un port spécifique (ex: port 80 ou 443). Le modèle s'appuie strictement sur 9 métriques de dynamique de flux réseau :

| # | Feature | Description | Rôle dans la détection |
| :-: | :--- | :--- | :--- |
| 1 | `Flow Duration` | Durée totale du flux (μs) | Identifie les flux asymétriques ultra-courts ou anormaux. |
| 2 | `Total Fwd Packets` | Nombre de paquets émis | Révèle les volumes massifs de requêtes d'inondation. |
| 3 | `Total Backward Packets` | Nombre de paquets en réponse | Révèle l'absence ou la quasi-absence de réponses du serveur saturé. |
| 4 | `Total Length of Fwd Packets` | Volume total des octets émis | Analyse la charge utile émise par l'émetteur. |
| 5 | `Total Length of Bwd Packets` | Volume total des octets reçus | Mesure la réponse applicative du serveur cible. |
| 6 | `Bwd Packet Length Std` | Écart-type taille paquets retour | Indique une régularité suspecte ou l'absence de trafic retour. |
| 7 | `Flow Packets/s` | Débit moyen en paquets/seconde | Métrique critique d'inondation de paquets (packet storm). |
| 8 | `Flow IAT Mean` | Intervalle moyen entre paquets | Détecte une cadence d'émission anormalement élevée. |
| 9 | `ACK Flag Count` | Présence du drapeau TCP ACK | Analyse le protocole de signalement TCP. |

### 3.2. Composition du Pipeline et Élimination des Fuites (Anti-Leakage)
- **Structure** : `sklearn.pipeline.Pipeline` contenant :
  1. `SimpleImputer(strategy='median')` : Imputation des valeurs manquantes (`NaN`) via la médiane calculée sur le jeu d'entraînement.
  2. `RandomForestClassifier(class_weight='balanced', max_depth=20, min_samples_leaf=5, n_jobs=-1, random_state=42)` : Forêt d'arbres décisionnels.
- **Absence de Scaler** : Aucun composant de mise à l'échelle n'est appliqué. Les arbres de décision étant naturellement invariants aux changements d'échelle monotones, l'omission du scaler simplifie la chaîne de traitement et élimine toute distorsion statistique.
- **Architecture Dédiée** : Le modèle de production est exclusivement le `RandomForestClassifier`.
- **Étanchéité des Données** : L'entraînement et le test ont été conduits sur des sous-ensembles et fichiers strictement disjoints. L'imputation est encapsulée dans le pipeline et ajustée (`fit`) uniquement sur le train set.

### 3.3. Évaluation Réelle sur Test Externe
Les métriques proviennent directement de l'évaluation sur le jeu de test externe réservé (documentées dans `ml/artifacts/features.json`) :
- **Jeu Global (5 374 929 flux)** :
  - Exactitude (Accuracy) : 99.61 %
  - Précision DDoS : 99.93 %
  - Rappel DDoS : 99.61 %
  - F1-Score DDoS : 99.77 %
  - Matrice de confusion :
    - Vrais Négatifs (TN) : 845 791
    - Faux Positifs (FP) : 3 257
    - Faux Négatifs (FN) : 17 510
    - Vrais Positifs (TP) : 4 508 371
- **Évaluation Normal 2017 Seul (818 484 flux)** :
  - Rappel DDoS : 99.61 %
  - Taux de Faux Positifs : 0.37 %

---

## 4. Architecture Backend (FastAPI)

### 4.1. Organisation des Modules et Arborescence Réelle

```text
Attack-Watcher/
├── app.py                               # Entrée Hugging Face Spaces (Gradio + FastAPI sur port 7860)
├── requirements.txt                     # Dépendances Python du Space (incluant huggingface_hub)
├── package.json                         # Script build racine pour Vercel (copie frontend/dist -> dist/)
├── vercel.json                          # Configuration Vercel (outputDirectory: dist, rewrites SPA)
├── pytest.ini                           # Configuration Pytest (pythonpath = ., testpaths = backend/tests)
├── ml/
│   └── artifacts/
│       ├── model.joblib                 # Pipeline scikit-learn 1.6.1
│       └── features.json                # Métadonnées, métriques réelles et limitations
├── backend/
│   ├── app/
│   │   ├── main.py                      # Routes FastAPI, lifespan, CORS, dépendances d'authentification
│   │   ├── config.py                    # Constantes, chemins absolus Path(__file__) et variables d'env
│   │   ├── schemas.py                   # Modèles Pydantic v2 (inférence, /model-info, TP verify/submit/stats)
│   │   ├── predictor.py                 # Chargement tolérant des artefacts et inférence vectorisée
│   │   ├── tp_store.py                  # Vérification Google tokeninfo, code séance, empreinte et SQLite
│   │   ├── tp_service.py                # Sous-échantillon déterministe (150 lignes) et évaluation /tp/submit
│   │   ├── tp_train.py                  # Téléchargement sécurisé de l'échantillon depuis dataset HF privé
│   │   └── tp_verifier.py               # Vérification des rendus TP au format tp-ai-cyber-3.0
│   ├── tests/
│   │   ├── test_api.py                  # Tests santé, inférence unitaire/CSV, erreurs 413/422/503
│   │   ├── test_tp_student_and_admin.py # Tests OAuth Google, code séance, empreinte, rate limit, admin
│   │   ├── test_tp_train.py             # Tests téléchargement sécurisé /api/tp/train-sample
│   │   └── test_tp_verify.py            # Tests vérificateur tp-ai-cyber-3.0 et migration SQLite
│   ├── requirements.txt                 # Dépendances backend (runtime + CI)
│   └── requirements-dev.txt             # Outils de dev/CI (ruff, pytest)
└── frontend/
    └── src/
        ├── components/                  # Sections UI (Console, CsvPrediction, TpVerifySection, etc.)
        └── services/api.js              # Appels fetch avec timeouts et sans données simulées
```

### 4.2. Routes API (`backend/app/main.py`, préfixe `/api`)

| Méthode | Chemin | Protection | Réponses d'erreur principales |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Publique | Toujours `200` (`status="healthy"` ou `"degraded"` si modèle absent) |
| `GET` | `/api/model-info` | Publique | `503` si modèle/artefact non prêt |
| `GET` | `/api/feature-importance` | Publique | `500` si extraction impossible, `503` si modèle non prêt |
| `POST` | `/api/predict` | Publique | `422` (validation), `500` (erreur inférence), `503` (modèle non prêt) |
| `POST` | `/api/predict-csv` | Publique | `413` (> 50 Mo), `422` (non `.csv` ou colonnes manquantes), `500`, `503` |
| `POST` | `/api/download-annotated-csv` | Publique | `413` (> 50 Mo), `422` (non `.csv` ou colonnes manquantes), `500`, `503` |
| `POST` | `/api/tp/verify` | Publique (enrichie si `Authorization` + `X-Code-Seance` valides) | `413` (> 5 Mo par fichier), `422` (JSON/CSV invalide), `500` |
| `GET` | `/api/tp/test-features` | Protégée (`require_seance_session`) | `401` (jeton OAuth), `403` (code séance), `422`, `503` (`SEANCE_SALT` ou labels absents) |
| `GET` | `/api/tp/train-sample` | Protégée (`require_seance_session`) | `401`, `403`, `503` (`TP_TRAIN_REPO` / `TP_TRAIN_FILE` / `HF_TOKEN` ou réseau) |
| `POST` | `/api/tp/submit` | Protégée (`require_seance_session`) | `401`, `403`, `422`, `429` (> 5 soumissions/jour UTC), `503` |
| `GET` | `/api/admin/tp-stats` | Protégée (`require_admin_token`) | `401` (jeton admin manquant ou invalide) |

---

## 5. Accès Étudiant et Sécurité (`tp_store.py`, `tp_service.py`)

- **Authentification Google OAuth** : `verify_google_access_token` appelle `GOOGLE_TOKENINFO_URL` (`https://oauth2.googleapis.com/tokeninfo`), vérifie HTTP 200, `expires_in > 0`, `email_verified=true` et la présence des scopes `openid` et `email`. Seul l'identifiant stable `sub` (ou `user_id` à défaut) est extrait : **aucune adresse e-mail ni aucun jeton Bearer brut n'est stocké, journalisé ou renvoyé**.
- **Code de séance** : `verify_seance_code` contrôle l'en-tête `X-Code-Seance` en temps constant (`hmac.compare_digest` après `strip().upper()`) et vérifie que l'horodatage UTC courant est antérieur ou égal à `SEANCE_VALID_UNTIL`.
- **Empreinte anonymisée et sous-échantillon** : `compute_fingerprint` calcule `SHA-256(sub + SEANCE_SALT)` (et lève `SeanceNotConfiguredError` → HTTP `503` si `SEANCE_SALT` est vide). Cette empreinte détermine de façon déterministe un sous-échantillon de **150 lignes** dans `tp_service.py`.
- **Quota quotidien** : `POST /api/tp/submit` limite chaque empreinte à **5 soumissions par jour UTC** (HTTP `429` au-delà), comptabilisées dans `tp_events`.
- **Niveaux de vérification (`/api/tp/verify`)** :
  - `concordance_serveur` : lorsque `Authorization` et `X-Code-Seance` sont valides et qu'une soumission existe dans `tp_submissions`, le serveur compare `total_predictions`, `recall`, `precision`, `f1`, `taux_fp`, `ids_sha256` et `preds_sha256` (hash SHA-256 des paires `id:pred` triées par `id`).
  - `coherence` : sans jeton/séance valide ou sans soumission enregistrée, le vérificateur contrôle uniquement la cohérence interne du rendu (contrôle `coherence_partie4_serveur` au statut `warning`).

---

## 6. Vérification des Rendus TP (`tp_verifier.py`)

- **Format attendu** : `format == "tp-ai-cyber-3.0"`, `sklearn_version == "1.6.1"`, présence des 5 sections (`partie3_validation_interne`, `partie4_serveur`, `partie5_anomalie`, `partie6_phishing`, `partie7_site`). Les anciens formats sont refusés.
- **Contrôles effectués** :
  1. `schema_json` : conformité du format, de la version scikit-learn et des types des 5 blocs.
  2. `coherence_partie3_validation_interne`, `coherence_partie5_anomalie`, `coherence_partie6_phishing` : `vp + fn + fp + vn > 0` et cohérence de `recall_positif`, `precision_positif` et `taux_fp` à `0.0001` près.
  3. `coherence_partie4_serveur` : métriques dans `[0, 1]`, `total_predictions ==` nombre de lignes du CSV, et comparaison avec `tp_submissions` si disponible.
  4. `coherence_csv` : colonnes exactement `['id', 'pred']`, `id` entiers uniques, `pred` dans `{0, 1}`, taille ≤ 5 Mo (HTTP 413 au-delà).
  5. `coherence_partie7_site` : `lignes ==` nombre de lignes du CSV et `classees_ddos ==` nombre de lignes où `pred == 1`.
- **Limite explicite** : sans soumission serveur enregistrée pour l'étudiant, `partie4_serveur` ne peut pas être contrôlée contre les étiquettes du serveur (`PARTIE4_NOTE`), et la reproductibilité avec `model.joblib` n'est pas évaluée sur un CSV ne contenant que `id` et `pred`.

---

## 7. Architecture Frontend (React 19 + Vite 8)

### 7.1. Communication API (`frontend/src/services/api.js`)
`API_BASE` utilise `VITE_API_BASE_URL` si défini, sinon `DEFAULT_PROD_API` (`https://mohammed-es-attack-watcher-api.hf.space/api`) en production ou `/api` en développement local. Délais d'expiration configurés : `15 s` pour `getHealth` (avec 1 relance après 2 s) et `predictSingle`, `8 s` pour `getModelInfo` et `getFeatureImportance`, `60 s` pour `predictCsv` et `downloadAnnotatedCsv`, et `30 s` pour `verifyTp`. Aucune donnée simulée n'est utilisée en cas d'erreur.

### 7.2. Composants Principaux
- `App.jsx`, `Navbar.jsx`, `Footer.jsx`, `HelloSection.jsx`, `ConsoleSection.jsx` : structure générale, navigation et statut temps réel `/api/health`.
- `BenchmarkSection.jsx` : affiche dynamiquement les métriques et limitations de `/api/model-info`.
- `ManualPrediction.jsx` & `CsvPrediction.jsx` : inférence unitaire (9 features) et analyse par lot CSV (limite 50 Mo). Gère l'historique des 10 dernières analyses stocké en état local (non persisté).
- `TpVerifySection.jsx` : dépôt des fichiers TP (`resultats_TP_NOM.json` et `predictions_TP_NOM.csv`, 5 Mo max), affichage du niveau de vérification, des contrôles, du tableau comparatif Partie 3 vs Partie 4 et de l'alerte d'écart (`ECART_RECALL_ALERTE = 0.20`).
- `FaqSection.jsx` : documentation technique alignée sur le pipeline réel.

---

## 8. Limites et Périmètre Opérationnel

Conformément à la documentation officielle des artefacts (`ml/artifacts/features.json`) :
1. **Prototype de recherche** : Non validé pour un déploiement en production industrielle.
2. **Famille d'attaques** : Les attaques réservées au test appartiennent aux mêmes familles que celles de l'entraînement (DrDoS) ; la généralisation à d'autres types d'attaques non volumétriques n'est pas mesurée.
3. **Attaques exclues** : Les attaques applicatives ciblées sans volume anormal ou sans signature volumétrique (PortScan, Bot, Web Attack, FTP-Patator, Slowloris) sont expressément hors du champ de détection de ce modèle.
