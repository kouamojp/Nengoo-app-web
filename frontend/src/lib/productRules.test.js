import { MEAL_SPEC_KEYS, PROPERTY_SPEC_KEYS, VEHICLE_SPEC_KEYS, hasCondition, rentalCount, isArticle, isAvailable, isWhatsappOnly, kindLabel, kindTitle, listingText, offerOf, priceSuffix, productDetailsPayload, stockLabel, withKind } from './productRules';

test('plat en ligne : panier et portions, sans état', () => {
  const meal = { kind: 'meal', mealOrder: 'online', stock: 0, condition: 'new' };
  expect(isWhatsappOnly(meal)).toBe(false);
  expect(isAvailable(meal)).toBe(false);
  expect(isAvailable({ ...meal, stock: 4 })).toBe(true);
  expect(isArticle(meal)).toBe(false);
  expect(stockLabel(meal)).toBe('Portions disponibles');
  expect(kindLabel(meal)).toBe('Plat');
  expect(productDetailsPayload(meal)).toMatchObject({ kind: 'meal', mealOrder: 'online', condition: null });
});

test('plat sur WhatsApp : comme un service, visible sans stock', () => {
  const meal = { kind: 'meal', mealOrder: 'whatsapp', stock: 0 };
  expect(isWhatsappOnly(meal)).toBe(true);
  expect(isAvailable(meal)).toBe(true);
  expect(productDetailsPayload(meal).mealOrder).toBe('whatsapp');
});

test('produit et service : pas de mode de commande', () => {
  expect(productDetailsPayload({ kind: 'product', mealOrder: 'whatsapp', condition: 'used' }))
    .toMatchObject({ kind: 'product', mealOrder: null, condition: 'used' });
  expect(productDetailsPayload({ kind: 'service' })).toMatchObject({ kind: 'service', mealOrder: null });
  expect(isWhatsappOnly({ kind: 'service' })).toBe(true);
  expect(kindLabel({ kind: 'product' })).toBe('');
});

test('passage en plat : caractéristiques proposées, sans marque ; retour : retirées si vides', () => {
  const meal = withKind({ kind: 'product', brand: 'Zara', specList: [] }, 'meal');
  expect(meal).toMatchObject({ kind: 'meal', mealOrder: 'online', brand: '' });
  expect(meal.specList.map(([k]) => k)).toEqual(MEAL_SPEC_KEYS);
  expect(withKind(meal, 'product').specList).toEqual([]);
  // Caractéristiques déjà saisies : gardées
  const filled = withKind({ kind: 'product', specList: [['Taille', 'M']] }, 'meal');
  expect(filled.specList).toEqual([['Taille', 'M']]);
  expect(listingText(meal).submit).toBe('Ajouter le plat');
});

test('bien immobilier : WhatsApp, loué à la nuit par défaut, sans état ni marque', () => {
  const home = withKind({ kind: 'product', brand: 'Zara', condition: 'new', specList: [] }, 'property');
  expect(home).toMatchObject({ kind: 'property', offer: 'rent_night', brand: '', mealOrder: null });
  expect(home.specList.map(([k]) => k)).toEqual(PROPERTY_SPEC_KEYS);
  expect(isWhatsappOnly(home)).toBe(true);
  expect(isAvailable({ ...home, stock: 0 })).toBe(true);
  expect(isArticle(home)).toBe(false);
  expect(priceSuffix(home)).toBe(' / nuit');
  expect(priceSuffix({ ...home, offer: 'rent_month' }, 'en')).toBe(' / month');
  expect(listingText(home).price).toBe('Prix par nuit');
  expect(kindLabel(home)).toBe('Immobilier · Location');
  expect(kindLabel({ ...home, offer: 'sale' })).toBe('Immobilier · Vente');
  expect(productDetailsPayload(home)).toMatchObject({ kind: 'property', offer: 'rent_night', condition: null });
  // Offre d'un autre type : celle par défaut
  expect(offerOf({ kind: 'property', offer: 'rent_day' })).toBe('rent_night');
});

test('véhicule : vendu par défaut, état sans « reconditionné », prix par jour en location', () => {
  const car = withKind({ kind: 'product', brand: 'Toyota', specList: [] }, 'vehicle');
  expect(car).toMatchObject({ kind: 'vehicle', offer: 'sale', brand: 'Toyota' });
  expect(car.specList.map(([k]) => k)).toEqual(VEHICLE_SPEC_KEYS);
  expect(priceSuffix(car)).toBe('');
  expect(priceSuffix({ ...car, offer: 'rent_day' })).toBe(' / jour');
  expect(hasCondition(car)).toBe(true);
  expect(productDetailsPayload({ ...car, condition: 'used' }).condition).toBe('used');
  expect(productDetailsPayload({ ...car, condition: 'refurbished' }).condition).toBe(null);
  // Retour en produit : plus d'offre, caractéristiques proposées vides retirées
  const back = withKind(car, 'product');
  expect(back).toMatchObject({ kind: 'product', offer: null });
  expect(back.specList).toEqual([]);
  expect(productDetailsPayload(back).offer).toBe(null);
  expect(kindTitle(car)).toBe('Nouvelle annonce');
  expect(kindTitle({ kind: 'meal' }, true)).toBe('Modifier le plat');
});

test('durée d\'une location : nuits ou jours compris', () => {
  const home = { kind: 'property', offer: 'rent_night' };
  expect(rentalCount(home, '2026-12-24', '2026-12-27')).toBe(3);
  expect(rentalCount(home, '2026-12-27', '2026-12-24')).toBe(0);
  expect(rentalCount(home, '2026-12-24', '')).toBe(0);
  expect(rentalCount({ kind: 'vehicle', offer: 'rent_day' }, '2026-12-24', '2026-12-24')).toBe(1);
  expect(rentalCount({ kind: 'property', offer: 'rent_month' }, '2026-12-24', '2027-01-24')).toBe(0);
});
