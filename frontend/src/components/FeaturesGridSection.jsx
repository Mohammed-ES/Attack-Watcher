import { motion } from 'framer-motion';
import { Zap, ShieldCheck, Cpu, Database, CheckCircle2, Download, ArrowUpRight, Layers } from 'lucide-react';
import { ScrollReveal } from '../animations';

export default function FeaturesGridSection() {
  const scrollTo = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  };

  const cards = [
    {
      num: '01',
      title: 'Lecture de fichiers de flux',
      subtitle: 'Inspection Réseau',
      desc: 'Extraction des 9 variables discriminantes du trafic réseau IP/TCP sans dépendance au port de destination.',
      icon: Zap,
      tag: 'Flux TCP/IP',
      metric: '9 Variables',
      targetId: 'console',
      linkLabel: 'Ouvrir la console',
      accent: 'from-blue-500/20 to-cyan-500/10',
    },
    {
      num: '02',
      title: 'Pipeline anti-fuite',
      subtitle: 'Imputation Intégrée',
      desc: "Imputation médiane apprise sur l'entraînement uniquement. Pas de normalisation.",
      icon: ShieldCheck,
      tag: 'Séparation stricte',
      metric: 'SimpleImputer',
      targetId: 'how-it-works',
      linkLabel: 'Voir le processus',
      accent: 'from-sky-500/20 to-blue-500/10',
    },
    {
      num: '03',
      title: 'Random Forest Classifier',
      subtitle: 'Pipeline Scikit-Learn',
      desc: 'Random Forest entraîné sur CIC-IDS2017, testé sur CIC-DDoS2019.',
      icon: Cpu,
      tag: 'RandomForest',
      metric: 'scikit-learn 1.6.1',
      targetId: 'model-info',
      linkLabel: 'Voir limites & performances',
      accent: 'from-indigo-500/20 to-blue-500/10',
    },
    {
      num: '04',
      title: 'Analyse par lot',
      subtitle: 'Traitement Fichier',
      desc: "Fichiers CSV jusqu'à 50 Mo, limite appliquée côté serveur.",
      icon: Database,
      tag: 'Par lot',
      metric: '50 Mo max',
      targetId: 'console',
      linkLabel: 'Importer un CSV',
      accent: 'from-blue-600/20 to-indigo-600/10',
    },
    {
      num: '05',
      title: 'Évaluation Externe & TP',
      subtitle: 'Jeux Réservés Dédiés',
      desc: 'Validation sur jeux de données externes réservés et vérification automatisée des rendus de TP étudiants.',
      icon: CheckCircle2,
      tag: 'Test Externe',
      metric: 'Vérification TP',
      targetId: 'verify-tp',
      linkLabel: 'Vérifier mon TP',
      accent: 'from-emerald-500/20 to-blue-500/10',
    },
    {
      num: '06',
      title: 'Export CSV annoté',
      subtitle: 'Rapports Enrichis',
      desc: 'Génération et téléchargement direct de fichiers CSV enrichis des colonnes Attack_Watcher_Prediction et DDoS_Probability.',
      icon: Download,
      tag: 'Export CSV',
      metric: 'Export Direct',
      targetId: 'console',
      linkLabel: 'Tester dans la console',
      accent: 'from-cyan-500/20 to-blue-500/10',
    },
  ];

  return (
    <section
      id="capabilities"
      className="py-24 sm:py-36 bg-black border-t border-[#1a1a1e] relative overflow-hidden backdrop-blur-sm"
    >
      <div className="absolute top-1/2 left-1/4 -translate-y-1/2 w-[550px] h-[550px] bg-blue-600/10 rounded-full blur-[160px] pointer-events-none" />
      <div className="absolute top-1/3 right-1/4 w-[450px] h-[450px] bg-indigo-600/10 rounded-full blur-[150px] pointer-events-none" />

      <div className="max-w-6xl mx-auto px-4 sm:px-6 relative z-10">
        <ScrollReveal direction="up">
          <div className="text-center max-w-2xl mx-auto mb-16 space-y-3">
            <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full text-xs font-medium bg-[#0c0c0e] text-blue-400 border border-[#222228]">
              <Layers className="w-3.5 h-3.5" />
              <span>Architecture du Prototype</span>
            </div>

            <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold tracking-tight text-white">
              Fonctionnalités
            </h2>

            <p className="text-neutral-400 text-sm sm:text-base font-normal">
              Analyse de fichiers de flux réseau, évaluation sur jeu de test externe et vérification des travaux pratiques.
            </p>
          </div>
        </ScrollReveal>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {cards.map((card, idx) => {
            const Icon = card.icon;

            return (
              <ScrollReveal
                key={card.num}
                direction="up"
                delay={0.06 * (idx + 1)}
                className="h-full"
              >
                <motion.div
                  whileHover={{ y: -6, scale: 1.015 }}
                  transition={{ duration: 0.25, ease: 'easeOut' }}
                  onClick={() => scrollTo(card.targetId)}
                  className="relative p-7 rounded-3xl bg-[#0c0c0e] border border-[#1a1a1e] hover:border-blue-500/50 hover:shadow-[0_0_35px_rgba(37,99,235,0.25)] transition-all duration-300 group flex flex-col justify-between h-full space-y-6 overflow-hidden cursor-pointer"
                >
                  <div
                    className={`absolute -inset-full bg-gradient-to-r ${card.accent} opacity-0 group-hover:opacity-100 transition-opacity duration-500 blur-2xl pointer-events-none`}
                  />

                  <div className="relative z-10 flex items-center justify-between">
                    <div className="flex items-center space-x-3">
                      <div className="w-11 h-11 rounded-2xl bg-black border border-[#1a1a1e] group-hover:border-blue-500/40 group-hover:bg-blue-600/10 flex items-center justify-center text-neutral-400 group-hover:text-blue-400 transition-all duration-300 shadow-md">
                        <Icon className="w-5 h-5" />
                      </div>
                      <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-black/60 border border-[#1a1a1e] text-neutral-400 group-hover:text-blue-300 group-hover:border-blue-500/30 transition">
                        {card.tag}
                      </span>
                    </div>

                    <span className="text-xs font-mono font-bold text-neutral-600 group-hover:text-blue-400 transition">
                      {card.num}
                    </span>
                  </div>

                  <div className="relative z-10 space-y-2">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-neutral-500 group-hover:text-blue-300 transition">
                      {card.subtitle}
                    </span>
                    <h3 className="text-lg font-semibold text-white tracking-tight group-hover:text-blue-400 transition">
                      {card.title}
                    </h3>
                    <p className="text-xs sm:text-sm text-neutral-400 font-light leading-relaxed">
                      {card.desc}
                    </p>
                  </div>

                  <div className="relative z-10 pt-4 border-t border-[#1a1a1e] flex items-center justify-between text-xs font-mono text-neutral-500 group-hover:text-neutral-300 transition">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        scrollTo(card.targetId);
                      }}
                      className="text-[11px] text-blue-400/90 hover:text-blue-300 font-medium flex items-center gap-1"
                    >
                      <span>{card.linkLabel}</span>
                      <span className="text-neutral-600">({card.metric})</span>
                    </button>
                    <ArrowUpRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform text-neutral-500 group-hover:text-blue-400" />
                  </div>
                </motion.div>
              </ScrollReveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}
