import { useState } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import { ChevronDown, ArrowLeftRight } from 'lucide-react';
import { ScrollReveal } from '../animations';

const TECHNICAL_FAQS = [
  {
    question: "Comment la séparation entraînement / test est-elle assurée ?",
    answer:
      "Entraînement sur CIC-IDS2017 et une partie de CIC-DDoS2019, test sur des attaques réservées et du Normal réservé, imputation apprise sur l'entraînement uniquement.",
  },
  {
    question: 'Quel est le modèle déployé et comment a-t-il été évalué ?',
    answer:
      "Le système utilise un RandomForestClassifier scikit-learn 1.6.1 au sein d'une Pipeline avec SimpleImputer. Il a été entraîné sur des sous-ensembles de CIC-IDS2017 et CIC-DDoS2019, et évalué sur un jeu de test externe réservé comprenant des attaques réservées (TFTP, UDPLag, DrDoS_LDAP) et du trafic normal réservé.",
  },
  {
    question: "Quelles sont les 9 caractéristiques réseau extraites pour l'inférence ?",
    answer:
      "Le vecteur d'entrée capture la signature dynamique des flux TCP/IP : Flow Duration, Total Fwd Packets, Total Backward Packets, Total Length of Fwd Packets, Total Length of Bwd Packets, Bwd Packet Length Std, Flow Packets/s, Flow IAT Mean et ACK Flag Count. La variable Destination Port a été retirée pour éviter tout biais lié au contexte de capture.",
  },
  {
    question: "Quelles sont les limites de taille des fichiers ?",
    answer:
      "50 Mo maximum (erreur 413 au-delà), colonnes obligatoires contrôlées (erreur 422).",
  },
  {
    question: 'Comment exporter les résultats annotés vers les plateformes SIEM / SOC ?',
    answer:
      "Après chaque analyse par lot, l'utilisateur peut télécharger un fichier CSV annoté avec les colonnes Attack_Watcher_Prediction et DDoS_Probability (score du modèle), sans intégration directe avec Splunk, Elastic ou Graylog.",
  },
];

const COMPREHENSION_FAQS = [
  {
    question: 'Quelle différence entre DoS et DDoS ?',
    answer:
      'Une attaque DoS (déni de service) vient d\'une seule source qui sature une cible. Une attaque DDoS (déni de service distribué) vient de nombreuses sources à la fois, souvent des machines compromises, ce qui rend le blocage plus difficile.',
  },
  {
    question: "Comment distinguer un trafic normal d'une attaque ?",
    answer:
      "Le modèle ne regarde ni l'adresse IP ni le contenu des paquets. Il s'appuie sur 9 caractéristiques de chaque flux réseau : durée, nombre et volume des paquets envoyés et reçus, débit, intervalle moyen entre paquets, et présence du drapeau TCP ACK. Une attaque volumétrique produit en général des flux qui se distinguent nettement de ceux d'une navigation normale.",
  },
  {
    question: 'Comment le modèle est-il entraîné ?',
    answer:
      "Il est entraîné sur des sous-ensembles des jeux de données publics CIC-IDS2017 et CIC-DDoS2019, avec un pipeline scikit-learn : imputation des valeurs manquantes par la médiane, puis un RandomForestClassifier. L'imputation n'est ajustée que sur les données d'entraînement, pour éviter toute fuite d'information vers le test.",
  },
  {
    question: 'Pourquoi le modèle ne détecte-t-il pas toutes les attaques ?',
    answer:
      "Il est entraîné sur des attaques DDoS volumétriques. Les attaques applicatives sans volume anormal, comme PortScan, Bot, Web Attack ou Slowloris, ne font pas partie de son périmètre. Un score élevé sur un jeu de test ne garantit pas une détection sur un autre type de trafic.",
  },
  {
    question: 'Le modèle est-il prêt pour la production ?',
    answer:
      'Non. C\'est un prototype de recherche, évalué sur un jeu de test externe réservé. Il ne doit pas être utilisé seul pour bloquer du trafic : une alerte doit être validée par un analyste.',
  },
  {
    question: "Qu'est-ce qu'un faux positif, et pourquoi est-ce important ?",
    answer:
      'Un faux positif est un trafic normal classé comme attaque. Un trop grand nombre de fausses alertes fatigue les analystes et peut faire ignorer les vraies alertes.',
  },
];

