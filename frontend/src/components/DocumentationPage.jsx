import { useState, useEffect } from 'react';
import {
  ArrowLeft,
  Cpu,
  Database,
  ShieldAlert,
  Activity,
  Award,
  Grid,
  RefreshCw,
  ClipboardCheck,
  Server,
  AlertTriangle,
} from 'lucide-react';
import { getModelInfo } from '../services/api';
import { ScrollReveal } from '../animations';

const NETWORK_FEATURES = [
  {
    name: 'Flow Duration',
    unit: 'µs',
    role: 'Durée totale du flux réseau, utile pour repérer les rafales très courtes ou anormalement longues.',
  },
  {
    name: 'Total Fwd Packets',
    unit: 'paquets',
    role: 'Nombre de paquets émis dans le sens aller (détecte les volumes massifs d’inondation).',
  },
  {
    name: 'Total Backward Packets',
    unit: 'paquets',
    role: 'Nombre de paquets reçus en réponse (révèle une asymétrie ou un serveur saturé sans réponse).',
  },
  {
    name: 'Total Length of Fwd Packets',
    unit: 'octets',
    role: 'Volume cumulé des octets émis dans le sens aller.',
  },
  {
    name: 'Total Length of Bwd Packets',
    unit: 'octets',
    role: 'Volume cumulé des octets reçus en retour depuis la cible.',
  },
  {
    name: 'Bwd Packet Length Std',
    unit: 'octets',
    role: 'Écart-type de la taille des paquets retour (mesure la régularité ou l’absence de réponse).',
  },
  {
    name: 'Flow Packets/s',
    unit: 'paquets/s',
    role: 'Débit du flux en paquets par seconde (indicateur clé d’un packet storm).',
  },
  {
    name: 'Flow IAT Mean',
    unit: 'µs',
    role: 'Temps moyen inter-paquets (détecte une cadence d’émission anormalement serrée).',
  },
  {
    name: 'ACK Flag Count',
    unit: '0 ou 1',
    role: 'Indicateur de drapeau TCP ACK utilisé dans l’analyse protocolaire du flux.',
  },
];

const CHAPTERS = [
  { id: 'doc-overview', label: '1. Vue d’ensemble' },
  { id: 'doc-model', label: '2. Modèle & Entraînement' },
  { id: 'doc-detection', label: '3. Détection & Inférence' },
  { id: 'doc-performance', label: '4. Performances & Limites' },
  { id: 'doc-tp', label: '5. Vérification TP & Sécurité' },
];

