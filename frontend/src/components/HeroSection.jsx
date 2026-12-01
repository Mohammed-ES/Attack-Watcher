import { motion, useReducedMotion } from 'framer-motion';
import { ArrowRight, FileText } from 'lucide-react';
import HeroBeam from './HeroBeam';

const HERO_DESCRIPTION_LINES = [
  'Analyse du trafic réseau pour identifier les attaques DDoS.',
  'Un modèle Random Forest entraîné sur les jeux de données CIC-IDS2017 et CIC-DDoS2019.',
  'Un prototype de recherche, à valider par un analyste avant toute action.',
];

export default function HeroSection({ onLaunchConsole }) {
  const shouldReduceMotion = useReducedMotion();

  const scrollTo = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <section
      id="hero"
      className="relative pt-44 pb-36 sm:pt-60 sm:pb-48 overflow-hidden flex flex-col items-center justify-center text-center min-h-[95vh] sm:min-h-screen bg-transparent"
    >
      {/* 1. Orgues lumineuses en U d'Aura.build */}
      <HeroBeam />

      {/* 2. Contenu de premier plan agrandi et positionné avec aisance */}
      <div className="relative max-w-4xl mx-auto px-4 sm:px-6 z-20 space-y-8">
        {/* Titre Principal Majestueux */}
        <motion.h1
          initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.5 }}
          transition={
            shouldReduceMotion
              ? { duration: 0 }
              : { duration: 0.5, ease: [0.16, 1, 0.3, 1] }
          }
          className="text-4xl sm:text-5xl md:text-6xl xl:text-7xl font-extrabold tracking-tight text-white leading-[1.08] drop-shadow-2xl text-balance"
        >
          Détection <span className="whitespace-nowrap">DDoS</span> par{' '}
          <span className="whitespace-nowrap">Machine Learning</span>
        </motion.h1>

        {/* Description animée (3 phrases, une par ligne, déclenchement unique) */}
        <div className="text-sm sm:text-base md:text-lg text-neutral-300 max-w-3xl mx-auto font-normal leading-relaxed drop-shadow-md space-y-1.5">
          {HERO_DESCRIPTION_LINES.map((line, idx) => (
            <motion.p
              key={line}
              initial={shouldReduceMotion ? false : { opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.5 }}
              transition={
                shouldReduceMotion
                  ? { duration: 0 }
                  : {
                      duration: 0.5,
                      delay: 0.15 + idx * 0.4,
                      ease: [0.16, 1, 0.3, 1],
                    }
              }
            >
              {line}
            </motion.p>
          ))}
        </div>

        {/* Boutons d'action arrondis en pilule (Pill buttons) avec présence affirmée */}
        <motion.div
          initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.5 }}
          transition={
            shouldReduceMotion
              ? { duration: 0 }
              : { duration: 0.5, delay: 0.25, ease: [0.16, 1, 0.3, 1] }
          }
          className="pt-4 flex flex-wrap items-center justify-center gap-4"
        >
          <button
            onClick={() => {
              if (onLaunchConsole) onLaunchConsole();
              scrollTo('console');
            }}
            className="px-7 py-3.5 rounded-full bg-white hover:bg-neutral-100 text-black text-sm font-semibold tracking-tight transition shadow-xl shadow-blue-900/40 active:scale-95 flex items-center space-x-2"
          >
            <span>Lancer la Console</span>
            <ArrowRight className="w-4 h-4" />
          </button>

          <a
            href="https://github.com/Mohammed-ES/Attack-Watcher/blob/main/ARCHITECTURE.md"
            target="_blank"
            rel="noopener noreferrer"
            className="px-7 py-3.5 rounded-full bg-black/60 hover:bg-neutral-900 text-neutral-200 hover:text-white border border-neutral-700/80 text-sm font-medium tracking-tight transition flex items-center space-x-2 backdrop-blur-md"
          >
            <FileText className="w-4 h-4 text-neutral-400" />
            <span>Architecture & Modèles</span>
          </a>
        </motion.div>
      </div>
    </section>
  );
}
