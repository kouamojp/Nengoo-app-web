"""HTML déjà rempli de l'accueil, du catalogue et des fiches produit.

Le site est une application React : sans ce module, le navigateur reçoit une
page vide et n'affiche rien tant que le script (plusieurs centaines de Ko)
n'est pas téléchargé et exécuté. frontend/public/home.php et page.php placent
ici le HTML de la page dans <div id="root">, avec les données qui ont servi à
le produire (window.__nengooPage) : React démarre avec ces mêmes données et
remplace ce HTML par un rendu identique, sans repasser par l'écran de
chargement (src/lib/pagePreload.js).

Le balisage reprend celui des composants React, classe pour classe :
- en-tête : components/layout/Header.js (visiteur non connecté) ;
- carte produit : components/product/ProductCard.js ;
- accueil : components/pages/Homepage.js ;
- catalogue : components/pages/ProductCatalog.js ;
- fiche : components/pages/ProductDetail.js (haut de page et description).
Une classe modifiée là-bas doit l'être ici, sinon la page bouge légèrement à
l'arrivée de React. Les classes viennent toutes de ces composants : elles
existent donc dans la feuille de style compilée (Tailwind ne lit pas ce
fichier).

Seulement le français (langue du premier affichage). Aucune lecture de la
base : server.py passe les données, telles que l'API les renvoie au site.
"""
import html
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

# Textes de src/lib/translations.js (fr)
T = {
    "search": "Rechercher des produits...",
    "categories": "Catégories",
    "cart": "Panier",
    "signin": "Se connecter",
    "assistantCta": "Assistant Nengoo – Trouvez votre produit",
    "heroTitle": "Les vendeurs du Cameroun, réunis sur un seul marché",
    "heroText": "Parcourez leurs produits, ajoutez-les au panier ou écrivez directement au vendeur sur WhatsApp.",
    "browseCatalog": "Parcourir le catalogue",
    "pickupPoints": "Points de retrait",
    "shopByCategory": "Parcourir par catégorie",
    "viewAll": "Voir tout",
    "allProducts": "Tous les produits",
    "addShort": "Ajouter",
    "addToCart": "Ajouter au Panier",
    "buyNow": "Acheter Maintenant",
    "inStock": "En Stock",
    "outOfStock": "Rupture de Stock",
    "contactSeller": "Contacter",
    "contactWhatsApp": "Contacter sur WhatsApp",
    "newBadge": "Nouveau",
    "serviceBadge": "Service",
    "mealBadge": "Plat",
    "mealSoldOut": "Épuisé",
    "mealAvailable": "Disponible",
    "propertyBadge": "Immobilier",
    "vehicleBadge": "Véhicule",
    "rentBadge": "Location",
    "saleBadge": "Vente",
    "seeListing": "Voir l'annonce",
    "seeMeal": "Voir le plat",
    "seeService": "Voir le service",
    "catalogTitle": "Catalogue",
    "allCategories": "Toutes",
    "maxPrice": "Prix maximum",
    "filters": "Filtres",
    "sortLabel": "Trier par",
    "sortRecent": "Plus récents",
    "sortName": "Nom (A → Z)",
    "sortPriceLow": "Prix croissant",
    "sortPriceHigh": "Prix décroissant",
    "sortPickup": "Près d'un point de retrait",
    "showMoreProducts": "Voir plus de produits",
    "quantity": "Quantité",
    "zoomPhoto": "Agrandir la photo",
    "soldBy": "Vendu par",
    "aboutShop": "À propos de la boutique",
    "visitShop": "Voir la boutique",
    "sendMessage": "Envoyer un message",
    "productDetails": "Caractéristiques",
    "brand": "Marque",
    "condition": "État",
    "conditions": {"new": "Neuf", "used": "Occasion", "refurbished": "Reconditionné"},
    "availableColors": "Couleurs disponibles",
    "serviceHint": "Ce service se réserve directement auprès du vendeur : précisez votre besoin, il vous répond avec ses disponibilités et son prix.",
    "mealHint": "Ce plat se commande directement auprès du restaurant : indiquez la quantité, l'heure et le lieu de livraison ou de retrait.",
    "propertyRentHint": "Choisissez vos dates : la demande part sur WhatsApp, l'hôte vous confirme la disponibilité et les conditions (caution, arrivée).",
    "propertySaleHint": "Ce bien est à vendre : contactez le vendeur pour organiser une visite.",
    "vehicleRentHint": "Choisissez vos dates : la demande part sur WhatsApp, le loueur vous confirme la disponibilité et les conditions (chauffeur, caution).",
    "vehicleSaleHint": "Ce véhicule est à vendre : contactez le vendeur pour le voir ou l'essayer.",
    "bookOnWhatsApp": "Demander sur WhatsApp",
    "description": "Description",
    "subcategories": "Sous-catégories",
}

NENGOO_IMAGE = "/images/logo-nengoo-600.webp"
# Largeurs affichées du carrousel : identiques à HeroCarousel.js et home.php
HERO_SIZES = "(min-width: 1024px) 46vw, (min-width: 640px) 576px, calc(100vw - 2rem)"

# Icônes des catégories sans image (Homepage.js)
CATEGORY_ICONS = {
    "Téléphones et accessoires": "📱", "Informatique": "💻", "Électronique": "🔌",
    "Mode femme": "👗", "Mode homme": "👔", "Mode enfant": "👕",
    "Beauté et cosmétiques": "💄", "Santé et bien-être": "🩺", "Maison et décoration": "🛋️",
    "Électroménager": "🍳", "Alimentation et épicerie": "🛒", "Produits du terroir camerounais": "🧺",
    "Agriculture et élevage": "🌱", "Construction et bricolage": "🧱",
    "Automobile et pièces détachées": "🚗", "Motos et transport": "🏍️", "Bébé et maternité": "🍼",
    "Sport et loisirs": "⚽", "Livres, école et bureau": "📚", "Artisanat et Made in Cameroon": "🪘",
    "Équipements professionnels": "🧰",
    "Produits locaux": "🧺", "Constructions": "🧱", "Chaussures hommes": "👞",
    "Chaussures femmes": "👠", "Chaussures enfants": "👟", "Vetements hommes": "👔",
    "Vetements femmes": "👗", "Vetements enfants": "👕", "Accessoires hommes": "⌚",
    "Accessoires femmes": "👜", "Articles pour enfant": "🧸", "Electroniques": "🔌",
    "Bijoux et accessoires de beauté": "💍", "Fruits et légumes": "🥭", "Meubles": "🛋️",
    "Textiles et Décorations": "🧵", "Autres": "📦",
}


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def price(amount) -> str:
    """« 12 500 FCFA », comme src/lib/numberFormat.js (espaces insécables)."""
    try:
        value = int(round(float(amount or 0)))
    except (TypeError, ValueError):
        value = 0
    return f"{value:,}".replace(",", " ") + " FCFA"