export default function FaqSection() {
  const [faqSet, setFaqSet] = useState('technical');
  const [openIndex, setOpenIndex] = useState(null);
  const shouldReduceMotion = useReducedMotion();

  const faqs = faqSet === 'technical' ? TECHNICAL_FAQS : COMPREHENSION_FAQS;
  const toggleButtonLabel =
    faqSet === 'technical' ? 'Questions de compréhension' : 'Questions techniques';

  const handleSwitchSet = () => {
    setOpenIndex(null);
    setFaqSet((prev) => (prev === 'technical' ? 'comprehension' : 'technical'));
  };

  const toggleFaq = (idx) => {
    setOpenIndex(openIndex === idx ? null : idx);
  };

  const swapMotionProps = shouldReduceMotion
    ? {
        initial: { opacity: 0 },
        animate: { opacity: 1 },
        exit: { opacity: 0 },
        transition: { duration: 0.15 },
      }
    : {
        initial: { opacity: 0, y: 12 },
        animate: { opacity: 1, y: 0 },
        exit: { opacity: 0, y: -12 },
        transition: { duration: 0.3, ease: [0.16, 1, 0.3, 1] },
      };

  return (
    <section id="faq" className="py-24 sm:py-36 bg-black/80 border-t border-[#1a1a1e] relative backdrop-blur-sm">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 relative z-10">
        {/* En-tête centré épuré */}
        <ScrollReveal direction="up">
          <div className="text-center max-w-2xl mx-auto mb-16 space-y-4">
            <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold tracking-tight text-white">
              Foire aux questions
            </h2>

            <p className="text-neutral-400 text-sm sm:text-base font-normal">
              Éclairages techniques sur la pipeline de machine learning, les jeux de données d&apos;évaluation et le prototype de détection.
            </p>

            <div className="pt-2">
              <button
                type="button"
                onClick={handleSwitchSet}
                className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 hover:border-blue-500/60 text-xs sm:text-sm font-medium text-zinc-200 hover:text-white transition-all duration-200 motion-safe:hover:-translate-y-0.5 motion-reduce:transition-none motion-reduce:transform-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 cursor-pointer"
              >
                <ArrowLeftRight className="w-3.5 h-3.5 text-blue-400" aria-hidden="true" />
                <span>{toggleButtonLabel}</span>
              </button>
            </div>
          </div>
        </ScrollReveal>

        {/* Liste accordéon moderne avec transition animée entre les deux ensembles */}
        <div aria-live="polite">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={faqSet}
              {...swapMotionProps}
              className="space-y-3"
            >
              {faqs.map((faq, idx) => {
                const isOpen = openIndex === idx;

                return (
                  <div
                    key={faq.question}
                    className={`rounded-2xl border transition-all duration-300 overflow-hidden ${
                      isOpen
                        ? 'bg-[#0c0c0e] border-blue-500/50 shadow-xl shadow-blue-900/10'
                        : 'bg-[#0c0c0e]/80 border-[#1a1a1e] hover:border-neutral-700'
                    }`}
                  >
                    {/* Bouton de l'accordéon */}
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      onClick={() => toggleFaq(idx)}
                      className="w-full py-5 px-6 sm:px-7 text-left flex items-center justify-between space-x-4 transition cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-400"
                    >
                      <span className="text-sm sm:text-base font-semibold text-white tracking-tight flex-1">
                        {faq.question}
                      </span>

                      <div
                        className={`w-7 h-7 rounded-full flex items-center justify-center border transition-all duration-300 flex-shrink-0 ${
                          isOpen
                            ? 'bg-blue-600 border-blue-500 text-white rotate-180'
                            : 'bg-black border-[#1a1a1e] text-neutral-400'
                        }`}
                      >
                        <ChevronDown className="w-4 h-4" />
                      </div>
                    </button>

                    {/* Contenu dépliable */}
                    <AnimatePresence initial={false}>
                      {isOpen && (
                        <motion.div
                          initial={{ opacity: 0, height: 0 }}
                          animate={{ opacity: 1, height: 'auto' }}
                          exit={{ opacity: 0, height: 0 }}
                          transition={{
                            duration: shouldReduceMotion ? 0.1 : 0.3,
                            ease: [0.16, 1, 0.3, 1],
                          }}
                          className="overflow-hidden"
                        >
                          <div className="px-6 pb-6 sm:px-7 text-neutral-300 text-xs sm:text-sm font-light leading-relaxed border-t border-[#1a1a1e]/60 pt-4">
                            {faq.answer}
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}
