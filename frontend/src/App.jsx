import { useState, useEffect } from 'react';
import Navbar from './components/Navbar';
import HelloSection from './components/HelloSection';
import HeroSection from './components/HeroSection';
import HowItWorksSection from './components/HowItWorksSection';
import FeaturesGridSection from './components/FeaturesGridSection';
import ConsoleSection from './components/ConsoleSection';
import TpVerifySection from './components/TpVerifySection';
import FaqSection from './components/FaqSection';
import Footer from './components/Footer';
import DocumentationPage from './components/DocumentationPage';
import GlobalAsciiCanvas from './components/GlobalAsciiCanvas';
import { getHealth, getModelInfo } from './services/api';

const DOCS_PATH = '/documentation';

export default function App() {
  const [modelInfo, setModelInfo] = useState(null);
  const [currentPath, setCurrentPath] = useState(() => window.location.pathname);

  useEffect(() => {
    const onPopState = () => setCurrentPath(window.location.pathname);
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    async function init() {
      try {
        const [_, infoRes] = await Promise.all([
          getHealth().catch(() => null),
          getModelInfo().catch(() => null),
        ]);
        setModelInfo(infoRes);
      } catch (e) {
        console.error('Erreur initialisation frontend:', e);
      }
    }
    init();
  }, []);

  const navigateTo = (path, sectionId = null) => {
    if (window.location.pathname !== path) {
      window.history.pushState({}, '', path);
      setCurrentPath(path);
    }
    if (sectionId) {
      setTimeout(() => {
        const el = document.getElementById(sectionId);
        if (el) el.scrollIntoView({ behavior: 'smooth' });
      }, 60);
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const scrollToConsole = () => {
    navigateTo('/', 'console');
  };

  const scrollToHero = () => {
    const heroEl = document.getElementById('hero');
    if (heroEl) {
      heroEl.scrollIntoView({ behavior: 'smooth' });
    }
  };

  const isDocsPage = currentPath === DOCS_PATH;

  return (
    <div className="min-h-screen bg-black text-neutral-100 selection:bg-blue-600 selection:text-white flex flex-col antialiased relative">
      {/* Barre de navigation flottante façon pilule */}
      <Navbar
        onNavigateToConsole={scrollToConsole}
        isDocsPage={isDocsPage}
        onNavigateHome={(sectionId) => navigateTo('/', sectionId)}
      />

      {isDocsPage ? (
        <div className="relative bg-black isolate flex-1 flex flex-col">
          <GlobalAsciiCanvas />
          <DocumentationPage
            initialModelInfo={modelInfo}
            onBackHome={() => navigateTo('/')}
          />
          <Footer
            onOpenDocs={() => navigateTo(DOCS_PATH)}
            onNavigateSection={(sectionId) => navigateTo('/', sectionId)}
          />
        </div>
      ) : (
        <>
          {/* 1. HELLO SECTION : Présentation plein écran du logo */}
          <HelloSection onExplore={scrollToHero} />

          {/* Flux Sombre Continu : Matrice ASCII interactive */}
          <div className="relative bg-black isolate">
            {/* Fond ASCII interactif global */}
            <GlobalAsciiCanvas />

            {/* 2. HERO SECTION : Detection That Scales */}
            <HeroSection onLaunchConsole={scrollToConsole} />

            {/* 3. Section "How it works" */}
            <HowItWorksSection />

            {/* 4. Section "Intelligence at every layer" */}
            <FeaturesGridSection />

            {/* 5. Console d'analyse (Saisie Manuelle 9 features & Analyse CSV) */}
            <ConsoleSection featuresMetadata={modelInfo} />

            {/* 6. Vérification des TP étudiants */}
            <TpVerifySection />

            {/* 7. Section "Questions, answered" : Foire aux questions */}
            <FaqSection />

            {/* 8. Pied de page */}
            <Footer
              onOpenDocs={() => navigateTo(DOCS_PATH)}
              onNavigateSection={(sectionId) => navigateTo('/', sectionId)}
            />
          </div>
        </>
      )}
    </div>
  );
}
