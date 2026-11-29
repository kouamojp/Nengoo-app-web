// Règles d'une fiche produit, identiques à celles du serveur
// (backend/catalog_rules.py) : on prévient avant l'envoi plutôt qu'après.

export const MIN_DESCRIPTION_LENGTH = 20;

export const PRODUCT_CONDITIONS = [
  { value: 'new', label: 'Neuf' },
  { value: 'used', label: 'Occasion' },
  { value: 'refurbished', label: 'Reconditionné' },
];

// Produit (vendu en ligne, ajouté au panier), service (prestation : le
// client contacte le vendeur sur WhatsApp, pas de panier ni de stock), plat
// (restaurants seulement, commandé en ligne ou sur WhatsApp : MEAL_ORDERS),
// bien immobilier ou véhicule (contact WhatsApp, vendu ou loué : OFFERS)
export const PRODUCT_KINDS = [
  { value: 'product', label: 'Produit', hint: 'Article vendu en ligne : ajouté au panier, avec un stock.' },
  { value: 'service', label: 'Service', hint: 'Prestation (réparation, coiffure, transport…) : le client vous contacte sur WhatsApp.' },
  { value: 'meal', label: 'Plat', hint: 'Plat de votre restaurant : commandé en ligne ou sur WhatsApp, au choix.', restaurantOnly: true },
  { value: 'property', label: 'Bien immobilier', hint: 'Logement à louer (à la nuit ou au mois) ou à vendre : le client vous contacte sur WhatsApp.' },
  { value: 'vehicle', label: 'Véhicule', hint: 'Voiture ou moto à vendre, ou à louer à la journée : le client vous contacte sur WhatsApp.' },
];

export const MEAL_ORDERS = [
  { value: 'online', label: 'Commande en ligne', hint: 'Ajouté au panier, avec le nombre de portions disponibles.' },
  { value: 'whatsapp', label: 'Sur WhatsApp', hint: 'Le client vous écrit pour commander : pas de panier.' },
];

// Bien immobilier ou véhicule : vendu, ou loué (le prix est alors par nuit,
// par mois ou par jour). La première offre est celle par défaut, comme côté
// serveur (OFFERS_BY_KIND dans backend/server.py).
export const OFFERS = {
  property: [
    { value: 'rent_night', label: 'Location à la nuit', hint: 'Séjour court, comme Airbnb : prix par nuit.' },
    { value: 'rent_month', label: 'Location au mois', hint: 'Location longue durée : loyer mensuel.' },
    { value: 'sale', label: 'Vente', hint: 'Bien à vendre : prix total.' },
  ],
  vehicle: [
    { value: 'sale', label: 'Vente', hint: 'Véhicule à vendre : prix total.' },
    { value: 'rent_day', label: 'Location à la journée', hint: 'Prix par jour, avec ou sans chauffeur.' },
  ],
};

const PRICE_UNITS = { rent_night: 'nuit', rent_month: 'mois', rent_day: 'jour' };
const PRICE_UNITS_EN = { rent_night: 'night', rent_month: 'month', rent_day: 'day' };

export const isService = (product) => product?.kind === 'service';
export const isMeal = (product) => product?.kind === 'meal';
export const isProperty = (product) => product?.kind === 'property';
export const isVehicle = (product) => product?.kind === 'vehicle';
/** Bien immobilier ou véhicule : vendu ou loué (offer). */
export const isListing = (product) => isProperty(product) || isVehicle(product);
/** Article classique : seul à avoir des couleurs. */
export const isArticle = (product) => !isService(product) && !isMeal(product) && !isListing(product);
/** A un état : article (neuf, occasion, reconditionné) ou véhicule (neuf, occasion). */
export const hasCondition = (product) => isArticle(product) || isVehicle(product);
export const conditionsFor = (product) => (isVehicle(product)
  ? PRODUCT_CONDITIONS.filter((c) => c.value !== 'refurbished')
  : PRODUCT_CONDITIONS);
/** Type d'annonce connu, « product » sinon. */
export const kindOf = (product) =>
  (PRODUCT_KINDS.some((k) => k.value === product?.kind) ? product.kind : 'product');
/** Se commande sur WhatsApp, pas au panier : service, bien, véhicule, ou plat « whatsapp ». */
export const isWhatsappOnly = (product) =>
  isService(product) || isListing(product) || (isMeal(product) && product?.mealOrder === 'whatsapp');