# --- Règles des fiches (src/lib/productRules.js) ---------------------------

OFFERS = {"property": ["rent_night", "rent_month", "sale"], "vehicle": ["sale", "rent_day"]}
PRICE_UNITS = {"rent_night": "nuit", "rent_month": "mois", "rent_day": "jour"}


def is_listing(p) -> bool:
    return p.get("kind") in ("property", "vehicle")


def is_whatsapp_only(p) -> bool:
    return (p.get("kind") == "service" or is_listing(p)
            or (p.get("kind") == "meal" and p.get("mealOrder") == "whatsapp"))


def is_available(p) -> bool:
    return is_whatsapp_only(p) or (p.get("stock") or 0) > 0


def offer_of(p) -> Optional[str]:
    offers = OFFERS.get(p.get("kind"))
    if not offers:
        return None
    return p.get("offer") if p.get("offer") in offers else offers[0]


def is_rental(p) -> bool:
    return offer_of(p) in PRICE_UNITS


def price_suffix(p) -> str:
    unit = PRICE_UNITS.get(offer_of(p) or "")
    return f" / {unit}" if unit else ""


def listing_badge(p) -> str:
    if not is_listing(p):
        return ""
    what = T["propertyBadge"] if p.get("kind") == "property" else T["vehicleBadge"]
    return f"{what} · {T['rentBadge'] if is_rental(p) else T['saleBadge']}"


def _variant(p, field, index=0) -> str:
    for key in (field, "images"):
        values = p.get(key) or []
        if index < len(values) and values[index]:
            return values[index]
    return ""


def card_image(p) -> str:
    return _variant(p, "thumbnails") or p.get("sellerLogo") or NENGOO_IMAGE


def is_logo_image(p, src) -> bool:
    return bool(src) and (src == p.get("sellerLogo") or src.startswith("/images/logo-nengoo"))


def _parse_date(value) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def is_new(p, now: Optional[datetime] = None) -> bool:
    created = _parse_date(p.get("createdAt"))
    now = now or datetime.now(timezone.utc)
    return bool(created) and created > now - timedelta(days=2)


def discount(p) -> int:
    promo, full = p.get("promoPrice") or 0, p.get("price") or 0
    return round((full - promo) / full * 100) if promo > 0 and full > promo else 0


# --- Icônes (src/components/ui/Icons.js) -----------------------------------

ICON_PATHS = {
    "search": '<circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>',
    "cart": ('<path d="M3 4h2l2.4 11.2a1.5 1.5 0 0 0 1.5 1.2h8.6a1.5 1.5 0 0 0 1.5-1.1L21 8H6.2"></path>'
             '<circle cx="9.5" cy="20" r="1.2"></circle><circle cx="17" cy="20" r="1.2"></circle>'),
    "user": '<circle cx="12" cy="8" r="4"></circle><path d="M4 21c1.2-4 4.3-6 8-6s6.8 2 8 6"></path>',
    "pin": '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"></path><circle cx="12" cy="9.5" r="2.5"></circle>',
    "filter": '<path d="M4 6h16"></path><path d="M7 12h10"></path><path d="M10 18h4"></path>',
    "spark": ('<path d="M12 3l1.9 5.6a3 3 0 0 0 1.9 1.9L21 12l-5.2 1.5a3 3 0 0 0-1.9 1.9L12 21l-1.9-5.6'
              'a3 3 0 0 0-1.9-1.9L3 12l5.2-1.5a3 3 0 0 0 1.9-1.9z"></path>'),
    "book": ('<path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5z"></path>'
             '<path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H13v16h5.5a1.5 1.5 0 0 0 1.5-1.5z"></path>'
             '<path d="M7 8h1.5M15.5 8H17"></path>'),
    "info": '<circle cx="12" cy="12" r="8.5"></circle><path d="M12 11v5"></path><path d="M12 7.8v.2"></path>',
}
WHATSAPP_PATH = (
    "M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9"
    "-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 "
    "6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 "
    "0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.2 2.2 2.2 0 0 "
    "0 .1-1.2c0-.1-.2-.2-.4-.3z"
)


def icon(name: str, cls: str = "w-6 h-6", stroke: float = 1.8) -> str:
    return (f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="{stroke}" '
            f'stroke-linecap="round" stroke-linejoin="round" class="{cls}" aria-hidden="true">'
            f"{ICON_PATHS[name]}</svg>")


def whatsapp_icon(cls: str = "w-5 h-5") -> str:
    return f'<svg viewBox="0 0 24 24" fill="currentColor" class="{cls}" aria-hidden="true"><path d="{WHATSAPP_PATH}"></path></svg>'


# --- Catégories (src/lib/categories.js) ------------------------------------

def _name_key(name: str) -> str:
    text = unicodedata.normalize("NFD", name or "")
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def by_order(categories: List[dict]) -> List[dict]:
    return sorted(categories, key=lambda c: (c.get("order") or 0, _name_key(c.get("name"))))


def top_level(categories: List[dict]) -> List[dict]:
    return by_order([c for c in categories if not c.get("parentId")])


def subcategories(categories: List[dict], parent_id) -> List[dict]:
    return by_order([c for c in categories if c.get("parentId") == parent_id])


def family_ids(categories: List[dict], cid) -> List:
    return [cid, *[c.get("id") for c in subcategories(categories, cid)]]


# --- Morceaux communs -------------------------------------------------------

ACTION = ("relative flex flex-col items-center gap-0.5 px-2 py-1 rounded-lg text-purple-100 "
          "hover:text-white hover:bg-white/10 transition-colors")


