import { useState, useEffect } from 'react';
import { Sliders, FileSpreadsheet, Activity, RefreshCw } from 'lucide-react';
import ManualPrediction from './ManualPrediction';
import CsvPrediction from './CsvPrediction';
import { ScrollReveal } from '../animations';
import { getHealth } from '../services/api';

export default function ConsoleSection({ featuresMetadata }) {
  const [activeTab, setActiveTab] = useState('manual');
  const [health, setHealth] = useState(null);
  const [checking, setChecking] = useState(true);
  const [healthError, setHealthError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let active = true;
    async function runCheck() {
      try {
        const res = await getHealth(5000);
        if (!active) return;
        setHealth(res);
        if (!res?.model_loaded) {
          setHealthError("Le modèle d'inférence n'est pas chargé sur le serveur.");
        } else {
          setHealthError('');
        }
      } catch (err) {
        if (!active) return;
        setHealth({ model_loaded: false, status: 'degraded' });
        setHealthError(err?.message || 'Service inaccessible, réessayez plus tard.');
      } finally {
        if (active) setChecking(false);
      }
    }
    runCheck();
    return () => {
      active = false;
    };
  }, [retryCount]);

  const checkHealth = () => {
    setChecking(true);
    setHealthError('');
    setRetryCount((c) => c + 1);
  };

  const isModelReady = !checking && health?.model_loaded === true;
  const versionLabel = featuresMetadata?.version ? `Version ${featuresMetadata.version}` : '';

  return (
    <section id="console" className="py-24 sm:py-32 bg-black border-t border-[#1a1a1e] relative">
      <div className="max-w-6xl mx-auto px-4 sm:px-6">
        <ScrollReveal direction="up">
          <div className="text-center max-w-2xl mx-auto mb-12 space-y-3">
            <div className="inline-flex flex-wrap items-center justify-center gap-2">
              <div
                role="status"
                aria-live="polite"
                className={`inline-flex items-center space-x-2 px-3 py-1 rounded-full text-xs font-medium border ${
                  checking
                    ? 'bg-zinc-900 text-zinc-300 border-zinc-700'
                    : isModelReady
                      ? 'bg-emerald-950/40 text-emerald-400 border-emerald-800/60'
                      : 'bg-rose-950/40 text-rose-400 border-rose-800/60'
                }`}
              >
                <Activity className="w-3.5 h-3.5" />
                <span>
                  {checking
                    ? 'Vérification du service...'
                    : isModelReady
                      ? "Moteur d'Inférence Actif"
                      : 'Moteur d’Inférence Indisponible'}
                </span>
              </div>

              {!checking && !isModelReady && (
                <button
                  type="button"
                  onClick={checkHealth}
                  className="inline-flex items-center space-x-1 px-3 py-1 rounded-full text-xs font-medium bg-zinc-900 hover:bg-zinc-800 text-zinc-200 border border-zinc-700 transition"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Réessayer</span>
                </button>
              )}
            </div>

            {!checking && !isModelReady && healthError && (
              <p role="alert" className="text-xs text-rose-400">
                Motif : {healthError}
              </p>
            )}

            <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold tracking-tight text-white">
              Console d&apos;analyse
            </h2>
            <p className="text-neutral-400 text-sm sm:text-base font-normal">
              Testez le modèle sur 9 variables réseau (sans Destination Port) ou téléversez vos fichiers CSV.
            </p>

            <div className="pt-4 flex justify-center">
              <div className="p-1 rounded-full bg-black border border-[#1a1a1e] inline-flex items-center space-x-1">
                <button
                  type="button"
                  onClick={() => setActiveTab('manual')}
                  className={`flex items-center space-x-2 px-5 py-2 rounded-full text-xs font-semibold transition ${
                    activeTab === 'manual'
                      ? 'bg-white text-black shadow-lg shadow-white/10'
                      : 'text-neutral-400 hover:text-white'
                  }`}
                >
                  <Sliders className="w-3.5 h-3.5" />
                  <span>Saisie Manuelle (9 Variables)</span>
                </button>

                <button
                  type="button"
                  onClick={() => setActiveTab('csv')}
                  className={`flex items-center space-x-2 px-5 py-2 rounded-full text-xs font-semibold transition ${
                    activeTab === 'csv'
                      ? 'bg-white text-black shadow-lg shadow-white/10'
                      : 'text-neutral-400 hover:text-white'
                  }`}
                >
                  <FileSpreadsheet className="w-3.5 h-3.5" />
                  <span>Analyse par Fichier CSV</span>
                </button>
              </div>
            </div>
          </div>
        </ScrollReveal>

        <ScrollReveal direction="up" delay={0.15}>
          <div className="rounded-3xl bg-[#0c0c0e] border border-[#1a1a1e] p-6 sm:p-8 backdrop-blur-xl shadow-2xl">
            {activeTab === 'manual' ? (
              <ManualPrediction
                featuresMetadata={featuresMetadata}
                apiUnavailable={!isModelReady}
                unavailableReason={healthError}
                versionLabel={versionLabel}
              />
            ) : (
              <CsvPrediction
                apiUnavailable={!isModelReady}
                unavailableReason={healthError}
                versionLabel={versionLabel}
              />
            )}
          </div>
        </ScrollReveal>
      </div>
    </section>
  );
}
