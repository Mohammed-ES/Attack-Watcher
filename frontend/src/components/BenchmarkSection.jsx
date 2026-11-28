import { useState, useEffect } from 'react';
import { AlertTriangle, Database, Award, Grid, RefreshCw } from 'lucide-react';
import { getModelInfo } from '../services/api';
import { ScrollReveal } from '../animations';

export default function BenchmarkSection({ initialModelInfo = null }) {
  const [fetchedInfo, setFetchedInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let active = true;
    async function fetchInfo() {
      try {
        const info = await getModelInfo();
        if (!active) return;
        setFetchedInfo(info);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err?.message || 'Impossible de charger les données depuis /api/model-info.');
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
    setError(null);
    setRetryCount((c) => c + 1);
  };

  const modelInfo = initialModelInfo || fetchedInfo;
  const isLoading = loading && !modelInfo;

  const {
    version,
    date_entrainement,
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
    <section
      id="model-info"
      className="py-24 sm:py-32 border-t border-[#1a1a1e] bg-black relative"
    >
      <div className="max-w-6xl mx-auto px-4 sm:px-6 space-y-10">
        {/* En-tête de la section Limites et performances */}
        <ScrollReveal direction="up">
          <div className="text-center max-w-3xl mx-auto space-y-3">
            <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full text-xs font-medium bg-[#0c0c0e] text-amber-400 border border-[#222228]">
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>Évaluation Externe & Périmètre</span>
            </div>

            <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold text-white tracking-tight">
              Limites et performances
            </h2>
            <p className="text-neutral-400 text-sm sm:text-base font-normal">
              Distinction entre entraînement et test externe, limitations mesurées et résultats lus depuis /api/model-info.
            </p>
          </div>
        </ScrollReveal>

        {/* 1. Encadré obligatoire : Prototype de recherche, non valide en production */}
        <ScrollReveal direction="up" delay={0.05}>
          <div className="p-5 sm:p-6 rounded-2xl bg-amber-950/30 border border-amber-700/60 text-amber-200 text-xs sm:text-sm flex items-start space-x-3.5 shadow-lg">
            <AlertTriangle className="w-5 h-5 flex-shrink-0 text-amber-400 mt-0.5" />
            <div className="space-y-1.5">
              <span className="font-bold uppercase tracking-wider text-amber-400 block">
                Prototype de recherche, non valide en production
              </span>
              <p className="text-amber-200/90 leading-relaxed">
                Ce système est un prototype expérimental évalué hors ligne sur des captures académiques (CIC-IDS2017 et CIC-DDoS2019). Contrairement à un test interne effectué sur la même distribution que l&apos;entraînement, les métriques ci-dessous mesurent le comportement sur un jeu de test externe réservé.
              </p>
            </div>
          </div>
        </ScrollReveal>

        {/* État de chargement ou d'erreur (sans jamais masquer la section) */}
        {isLoading && (
          <div className="p-8 rounded-2xl bg-[#0c0c0e] border border-zinc-800 text-center text-zinc-400 text-xs font-mono">
            Chargement des limitations et métriques depuis /api/model-info...
          </div>
        )}

        {!isLoading && error && !modelInfo && (
          <div className="p-6 rounded-2xl bg-rose-950/30 border border-rose-800/70 text-rose-200 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <strong className="font-semibold block text-rose-100 mb-1">
                Impossible de récupérer les métriques depuis /api/model-info
              </strong>
              <span>{error}</span>
            </div>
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
          <div className="space-y-8">
            {/* Distinction Test Interne (Entraînement) vs Test Externe */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-3">
                <div className="flex items-center space-x-2 text-xs font-semibold text-blue-400 uppercase tracking-wider">
                  <Database className="w-4 h-4" />
                  <span>Données d&apos;entraînement (périmètre interne)</span>
                </div>
                <ul className="text-xs sm:text-sm text-zinc-300 space-y-1.5 font-mono list-disc list-inside">
                  {datasets_entrainement.map((ds, i) => (
                    <li key={i}>{ds}</li>
                  ))}
                </ul>
                <p className="text-[11px] text-zinc-500 pt-1">
                  Modèle : {modele} (v{version}, entraîné le {date_entrainement})
                </p>
              </div>

              <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-3">
                <div className="flex items-center space-x-2 text-xs font-semibold text-emerald-400 uppercase tracking-wider">
                  <Award className="w-4 h-4" />
                  <span>Jeu de test externe réservé (hors entraînement)</span>
                </div>
                <p className="text-xs sm:text-sm text-zinc-300 font-mono leading-relaxed">
                  {dataset_test_externe}
                </p>
                <p className="text-[11px] text-zinc-500 pt-1">
                  Échantillons évalués : {(totalNormal + totalDDoS).toLocaleString()} flux au total
                </p>
              </div>
            </div>

            {/* 2. Liste des limitations lue depuis /api/model-info */}
            <div className="bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-4">
              <h3 className="text-base font-semibold text-white pb-3 border-b border-zinc-800">
                Limitations du modèle (lues depuis /api/model-info)
              </h3>
              <ul className="text-xs sm:text-sm text-zinc-300 space-y-2.5 leading-relaxed">
                {limitations.map((lim, i) => (
                  <li key={i} className="flex items-start space-x-2.5">
                    <span className="text-amber-400 font-bold">•</span>
                    <span>{lim}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* 3. Recall DDoS et taux de faux positifs du test externe avec nombre d'échantillons + 4. Matrice de confusion */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
              {/* Recall DDoS & Taux de faux positifs avec nombre d'échantillons */}
              <div className="lg:col-span-5 bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-5">
                <h3 className="text-base font-semibold text-white pb-3 border-b border-zinc-800">
                  Recall DDoS et Taux de faux positifs (test externe)
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 font-mono">
                  <div className="bg-black border border-zinc-800 p-4 rounded-xl space-y-1">
                    <span className="text-[11px] text-zinc-400 uppercase block">
                      Recall DDoS (test externe)
                    </span>
                    <span className="text-2xl font-bold text-blue-400 block">
                      {metriques_test_externe.recall_ddos != null
                        ? `${(metriques_test_externe.recall_ddos * 100).toFixed(2)}%`
                        : '—'}
                    </span>
                    <span className="text-[11px] text-zinc-500 block">
                      Sur {totalDDoS.toLocaleString()} échantillons DDoS
                    </span>
                  </div>

                  <div className="bg-black border border-zinc-800 p-4 rounded-xl space-y-1">
                    <span className="text-[11px] text-zinc-400 uppercase block">
                      Taux de faux positifs
                    </span>
                    <span className="text-2xl font-bold text-amber-400 block">
                      {metriques_test_externe_normal_2017_seul?.taux_faux_positifs != null
                        ? `${(metriques_test_externe_normal_2017_seul.taux_faux_positifs * 100).toFixed(2)}%`
                        : fprGlobal != null
                          ? `${(fprGlobal * 100).toFixed(2)}%`
                          : '—'}
                    </span>
                    <span className="text-[11px] text-zinc-500 block">
                      {metriques_test_externe_normal_2017_seul?.n_normal != null
                        ? `Sur ${metriques_test_externe_normal_2017_seul.n_normal.toLocaleString()} échantillons Normal 2017 (${totalNormal.toLocaleString()} Normal total)`
                        : `Sur ${totalNormal.toLocaleString()} échantillons Normal`}
                    </span>
                  </div>
                </div>
              </div>

              {/* 4. Matrice de confusion lue depuis l'API */}
              <div className="lg:col-span-7 bg-[#0c0c0e] border border-zinc-800 rounded-2xl p-6 space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-zinc-800">
                  <h3 className="text-base font-semibold text-white flex items-center gap-2">
                    <Grid className="w-4 h-4 text-blue-400" />
                    <span>Matrice de confusion (test externe)</span>
                  </h3>
                  <span className="text-xs font-mono text-zinc-400">
                    {(totalNormal + totalDDoS).toLocaleString()} échantillons
                  </span>
                </div>

                <div className="bg-black/80 border border-zinc-800 rounded-2xl p-4 overflow-x-auto">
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
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
