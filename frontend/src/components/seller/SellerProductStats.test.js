import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import SellerAnalytics from './SellerAnalytics';

// react-router v7 ne se charge pas dans le Jest de CRA : un simple lien suffit ici
jest.mock('react-router-dom', () => ({
  // eslint-disable-next-line jsx-a11y/anchor-has-content
  Link: ({ to, ...props }) => <a href={to} {...props} />,
}), { virtual: true });

global.IS_REACT_ACT_ENVIRONMENT = true;

const today = new Date().toISOString().slice(0, 10);
const stats = {
  days: 30,
  since: '2026-11-15',
  viewsTrackedSince: today,
  totals: { views: 12, viewsAllTime: 80, contacts: 3, orders: 1, units: 2, revenue: 10000, favorites: 4, products: 2 },
  daily: [{ day: today, views: 12, contacts: 3, orders: 1 }],
  products: [
    { id: 'a', name: 'Robe wax', slug: 'robe-wax', status: 'approved', image: '', views: 2, viewsAllTime: 70,
      contacts: 0, orders: 1, units: 2, revenue: 10000, favorites: 4, rating: 4.5, reviewsCount: 2 },
    { id: 'b', name: 'Coiffure', status: 'pending', image: '', views: 10, viewsAllTime: 10,
      contacts: 3, orders: 0, units: 0, revenue: 0, favorites: 0, rating: 0, reviewsCount: 0 },
  ],
};

let container;
let root;

beforeEach(() => {
  global.fetch = jest.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(stats) }));
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
});

const render = async () => {
  await act(async () => {
    root.render(<SellerAnalytics user={{ id: 's1' }} />);
  });
};

test("l'onglet Produits montre les chiffres et le détail par produit", async () => {
  await render();
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/sellers/s1/product-stats?days=30'), expect.anything());
  const text = container.textContent;
  expect(text).toContain('Visites des fiches');
  expect(text).toContain('80 depuis la mise en ligne');
  expect(text).toContain('33,3 %'); // (3 + 1) / 12
  const rows = [...container.querySelectorAll('tbody tr')].filter(r => !r.closest('.sr-only'));
  // Tri par visites sur la période : Coiffure (10) avant Robe wax (2)
  expect(rows.map(r => r.querySelector('a').textContent)).toEqual(['Coiffure', 'Robe wax']);
  expect(rows[0].textContent).toContain('En attente de validation');
});

test('changer de période recharge les chiffres', async () => {
  await render();
  const button = [...container.querySelectorAll('button')].find(b => b.textContent === '7 jours');
  await act(async () => button.click());
  expect(global.fetch).toHaveBeenLastCalledWith(expect.stringContaining('days=7'), expect.anything());
});
