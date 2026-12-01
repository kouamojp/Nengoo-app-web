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