export default function DocumentationPage({ initialModelInfo = null, onBackHome }) {
  const [fetchedInfo, setFetchedInfo] = useState(null);
  const [loading, setLoading] = useState(!initialModelInfo);
  const [unavailable, setUnavailable] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, []);

  useEffect(() => {
    let active = true;
    async function fetchInfo() {
      try {
        const info = await getModelInfo();
        if (!active) return;
        setFetchedInfo(info);
        setUnavailable(false);
      } catch {
        if (!active) return;
        setUnavailable(true);
      } finally {
        if (active) setLoading(false);
      }
    }
    fetchInfo();
    return () => {
      active = false;
    };
  }, [retryCount]);

  const handleRetry = () => {
    setLoading(true);
    setUnavailable(false);
    setRetryCount((c) => c + 1);
  };

  const scrollToChapter = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  };

  const modelInfo = fetchedInfo || initialModelInfo;
  const {
    version,
    date_entrainement,
    sklearn_version,
    modele,
    datasets_entrainement = [],
    dataset_test_externe,
    metriques_test_externe = {},
    metriques_test_externe_normal_2017_seul = {},
    limitations = [],
  } = modelInfo || {};

  const cm = metriques_test_externe.matrice_confusion || [
    [0, 0],
    [0, 0],
  ];
  const tn = cm[0]?.[0] ?? 0;
  const fp = cm[0]?.[1] ?? 0;
  const fn = cm[1]?.[0] ?? 0;
  const tp = cm[1]?.[1] ?? 0;

  const totalNormal = metriques_test_externe.n_test_normal ?? tn + fp;
  const totalDDoS = metriques_test_externe.n_test_ddos ?? fn + tp;
  const tnPct = totalNormal > 0 ? ((tn / totalNormal) * 100).toFixed(2) : '0.00';
  const fpPct = totalNormal > 0 ? ((fp / totalNormal) * 100).toFixed(2) : '0.00';
  const fnPct = totalDDoS > 0 ? ((fn / totalDDoS) * 100).toFixed(2) : '0.00';
  const tpPct = totalDDoS > 0 ? ((tp / totalDDoS) * 100).toFixed(2) : '0.00';
  const fprGlobal = totalNormal > 0 ? fp / totalNormal : null;

  return (
    <main className="min-h-screen bg-black text-neutral-100 pt-24 pb-24 relative z-10">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 space-y-10">
        {/* En-tête */}
        <div className="border-b border-zinc-800 pb-8 space-y-5">
          <button
            type="button"
            onClick={onBackHome}
            className="inline-flex items-center space-x-2 px-4 py-2 rounded-full bg-zinc-950 hover:bg-zinc-900 border border-zinc-800 text-xs font-medium text-zinc-300 hover:text-white transition"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Retour à l&apos;accueil</span>
          </button>

          <div className="space-y-3">
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white">
              Documentation Attack Watcher
            </h1>
            <p className="text-sm sm:text-base text-neutral-400 max-w-3xl leading-relaxed">
              Guide complet du système de détection DDoS : architecture applicative, entraînement du modèle Random Forest, pipeline d&apos;inférence, performances mesurées sur jeu de test externe, limites connues et fonctionnement de la vérification des TP.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
          {/* Sommaire latéral fixe sur desktop */}
          <aside className="lg:col-span-3 lg:sticky lg:top-24 bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-5 space-y-3">
            <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-400">
              Sommaire
            </h2>
            <nav className="flex flex-col space-y-1.5 text-xs">
              {CHAPTERS.map((chap) => (
                <button
                  key={chap.id}
                  type="button"
                  onClick={() => scrollToChapter(chap.id)}
                  className="text-left px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-zinc-900/70 transition"
                >
                  {chap.label}
                </button>
              ))}
            </nav>
          </aside>

          {/* Contenu principal */}
          <div className="lg:col-span-9 space-y-12">
            {/* 1. Vue d'ensemble */}
            <ScrollReveal direction="up">
              <section id="doc-overview" className="scroll-mt-24 space-y-4">
              <div className="flex items-center space-x-2.5 text-white">
                <Server className="w-5 h-5 text-blue-400" />
                <h2 className="text-2xl font-bold tracking-tight">1. Vue d&apos;ensemble & Architecture</h2>
              </div>
              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-4 text-sm text-neutral-300 leading-relaxed">
                <p>
                  <strong className="text-white">Attack Watcher</strong> est une plateforme d&apos;analyse et de classification du trafic réseau IP/TCP dédiée à la détection des attaques par déni de service distribué (<strong className="text-white">DDoS</strong>).
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2 text-xs">
                  <div className="p-4 rounded-xl bg-black border border-zinc-800 space-y-1.5">
                    <span className="font-mono font-semibold text-blue-400 block">Frontend (Vercel)</span>
                    <p className="text-zinc-400">
                      Interface React 19 / Vite 8 communiquant exclusivement avec le backend sans aucune donnée simulée.
                    </p>
                  </div>
                  <div className="p-4 rounded-xl bg-black border border-zinc-800 space-y-1.5">
                    <span className="font-mono font-semibold text-emerald-400 block">Backend (Hugging Face Spaces)</span>
                    <p className="text-zinc-400">
                      Service Python 3.13 / FastAPI exécutant l&apos;inférence ML, la lecture des métadonnées et la vérification des rendus TP.
                    </p>
                  </div>
                  <div className="p-4 rounded-xl bg-black border border-zinc-800 space-y-1.5">
                    <span className="font-mono font-semibold text-cyan-400 block">Artefacts ML (scikit-learn)</span>
                    <p className="text-zinc-400">
                      Modèle entraîné hors-ligne et sérialisé dans <code className="text-zinc-200">ml/artifacts/model.joblib</code> avec ses métadonnées <code className="text-zinc-200">features.json</code>.
                    </p>
                  </div>
                </div>
              </div>
              </section>
            </ScrollReveal>

            {/* 2. Modèle & Entraînement */}
            <ScrollReveal direction="up">
              <section id="doc-model" className="scroll-mt-24 space-y-4">
              <div className="flex items-center space-x-2.5 text-white">
                <Cpu className="w-5 h-5 text-blue-400" />
                <h2 className="text-2xl font-bold tracking-tight">2. Le Modèle & l&apos;Entraînement</h2>
              </div>
              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-5 text-sm text-neutral-300 leading-relaxed">
                <ul className="space-y-2.5 text-xs sm:text-sm list-disc list-inside text-zinc-300">
                  <li>
                    <strong className="text-white">Pipeline scikit-learn ({sklearn_version ?? '1.6.1'})</strong> :{' '}
                    <code className="text-blue-300">Pipeline([(&apos;imputer&apos;, SimpleImputer(strategy=&apos;median&apos;)), (&apos;classifier&apos;, RandomForestClassifier(...))])</code>.
                  </li>
                  <li>
                    <strong className="text-white">Aucun Scaler</strong> : les arbres de décision du Random Forest sont invariants aux transformations monotones d&apos;échelle ; aucune normalisation artificielle n&apos;est appliquée.
                  </li>
                  <li>
                    <strong className="text-white">Étanchéité entraînement / test (anti-leakage)</strong> : le <code className="text-zinc-200">SimpleImputer</code> est ajusté uniquement sur les données d&apos;entraînement, et le jeu de test externe est strictement disjoint.
                  </li>
                  <li>
                    <strong className="text-white">Suppression de Destination Port</strong> : pour éviter que le modèle n&apos;apprenne des biais liés à un port spécifique (ex. 80 ou 443), seule la dynamique de flux est conservée à travers <strong className="text-white">9 variables</strong>.
                  </li>
                </ul>

                <div className="overflow-x-auto bg-black border border-zinc-800 rounded-xl">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-zinc-800 text-zinc-400 bg-zinc-950">
                        <th className="py-2.5 px-4 font-mono">Variable</th>
                        <th className="py-2.5 px-4 font-mono">Unité</th>
                        <th className="py-2.5 px-4">Rôle dans la détection</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-800/70">
                      {NETWORK_FEATURES.map((feat) => (
                        <tr key={feat.name} className="hover:bg-zinc-900/30">
                          <td className="py-2.5 px-4 font-mono text-blue-300 whitespace-nowrap">{feat.name}</td>
                          <td className="py-2.5 px-4 font-mono text-zinc-400 whitespace-nowrap">{feat.unit}</td>
                          <td className="py-2.5 px-4 text-zinc-300">{feat.role}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              </section>
            </ScrollReveal>

            {/* 3. Détection & Inférence */}
            <ScrollReveal direction="up">
              <section id="doc-detection" className="scroll-mt-24 space-y-4">
              <div className="flex items-center space-x-2.5 text-white">
                <Activity className="w-5 h-5 text-cyan-400" />
                <h2 className="text-2xl font-bold tracking-tight">3. Détection & Pipeline d&apos;Inférence</h2>
              </div>
              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-4 text-xs sm:text-sm text-neutral-300 leading-relaxed">
                <p>
                  Lors d&apos;une analyse (unitaire ou par lot CSV), le moteur de détection applique exactement les étapes suivantes :
                </p>
                <ol className="list-decimal list-inside space-y-2 text-zinc-300">
                  <li>
                    <strong className="text-white">Contrôle de taille &amp; format</strong> : limite de <strong className="text-white">50 Mo</strong> pour l&apos;analyse par lot CSV et vérification des 9 colonnes obligatoires après nettoyage des espaces (<code className="text-zinc-200">strip()</code>) ; les colonnes superflues sont ignorées.
                  </li>
                  <li>
                    <strong className="text-white">Nettoyage vectorisé</strong> : conversion numérique avec <code className="text-zinc-200">pd.to_numeric(errors=&quot;coerce&quot;)</code> et remplacement des valeurs <code className="text-zinc-200">+inf</code> / <code className="text-zinc-200">-inf</code> par <code className="text-zinc-200">NaN</code>.
                  </li>
                  <li>
                    <strong className="text-white">Imputation &amp; Prédiction</strong> : le pipeline impute automatiquement les <code className="text-zinc-200">NaN</code> par la médiane d&apos;entraînement et calcule la classe (<code className="text-zinc-200">Normal</code> ou <code className="text-zinc-200">DDoS</code>) et la probabilité continue via <code className="text-zinc-200">predict_proba</code>.
                  </li>
                  <li>
                    <strong className="text-white">Restitution &amp; Export</strong> : affichage des statistiques globales, de l&apos;histogramme des scores, des 20 flux les plus suspects, de l&apos;historique local des 10 dernières analyses en session et export CSV enrichi (<code className="text-zinc-200">Attack_Watcher_Prediction</code>, <code className="text-zinc-200">DDoS_Probability</code>).
                  </li>
                </ol>
              </div>
              </section>
            </ScrollReveal>

            {/* 4. Performances & Limites */}
            <ScrollReveal direction="up">
              <section id="doc-performance" className="scroll-mt-24 space-y-5">
              <div className="flex items-center space-x-2.5 text-white">
                <ShieldAlert className="w-5 h-5 text-amber-400" />
                <h2 className="text-2xl font-bold tracking-tight">4. Performances & Limites (Test Externe)</h2>
              </div>

              <div className="p-5 rounded-2xl bg-amber-950/30 border border-amber-700/60 text-amber-200 text-xs sm:text-sm flex items-start space-x-3">
                <AlertTriangle className="w-5 h-5 flex-shrink-0 text-amber-400 mt-0.5" />
                <div className="space-y-1">
                  <span className="font-bold uppercase tracking-wider text-amber-400 block">
                    Prototype de recherche, non validé en production
                  </span>
                  <p className="text-amber-200/90 leading-relaxed">
                    Toutes les métriques ci-dessous proviennent directement des artefacts officiels du modèle (<code className="text-amber-100">ml/artifacts/features.json</code>) et mesurent le comportement sur un jeu de test externe réservé, distinct de l&apos;entraînement.
                  </p>
                </div>
              </div>

              {loading && !modelInfo && (
                <div className="p-6 rounded-2xl bg-[#0c0c0e] border border-zinc-800 text-center text-zinc-400 text-xs font-mono">
                  Chargement des métriques et limitations...
                </div>
              )}

              {!loading && unavailable && !modelInfo && (
                <div className="p-6 rounded-2xl bg-[#0c0c0e] border border-zinc-800 text-zinc-300 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <span>Les métriques ne sont pas disponibles pour le moment.</span>
                  <button
                    type="button"
                    onClick={handleRetry}
                    className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-full bg-zinc-900 hover:bg-zinc-800 text-white border border-zinc-700 text-xs font-semibold transition"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Réessayer</span>
                  </button>
                </div>
              )}

              {modelInfo && (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-5 space-y-3">
                      <div className="flex items-center space-x-2 text-xs font-semibold text-blue-400 uppercase tracking-wider">
                        <Database className="w-4 h-4" />
                        <span>Données d&apos;entraînement</span>
                      </div>
                      <ul className="text-xs text-zinc-300 space-y-1.5 font-mono list-disc list-inside">
                        {datasets_entrainement.map((ds, i) => (
                          <li key={i}>{ds}</li>
                        ))}
                      </ul>
                      <p className="text-[11px] text-zinc-500">
                        Modèle : {modele} (v{version}, entraîné le {date_entrainement})
                      </p>
                    </div>

                    <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-5 space-y-3">
                      <div className="flex items-center space-x-2 text-xs font-semibold text-emerald-400 uppercase tracking-wider">
                        <Award className="w-4 h-4" />
                        <span>Jeu de test externe réservé</span>
                      </div>
                      <p className="text-xs text-zinc-300 font-mono leading-relaxed">
                        {dataset_test_externe}
                      </p>
                      <p className="text-[11px] text-zinc-500">
                        Échantillons évalués : {(totalNormal + totalDDoS).toLocaleString()} flux au total
                      </p>
                    </div>
                  </div>

                  {/* Indicateurs clés */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 font-mono">
                    <div className="bg-[#0c0c0e] border border-zinc-800 p-4 rounded-xl">
                      <span className="text-[11px] text-zinc-400 uppercase block">Accuracy</span>
                      <span className="text-xl font-bold text-white mt-1 block">
                        {metriques_test_externe.accuracy != null
                          ? `${(metriques_test_externe.accuracy * 100).toFixed(2)}%`
                          : '—'}
                      </span>
                    </div>
                    <div className="bg-[#0c0c0e] border border-zinc-800 p-4 rounded-xl">
                      <span className="text-[11px] text-zinc-400 uppercase block">Précision DDoS</span>
                      <span className="text-xl font-bold text-emerald-400 mt-1 block">
                        {metriques_test_externe.precision_ddos != null
                          ? `${(metriques_test_externe.precision_ddos * 100).toFixed(2)}%`
                          : '—'}
                      </span>
                    </div>
                    <div className="bg-[#0c0c0e] border border-zinc-800 p-4 rounded-xl">
                      <span className="text-[11px] text-zinc-400 uppercase block">Recall DDoS</span>
                      <span className="text-xl font-bold text-blue-400 mt-1 block">
                        {metriques_test_externe.recall_ddos != null
                          ? `${(metriques_test_externe.recall_ddos * 100).toFixed(2)}%`
                          : '—'}
                      </span>
                    </div>
                    <div className="bg-[#0c0c0e] border border-zinc-800 p-4 rounded-xl">
                      <span className="text-[11px] text-zinc-400 uppercase block">Taux FP (Normal 2017)</span>
                      <span className="text-xl font-bold text-amber-400 mt-1 block">
                        {metriques_test_externe_normal_2017_seul?.taux_faux_positifs != null
                          ? `${(metriques_test_externe_normal_2017_seul.taux_faux_positifs * 100).toFixed(2)}%`
                          : fprGlobal != null
                            ? `${(fprGlobal * 100).toFixed(2)}%`
                            : '—'}
                      </span>
                    </div>
                  </div>

                  {/* Matrice de confusion */}
                  <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-5 space-y-4">
                    <div className="flex items-center justify-between pb-3 border-b border-zinc-800">
                      <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                        <Grid className="w-4 h-4 text-blue-400" />
                        <span>Matrice de confusion (test externe)</span>
                      </h3>
                      <span className="text-xs font-mono text-zinc-400">
                        {(totalNormal + totalDDoS).toLocaleString()} échantillons
                      </span>
                    </div>
                    <div className="bg-black border border-zinc-800 rounded-xl p-4 overflow-x-auto">
                      <table className="w-full text-center text-xs font-mono border-collapse">
                        <thead>
                          <tr>
                            <th className="p-2 text-zinc-400 font-normal text-left">Réel \ Prédit</th>
                            <th className="p-2 text-zinc-200 font-semibold bg-zinc-900/60">Prédit : Normal</th>
                            <th className="p-2 text-zinc-200 font-semibold bg-zinc-900/60">Prédit : DDoS</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <td className="p-2.5 text-left font-semibold text-zinc-200 bg-zinc-900/40">
                              Normal ({totalNormal.toLocaleString()})
                            </td>
                            <td className="p-3 bg-emerald-950/70 border border-emerald-500/50 text-emerald-300">
                              <div className="text-base font-bold">{tn.toLocaleString()}</div>
                              <div className="text-[10px] text-emerald-400/90 mt-0.5">{tnPct}% (Vrais Négatifs)</div>
                            </td>
                            <td className="p-3 bg-amber-950/30 border border-amber-500/30 text-amber-300">
                              <div className="text-base font-bold">{fp.toLocaleString()}</div>
                              <div className="text-[10px] text-amber-400/90 mt-0.5">{fpPct}% (Faux Positifs)</div>
                            </td>
                          </tr>
                          <tr>
                            <td className="p-2.5 text-left font-semibold text-zinc-200 bg-zinc-900/40">
                              DDoS ({totalDDoS.toLocaleString()})
                            </td>
                            <td className="p-3 bg-rose-950/30 border border-rose-500/30 text-rose-300">
                              <div className="text-base font-bold">{fn.toLocaleString()}</div>
                              <div className="text-[10px] text-rose-400/90 mt-0.5">{fnPct}% (Faux Négatifs)</div>
                            </td>
                            <td className="p-3 bg-blue-950/70 border border-blue-500/50 text-blue-300">
                              <div className="text-base font-bold">{tp.toLocaleString()}</div>
                              <div className="text-[10px] text-blue-400/90 mt-0.5">{tpPct}% (Vrais Positifs)</div>
                            </td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Limitations officielles */}
                  <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-5 space-y-3">
                    <h3 className="text-sm font-semibold text-white">Limitations officielles du modèle</h3>
                    <ul className="text-xs sm:text-sm text-zinc-300 space-y-2 leading-relaxed">
                      {limitations.map((lim, i) => (
                        <li key={i} className="flex items-start space-x-2.5">
                          <span className="text-amber-400 font-bold">•</span>
                          <span>{lim}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
              </section>
            </ScrollReveal>

            {/* 5. Vérification TP & Sécurité */}
            <ScrollReveal direction="up">
              <section id="doc-tp" className="scroll-mt-24 space-y-4">
              <div className="flex items-center space-x-2.5 text-white">
                <ClipboardCheck className="w-5 h-5 text-blue-400" />
                <h2 className="text-2xl font-bold tracking-tight">5. Vérification des TP & Sécurité</h2>
              </div>
              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-3 text-xs sm:text-sm text-zinc-300 leading-relaxed">
                <p>
                  L&apos;espace <strong className="text-white">Vérifier mon TP</strong> contrôle les fichiers exportés depuis le notebook au format <code className="text-blue-300">tp-ai-cyber-3.0</code> (<code className="text-zinc-200">resultats_TP_NOM.json</code> et <code className="text-zinc-200">predictions_TP_NOM.csv</code>, 5 Mo max par fichier) :
                </p>
                <ul className="list-disc list-inside space-y-1.5">
                  <li>
                    <strong className="text-white">Authentification étudiante</strong> : accès protégé par compte Google (identifiant stable sans stockage d&apos;adresse e-mail) et code de séance temporaire.
                  </li>
                  <li>
                    <strong className="text-white">Niveaux de vérification</strong> : concordance directe avec la dernière soumission enregistrée sur le serveur lorsque la session est authentifiée, ou contrôle de cohérence du fichier seul.
                  </li>
                  <li>
                    <strong className="text-white">Confidentialité</strong> : aucun fichier déposé n&apos;est conservé sur le serveur après vérification.
                  </li>
                </ul>
              </div>
              </section>
            </ScrollReveal>
          </div>
        </div>
      </div>
    </main>
  );
}
