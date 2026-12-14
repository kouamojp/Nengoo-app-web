import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { trackPageView } from '../../lib/analytics';
import { expirePagePreload } from '../../lib/pagePreload';

// À chaque changement de page : retour en haut, une vue de page Google, et
// fin des données de la page d'arrivée (lib/pagePreload.js)
const ScrollToTop = () => {
  const { pathname, search } = useLocation();
  const landing = useRef(pathname);

  useEffect(() => {
    window.scrollTo(0, 0);
    trackPageView();
    // Plus sur la page d'arrivée : ses données (déjà dans le HTML) ne servent plus
    if (pathname !== landing.current) expirePagePreload();
  }, [pathname, search]);

  return null;
};

export default ScrollToTop;