def header() -> str:
    """En-tête d'un visiteur non connecté (Header.js). La recherche marche
    même avant le chargement du script (formulaire vers /search?q=)."""
    return (
        '<header class="on-dark text-left bg-purple-800 text-white sticky top-0 z-50 shadow-[0_1px_0_rgba(255,255,255,0.08)]">'
        '<div class="container mx-auto px-4 py-2.5 md:py-3"><div class="flex items-center gap-3 md:gap-8">'
        '<a class="shrink-0 rounded-md" aria-label="Nengoo, accueil" href="/">'
        '<img src="/images/logo-nengoo-white-300.webp" alt="Nengoo" width="300" height="121" class="h-8 md:h-11 w-auto"></a>'
        '<div class="flex-1 max-w-2xl search-container">'
        '<form class="relative w-full" role="search" action="/search" method="get">'
        f'<input type="search" name="q" placeholder="{esc(T["search"])}" aria-label="{esc(T["search"])}" '
        'class="w-full h-11 pl-4 pr-[5.25rem] text-gray-900 placeholder:text-gray-500 bg-white !rounded-full border-0 '
        'focus:outline-none focus:ring-2 focus:ring-yellow-300" value="">'
        f'<button type="button" aria-label="{esc(T["assistantCta"])}" title="{esc(T["assistantCta"])}" '
        'class="absolute right-11 top-1/2 -translate-y-1/2 !min-h-0 !min-w-0 w-9 h-9 rounded-full text-purple-800 '
        f'hover:bg-purple-100 flex items-center justify-center transition-colors">{icon("spark", "w-5 h-5")}</button>'
        f'<button type="submit" aria-label="{esc(T["search"])}" '
        'class="absolute right-1 top-1/2 -translate-y-1/2 !min-h-0 !min-w-0 w-9 h-9 rounded-full bg-purple-700 '
        'hover:bg-purple-900 text-white flex items-center justify-center transition-colors">'
        f'{icon("search", "w-5 h-5", 2.2)}</button>'
        '</form></div>'
        '<nav class="hidden md:flex items-center gap-1 text-xs ml-auto">'
        f'<a class="{ACTION}" href="/documents">{icon("book")}<span>Documents</span></a>'
        f'<a class="{ACTION}" href="/cart"><span class="relative">{icon("cart")}</span><span>{T["cart"]}</span></a>'
        f'<a class="{ACTION}" href="/login">{icon("user")}<span>{T["signin"]}</span></a>'
        '</nav></div></div></header>'
    )


def shell(main: str) -> str:
    """Même structure que App.js et les pages : .App > .min-h-screen > en-tête + contenu."""
    return f'<div class="App"><div class="min-h-screen bg-gray-50 text-left">{header()}{main}</div></div>'


def product_card(p: dict, now: Optional[datetime] = None) -> str:
    """ProductCard.js, sans gestionnaires : les boutons servent une fois React chargé."""
    url = f"/product/{esc(p.get('slug') or p.get('id'))}"
    name = esc(p.get("name"))
    image = card_image(p)
    service = is_whatsapp_only(p)
    meal = p.get("kind") == "meal"
    badge = listing_badge(p)
    suffix = price_suffix(p)
    in_stock = is_available(p)
    whatsapp = p.get("sellerWhatsApp") or p.get("sellerWhatsapp")
    contact_only = service or (not in_stock and bool(whatsapp))
    off = discount(p)

    if service or (meal and in_stock):
        corner = ('<span class="absolute top-2 left-2 bg-purple-900/90 text-white px-2 py-0.5 text-xs font-semibold rounded-md">'
                  f'{esc(badge or (T["mealBadge"] if meal else T["serviceBadge"]))}</span>')
    elif not in_stock:
        corner = ('<span class="absolute top-2 left-2 bg-gray-900/80 text-white px-2 py-0.5 text-xs font-semibold rounded-md">'
                  f'{esc(T["mealSoldOut"] if meal else T["outOfStock"])}</span>')
    elif is_new(p, now):
        corner = ('<span class="absolute top-2 left-2 bg-yellow-300 text-purple-950 px-2 py-0.5 text-xs font-bold rounded-md">'
                  f'{T["newBadge"]}</span>')
    else:
        corner = ""
    promo_badge = (f'<span class="price absolute top-2 right-2 bg-red-600 text-white px-2 py-0.5 text-sm rounded-md">-{off} %</span>'
                   if off > 0 else "")
    unit = f'<span class="text-sm text-gray-600">{esc(suffix)}</span>' if suffix else ""
    if p.get("promoPrice") and p.get("promoPrice") > 0:
        prices = (f'<span class="price text-lg sm:text-xl text-red-600">{price(p["promoPrice"])}{unit}</span>'
                  f'<span class="text-xs sm:text-sm text-gray-500 line-through">{price(p.get("price"))}</span>')
    else:
        prices = f'<span class="price text-lg sm:text-xl text-purple-800">{price(p.get("price"))}{unit}</span>'

    if contact_only:
        if whatsapp:
            action = ('<button type="button" aria-label="' + esc(f'{T["contactWhatsApp"]} : {p.get("name") or ""}') + '" '
                      'class="w-full !min-w-0 h-10 !min-h-0 px-2 rounded-lg bg-green-700 hover:bg-green-800 text-white '
                      'text-[0.8rem] sm:text-sm font-semibold leading-tight flex items-center justify-center gap-1.5 transition-colors">'
                      f'{whatsapp_icon("w-[1.1rem] h-[1.1rem] shrink-0")}<span>{T["contactSeller"]}</span></button>')
        else:
            label = T["seeListing"] if badge else T["seeMeal"] if meal else T["seeService"]
            action = (f'<a class="w-full h-10 px-2 rounded-lg border border-purple-700 text-purple-800 hover:bg-purple-50 '
                      f'text-[0.8rem] sm:text-sm font-semibold flex items-center justify-center" href="{url}">{esc(label)}</a>')
        actions = f'<div class="mt-auto">{action}</div>'
    else:
        disabled = "" if in_stock else " disabled"
        add = ('<button type="button"' + disabled + ' aria-label="' + esc(f'{T["addToCart"]} : {p.get("name") or ""}') + '" '
               'class="flex-1 !min-w-0 h-10 !min-h-0 px-2 rounded-lg bg-purple-700 hover:bg-purple-800 disabled:bg-gray-300 '
               'disabled:text-gray-600 text-white text-[0.8rem] sm:text-sm font-semibold leading-tight flex items-center '
               'justify-center gap-1.5 transition-colors">'
               f'{icon("cart", "w-[1.1rem] h-[1.1rem] shrink-0 max-sm:hidden", 2.2)}<span>{T["addShort"]}</span></button>')
        wa = ""
        if whatsapp:
            wa = ('<button type="button" aria-label="' + esc(f'{T["contactWhatsApp"]} : {p.get("name") or ""}') + '" '
                  f'title="{esc(T["contactWhatsApp"])}" class="shrink-0 !min-w-0 !min-h-0 w-10 h-10 rounded-lg border-[1.5px] '
                  'border-gray-300 text-green-600 hover:border-green-600 hover:bg-green-50 flex items-center justify-center '
                  f'transition-colors">{whatsapp_icon("w-5 h-5")}</button>')
        actions = f'<div class="mt-auto flex gap-2">{add}{wa}</div>'

    logo = " img-logo" if is_logo_image(p, image) else ""
    return (
        '<article class="group text-left flex flex-col bg-white rounded-xl border border-gray-200 hover:border-purple-300 overflow-hidden transition-colors">'
        f'<a class="relative block aspect-square bg-gray-100 overflow-hidden" tabindex="-1" aria-hidden="true" href="{url}">'
        f'<img src="{esc(image)}" alt="" class="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300{logo}" loading="lazy">'
        f"{corner}{promo_badge}</a>"
        '<div class="flex flex-col flex-1 p-3 sm:p-4">'
        '<h3 class="text-[0.95rem] sm:text-base font-semibold leading-snug line-clamp-2 min-h-[2.6em]">'
        f'<a class="hover:text-purple-700" href="{url}">{name}</a></h3>'
        f'<div class="mt-2 mb-3 flex flex-wrap items-baseline gap-x-2">{prices}</div>'
        f"{actions}</div></article>"
    )


