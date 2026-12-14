import { useCallback, useEffect, useRef, useState } from 'react';

// Produits demandés à chaque appel : assez pour remplir l'écran et un peu plus
export const PRODUCT_PAGE_SIZE = 24;

/**
 * Paramètres de requête sans les valeurs vides, avec la page demandée.
 */
export const productPageQuery = (params, skip, limit) => {
  const query = new URLSearchParams();
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value));
  });
  query.set('limit', String(limit));
  query.set('skip', String(skip));
  return query.toString();
};

/**
 * Produits chargés au fur et à mesure du défilement : la première page tout
 * de suite, la suivante quand le repère `sentinelRef` (placé sous la grille)
 * approche de l'écran. Changer `params` repart de la première page.
 *
 * `adapt` transforme chaque produit reçu (format attendu par les cartes).
 * `enabled` à false met le chargement en attente (catégories pas encore là…).
 * `resetOn` : autre valeur qui relance le chargement (langue d'affichage…).
 * `initial` : première page déjà connue ({ products, total }, réponse brute de
 * l'API, lib/pagePreload.js) pour les paramètres du premier affichage : pas
 * de chargement tant que ces paramètres ne changent pas.
 */
export default function useProductPages(apiBaseUrl, params, { adapt, enabled = true, pageSize = PRODUCT_PAGE_SIZE, resetOn = '', initial = null } = {}) {
  const query = JSON.stringify(params);
  const key = `${query}|${resetOn}`;
  // Première page fournie : valable pour la clé du premier affichage seulement
  const initialRef = useRef(initial && Array.isArray(initial.products) ? { key, ...initial } : null);
  const seeded = initialRef.current;
  const [items, setItems] = useState(() => (seeded
    ? (adapt ? seeded.products.map(adapt) : seeded.products) : []));
  const [total, setTotal] = useState(seeded && Number.isFinite(seeded.total) ? seeded.total : null);
  const [loading, setLoading] = useState(!seeded);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(false);
  const [hasMore, setHasMore] = useState(Boolean(seeded && seeded.products.length === pageSize));
  const [attempt, setAttempt] = useState(0);

  // Requête en cours : une réponse d'une ancienne recherche est ignorée
  const current = useRef({ key: null, query: null, skip: 0, busy: false });
  const adaptRef = useRef(adapt);
  adaptRef.current = adapt;

  const fetchPage = useCallback(async (requestQuery, skip) => {
    const response = await fetch(`${apiBaseUrl}/products?${productPageQuery(JSON.parse(requestQuery), skip, pageSize)}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    const list = Array.isArray(data) ? data : [];
    const header = response.headers.get('X-Total-Count');
    return {
      products: adaptRef.current ? list.map(adaptRef.current) : list,
      total: header != null && header !== '' ? Number(header) : null,
      more: list.length === pageSize,
    };
  }, [apiBaseUrl, pageSize]);

  // Première page à chaque changement de filtres
  useEffect(() => {
    if (!enabled) return undefined;
    if (initialRef.current && initialRef.current.key === key && attempt === 0) {
      // Première page déjà affichée : la suivante partira de là
      current.current = { key, query, skip: initialRef.current.products.length, busy: false };
      return undefined;
    }
    initialRef.current = null;
    const state = { key, query, skip: 0, busy: true };
    current.current = state;
    setItems([]);
    setTotal(null);
    setHasMore(false);
    setError(false);
    setLoading(true);
    fetchPage(query, 0)
      .then(({ products, total: count, more }) => {
        if (current.current !== state) return;
        state.skip = products.length;
        setItems(products);
        setTotal(count);
        setHasMore(more);
      })
      .catch(() => {
        if (current.current === state) setError(true);
      })
      .finally(() => {
        if (current.current !== state) return;
        state.busy = false;
        setLoading(false);
      });
    return undefined;
  }, [key, enabled, attempt, fetchPage]);

  const loadMore = useCallback(() => {
    const state = current.current;
    if (!state.key || state.busy || !hasMore) return;
    state.busy = true;
    setLoadingMore(true);
    fetchPage(state.query, state.skip)
      .then(({ products, more }) => {
        if (current.current !== state) return;
        state.skip += products.length;
        // Un produit déjà affiché (catalogue modifié entre deux pages) n'est pas répété
        setItems(previous => {
          const seen = new Set(previous.map(p => p.id));
          return previous.concat(products.filter(p => !seen.has(p.id)));
        });
        setHasMore(more);
      })
      .catch(() => {
        // Réseau coupé : on garde ce qui est affiché, le bouton permet de réessayer
        if (current.current === state) setHasMore(true);
      })
      .finally(() => {
        if (current.current !== state) return;
        state.busy = false;
        setLoadingMore(false);
      });
  }, [fetchPage, hasMore]);

  // Repère sous la grille : page suivante quand il arrive à 800 px de l'écran
  const observer = useRef(null);
  const visible = useRef(false);
  const loadMoreRef = useRef(loadMore);
  loadMoreRef.current = loadMore;
  const sentinelRef = useCallback((node) => {
    if (observer.current) observer.current.disconnect();
    observer.current = null;
    visible.current = false;
    if (!node || typeof IntersectionObserver === 'undefined') return;
    observer.current = new IntersectionObserver((entries) => {
      visible.current = entries.some(entry => entry.isIntersecting);
      if (visible.current) loadMoreRef.current();
    }, { rootMargin: '800px 0px' });
    observer.current.observe(node);
  }, []);
  useEffect(() => () => observer.current && observer.current.disconnect(), []);

  // Page trop courte pour faire défiler : le repère est encore visible, on
  // enchaîne sur la suivante
  useEffect(() => {
    if (visible.current && hasMore && !loading && !loadingMore) loadMoreRef.current();
  }, [items.length, hasMore, loading, loadingMore]);

  const retry = useCallback(() => setAttempt(n => n + 1), []);

  return { items, total, loading: enabled ? loading : true, loadingMore, error, hasMore, loadMore, retry, sentinelRef };
}
