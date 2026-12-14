import { productPageQuery } from './useProductPages';

describe('productPageQuery', () => {
  it('drops empty values and adds the page', () => {
    const query = new URLSearchParams(productPageQuery(
      { status: 'approved', category: undefined, maxPrice: null, sort: 'recent', search: '' }, 48, 24));
    expect(Object.fromEntries(query)).toEqual({ status: 'approved', sort: 'recent', limit: '24', skip: '48' });
  });

  it('keeps zero values', () => {
    const query = new URLSearchParams(productPageQuery({ seed: 0, near_lat: 0 }, 0, 24));
    expect(query.get('seed')).toBe('0');
    expect(query.get('near_lat')).toBe('0');
  });
});

describe('useProductPages with a preloaded first page', () => {
  // eslint-disable-next-line global-require
  const React = require('react');
  // eslint-disable-next-line global-require
  const { createRoot } = require('react-dom/client');
  const useProductPages = require('./useProductPages').default;

  let container;
  let root;
  let seen;
  const Probe = ({ params, initial }) => {
    seen = useProductPages('http://api', params, { initial, adapt: (p) => ({ ...p, adapted: true }) });
    return null;
  };
  const render = async (props) => {
    await React.act(async () => { root.render(React.createElement(Probe, props)); });
  };

  beforeEach(() => {
    global.IS_REACT_ACT_ENVIRONMENT = true;
    container = document.createElement('div');
    root = createRoot(container);
    global.fetch = jest.fn(() => Promise.resolve({
      ok: true, json: () => Promise.resolve([{ id: 'fresh' }]), headers: { get: () => '1' },
    }));
  });

  afterEach(async () => {
    await React.act(async () => root.unmount());
    delete global.fetch;
  });

  it('shows the given products at once, without asking the API', async () => {
    const products = Array.from({ length: 24 }, (_, i) => ({ id: `p${i}` }));
    await render({ params: { sort: 'recent' }, initial: { products, total: 40 } });
    expect(global.fetch).not.toHaveBeenCalled();
    expect(seen.loading).toBe(false);
    expect(seen.items).toHaveLength(24);
    expect(seen.items[0].adapted).toBe(true);
    expect(seen.total).toBe(40);
    expect(seen.hasMore).toBe(true);
  });

  it('loads from the API once the filters change', async () => {
    const initial = { products: [{ id: 'old' }], total: 1 };
    await render({ params: { sort: 'recent' }, initial });
    await render({ params: { sort: 'name' }, initial });
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(seen.items.map((p) => p.id)).toEqual(['fresh']);
  });
});
