import React, { useState, useEffect, useRef } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link, useParams, useNavigate } from 'react-router-dom';
import { translations } from '../../lib/translations';
import PromoSlot from '../promotions/PromoSlot';
import ProductGridWithPromos from '../promotions/ProductGridWithPromos';
import Header from '../layout/Header';
import Footer from '../layout/Footer';
import ProductCard from '../product/ProductCard';
import ProductGridSkeleton from '../ui/ProductGridSkeleton';
import { FilterIcon } from '../ui/Icons';
import { topLevelCategories, subcategoriesOf, categoryFamilyIds, categoryName, findCategoryByName } from '../../lib/categories';
import { cardImage } from '../../lib/productImages';
import { numberFormat } from '../../lib/numberFormat';
import { isAvailable } from '../../lib/productRules';
import { categoryUrl, slugify } from '../../lib/slug';
import { formatDistance, locatedPickupPoints, sellerDistanceKm } from '../../lib/pickupDistance';
import useProductPages from '../../lib/useProductPages';
import PickupSortPicker from '../catalog/PickupSortPicker';
import { pagePreload } from '../../lib/pagePreload';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://127.0.0.1:8001/api';

const formatPrice = (price) => numberFormat('fr-FR', {
  style: 'currency',
  currency: 'XAF',
  minimumFractionDigits: 0,
}).format(price);

// Prix maximum du curseur : arrondi au millier supérieur
const roundedMaxPrice = (value) => (typeof value === 'number' && value > 0 ? Math.ceil(value / 1000) * 1000 : null);

// Point de retrait choisi pour le tri « Près d'un point de retrait », gardé d'une visite à l'autre
const PICKUP_SORT_KEY = 'nengoo-catalog-pickup';
const readPickupSort = () => {
  try { return localStorage.getItem(PICKUP_SORT_KEY) || ''; } catch { return ''; }
};

