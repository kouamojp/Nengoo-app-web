// Données de la page d'arrivée, déjà dans le HTML.
//
// Accueil, catalogue et fiches produit arrivent déjà remplis
// (public/home.php et public/page.php, HTML produit par backend/prerender.py),
// avec les données qui ont servi à les produire : window.__nengooPage =
// { kind: 'home' | 'catalog' | 'product', path, … }, au format des réponses
// de l'API. Les pages démarrent avec ces données au lieu de les redemander :
// React remplace le HTML reçu par le même contenu, sans écran de chargement.
//
// Valables seulement pour la page d'arrivée, et jusqu'à la première navigation
// dans le site (expirePagePreload, appelé par App.js).

let data = typeof window !== 'undefined' ? window.__nengooPage || null : null;

const normalize = (path) => (path || '').replace(/\/+$/, '') || '/';

/** Données préchargées de cette page (kind), ou null. */
export const pagePreload = (kind) => {
  if (!data || data.kind !== kind) return null;
  if (typeof window === 'undefined' || normalize(window.location.pathname) !== normalize(data.path)) return null;
  return data;
};

/** Le visiteur a changé de page : les données d'arrivée ne servent plus. */
export const expirePagePreload = () => {
  data = null;
};
