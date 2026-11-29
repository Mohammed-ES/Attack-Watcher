import { useState } from 'react';
import {
  FileJson,
  FileSpreadsheet,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Loader2,
  ClipboardCheck,
  ShieldAlert,
  BarChart3,
  GitCompare,
  Table as TableIcon,
  Info,
  HelpCircle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from 'recharts';
import { ScrollReveal } from '../animations';
import { verifyTp } from '../services/api';

const TP_MAX_FILE_BYTES = 5 * 1024 * 1024;
export const ECART_RECALL_ALERTE = 0.20;

const F1_NULL_TOOLTIP = "Le notebook n'a pas transmis le F1 pour cette partie.";
const COHERENCE_LEVEL_NOTE =
  'Ce niveau vérifie la cohérence du fichier. La concordance avec le serveur se vérifie depuis le notebook.';
const ECART_RECALL_ALERTE_MESSAGE =
  'Écart important entre la validation interne et le test serveur : le modèle ne généralise pas à ces données. Expliquez ce constat dans votre rapport.';

function renderF1Cell(f1Value) {
  if (f1Value != null) {
    return `${(f1Value * 100).toFixed(2)}%`;
  }
  return (
    <span
      title={F1_NULL_TOOLTIP}
      className="inline-flex items-center space-x-1 text-zinc-500 underline decoration-dotted underline-offset-4 cursor-help"
    >
      <span>non calculé</span>
      <HelpCircle className="w-3 h-3 text-zinc-500 flex-shrink-0" />
    </span>
  );
}

export default function TpVerifySection() {
  const [jsonFile, setJsonFile] = useState(null);
  const [csvFile, setCsvFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [report, setReport] = useState(null);

  const handleFileSelect = (type, selected) => {
    if (!selected) return;
    if (type === 'json' && !selected.name.toLowerCase().endsWith('.json')) {
      setError('Le fichier de résultats doit être au format .json (ex: resultats_TP_NOM.json).');
      return;
    }
    if (type === 'csv' && !selected.name.toLowerCase().endsWith('.csv')) {
      setError('Le fichier de prédictions doit être au format .csv (ex: predictions_TP_NOM.csv).');
      return;
    }
    if (selected.size > TP_MAX_FILE_BYTES) {
      setError(`Erreur 413 : Le fichier "${selected.name}" dépasse la limite de 5 Mo.`);
      return;
    }
    setError(null);
    setReport(null);
    if (type === 'json') setJsonFile(selected);
    else setCsvFile(selected);
  };

  const handleVerify = async () => {
    if (!jsonFile || !csvFile) {
      setError('Veuillez déposer les deux fichiers (JSON et CSV) avant de lancer la vérification.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await verifyTp(jsonFile, csvFile);
      setReport(data);
    } catch (err) {
      setError(err.message || 'Erreur lors de la vérification du TP.');
    } finally {
      setLoading(false);
    }
  };

  const metricsByPart = report?.metrics_by_part || [];
  const partie3Part = metricsByPart.find((m) => m.key === 'partie3_validation_interne');
  const partie4Part = metricsByPart.find((m) => m.key === 'partie4_serveur');
  const partie7Part = metricsByPart.find((m) => m.key === 'partie7_site');

  const isConcordanceServeur = report?.niveau_verification === 'concordance_serveur';
  const hasComparisonF1 =
    Boolean(partie3Part && partie4Part) &&
    (partie3Part.f1 != null || partie4Part.f1 != null);

  const recallGapAbs =
    partie3Part?.recall != null && partie4Part?.recall != null
      ? Math.abs(partie3Part.recall - partie4Part.recall)
      : null;
  const hasHighRecallGap =
    recallGapAbs != null && recallGapAbs > ECART_RECALL_ALERTE;

  const chartData = metricsByPart
    .filter((m) => m.recall != null || m.taux_fp != null)
    .map((m) => ({
      name: m.label,
      recallPct: m.recall != null ? Number((m.recall * 100).toFixed(2)) : 0,
      tauxFpPct: m.taux_fp != null ? Number((m.taux_fp * 100).toFixed(2)) : 0,
    }));

  return (
    <section id="verify-tp" className="py-24 sm:py-32 bg-black border-t border-[#1a1a1e] relative">
      <div className="max-w-6xl mx-auto px-4 sm:px-6">
        <ScrollReveal direction="up">
          <div className="text-center max-w-2xl mx-auto mb-12 space-y-3">
            <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full text-xs font-medium bg-[#0c0c0e] text-blue-400 border border-[#222228]">
              <ClipboardCheck className="w-3.5 h-3.5" />
              <span>Évaluation Automatique</span>
            </div>

            <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold tracking-tight text-white">
              Vérifier mon TP
            </h2>
            <p className="text-neutral-400 text-sm sm:text-base font-normal">
              Déposez vos deux fichiers exportés depuis le notebook pour contrôler le schéma, la cohérence des matrices et la concordance avec vos prédictions CSV.
            </p>
          </div>
        </ScrollReveal>

        <ScrollReveal direction="up">
          <div className="rounded-3xl bg-[#0c0c0e] border border-[#1a1a1e] p-6 sm:p-8 backdrop-blur-xl shadow-2xl space-y-6">
            <ol className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <li className="p-4 rounded-2xl bg-black/70 border border-zinc-800">
                <span className="font-mono font-bold text-blue-400 block mb-1">
                  1. Importer les deux fichiers
                </span>
                <span className="text-zinc-400">
                  Déposez resultats_TP_NOM.json et predictions_TP_NOM.csv (5 Mo max).
                </span>
              </li>
              <li className="p-4 rounded-2xl bg-black/70 border border-zinc-800">
                <span className="font-mono font-bold text-blue-400 block mb-1">
                  2. Lancer la vérification
                </span>
                <span className="text-zinc-400">
                  Contrôle du format tp-ai-cyber-3.0, des matrices et du fichier CSV (id, pred).
                </span>
              </li>
              <li className="p-4 rounded-2xl bg-black/70 border border-zinc-800">
                <span className="font-mono font-bold text-blue-400 block mb-1">
                  3. Lire le rapport
                </span>
                <span className="text-zinc-400">
                  Consultez les contrôles des Parties 3, 4, 5, 6 et 7 ainsi que les graphiques.
                </span>
              </li>
            </ol>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  handleFileSelect('json', e.dataTransfer.files?.[0]);
                }}
                onClick={() => document.getElementById('tp-json-input')?.click()}
                className="border-2 border-dashed border-zinc-800 hover:border-blue-500/80 rounded-2xl p-8 text-center bg-zinc-950/50 transition cursor-pointer"
              >
                <input
                  id="tp-json-input"
                  type="file"
                  accept=".json"
                  onChange={(e) => handleFileSelect('json', e.target.files?.[0])}
                  className="hidden"
                />
                <FileJson className="w-9 h-9 mx-auto text-blue-400 mb-3" />
                <p className="text-sm font-medium text-white">
                  {jsonFile ? jsonFile.name : 'resultats_TP_NOM.json'}
                </p>
                <p className="text-xs text-zinc-500 mt-1">
                  {jsonFile
                    ? `${(jsonFile.size / 1024).toFixed(1)} Ko — Prêt`
                    : 'Format tp-ai-cyber-3.0 (5 Mo max)'}
                </p>
              </div>

              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  handleFileSelect('csv', e.dataTransfer.files?.[0]);
                }}
                onClick={() => document.getElementById('tp-csv-input')?.click()}
                className="border-2 border-dashed border-zinc-800 hover:border-blue-500/80 rounded-2xl p-8 text-center bg-zinc-950/50 transition cursor-pointer"
              >
                <input
                  id="tp-csv-input"
                  type="file"
                  accept=".csv"
                  onChange={(e) => handleFileSelect('csv', e.target.files?.[0])}
                  className="hidden"
                />
                <FileSpreadsheet className="w-9 h-9 mx-auto text-cyan-400 mb-3" />
                <p className="text-sm font-medium text-white">
                  {csvFile ? csvFile.name : 'predictions_TP_NOM.csv'}
                </p>
                <p className="text-xs text-zinc-500 mt-1">
                  {csvFile
                    ? `${(csvFile.size / 1024).toFixed(1)} Ko — Prêt`
                    : 'Colonnes id et pred uniquement (5 Mo max)'}
                </p>
              </div>
            </div>

            {error && (
              <div className="p-3.5 rounded-xl bg-rose-950/40 border border-rose-800/80 text-rose-300 text-xs flex items-start space-x-2.5">
                <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5 text-rose-400" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex justify-end pt-2 border-t border-zinc-800/80">
              <button
                type="button"
                onClick={handleVerify}
                disabled={!jsonFile || !csvFile || loading}
                className="px-6 py-2.5 text-xs font-semibold rounded-full bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white shadow-xl shadow-blue-600/30 transition flex items-center space-x-2 active:scale-95"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Vérification en cours...</span>
                  </>
                ) : (
                  <>
                    <ClipboardCheck className="w-3.5 h-3.5" />
                    <span>Lancer la vérification</span>
                  </>
                )}
              </button>
            </div>

            {report && (
              <div className="space-y-6 pt-4 border-t border-zinc-800">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                  <div className="p-5 rounded-2xl bg-black border border-zinc-800 flex flex-col justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                      Score automatique
                    </span>
                    <div className="mt-2 flex items-baseline space-x-2">
                      <span
                        className={`text-3xl font-bold font-mono ${
                          report.all_numeric_passed ? 'text-emerald-400' : 'text-amber-400'
                        }`}
                      >
                        {report.score} / {report.max_score}
                      </span>
                      <span className="text-sm font-mono text-zinc-400">
                        ({report.percentage}%)
                      </span>
                    </div>
                  </div>

                  <div className="p-5 rounded-2xl bg-black border border-zinc-800 flex flex-col justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                      Niveau de vérification
                    </span>
                    <div className="mt-2 space-y-2">
                      <span
                        className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded-full text-xs font-mono font-semibold border ${
                          isConcordanceServeur
                            ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700/60'
                            : 'bg-zinc-900 text-zinc-300 border-zinc-700'
                        }`}
                      >
                        {isConcordanceServeur ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                        ) : (
                          <Info className="w-3.5 h-3.5 text-zinc-400 flex-shrink-0" />
                        )}
                        <span>{report.niveau_verification_label || report.niveau_verification}</span>
                      </span>
                      {!isConcordanceServeur && (
                        <p className="text-[11px] leading-snug text-zinc-400">
                          {COHERENCE_LEVEL_NOTE}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="p-5 rounded-2xl bg-black border border-zinc-800 flex flex-col justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                      Format vérifié
                    </span>
                    <div className="mt-2 text-lg font-bold font-mono text-white">
                      {report.format || '—'}
                    </div>
                  </div>

                  <div className="p-5 rounded-2xl bg-black border border-zinc-800 flex flex-col justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                      Lignes CSV (predictions_TP_NOM.csv)
                    </span>
                    <div className="mt-2 text-2xl font-bold font-mono text-white">
                      {report.total_csv_rows?.toLocaleString()}
                    </div>
                  </div>

                  <div className="p-5 rounded-2xl bg-black border border-zinc-800 flex flex-col justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                      Version scikit-learn
                    </span>
                    <div className="mt-2 text-2xl font-bold font-mono text-blue-400">
                      {report.sklearn_version || '—'}
                    </div>
                  </div>
                </div>

                <div className="p-4 sm:p-5 rounded-2xl bg-zinc-950/90 border border-zinc-800 text-xs space-y-2">
                  <div className="flex items-center space-x-2 text-zinc-200 font-semibold">
                    <HelpCircle className="w-4 h-4 text-blue-400 flex-shrink-0" />
                    <span>Comment lire ce rapport</span>
                  </div>
                  <div className="space-y-1 text-zinc-400 leading-relaxed">
                    <p>
                      <strong className="text-zinc-200">Concordance serveur :</strong> les métriques et chaque prédiction du CSV correspondent exactement à la dernière soumission enregistrée sur le serveur.
                    </p>
                    <p>
                      <strong className="text-zinc-200">Cohérence seulement :</strong> la structure et les calculs internes du rendu sont conformes, sans comparaison directe avec une soumission serveur authentifiée.
                    </p>
                    <p>
                      <strong className="text-zinc-200">Recall (rappel) :</strong> part des attaques réelles correctement détectées par le modèle parmi l&apos;ensemble des attaques présentes.
                    </p>
                    <p>
                      <strong className="text-zinc-200">Taux FP (faux positifs) :</strong> part du trafic légitime classée à tort comme attaque DDoS (fausses alertes).
                    </p>
                  </div>
                </div>

                {report.partie4_note && (
                  <div className="p-4 rounded-2xl bg-blue-950/30 border border-blue-800/60 text-blue-200 text-xs flex items-start space-x-3">
                    <Info className="w-4 h-4 flex-shrink-0 text-blue-400 mt-0.5" />
                    <span>{report.partie4_note}</span>
                  </div>
                )}

                <div className="bg-black/80 border border-zinc-800 rounded-2xl overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-zinc-800 text-zinc-500 bg-zinc-950/60">
                          <th className="py-3 px-4 font-medium w-16 text-center">Statut</th>
                          <th className="py-3 px-4 font-medium">Contrôle</th>
                          <th className="py-3 px-4 font-medium">Détail</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-800/60">
                        {report.checks?.map((chk) => (
                          <tr key={chk.id} className="hover:bg-zinc-900/30 transition">
                            <td className="py-3 px-4 text-center">
                              {chk.status === 'pass' && (
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-emerald-950/60 text-emerald-400 border border-emerald-700/50" title="Validé">
                                  <CheckCircle2 className="w-3.5 h-3.5" />
                                </span>
                              )}
                              {chk.status === 'fail' && (
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-rose-950/60 text-rose-400 border border-rose-700/50" title="Échec">
                                  <XCircle className="w-3.5 h-3.5" />
                                </span>
                              )}
                              {chk.status === 'warning' && (
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-950/60 text-amber-400 border border-amber-700/50" title="Avertissement">
                                  <AlertTriangle className="w-3.5 h-3.5" />
                                </span>
                              )}
                            </td>
                            <td className="py-3 px-4 font-medium text-white">
                              {chk.label}
                              {!chk.numeric && (
                                <span className="ml-2 text-[10px] font-mono px-2 py-0.5 rounded-full bg-zinc-900 text-zinc-400 border border-zinc-800">
                                  Informatif
                                </span>
                              )}
                            </td>
                            <td className="py-3 px-4 text-zinc-300 font-mono text-[11px]">
                              {chk.detail}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {metricsByPart.length > 0 && (
                  <div className="bg-black/80 border border-zinc-800 rounded-2xl p-5 space-y-4">
                    <div className="flex items-center space-x-2 pb-3 border-b border-zinc-800">
                      <TableIcon className="w-4 h-4 text-blue-400" />
                      <h4 className="text-sm font-semibold text-white">
                        Sections du rapport ({report.format || 'tp-ai-cyber-3.0'})
                      </h4>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead>
                          <tr className="text-zinc-500 border-b border-zinc-800">
                            <th className="py-2 px-3 font-sans">Section</th>
                            <th className="py-2 px-3">VP</th>
                            <th className="py-2 px-3">FP</th>
                            <th className="py-2 px-3">VN</th>
                            <th className="py-2 px-3">FN</th>
                            <th className="py-2 px-3">Recall</th>
                            <th className="py-2 px-3">Précision</th>
                            <th className="py-2 px-3">F1</th>
                            <th className="py-2 px-3">Taux FP</th>
                            <th className="py-2 px-3">Lignes / Classées DDoS</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-zinc-800/60">
                          {metricsByPart.map((m) => (
                            <tr key={m.key} className="hover:bg-zinc-900/30 text-zinc-200">
                              <td className="py-2.5 px-3 font-sans font-medium text-white">{m.label}</td>
                              <td className="py-2.5 px-3 text-blue-400">{m.vp ?? '—'}</td>
                              <td className="py-2.5 px-3 text-amber-400">{m.fp ?? '—'}</td>
                              <td className="py-2.5 px-3 text-emerald-400">{m.vn ?? '—'}</td>
                              <td className="py-2.5 px-3 text-rose-400">{m.fn ?? '—'}</td>
                              <td className="py-2.5 px-3 font-semibold text-white">
                                {m.recall != null ? `${(m.recall * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-3 text-zinc-300">
                                {m.precision != null ? `${(m.precision * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-3 text-zinc-300">
                                {m.key === 'partie7_site' ? '—' : renderF1Cell(m.f1)}
                              </td>
                              <td className="py-2.5 px-3 font-semibold text-zinc-300">
                                {m.taux_fp != null ? `${(m.taux_fp * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-3 text-cyan-400">
                                {m.lignes != null || m.classees_ddos != null
                                  ? `${m.lignes ?? '—'} lignes / ${m.classees_ddos ?? '—'} DDoS`
                                  : m.total_predictions != null
                                    ? `${m.total_predictions} prédictions`
                                    : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {(partie3Part && partie4Part) || partie7Part ? (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    {partie3Part && partie4Part && (
                      <div className="bg-black/80 border border-zinc-800 rounded-2xl p-5 space-y-4">
                        <div className="flex items-center space-x-2 pb-3 border-b border-zinc-800">
                          <GitCompare className="w-4 h-4 text-cyan-400" />
                          <h4 className="text-sm font-semibold text-white">
                            {partie3Part.label} vs {partie4Part.label}
                          </h4>
                        </div>
                        <table className="w-full text-left text-xs font-mono">
                          <thead>
                            <tr className="text-zinc-500 border-b border-zinc-800">
                              <th className="py-2 px-2 font-sans">Indicateur</th>
                              <th className="py-2 px-2">{partie3Part.label}</th>
                              <th className="py-2 px-2">{partie4Part.label}</th>
                              <th className="py-2 px-2">Écart</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-zinc-800/60">
                            <tr>
                              <td className="py-2.5 px-2 font-sans text-zinc-300">Recall</td>
                              <td className="py-2.5 px-2 text-blue-400">
                                {partie3Part.recall != null ? `${(partie3Part.recall * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-emerald-400">
                                {partie4Part.recall != null ? `${(partie4Part.recall * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-zinc-200">
                                {partie3Part.recall != null && partie4Part.recall != null
                                  ? `${((partie3Part.recall - partie4Part.recall) * 100).toFixed(2)} pts`
                                  : '—'}
                              </td>
                            </tr>
                            <tr>
                              <td className="py-2.5 px-2 font-sans text-zinc-300">Précision</td>
                              <td className="py-2.5 px-2 text-blue-400">
                                {partie3Part.precision != null ? `${(partie3Part.precision * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-emerald-400">
                                {partie4Part.precision != null ? `${(partie4Part.precision * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-zinc-200">
                                {partie3Part.precision != null && partie4Part.precision != null
                                  ? `${((partie3Part.precision - partie4Part.precision) * 100).toFixed(2)} pts`
                                  : '—'}
                              </td>
                            </tr>
                            {hasComparisonF1 && (
                              <tr>
                                <td className="py-2.5 px-2 font-sans text-zinc-300">F1</td>
                                <td className="py-2.5 px-2 text-blue-400">
                                  {renderF1Cell(partie3Part.f1)}
                                </td>
                                <td className="py-2.5 px-2 text-emerald-400">
                                  {renderF1Cell(partie4Part.f1)}
                                </td>
                                <td className="py-2.5 px-2 text-zinc-200">
                                  {partie3Part.f1 != null && partie4Part.f1 != null
                                    ? `${((partie3Part.f1 - partie4Part.f1) * 100).toFixed(2)} pts`
                                    : '—'}
                                </td>
                              </tr>
                            )}
                            <tr>
                              <td className="py-2.5 px-2 font-sans text-zinc-300">Taux FP</td>
                              <td className="py-2.5 px-2 text-amber-400">
                                {partie3Part.taux_fp != null ? `${(partie3Part.taux_fp * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-emerald-400">
                                {partie4Part.taux_fp != null ? `${(partie4Part.taux_fp * 100).toFixed(2)}%` : '—'}
                              </td>
                              <td className="py-2.5 px-2 text-zinc-200">
                                {partie3Part.taux_fp != null && partie4Part.taux_fp != null
                                  ? `${((partie3Part.taux_fp - partie4Part.taux_fp) * 100).toFixed(2)} pts`
                                  : '—'}
                              </td>
                            </tr>
                          </tbody>
                        </table>

                        {hasHighRecallGap && (
                          <div className="p-3.5 rounded-xl bg-amber-950/40 border border-amber-700/70 text-amber-200 text-xs flex items-start space-x-2.5">
                            <AlertTriangle className="w-4 h-4 flex-shrink-0 text-amber-400 mt-0.5" />
                            <span>{ECART_RECALL_ALERTE_MESSAGE}</span>
                          </div>
                        )}
                      </div>
                    )}

                    {partie7Part && (
                      <div className="bg-black/80 border border-zinc-800 rounded-2xl p-5 space-y-4">
                        <div className="flex items-center space-x-2 pb-3 border-b border-zinc-800">
                          <ClipboardCheck className="w-4 h-4 text-blue-400" />
                          <h4 className="text-sm font-semibold text-white">
                            {partie7Part.label}
                          </h4>
                        </div>
                        <div className="grid grid-cols-2 gap-4 pt-1">
                          <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
                            <span className="text-[11px] font-mono uppercase text-zinc-500 block">
                              Lignes déclarées
                            </span>
                            <span className="text-2xl font-bold font-mono text-white mt-1 block">
                              {partie7Part.lignes ?? '—'}
                            </span>
                          </div>
                          <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800">
                            <span className="text-[11px] font-mono uppercase text-zinc-500 block">
                              Classées DDoS (pred = 1)
                            </span>
                            <span className="text-2xl font-bold font-mono text-cyan-400 mt-1 block">
                              {partie7Part.classees_ddos ?? '—'}
                            </span>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                ) : null}

                {chartData.length > 0 && (
                  <div className="bg-black/80 border border-zinc-800 rounded-2xl p-5 space-y-4">
                    <div className="flex items-center space-x-2 pb-3 border-b border-zinc-800">
                      <BarChart3 className="w-4 h-4 text-blue-400" />
                      <h4 className="text-sm font-semibold text-white">
                        Graphique des scores par partie
                      </h4>
                    </div>
                    <div className="h-72 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                          <XAxis dataKey="name" tick={{ fill: '#a1a1aa', fontSize: 11 }} />
                          <YAxis domain={[0, 100]} tick={{ fill: '#a1a1aa', fontSize: 11 }} unit="%" />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: '#09090b',
                              borderColor: '#27272a',
                              borderRadius: '12px',
                              fontSize: '12px',
                              color: '#fff',
                            }}
                            formatter={(value) => `${value}%`}
                          />
                          <Legend wrapperStyle={{ fontSize: '12px' }} />
                          <Bar dataKey="recallPct" name="Recall (%)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                          <Bar dataKey="tauxFpPct" name="Taux FP (%)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                <div className="p-4 sm:p-5 rounded-2xl bg-amber-950/30 border border-amber-800/60 text-amber-200 text-xs flex items-start space-x-3">
                  <AlertTriangle className="w-5 h-5 flex-shrink-0 text-amber-400 mt-0.5" />
                  <div className="space-y-1">
                    <span className="font-bold uppercase tracking-wider text-amber-400 block">
                      Limites de la vérification automatique
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-amber-200/90">
                      {report.limitations?.map((lim, idx) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}
          </div>
        </ScrollReveal>
      </div>
    </section>
  );
}