/** Visible des clients : en stock, ou commandé sur WhatsApp (sans stock). */
export const isAvailable = (product) => isWhatsappOnly(product) || product?.stock > 0;
export const stockLabel = (product) => (isMeal(product) ? 'Portions disponibles' : 'Stock');

/** Offre d'un bien ou d'un véhicule (celle par défaut si absente), sinon null. */
export const offerOf = (product) => {
  const offers = OFFERS[product?.kind];
  if (!offers) return null;
  return offers.some((o) => o.value === product.offer) ? product.offer : offers[0].value;
};
export const isRental = (product) => Boolean(PRICE_UNITS[offerOf(product)]);
/** Unité du prix d'une location (« nuit », « mois », « jour »), sinon ''. */
export const priceUnit = (product, language = 'fr') =>
  (language === 'en' ? PRICE_UNITS_EN : PRICE_UNITS)[offerOf(product)] || '';
/** Suffixe affiché après le prix : « / nuit », ou rien. */
export const priceSuffix = (product, language = 'fr') => {
  const unit = priceUnit(product, language);
  return unit ? ` / ${unit}` : '';
};

// Caractéristiques proposées par type (laissées vides, elles ne sont pas envoyées)
export const MEAL_SPEC_KEYS = ['Portion', 'Accompagnement', 'Temps de préparation', 'Piment'];
export const PROPERTY_SPEC_KEYS = ['Type de bien', 'Ville', 'Quartier', 'Chambres', 'Salles de bain', 'Voyageurs', 'Superficie', 'Équipements'];
export const VEHICLE_SPEC_KEYS = ['Modèle', 'Année', 'Kilométrage', 'Carburant', 'Boîte de vitesses', 'Places', 'Couleur', 'Ville'];
const SPEC_KEYS = { meal: MEAL_SPEC_KEYS, property: PROPERTY_SPEC_KEYS, vehicle: VEHICLE_SPEC_KEYS };
const PROPOSED_KEYS = new Set([...MEAL_SPEC_KEYS, ...PROPERTY_SPEC_KEYS, ...VEHICLE_SPEC_KEYS]);

/**
 * Change le type d'annonce. Un plat reçoit un mode de commande, un bien ou un
 * véhicule une offre (vente, location) et, si aucune caractéristique n'est
 * saisie, les caractéristiques proposées pour ce type, à remplir.
 */
export const withKind = (product, kind) => {
  const specList = product.specList || [];
  // Lignes proposées restées vides : retirées au changement de type
  const kept = specList.filter(([k, v]) => String(v).trim() || !PROPOSED_KEYS.has(k));
  const filled = kept.some(([, v]) => String(v).trim());
  const proposed = SPEC_KEYS[kind];
  const next = {
    ...product,
    kind,
    mealOrder: kind === 'meal' ? (product.mealOrder || 'online') : null,
    offer: OFFERS[kind] ? offerOf({ ...product, kind }) : null,
    specList: proposed && !filled ? proposed.map((key) => [key, '']) : kept,
  };
  // Un plat et un logement n'ont pas de marque
  if (kind === 'meal' || kind === 'property') next.brand = '';
  return next;
};

/** Libellés du formulaire selon le type d'annonce. */
export const listingText = (product) => {
  if (isMeal(product)) {
    return {
      name: 'Nom du plat',
      namePlaceholder: 'Ex. : Ndolé aux crevettes et miondo',
      photos: 'Photos du plat',
      price: 'Prix',
      descriptionHint: 'Au moins 20 caractères : ingrédients, accompagnement, taille de la portion, piment… Une description précise donne envie de commander.',
      descriptionPlaceholder: 'Ex. : Ndolé aux crevettes, viande de bœuf, servi avec 2 bâtons de miondo. Portion pour 1 personne.',
      submit: 'Ajouter le plat',
    };
  }
  const unit = priceUnit(product);
  const price = unit ? `Prix par ${unit}` : 'Prix';
  if (isProperty(product)) {
    return {
      name: "Titre de l'annonce",
      namePlaceholder: 'Ex. : Studio meublé climatisé à Bonapriso',
      photos: 'Photos du logement',
      price,
      descriptionHint: 'Au moins 20 caractères : pièces, équipements, quartier, règles (fumeurs, animaux), caution… Les clients vous contactent sur WhatsApp.',
      descriptionPlaceholder: 'Ex. : Studio meublé de 30 m², climatisé, Wi-Fi, eau chaude, parking gardé. À 5 min du carrefour Bonapriso.',
      submit: "Publier l'annonce",
    };
  }
  if (isVehicle(product)) {
    return {
      name: "Titre de l'annonce",
      namePlaceholder: 'Ex. : Toyota Corolla 2015, boîte automatique',
      photos: 'Photos du véhicule',
      price,
      descriptionHint: 'Au moins 20 caractères : état, entretien, options, papiers ; pour une location, chauffeur, caution et conditions.',
      descriptionPlaceholder: 'Ex. : Toyota Corolla 2015 en très bon état, climatisée, entretien suivi, papiers à jour.',
      submit: "Publier l'annonce",
    };
  }
  return {
    name: 'Nom du produit',
    namePlaceholder: '',
    photos: 'Photos du produit',
    price: 'Prix',
    descriptionHint: 'Au moins 20 caractères : matière, taille, usage… Une description précise aide les clients à trouver le produit.',
    descriptionPlaceholder: '',
    submit: 'Ajouter le produit',
  };
};