def more_link(href: str, wrapper: str) -> str:
    """À la place du bouton « Voir plus » (il charge la suite une fois React là)."""
    return (f'<div class="{wrapper}"><a class="inline-flex items-center h-11 px-5 rounded-full border border-purple-700 '
            f'text-purple-800 font-semibold hover:bg-purple-50" href="{href}">{T["showMoreProducts"]}</a></div>')


# --- Accueil ----------------------------------------------------------------

def hero_image(settings: dict) -> str:
    images = [i for i in (settings or {}).get("heroImages") or [] if isinstance(i, str) and i]
    if not images:
        return '<div class="relative rounded-2xl w-full aspect-[4/3] bg-white/10" aria-hidden="true"></div>'
    source = ((settings.get("heroSources") or [{}]) + [{}])[0] or {}
    srcset = (f' srcset="{esc(source["webp"])}" sizes="{HERO_SIZES}"' if source.get("webp") else "")
    img = (f'<img src="{esc(source.get("src") or images[0])}"{srcset} alt="Nengoo, visuel 1" width="1000" height="750" '
           'class="w-full h-full object-cover" loading="eager" fetchpriority="high" decoding="sync">')
    if source.get("avif"):
        img = (f'<picture class="block w-full h-full"><source type="image/avif" srcset="{esc(source["avif"])}" '
               f'sizes="{HERO_SIZES}">{img}</picture>')
    return (
        '<div class="hero-carousel relative overflow-hidden rounded-2xl shadow-[0_24px_60px_-20px_rgba(59,7,100,0.7)] w-full aspect-[4/3]" '
        'role="region" aria-roledescription="carrousel" aria-label="Nengoo – à la une">'
        '<div class="hero-slide absolute inset-0 bg-purple-900/40 is-active" role="group" aria-roledescription="diapositive" '
        f'aria-label="1 / {len(images)}">{img}</div></div>'
    )


def home_categories(categories: List[dict]) -> List[dict]:
    """Catégories principales qui ont des produits, les plus fournies d'abord (Homepage.js)."""
    by_id = {c.get("id"): c for c in categories}

    def count(cat):
        return sum((by_id.get(i) or {}).get("productCount") or 0 for i in family_ids(categories, cat.get("id")))

    shown = [{**c, "productCount": count(c)} for c in top_level(categories)]
    return sorted([c for c in shown if c["productCount"] > 0], key=lambda c: -c["productCount"])


def section_title(title: str, link_text: str, href: str = "/catalog") -> str:
    return ('<div class="flex items-baseline justify-between gap-4 mb-5">'
            f'<h2 class="text-2xl sm:text-3xl font-extrabold">{esc(title)}</h2>'
            '<a class="shrink-0 text-sm font-semibold text-purple-700 hover:text-purple-900 hover:underline underline-offset-4" '
            f'href="{href}">{esc(link_text)}</a></div>')