const ProductCatalog = (props) => {
  const { language, addToCart } = props;
  const { category } = useParams();
  const navigate = useNavigate();
  // Page arrivée déjà remplie (lib/pagePreload.js) : mêmes données, pas de chargement
  const [preload] = useState(() => pagePreload('catalog'));
  const [categories, setCategories] = useState(() => preload?.categories || []);
  const [categoriesLoading, setCategoriesLoading] = useState(!preload);
  // Nombre de produits par id de catégorie (filtres), calculé par le serveur
  const [countByCategory, setCountByCategory] = useState(() => preload?.counts || {});
  const [sortBy, setSortBy] = useState('recent');
  const [maxAllowedPrice, setMaxAllowedPrice] = useState(() => roundedMaxPrice(preload?.maxPrice) || 2000000); // Default max price
  const [maxPrice, setMaxPrice] = useState(() => roundedMaxPrice(preload?.maxPrice) || 2000000);
  const productListRef = useRef(null);
  // Tri par point de retrait : points chargés au premier choix de ce tri
  const [pickupPoints, setPickupPoints] = useState(null);
  const [pickupPointId, setPickupPointId] = useState(readPickupSort);

  // La catégorie vient de l'URL : les liens du pied de page et de l'accueil fonctionnent aussi depuis cette page
  const selectedCategory = category || 'all';
  const t = translations[language];

  useEffect(() => {
    if (window.innerWidth < 1024 && productListRef.current && selectedCategory !== 'all') {
      productListRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [selectedCategory]);

  useEffect(() => {
    if (preload) return; // déjà dans la page
    const fetchMaxPrice = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/products/max-price`);

        if (!response.ok) {
          throw new Error(`API responded with status: ${response.status}`);
        }

        const data = await response.json();

        const fetchedMaxPrice = roundedMaxPrice(data?.maxPrice);
        if (fetchedMaxPrice) {
          setMaxAllowedPrice(fetchedMaxPrice);
          setMaxPrice(fetchedMaxPrice);
        }
      } catch (error) {
        console.error("❌ [ProductCatalog] Critical error during fetchMaxPrice:", error);
      }
    };
    fetchMaxPrice();
  }, [preload]);

  useEffect(() => {
    if (preload) return;
    const fetchCategories = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/categories`);

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        setCategories(data);
      } catch (error) {
        console.error("❌ [ProductCatalog] Erreur lors de la récupération des catégories:", error);
        setCategories([]);
      } finally {
        setCategoriesLoading(false);
      }
    };

    fetchCategories();
  }, [preload]);

  useEffect(() => {
    if (preload) return;
    fetch(`${API_BASE_URL}/products/category-counts?status=approved`)
      .then(r => (r.ok ? r.json() : {}))
      .catch(() => ({}))
      .then(data => setCountByCategory(data && typeof data === 'object' ? data : {}));
  }, [preload]);

  // Le curseur de prix bouge vite : on attend qu'il s'arrête pour recharger
  const [priceQuery, setPriceQuery] = useState(maxPrice);
  useEffect(() => {
    const timer = setTimeout(() => setPriceQuery(maxPrice), 350);
    return () => clearTimeout(timer);
  }, [maxPrice]);

  useEffect(() => {
    if (sortBy !== 'pickup' || pickupPoints) return;
    fetch(`${API_BASE_URL}/pickup-points`)
      .then(r => (r.ok ? r.json() : []))
      .catch(() => [])
      .then(data => setPickupPoints(locatedPickupPoints(Array.isArray(data) ? data : [])));
  }, [sortBy, pickupPoints]);

  const choosePickupPoint = (id) => {
    setPickupPointId(id);
    try { localStorage.setItem(PICKUP_SORT_KEY, id); } catch { /* stockage indisponible */ }
  };
  const pickupPoint = sortBy === 'pickup' ? (pickupPoints || []).find(p => p.id === pickupPointId) : null;

  const selectCategory = (name) => {
    navigate(name === 'all' ? '/catalog' : `/catalog/${slugify(name)}`);
  };

  // L'URL porte le slug du nom de la catégorie (sans accents) ; les produits
  // référencent son id. Nom avec accents, nom approchant ou ancien nom d'une
  // catégorie renommée : on redirige vers l'adresse actuelle (anciens liens et
  // référencement conservés)
  const selectedCategoryObj = selectedCategory === 'all' ? undefined : findCategoryByName(categories, selectedCategory);
  const selectedCategoryId = selectedCategoryObj?.id;
  const selectedLabel = selectedCategoryObj ? categoryName(selectedCategoryObj, language) : selectedCategory;
  useEffect(() => {
    if (selectedCategoryObj && slugify(selectedCategoryObj.name) !== selectedCategory) {
      navigate(categoryUrl(selectedCategoryObj), { replace: true });
    }
  }, [selectedCategoryObj, selectedCategory, navigate]);
  // Une catégorie principale montre aussi les produits de ses sous-catégories
  const selectedIds = selectedCategoryId ? categoryFamilyIds(categories, selectedCategoryId) : [];

  const catalogSize = Object.values(countByCategory).reduce((sum, n) => sum + n, 0);
  const familyCount = (cat) => categoryFamilyIds(categories, cat.id)
    .reduce((sum, id) => sum + (countByCategory[id] || 0), 0);

  // Catégorie principale concernée par la sélection (elle-même, ou le parent d'une sous-catégorie)
  const activeParent = selectedCategoryObj?.parentId
    ? categories.find(cat => cat.id === selectedCategoryObj.parentId)
    : selectedCategoryObj;

  // Catégories principales proposées : celles qui ont des produits (et la courante), les plus fournies d'abord
  const categoryOptions = topLevelCategories(categories)
    .filter(cat => familyCount(cat) > 0 || cat.id === activeParent?.id)
    .sort((a, b) => familyCount(b) - familyCount(a));

  // Sous-catégories de la catégorie principale active qui ont des produits
  const subcategoryOptions = activeParent
    ? subcategoriesOf(categories, activeParent.id)
        .filter(cat => (countByCategory[cat.id] || 0) > 0 || cat.id === selectedCategoryId)
    : [];

  // Produits chargés par lots au fil du défilement : la base filtre et trie
  const serverSort = {
    recent: 'recent',
    name: 'name',
    'price-low': 'price_asc',
    'price-high': 'price_desc',
    pickup: pickupPoint ? 'pickup' : 'recent',
  }[sortBy] || 'recent';
  const {
    items: products,
    total,
    loading,
    loadingMore,
    error: loadError,
    hasMore,
    loadMore,
    retry,
    sentinelRef,
  } = useProductPages(API_BASE_URL, {
    status: 'approved',
    category: selectedCategoryId,
    maxPrice: priceQuery < maxAllowedPrice ? priceQuery : undefined,
    sort: serverSort,
    near_lat: serverSort === 'pickup' ? pickupPoint.latitude : undefined,
    near_lng: serverSort === 'pickup' ? pickupPoint.longitude : undefined,
  }, {
    // Lien vers une catégorie : on attend son id avant de charger
    enabled: selectedCategory === 'all' || !categoriesLoading,
    resetOn: language,
    // Première page déjà dans la page, pour la catégorie de l'adresse et le tri par défaut
    initial: preload && (preload.categoryId || undefined) === selectedCategoryId
      ? { products: preload.products, total: preload.total } : null,
    adapt: (p) => ({
      ...p,
      name: { [language]: p.name }, // Adapt name to be an object
      image: cardImage(p),
      inStock: isAvailable(p),
      sellerWhatsApp: p.sellerWhatsapp,
      reviews: p.reviewsCount || 0,
      rating: p.rating || 0,
    }),
  });

  // Tri par point de retrait : distance de chaque boutique au point choisi
  const filteredProducts = pickupPoint
    ? products.map(p => ({ ...p, pickupDistanceKm: sellerDistanceKm(p, pickupPoint) }))
    : products;

  // Total : en-tête X-Total-Count du serveur ; à défaut, compteurs des catégories
  // (sans filtre de prix) ou nombre chargé une fois la liste complète
  const shownTotal = total ?? (!hasMore && !loading
    ? filteredProducts.length
    : priceQuery >= maxAllowedPrice
      ? (selectedCategoryObj ? familyCount(selectedCategoryObj) : catalogSize)
      : null);

  const filtersActive = selectedCategory !== 'all' || maxPrice < maxAllowedPrice;

  const resetFilters = () => {
    setMaxPrice(maxAllowedPrice);
    selectCategory('all');
  };

  const pageTitle = selectedCategory !== 'all'
    ? `${selectedLabel} — Catalogue Nengoo`
    : 'Catalogue — Nengoo Marketplace Cameroun';

  const pageDescription = selectedCategory !== 'all'
    ? `Découvrez tous les produits de la catégorie ${selectedLabel} sur Nengoo, la marketplace camerounaise de confiance.`
    : 'Parcourez des milliers de produits locaux et internationaux sur Nengoo, votre marketplace camerounaise. Livraison au Cameroun.';

  const chipClass = (active) => `shrink-0 inline-flex items-center gap-1.5 h-9 !min-h-0 px-4 rounded-full text-sm font-semibold border transition-colors ${
    active
      ? 'bg-purple-700 border-purple-700 text-white'
      : 'bg-white border-gray-300 text-gray-800 hover:border-purple-400'
  }`;

  const priceFilter = (
    <div>
      <label htmlFor="max-price" className="flex items-baseline justify-between gap-2 font-semibold">
        <span>{t.maxPrice}</span>
        <span className="price text-purple-800">{formatPrice(maxPrice)}</span>
      </label>
      <input
        id="max-price"
        type="range"
        min="0"
        max={maxAllowedPrice}
        step="1000"
        value={maxPrice}
        onChange={(e) => setMaxPrice(parseInt(e.target.value, 10))}
        className="w-full mt-3 accent-purple-700"
      />
      <div className="flex justify-between text-xs text-gray-500">
        <span>{formatPrice(0)}</span>
        <span>{formatPrice(maxAllowedPrice)}</span>
      </div>
    </div>
  );

  return (
    <>
      <Helmet>
        <title>{pageTitle}</title>
        <meta name="description" content={pageDescription} />
        <link rel="canonical" href={
          selectedCategory !== 'all'
            ? `https://www.nengoo.com/catalog/${slugify(selectedCategoryObj?.name || selectedCategory)}`
            : 'https://www.nengoo.com/catalog'
        } />
      </Helmet>
    <div className="min-h-screen bg-gray-50 text-left">
      <Header {...props} />

      <main className="container mx-auto px-4 pt-6 sm:pt-10 pb-14">
        <div className="mb-5 sm:mb-8">
          {selectedCategoryObj?.parentId && activeParent && (
            <Link
              to={categoryUrl(activeParent)}
              className="inline-block mb-1 text-sm font-semibold text-purple-700 hover:text-purple-900 hover:underline underline-offset-4"
            >
              {categoryName(activeParent, language)}
            </Link>
          )}
          <h1 className="font-display text-4xl sm:text-5xl text-purple-950">
            {selectedCategory === 'all' ? t.catalogTitle : selectedLabel}
          </h1>
          {!loading && !loadError && !(selectedCategory !== 'all' && categoriesLoading) && (
            <p className="mt-2 text-gray-600">{shownTotal != null ? t.productCount(shownTotal) : t.loadingProducts}</p>
          )}
        </div>

        {/* Bannière publicitaire : ciblée sur la catégorie et sa catégorie parente */}
        {(selectedCategory === 'all' || !categoriesLoading) && (
          <div className="mb-6 sm:mb-8 empty:hidden">
            <PromoSlot
              placement="category_top"
              categories={[selectedCategoryId, selectedCategoryObj?.parentId]}
              language={language}
              eager
            />
          </div>
        )}

        {/* Catégories (mobile et tablette) */}
        <div className="lg:hidden -mx-4 px-4 mb-4 flex gap-2 overflow-x-auto hide-scrollbar">
          <button type="button" onClick={() => selectCategory('all')} aria-pressed={selectedCategory === 'all'} className={chipClass(selectedCategory === 'all')}>
            {t.allCategories}
          </button>
          {categoryOptions.map(cat => (
            <button
              key={cat.id}
              type="button"
              onClick={() => selectCategory(cat.name)}
              aria-pressed={activeParent?.id === cat.id}
              className={chipClass(activeParent?.id === cat.id)}
            >
              {categoryName(cat, language)}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-[15rem_minmax(0,1fr)] gap-8">
          {/* Filtres (ordinateur) */}
          <aside className="hidden lg:block">
            <div className="sticky top-24 flex flex-col gap-8 max-h-[calc(100vh-7rem)]">
              <nav aria-label={t.categories} className="flex flex-col min-h-0">
                <h2 className="text-lg font-bold mb-3">{t.categories}</h2>
                {/* Liste longue : elle défile seule, le bloc reste collé */}
                <ul className="space-y-0.5 overflow-y-auto overscroll-contain min-h-0 -mx-1 px-1 pb-1 thin-scrollbar">
                  {[{ id: 'all', name: 'all', label: t.allCategories, count: catalogSize }, ...categoryOptions.map(cat => ({ id: cat.id, name: cat.name, label: categoryName(cat, language), count: familyCount(cat) }))].map(item => {
                    const active = item.id === 'all' ? selectedCategory === 'all' : selectedCategoryId === item.id;
                    const subs = activeParent?.id === item.id ? subcategoryOptions : [];
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          onClick={() => selectCategory(item.name)}
                          aria-current={active ? 'true' : undefined}
                          className={`w-full !min-h-0 flex items-baseline justify-between gap-3 px-3 py-2 rounded-lg text-left text-sm transition-colors ${
                            active ? 'bg-purple-100 text-purple-900 font-semibold' : 'text-gray-700 hover:bg-gray-100'
                          }`}
                        >
                          <span>{item.label}</span>
                          <span className={`tabular-nums text-xs ${active ? 'text-purple-700' : 'text-gray-400'}`}>{item.count}</span>
                        </button>
                        {subs.length > 0 && (
                          <ul className="mt-0.5 mb-1 ml-3 pl-2 border-l border-purple-200 space-y-0.5">
                            {subs.map(sub => {
                              const subActive = selectedCategoryId === sub.id;
                              return (
                                <li key={sub.id}>
                                  <button
                                    type="button"
                                    onClick={() => selectCategory(sub.name)}
                                    aria-current={subActive ? 'true' : undefined}
                                    className={`w-full !min-h-0 flex items-baseline justify-between gap-3 px-3 py-1.5 rounded-lg text-left text-sm transition-colors ${
                                      subActive ? 'bg-purple-100 text-purple-900 font-semibold' : 'text-gray-600 hover:bg-gray-100'
                                    }`}
                                  >
                                    <span>{categoryName(sub, language)}</span>
                                    <span className={`tabular-nums text-xs ${subActive ? 'text-purple-700' : 'text-gray-400'}`}>{countByCategory[sub.id] || 0}</span>
                                  </button>
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </nav>

              {priceFilter}

              {filtersActive && (
                <button type="button" onClick={resetFilters} className="!min-h-0 text-sm font-semibold text-purple-700 hover:text-purple-900 hover:underline underline-offset-4">
                  {t.resetFilters}
                </button>
              )}
            </div>
          </aside>

          <section ref={productListRef} className="scroll-mt-20 min-w-0">
            {/* Sous-catégories de la catégorie principale active */}
            {subcategoryOptions.length > 0 && (
              <div className="-mx-4 px-4 sm:mx-0 sm:px-0 mb-4 flex gap-2 overflow-x-auto hide-scrollbar" role="group" aria-label={t.subcategories}>
                <button type="button" onClick={() => selectCategory(activeParent.name)} aria-pressed={selectedCategoryId === activeParent.id} className={chipClass(selectedCategoryId === activeParent.id)}>
                  {t.allOf(categoryName(activeParent, language))}
                </button>
                {subcategoryOptions.map(sub => (
                  <button key={sub.id} type="button" onClick={() => selectCategory(sub.name)} aria-pressed={selectedCategoryId === sub.id} className={chipClass(selectedCategoryId === sub.id)}>
                    {categoryName(sub, language)}
                  </button>
                ))}
              </div>
            )}
            {/* Barre d'outils : prix (mobile) et tri */}
            <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
              <details className="lg:hidden group">
                <summary className="list-none cursor-pointer inline-flex items-center gap-2 h-10 px-4 rounded-full bg-white border border-gray-300 text-sm font-semibold">
                  <FilterIcon className="w-4 h-4" strokeWidth={2.2} />
                  {maxPrice < maxAllowedPrice ? t.upTo(formatPrice(maxPrice)) : t.filters}
                </summary>
                <div className="mt-3 p-4 w-[min(22rem,calc(100vw-2rem))] bg-white rounded-xl border border-gray-200">
                  {priceFilter}
                  {filtersActive && (
                    <button type="button" onClick={resetFilters} className="mt-4 !min-h-0 text-sm font-semibold text-purple-700 hover:underline underline-offset-4">
                      {t.resetFilters}
                    </button>
                  )}
                </div>
              </details>

              <label className="ml-auto flex items-center gap-2 text-sm text-gray-600">
                <span className="max-sm:sr-only">{t.sortLabel}</span>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="h-10 pl-3 pr-8 !rounded-full border border-gray-300 bg-white text-gray-900 font-semibold focus:outline-none focus:ring-2 focus:ring-purple-500"
                >
                  <option value="recent">{t.sortRecent}</option>
                  <option value="name">{t.sortName}</option>
                  <option value="price-low">{t.sortPriceLow}</option>
                  <option value="price-high">{t.sortPriceHigh}</option>
                  <option value="pickup">{t.sortPickup}</option>
                </select>
              </label>
            </div>

            {sortBy === 'pickup' && pickupPoints && (
              <PickupSortPicker points={pickupPoints} value={pickupPoint?.id} onChange={choosePickupPoint} t={t} />
            )}

            {loading || (selectedCategory !== 'all' && categoriesLoading) ? (
              <ProductGridSkeleton count={9} className="grid grid-cols-2 md:grid-cols-3 gap-3 sm:gap-5" label={t.loadingProducts} />
            ) : loadError ? (
              <div className="py-14 px-6 bg-white rounded-xl border border-gray-200 text-center" role="alert">
                <p className="text-gray-800 max-w-md mx-auto">{t.loadError}</p>
                <button type="button" onClick={retry} className="mt-5 inline-flex items-center h-11 px-5 rounded-full bg-purple-700 text-white font-semibold hover:bg-purple-800">
                  {t.retry}
                </button>
              </div>
            ) : filteredProducts.length > 0 ? (
              <>
              <ProductGridWithPromos
                className="grid grid-cols-2 md:grid-cols-3 gap-3 sm:gap-5"
                products={filteredProducts}
                categories={[selectedCategoryId, selectedCategoryObj?.parentId]}
                language={language}
                renderProduct={(product) => (
                  <ProductCard
                    product={product}
                    language={language}
                    addToCart={addToCart}
                    // Tri par point de retrait : distance de la boutique au point
                    ribbon={product.pickupDistanceKm != null
                      ? t.pickupDistance(formatDistance(product.pickupDistanceKm, language))
                      : undefined}
                  />
                )}
              />
              {hasMore && (
                <div ref={sentinelRef} className="mt-8 flex justify-center">
                  {loadingMore ? (
                    <p className="text-sm text-gray-500" role="status">{t.loadingMore}</p>
                  ) : (
                    <button type="button" onClick={loadMore} className="inline-flex items-center h-11 px-5 rounded-full border border-purple-700 text-purple-800 font-semibold hover:bg-purple-50">
                      {t.showMoreProducts}
                    </button>
                  )}
                </div>
              )}
              </>
            ) : (
              <div className="py-14 px-6 bg-white rounded-xl border border-dashed border-gray-300 text-center">
                <h2 className="text-xl font-bold mb-2">{catalogSize === 0 ? t.noProducts : t.noMatch}</h2>
                <p className="text-gray-600 max-w-md mx-auto">{catalogSize === 0 ? t.noProductsText : t.noMatchText}</p>
                {filtersActive && (
                  <button type="button" onClick={resetFilters} className="mt-5 inline-flex items-center h-11 px-5 rounded-full bg-purple-700 text-white font-semibold hover:bg-purple-800">
                    {t.resetFilters}
                  </button>
                )}
              </div>
            )}
          </section>
        </div>
      </main>

      <Footer language={language} />
    </div>
    </>
  );
};

export default ProductCatalog;