/** Badge du type d'annonce : « Service », « Plat », « Immobilier · Location »…, ou rien pour un article. */
export const kindLabel = (product) => {
  if (isService(product)) return 'Service';
  if (isMeal(product)) return 'Plat';
  if (isListing(product)) {
    return `${isProperty(product) ? 'Immobilier' : 'Véhicule'} · ${isRental(product) ? 'Location' : 'Vente'}`;
  }
  return '';
};

/** Titre des fenêtres de création (« Nouveau plat ») et de modification (« Modifier le plat »). */
export const kindTitle = (product, editing = false) => {
  if (isListing(product)) return editing ? "Modifier l'annonce" : 'Nouvelle annonce';
  const noun = isService(product) ? 'service' : isMeal(product) ? 'plat' : 'produit';
  return editing ? `Modifier le ${noun}` : `Nouveau ${noun}`;
};

export const conditionLabel = (value) =>
  PRODUCT_CONDITIONS.find((c) => c.value === value)?.label || '';

/**
 * Premier problème de la fiche, ou null. En modification (previous), une
 * description inchangée ne bloque pas, comme côté serveur.
 */
export const productFormError = (product, _imageCount, previous = null) => {
  const price = Number(product.price) || 0;
  const promo = Number(product.promoPrice) || 0;
  if (price <= 0) return 'Le prix doit être supérieur à 0.';
  if (promo > 0 && promo >= price) return 'Le prix promo doit être inférieur au prix normal.';
  const descriptionChanged = !previous || product.description !== previous.description;
  if (descriptionChanged && (product.description || '').trim().length < MIN_DESCRIPTION_LENGTH) {
    return `La description doit faire au moins ${MIN_DESCRIPTION_LENGTH} caractères.`;
  }
  // Photo facultative : sans photo, le logo de la boutique s'affiche
  return null;
};

/** Produit prêt pour le formulaire : caractéristiques en liste éditable. */
export const withSpecList = (product) => ({
  ...product,
  specList: Object.entries(product.specs || {}),
});

/** Marque, état et caractéristiques au format attendu par le serveur. */
export const productDetailsPayload = (product) => ({
  kind: kindOf(product),
  mealOrder: isMeal(product) ? (product.mealOrder === 'whatsapp' ? 'whatsapp' : 'online') : null,
  offer: offerOf(product),
  brand: (product.brand || '').trim() || null,
  // L'état ne concerne que les articles et les véhicules
  condition: (hasCondition(product)
    && conditionsFor(product).some((c) => c.value === product.condition)
    && product.condition) || null,
  specs: Object.fromEntries(
    (product.specList || [])
      .map(([k, v]) => [k.trim(), String(v).trim()])
      .filter(([k, v]) => k && v)
  ),
});

/** Corps de requête : champs de saisie retirés, détails normalisés. */
export const productPayload = (product) => {
  const { specList, image, ...rest } = product;
  return { ...rest, ...productDetailsPayload(product), promoPrice: Number(product.promoPrice) || null };
};

/**
 * Nombre de nuits (location à la nuit) ou de jours (location à la journée,
 * jour de début et de fin compris) entre deux dates ISO, 0 si incomplet.
 */
export const rentalCount = (product, from, to) => {
  if (!from || !to) return 0;
  const days = Math.round((Date.parse(to) - Date.parse(from)) / 86400000);
  if (!(days >= 0)) return 0;
  if (offerOf(product) === 'rent_night') return days;
  return offerOf(product) === 'rent_day' ? days + 1 : 0;
};
