import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { numberFormat } from '../../lib/numberFormat';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://127.0.0.1:8001/api';

const PERIODS = [7, 30, 90];

const fmt = (value) => numberFormat('fr-FR', { maximumFractionDigits: 0 }).format(value || 0);
const formatXAF = (value) => `${fmt(value)} XAF`;
const percent = (part, whole) => (whole > 0 ? `${numberFormat('fr-FR', { maximumFractionDigits: 1 }).format((part / whole) * 100)} %` : '–');
// 2026-12-14 -> « 14 déc. »
const dayLabel = (day) => new Date(`${day}T12:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });

const Stat = ({ label, value, hint }) => (
  <div className="adm-card p-5">
    <p className="text-sm font-semibold text-gray-600">{label}</p>
    <p className="price mt-1 text-3xl text-purple-950 tabular-nums">{value}</p>
    {hint && <p className="mt-1 text-xs text-gray-500">{hint}</p>}
  </div>
);

/**
 * Visites par jour : une barre par jour. Le survol (ou le focus clavier sur le
 * graphique) donne le détail du jour : visites, contacts, commandes. Le
 * tableau caché sert aux lecteurs d'écran.
 */
const DailyChart = ({ daily }) => {
  const [active, setActive] = useState(null);
  const max = Math.max(...daily.map(d => d.views), 0);
  const shown = active ?? daily.length - 1;
  const current = daily[shown];
  const totalActivity = daily.reduce((sum, d) => sum + d.views + d.contacts + d.orders, 0);

  if (totalActivity === 0) {
    return <p className="py-16 text-center text-gray-600">Pas encore de visites sur la période.</p>;
  }

  // Étiquettes de l'axe : début, milieu, fin
  const ticks = new Set([0, Math.floor((daily.length - 1) / 2), daily.length - 1]);

  return (
    <>
      <p className="mb-3 text-sm text-gray-700" aria-live="polite">
        <span className="font-bold text-purple-950">{dayLabel(current.day)}</span>
        {' · '}{fmt(current.views)} visite{current.views > 1 ? 's' : ''}
        {' · '}{fmt(current.contacts)} contact{current.contacts > 1 ? 's' : ''}
        {' · '}{fmt(current.orders)} commande{current.orders > 1 ? 's' : ''}
      </p>
      <div
        className="relative h-48 flex items-end gap-px sm:gap-0.5 border-b border-gray-300"
        aria-hidden="true"
        onMouseLeave={() => setActive(null)}
      >
        {daily.map((d, i) => {
          const height = max > 0 ? Math.max((d.views / max) * 100, d.views > 0 ? 2 : 0) : 0;
          return (
            <div
              key={d.day}
              className="relative flex-1 h-full flex flex-col justify-end items-center"
              onMouseEnter={() => setActive(i)}
            >
              <div
                className={`w-full rounded-t-sm transition-opacity ${i === shown ? 'bg-purple-950' : 'bg-purple-600'} ${active !== null && active !== i ? 'opacity-50' : ''}`}
                style={{ height: `${height}%` }}
              />
              {d.contacts + d.orders > 0 && (
                <span className="absolute -bottom-2.5 w-1.5 h-1.5 rounded-full bg-yellow-400" />
              )}
            </div>
          );
        })}
      </div>
      <div className="mt-3 flex text-xs text-gray-600" aria-hidden="true">
        {daily.map((d, i) => (
          <span key={d.day} className="flex-1 text-center whitespace-nowrap overflow-visible">
            {ticks.has(i) ? dayLabel(d.day) : ''}
          </span>
        ))}
      </div>
      <p className="mt-3 flex items-center gap-2 text-xs text-gray-600" aria-hidden="true">
        <span className="inline-block w-1.5 h-1.5 rounded-full bg-yellow-400" /> jour avec au moins un contact ou une commande
      </p>

      <table className="sr-only">
        <caption>Visites, contacts et commandes par jour</caption>
        <thead><tr><th>Jour</th><th>Visites</th><th>Contacts</th><th>Commandes</th></tr></thead>
        <tbody>
          {daily.map(d => (
            <tr key={d.day}><td>{dayLabel(d.day)}</td><td>{d.views}</td><td>{d.contacts}</td><td>{d.orders}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
};

const COLUMNS = [
  { key: 'views', label: 'Visites', hint: 'sur la période' },
  { key: 'viewsAllTime', label: 'Visites totales', hint: 'depuis la mise en ligne' },
  { key: 'contacts', label: 'Contacts', hint: 'WhatsApp' },
  { key: 'units', label: 'Vendus' },
  { key: 'revenue', label: 'Revenus' },
  { key: 'conversion', label: 'Conversion', hint: 'contacts + commandes / visites' },
  { key: 'favorites', label: 'Favoris' },
  { key: 'rating', label: 'Note' },
];

const conversionOf = (p) => (p.views > 0 ? (p.contacts + p.orders) / p.views : -1);

const ProductTable = ({ products }) => {
  const [sort, setSort] = useState({ key: 'views', dir: -1 });
  const [query, setQuery] = useState('');

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const value = (p) => (sort.key === 'conversion' ? conversionOf(p) : p[sort.key] || 0);
    return products
      .filter(p => !q || p.name.toLowerCase().includes(q))
      .sort((a, b) => (value(a) - value(b)) * sort.dir || b.viewsAllTime - a.viewsAllTime);
  }, [products, sort, query]);

  const sortBy = (key) => setSort(s => ({ key, dir: s.key === key ? -s.dir : -1 }));

  return (
    <section className="adm-card mt-6">
      <div className="flex flex-wrap items-center justify-between gap-3 p-5 sm:p-6 pb-4 sm:pb-4">
        <h2 className="text-lg font-extrabold text-purple-950">Détail par produit</h2>
        <label className="w-full sm:w-64">
          <span className="sr-only">Rechercher un produit</span>
          <input
            type="search"
            className="adm-input"
            placeholder="Rechercher un produit"
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[52rem]">
          <thead className="bg-gray-50 border-y border-gray-200">
            <tr>
              <th className="adm-th">Produit</th>
              {COLUMNS.map(col => (
                <th
                  key={col.key}
                  className="adm-th text-right"
                  aria-sort={sort.key === col.key ? (sort.dir < 0 ? 'descending' : 'ascending') : undefined}
                >
                  <button
                    type="button"
                    onClick={() => sortBy(col.key)}
                    title={col.hint}
                    className="!min-h-0 inline-flex items-center gap-1 font-[inherit] uppercase hover:text-purple-950"
                  >
                    {col.label}
                    <span aria-hidden="true" className={sort.key === col.key ? 'text-purple-950' : 'text-gray-300'}>
                      {sort.key === col.key && sort.dir > 0 ? '▲' : '▼'}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {rows.length === 0 && (
              <tr><td colSpan={COLUMNS.length + 1} className="adm-td py-10 text-center text-gray-600">
                {products.length === 0 ? 'Ajoutez des produits pour voir leurs statistiques.' : 'Aucun produit ne correspond.'}
              </td></tr>
            )}
            {rows.map(p => (
              <tr key={p.id} className="hover:bg-gray-50">
                <td className="adm-td">
                  <div className="flex items-center gap-3 min-w-[14rem]">
                    {p.image
                      ? <img src={p.image} alt="" loading="lazy" className="w-10 h-10 rounded-lg object-cover bg-gray-100 shrink-0" />
                      : <span className="w-10 h-10 rounded-lg bg-gray-100 shrink-0" aria-hidden="true" />}
                    <div className="min-w-0">
                      <Link to={`/product/${p.slug || p.id}`} className="font-semibold text-gray-900 hover:text-purple-800 hover:underline line-clamp-2">
                        {p.name || 'Sans nom'}
                      </Link>
                      {p.status !== 'approved' && (
                        <p className="text-xs text-gray-500">{p.status === 'pending' ? 'En attente de validation' : 'Non publié'}</p>
                      )}
                    </div>
                  </div>
                </td>
                <td className="adm-td text-right tabular-nums font-semibold">{fmt(p.views)}</td>
                <td className="adm-td text-right tabular-nums text-gray-700">{fmt(p.viewsAllTime)}</td>
                <td className="adm-td text-right tabular-nums">{fmt(p.contacts)}</td>
                <td className="adm-td text-right tabular-nums">{fmt(p.units)}</td>
                <td className="adm-td text-right tabular-nums whitespace-nowrap">{p.revenue ? formatXAF(p.revenue) : '–'}</td>
                <td className="adm-td text-right tabular-nums">{percent(p.contacts + p.orders, p.views)}</td>
                <td className="adm-td text-right tabular-nums">{fmt(p.favorites)}</td>
                <td className="adm-td text-right tabular-nums whitespace-nowrap">
                  {p.reviewsCount > 0 ? `${numberFormat('fr-FR', { maximumFractionDigits: 1 }).format(p.rating)} / 5 (${p.reviewsCount})` : '–'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
};

/** Visites, contacts, ventes et avis de chaque produit du vendeur, sur 7, 30 ou 90 jours. */
const SellerProductStats = ({ user }) => {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!user?.id) return undefined;
    let cancelled = false;
    setLoading(true);
    fetch(`${API_BASE_URL}/sellers/${user.id}/product-stats?days=${days}`, { headers: { 'X-Seller-Id': user.id } })
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(json => { if (!cancelled) { setData(json); setError(false); } })
      .catch(err => { console.error('Error fetching product stats:', err); if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [user, days]);

  const totals = data?.totals;
  const value = (v) => (loading && !data ? '…' : v);
  // Détail par jour plus récent que la période (ou pas encore commencé) : on le dit
  const partialHistory = !!data && (data.viewsTrackedSince
    ? data.viewsTrackedSince > data.since
    : data.totals.viewsAllTime > 0);

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center gap-2" role="group" aria-label="Période">
        {PERIODS.map(p => (
          <button
            key={p}
            type="button"
            onClick={() => setDays(p)}
            aria-pressed={days === p}
            className={`adm-btn ${days === p ? 'adm-btn-primary' : 'adm-btn-secondary'}`}
          >
            {p} jours
          </button>
        ))}
        {loading && data && <span className="text-sm text-gray-500" role="status">Mise à jour…</span>}
      </div>

      {error && (
        <p className="adm-card p-5 mb-6 text-red-700">Impossible de charger les statistiques des produits. Rechargez la page pour réessayer.</p>
      )}

      <section aria-label="Chiffres clés des produits" className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Stat label="Visites des fiches" value={value(fmt(totals?.views))} hint={totals ? `${fmt(totals.viewsAllTime)} depuis la mise en ligne` : null} />
        <Stat label="Contacts WhatsApp" value={value(fmt(totals?.contacts))} hint="clics sur « Contacter »" />
        <Stat label="Commandes" value={value(fmt(totals?.orders))} hint={totals ? `${fmt(totals.units)} article${totals.units > 1 ? 's' : ''} · ${formatXAF(totals.revenue)}` : null} />
        <Stat
          label="Taux de conversion"
          value={value(totals ? percent(totals.contacts + totals.orders, totals.views) : '–')}
          hint="contacts et commandes pour 100 visites"
        />
      </section>

      <section className="adm-card p-5 sm:p-6">
        <h2 className="text-lg font-extrabold text-purple-950 mb-1">Visites par jour</h2>
        <p className="text-sm text-gray-600 mb-4">Survolez une barre pour voir le détail du jour.</p>
        {loading && !data
          ? <p className="py-16 text-center text-gray-600">Chargement…</p>
          : data && <DailyChart daily={data.daily} />}
        {partialHistory && (
          <p className="mt-4 text-xs text-gray-500">
            {data.viewsTrackedSince
              ? `Les visites sont enregistrées jour par jour depuis le ${dayLabel(data.viewsTrackedSince)}`
              : 'Les visites seront désormais enregistrées jour par jour'} ; la colonne « Visites totales » compte aussi les plus anciennes.
          </p>
        )}
      </section>

      {data && <ProductTable products={data.products} />}
    </div>
  );
};

export default SellerProductStats;