def home_page(settings: dict, categories: List[dict], products: List[dict], has_more: bool,
              slug_of: Callable[[str], str], now: Optional[datetime] = None) -> str:
    hero = (
        '<section class="on-dark relative overflow-hidden bg-gradient-to-br from-purple-700 via-purple-700 to-red-600 text-white">'
        '<div class="container mx-auto px-4 pt-8 pb-12 sm:pt-14 sm:pb-20">'
        '<div class="grid grid-cols-1 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] gap-10 lg:gap-16 items-center">'
        f'<div><h1 class="font-display text-[2.4rem] sm:text-6xl xl:text-7xl max-w-[13ch]">{esc(T["heroTitle"])}</h1>'
        f'<p class="mt-4 sm:mt-5 text-base sm:text-xl text-purple-100 max-w-[44ch] leading-relaxed">{esc(T["heroText"])}</p>'
        '<div class="mt-6 sm:mt-8 flex flex-wrap gap-2 sm:gap-3">'
        '<a class="inline-flex items-center h-11 sm:h-12 px-5 sm:px-6 text-sm sm:text-base rounded-full bg-white text-purple-800 '
        f'font-bold hover:bg-yellow-300 hover:text-purple-950 transition-colors" href="/catalog">{esc(T["browseCatalog"])}</a>'
        '<a class="inline-flex items-center gap-2 h-11 sm:h-12 px-4 sm:px-5 text-sm sm:text-base rounded-full border border-white/50 '
        f'text-white font-semibold hover:bg-white/10 transition-colors" href="/pickup-points">{icon("pin", "w-5 h-5")}'
        f'{esc(T["pickupPoints"])}</a></div></div>'
        # L'orbite dessinée autour de l'image n'est pas reprise : son animation
        # rejouerait à l'arrivée de React
        f'<div class="relative min-w-0 mx-auto w-full max-w-xl lg:max-w-none">{hero_image(settings)}</div>'
        '</div></div></section>'
    )

    shown = home_categories(categories)
    cats = ""
    if shown:
        items = []
        for c in shown:
            if c.get("image"):
                visual = f'<img src="{esc(c["image"])}" alt="" class="w-full h-full object-cover" loading="lazy">'
            else:
                visual = CATEGORY_ICONS.get(c.get("name"), "📦")
            n = c["productCount"]
            items.append(
                '<li class="shrink-0 w-36 md:w-auto">'
                '<a class="flex flex-col h-full p-3 rounded-xl bg-white border border-gray-200 hover:border-purple-400 hover:bg-purple-50 transition-colors" '
                f'href="/catalog/{esc(slug_of(c.get("name") or ""))}">'
                '<span class="w-11 h-11 rounded-full bg-purple-100 flex items-center justify-center text-2xl overflow-hidden" aria-hidden="true">'
                f'{visual}</span>'
                f'<span class="mt-3 font-semibold text-sm leading-tight line-clamp-2">{esc(c.get("name"))}</span>'
                f'<span class="mt-auto pt-1 text-xs text-gray-500">{n} produit{"s" if n > 1 else ""}</span></a></li>')
        cats = ('<section class="pt-10 lg:pt-14"><div class="container mx-auto px-4">'
                f'{section_title(T["shopByCategory"], T["viewAll"])}'
                '<ul class="flex md:grid md:grid-cols-4 lg:grid-cols-6 gap-3 overflow-x-auto md:overflow-visible hide-scrollbar -mx-4 px-4 md:mx-0 md:px-0 pb-1">'
                f'{"".join(items)}</ul></div></section>')

    grid = ('<div class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3 sm:gap-5">'
            + "".join(product_card(p, now) for p in products) + "</div>")
    if has_more:
        grid += more_link("/catalog", "mt-6 text-center")
    featured = ('<section class="pt-10 pb-14 lg:pt-14 lg:pb-20"><div class="container mx-auto px-4">'
                f'{section_title(T["allProducts"], T["browseCatalog"])}{grid}</div></section>')

    # Emplacement de la bannière publicitaire (vide tant qu'elle n'est pas chargée)
    promo = '<div class="container mx-auto px-4 pt-10 lg:pt-14 empty:hidden"></div>'
    return shell(f"<main>{hero}{cats}{promo}{featured}</main>")


# --- Catalogue --------------------------------------------------------------

CHIP = ("shrink-0 inline-flex items-center gap-1.5 h-9 !min-h-0 px-4 rounded-full text-sm font-semibold border transition-colors ")
CHIP_ON = CHIP + "bg-purple-700 border-purple-700 text-white"
CHIP_OFF = CHIP + "bg-white border-gray-300 text-gray-800 hover:border-purple-400"


def catalog_page(categories: List[dict], counts: Dict[str, int], selected: Optional[dict], products: List[dict],
                 total: int, max_price: float, slug_of: Callable[[str], str], has_more: bool,
                 now: Optional[datetime] = None) -> str:
    """Catalogue complet (selected=None) ou d'une catégorie (ProductCatalog.js, tri « Plus récents »)."""
    def url(cat):
        return f"/catalog/{esc(slug_of(cat.get('name') or ''))}" if cat else "/catalog"

    def family_count(cat):
        return sum(counts.get(i, 0) for i in family_ids(categories, cat.get("id")))

    selected_id = (selected or {}).get("id")
    parent = None
    if selected and selected.get("parentId"):
        parent = next((c for c in categories if c.get("id") == selected["parentId"]), None)
    active_parent = parent if selected and selected.get("parentId") else selected
    options = sorted([c for c in top_level(categories)
                      if family_count(c) > 0 or c.get("id") == (active_parent or {}).get("id")],
                     key=lambda c: -family_count(c))
    subs = ([c for c in subcategories(categories, active_parent.get("id"))
             if counts.get(c.get("id"), 0) > 0 or c.get("id") == selected_id] if active_parent else [])
    catalog_size = sum(counts.values())

    heading = ""
    if parent:
        heading += ('<a class="inline-block mb-1 text-sm font-semibold text-purple-700 hover:text-purple-900 hover:underline underline-offset-4" '
                    f'href="{url(parent)}">{esc(parent.get("name"))}</a>')
    title = selected.get("name") if selected else T["catalogTitle"]
    heading += f'<h1 class="font-display text-4xl sm:text-5xl text-purple-950">{esc(title)}</h1>'
    heading += f'<p class="mt-2 text-gray-600">{total} produit{"s" if total > 1 else ""}</p>'

    chips = [f'<a class="{CHIP_ON if not selected else CHIP_OFF}" href="/catalog">{T["allCategories"]}</a>']
    for c in options:
        on = (active_parent or {}).get("id") == c.get("id")
        chips.append(f'<a class="{CHIP_ON if on else CHIP_OFF}" href="{url(c)}">{esc(c.get("name"))}</a>')

    nav_items = []
    entries = [({"id": "all"}, T["allCategories"], catalog_size)] + [(c, c.get("name"), family_count(c)) for c in options]
    for cat, label, n in entries:
        on = (not selected) if cat["id"] == "all" else selected_id == cat.get("id")
        cls = "bg-purple-100 text-purple-900 font-semibold" if on else "text-gray-700 hover:bg-gray-100"
        num = "text-purple-700" if on else "text-gray-400"
        item = (f'<li><a class="w-full !min-h-0 flex items-baseline justify-between gap-3 px-3 py-2 rounded-lg text-left text-sm transition-colors {cls}" '
                f'href="{url(None if cat["id"] == "all" else cat)}"{" aria-current=\"true\"" if on else ""}>'
                f'<span>{esc(label)}</span><span class="tabular-nums text-xs {num}">{n}</span></a>')
        if cat["id"] != "all" and (active_parent or {}).get("id") == cat.get("id") and subs:
            sub_items = []
            for s in subs:
                s_on = selected_id == s.get("id")
                s_cls = "bg-purple-100 text-purple-900 font-semibold" if s_on else "text-gray-600 hover:bg-gray-100"
                s_num = "text-purple-700" if s_on else "text-gray-400"
                sub_items.append(
                    f'<li><a class="w-full !min-h-0 flex items-baseline justify-between gap-3 px-3 py-1.5 rounded-lg text-left text-sm transition-colors {s_cls}" '
                    f'href="{url(s)}"><span>{esc(s.get("name"))}</span>'
                    f'<span class="tabular-nums text-xs {s_num}">{counts.get(s.get("id"), 0)}</span></a></li>')
            item += f'<ul class="mt-0.5 mb-1 ml-3 pl-2 border-l border-purple-200 space-y-0.5">{"".join(sub_items)}</ul>'
        nav_items.append(item + "</li>")

    max_allowed = int(-(-float(max_price or 0) // 1000) * 1000) if max_price and max_price > 0 else 2000000
    price_filter = (
        '<div><label for="max-price" class="flex items-baseline justify-between gap-2 font-semibold">'
        f'<span>{T["maxPrice"]}</span><span class="price text-purple-800">{price(max_allowed)}</span></label>'
        f'<input id="max-price" type="range" min="0" max="{max_allowed}" step="1000" value="{max_allowed}" class="w-full mt-3 accent-purple-700">'
        f'<div class="flex justify-between text-xs text-gray-500"><span>{price(0)}</span><span>{price(max_allowed)}</span></div></div>'
    )
    aside = ('<aside class="hidden lg:block"><div class="sticky top-24 flex flex-col gap-8 max-h-[calc(100vh-7rem)]">'
             f'<nav aria-label="{T["categories"]}" class="flex flex-col min-h-0"><h2 class="text-lg font-bold mb-3">{T["categories"]}</h2>'
             f'<ul class="space-y-0.5 overflow-y-auto overscroll-contain min-h-0 -mx-1 px-1 pb-1 thin-scrollbar">{"".join(nav_items)}</ul></nav>{price_filter}</div></aside>')

    sub_chips = ""
    if subs:
        all_on = selected_id == active_parent.get("id")
        links = [f'<a class="{CHIP_ON if all_on else CHIP_OFF}" href="{url(active_parent)}">Tout {esc(active_parent.get("name"))}</a>']
        links += [f'<a class="{CHIP_ON if selected_id == s.get("id") else CHIP_OFF}" href="{url(s)}">{esc(s.get("name"))}</a>' for s in subs]
        sub_chips = (f'<div class="-mx-4 px-4 sm:mx-0 sm:px-0 mb-4 flex gap-2 overflow-x-auto hide-scrollbar" role="group" '
                     f'aria-label="{T["subcategories"]}">{"".join(links)}</div>')

    sorts = [("recent", T["sortRecent"]), ("name", T["sortName"]), ("price-low", T["sortPriceLow"]),
             ("price-high", T["sortPriceHigh"]), ("pickup", T["sortPickup"])]
    toolbar = (
        '<div class="flex flex-wrap items-center justify-between gap-3 mb-5">'
        '<details class="lg:hidden group"><summary class="list-none cursor-pointer inline-flex items-center gap-2 h-10 px-4 rounded-full bg-white border border-gray-300 text-sm font-semibold">'
        f'{icon("filter", "w-4 h-4", 2.2)}{T["filters"]}</summary>'
        f'<div class="mt-3 p-4 w-[min(22rem,calc(100vw-2rem))] bg-white rounded-xl border border-gray-200">{price_filter.replace("max-price", "max-price-m")}</div></details>'
        f'<label class="ml-auto flex items-center gap-2 text-sm text-gray-600"><span class="max-sm:sr-only">{T["sortLabel"]}</span>'
        '<select class="h-10 pl-3 pr-8 !rounded-full border border-gray-300 bg-white text-gray-900 font-semibold focus:outline-none focus:ring-2 focus:ring-purple-500">'
        + "".join(f'<option value="{v}"{" selected" if v == "recent" else ""}>{esc(label)}</option>' for v, label in sorts)
        + "</select></label></div>"
    )

    if products:
        grid = ('<div class="grid grid-cols-2 md:grid-cols-3 gap-3 sm:gap-5">'
                + "".join(product_card(p, now) for p in products) + "</div>")
        if has_more:
            grid += more_link(url(selected) if selected else "/catalog", "mt-8 flex justify-center")
    else:
        grid = ('<div class="py-14 px-6 bg-white rounded-xl border border-dashed border-gray-300 text-center">'
                '<h2 class="text-xl font-bold mb-2">Aucun produit pour le moment</h2></div>')

    main = (
        '<main class="container mx-auto px-4 pt-6 sm:pt-10 pb-14">'
        f'<div class="mb-5 sm:mb-8">{heading}</div>'
        '<div class="mb-6 sm:mb-8 empty:hidden"></div>'
        f'<div class="lg:hidden -mx-4 px-4 mb-4 flex gap-2 overflow-x-auto hide-scrollbar">{"".join(chips)}</div>'
        '<div class="grid grid-cols-1 lg:grid-cols-[15rem_minmax(0,1fr)] gap-8">'
        f'{aside}<section class="scroll-mt-20 min-w-0">{sub_chips}{toolbar}{grid}</section></div></main>'
    )
    return shell(main)


# --- Fiche produit ----------------------------------------------------------

def product_page(p: dict, seller: Optional[dict], category: Optional[dict], parent: Optional[dict],
                 slug_of: Callable[[str], str]) -> str:
    """Haut de la fiche et description (ProductDetail.js) ; les avis et les
    produits similaires arrivent avec React."""
    name = p.get("name") or ""
    images = [i for i in p.get("images") or [] if i] or [p.get("sellerLogo") or NENGOO_IMAGE]
    main_image = _variant(p, "previews") or images[0]
    service = is_whatsapp_only(p)
    meal = p.get("kind") == "meal"
    listing = is_listing(p)
    rental = is_rental(p)
    in_stock = is_available(p)
    suffix = price_suffix(p)
    badge = listing_badge(p)
    off = discount(p)

    crumbs = [c for c in (parent, category) if c]
    crumb_html = "".join(
        '<li aria-hidden="true">/</li><li><a class="hover:text-purple-700 hover:underline underline-offset-4" '
        f'href="/catalog/{esc(slug_of(c.get("name") or ""))}">{esc(c.get("name"))}</a></li>' for c in crumbs)
    breadcrumb = (
        '<nav aria-label="Fil d\'Ariane" class="mb-5 sm:mb-8 text-sm text-gray-500"><ol class="flex flex-wrap items-center gap-x-2 gap-y-1">'
        '<li><a class="hover:text-purple-700 hover:underline underline-offset-4" href="/">Accueil</a></li>'
        '<li aria-hidden="true">/</li><li><a class="hover:text-purple-700 hover:underline underline-offset-4" '
        f'href="/catalog">{T["catalogTitle"]}</a></li>{crumb_html}'
        '<li aria-hidden="true" class="max-sm:hidden">/</li>'
        f'<li class="max-sm:hidden text-gray-800 truncate max-w-[24ch]" aria-current="page">{esc(name)}</li></ol></nav>'
    )

    logo = " img-logo" if not (p.get("images") or []) and is_logo_image(p, images[0]) else ""
    promo_badge = (f'<span class="price absolute top-3 left-3 bg-red-600 text-white px-2.5 py-1 text-base rounded-lg">-{off} %</span>'
                   if off > 0 else "")
    photos = (
        f'<div class="lg:sticky lg:top-24"><button type="button" aria-label="{T["zoomPhoto"]}" '
        'class="relative block w-full !min-h-0 aspect-square rounded-2xl bg-white border border-gray-200 overflow-hidden cursor-zoom-in">'
        f'<img src="{esc(main_image)}" alt="{esc(name)}" class="w-full h-full object-contain{logo}" fetchpriority="high">{promo_badge}</button>'
    )
    if len(images) > 1:
        thumbs = "".join(
            f'<button type="button" aria-label="Photo {i + 1}" aria-pressed="{"true" if i == 0 else "false"}" '
            'class="shrink-0 !min-h-0 !min-w-0 w-[4.5rem] h-[4.5rem] rounded-lg overflow-hidden bg-white border-2 transition-colors '
            f'{"border-purple-600" if i == 0 else "border-transparent hover:border-gray-300"}">'
            f'<img src="{esc(_variant(p, "thumbnails", i) or img)}" alt="" class="w-full h-full object-cover" loading="lazy"></button>'
            for i, img in enumerate(images))
        photos += f'<div class="mt-3 flex gap-2 overflow-x-auto hide-scrollbar">{thumbs}</div>'
    photos += "</div>"

    info = []
    if category:
        info.append('<a class="text-sm font-semibold text-purple-700 hover:underline underline-offset-4" '
                    f'href="/catalog/{esc(slug_of(category.get("name") or ""))}">{esc(category.get("name"))}</a>')
    info.append(f'<h1 class="mt-1 text-3xl sm:text-4xl font-extrabold">{esc(name)}</h1>')
    unit = f'<span class="text-xl sm:text-2xl text-gray-600">{esc(suffix)}</span>' if suffix else ""
    if p.get("promoPrice") and p.get("promoPrice") > 0:
        prices = (f'<span class="price text-4xl sm:text-5xl text-red-600">{price(p["promoPrice"])}{unit}</span>'
                  f'<span class="text-lg text-gray-500 line-through">{price(p.get("price"))}</span>')
    else:
        prices = f'<span class="price text-4xl sm:text-5xl text-purple-800">{price(p.get("price"))}{unit}</span>'
    info.append(f'<div class="mt-5 flex flex-wrap items-baseline gap-x-3 gap-y-1">{prices}</div>')

    if service:
        info.append('<p class="mt-3 inline-flex items-center px-2.5 py-1 rounded-md bg-purple-100 text-purple-900 text-sm font-semibold">'
                    f'{esc(badge if listing else T["mealBadge"] if meal else T["serviceBadge"])}</p>')
    else:
        if meal:
            label = f'{T["mealBadge"]} · {T["mealAvailable"] if in_stock else T["mealSoldOut"]}'
        else:
            label = T["inStock"] if in_stock else T["outOfStock"]
        info.append(f'<p class="mt-3 inline-flex items-center gap-2 text-sm font-semibold {"text-green-700" if in_stock else "text-gray-500"}">'
                    f'<span class="w-2 h-2 rounded-full {"bg-green-600" if in_stock else "bg-gray-400"}" aria-hidden="true"></span>{esc(label)}</p>')

    colors = [c for c in p.get("colors") or [] if c]
    if colors:
        swatches = "".join(f'<li><span class="block w-8 h-8 rounded-full border border-gray-300" style="background-color:{esc(c)}" '
                           f'title="{esc(c)}" role="img" aria-label="{esc(c)}"></span></li>' for c in colors)
        info.append(f'<div class="mt-4"><p class="text-sm font-semibold text-gray-700 mb-2">{T["availableColors"]}</p>'
                    f'<ul class="flex flex-wrap gap-2">{swatches}</ul></div>')

    specs = []
    if p.get("brand"):
        specs.append((T["brand"], p["brand"]))
    if p.get("condition"):
        specs.append((T["condition"], T["conditions"].get(p["condition"], p["condition"])))
    specs += [(k, v) for k, v in (p.get("specs") or {}).items()]
    if specs:
        rows = "".join(f'<dt class="text-gray-500">{esc(k)}</dt><dd class="font-medium text-gray-900">{esc(v)}</dd>' for k, v in specs)
        info.append(f'<div class="mt-5"><p class="text-sm font-semibold text-gray-700 mb-2">{T["productDetails"]}</p>'
                    f'<dl class="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-sm">{rows}</dl></div>')

    secondary = ("inline-flex items-center justify-center gap-2 h-11 px-4 rounded-xl border border-gray-300 bg-white text-gray-900 "
                 "text-sm font-semibold hover:border-purple-400 transition-colors")
    whatsapp = (seller or {}).get("whatsapp")
    if service:
        if listing:
            hint = (T["propertyRentHint"] if rental else T["propertySaleHint"]) if p.get("kind") == "property" \
                else (T["vehicleRentHint"] if rental else T["vehicleSaleHint"])
        else:
            hint = T["mealHint"] if meal else T["serviceHint"]
        buttons = ""
        if whatsapp:
            buttons += ('<button type="button" class="inline-flex items-center justify-center gap-2 h-12 px-4 rounded-xl bg-green-600 '
                        f'hover:bg-green-700 text-white font-bold transition-colors">{whatsapp_icon()}'
                        f'{T["bookOnWhatsApp"] if rental else T["contactWhatsApp"]}</button>')
        span = " sm:col-span-2" if seller and not whatsapp else ""
        buttons += f'<button type="button" class="{secondary} h-12{span}">{T["sendMessage"]}</button>'
        # Les dates d'une location (RentalRequestFields) arrivent avec React
        info.append('<div class="mt-6 rounded-xl border border-green-200 bg-green-50 p-4">'
                    f'<p class="text-sm text-green-950">{esc(hint)}</p><div class="mt-3 grid sm:grid-cols-2 gap-2">{buttons}</div></div>')
    else:
        disabled = "" if in_stock else " disabled"
        info.append(
            f'<div class="mt-6 flex flex-wrap gap-3"><div class="inline-flex items-center h-12 rounded-xl border border-gray-300 bg-white" role="group" aria-label="{T["quantity"]}">'
            '<button type="button" aria-label="-1" class="!min-h-0 w-11 h-full text-xl text-gray-700 hover:text-purple-700">−</button>'
            '<span class="price w-10 text-center text-lg" aria-live="polite">1</span>'
            '<button type="button" aria-label="+1" class="!min-h-0 w-11 h-full text-xl text-gray-700 hover:text-purple-700">+</button></div>'
            f'<button{disabled} class="flex-1 min-w-[12rem] h-12 rounded-xl bg-purple-700 hover:bg-purple-800 disabled:bg-gray-200 disabled:text-gray-700 '
            f'text-white font-bold inline-flex items-center justify-center gap-2 transition-colors">{icon("cart", "w-5 h-5", 2.2)}{T["addToCart"]}</button></div>'
            f'<button{disabled} class="mt-3 w-full h-12 rounded-xl border-2 border-purple-700 text-purple-800 hover:bg-purple-50 disabled:border-gray-300 '
            f'disabled:text-gray-500 disabled:bg-transparent font-bold transition-colors">{T["buyNow"]}</button>'
        )

    if seller:
        shop = seller.get("businessName") or ""
        avatar = (f'<img src="{esc(seller["logoUrl"])}" alt="" class="w-full h-full object-cover">'
                  if seller.get("logoUrl") else esc(shop[:1].upper()))
        place = ", ".join(v for v in (seller.get("city"), seller.get("region")) if v)
        where = (f'<p class="mt-0.5 flex items-center gap-1 text-sm text-gray-600">{icon("pin", "w-4 h-4 shrink-0")}{esc(place)}</p>'
                 if place else "")
        contact = ""
        if not service:
            wa = ('<button class="inline-flex items-center justify-center gap-2 h-11 px-4 rounded-xl bg-green-600 hover:bg-green-700 '
                  f'text-white text-sm font-semibold transition-colors">{whatsapp_icon()}{T["contactWhatsApp"]}</button>') if whatsapp else ""
            contact = f'<div class="mt-4 grid sm:grid-cols-2 gap-2">{wa}<button class="{secondary}">{T["sendMessage"]}</button></div>'
        info.append(
            f'<section class="mt-8 p-5 rounded-xl bg-white border border-gray-200" aria-label="{T["soldBy"]}"><div class="flex items-center gap-4">'
            '<div class="shrink-0 w-12 h-12 rounded-full bg-purple-100 text-purple-800 flex items-center justify-center text-xl font-extrabold overflow-hidden" aria-hidden="true">'
            f'{avatar}</div><div class="min-w-0 flex-1"><p class="text-xs text-gray-500">{T["soldBy"]}</p>'
            '<button type="button" aria-haspopup="dialog" class="!min-h-0 block max-w-full text-left font-bold text-lg leading-tight hover:text-purple-700 hover:underline underline-offset-4 truncate">'
            f'{esc(shop)}</button>{where}</div></div>'
            '<div class="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm font-semibold">'
            '<button type="button" aria-haspopup="dialog" class="!min-h-0 inline-flex items-center gap-1.5 py-1.5 text-purple-800 hover:underline underline-offset-4">'
            f'{icon("info", "w-4 h-4")}{T["aboutShop"]}</button>'
            '<a class="inline-flex items-center py-1.5 text-purple-800 hover:underline underline-offset-4" '
            f'href="/seller/{esc(seller.get("slug") or seller.get("id"))}">{T["visitShop"]}</a></div>{contact}</section>'
        )

    # Place des boutons de partage (ShareButtons.js, ajoutés par React) : la
    # description ne bouge pas à leur arrivée
    info.append('<div class="mt-5" aria-hidden="true"><p class="text-sm font-semibold text-gray-700 mb-2">Partager</p>'
                '<div class="flex flex-wrap items-center gap-2"><span class="inline-flex w-11 h-11"></span></div></div>')

    if p.get("description"):
        info.append(f'<section class="mt-10"><h2 class="text-xl font-extrabold mb-3">{T["description"]}</h2>'
                    f'<p class="text-gray-700 leading-relaxed whitespace-pre-line max-w-[68ch]">{esc(p["description"])}</p></section>')

    main = (
        f'<main class="container mx-auto px-4 pt-5 sm:pt-8 pb-14">{breadcrumb}'
        '<div class="grid lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] gap-8 lg:gap-12 items-start">'
        f'{photos}<div>{"".join(info)}</div></div></main>'
    )
    return shell(main)
