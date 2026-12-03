import { isListing, isProperty, isRental, offerOf } from './productRules';
import { trackContactSeller } from './analytics';

export const API_URL = process.env.REACT_APP_API_BASE_URL || 'http://127.0.0.1:8001/api';

/**
 * Numéro au format attendu par wa.me : indicatif pays compris, chiffres seuls,
 * sans « + » ni « 00 ». Les vendeurs ont enregistré leur numéro dans des
 * formats variés ; un numéro camerounais local (9 chiffres commençant par 6
 * ou 2) reçoit l'indicatif 237. null s'il n'y a pas de numéro exploitable
 * (ancien compte identifié par un e-mail, par exemple). Même règle que l'app
 * mobile (PhoneFormatter.whatsappDigits).
 */
export const whatsappDigits = (phone) => {
  let digits = String(phone || '').replace(/\D/g, '');
  if (digits.startsWith('00')) digits = digits.slice(2);
  if (digits.length === 9 && /^[62]/.test(digits)) digits = `237${digits}`;
  if (digits.length < 8 || digits.length > 15) return null;
  return digits;
};

/** Lien https://wa.me/…, ou null si le numéro est inutilisable. */
export const whatsappUrl = (phone, message = '') => {
  const digits = whatsappDigits(phone);
  if (!digits) return null;
  return message
    ? `https://wa.me/${digits}?text=${encodeURIComponent(message)}`
    : `https://wa.me/${digits}`;
};

/** Ouvre la conversation ; prévient l'utilisateur si le numéro est inutilisable. */
export const openWhatsApp = (phoneNumber, message = '') => {
  const url = whatsappUrl(phoneNumber, message);
  if (!url) {
    window.alert("Ce vendeur n'a pas encore de numéro WhatsApp valide.");
    return false;
  }
  window.open(url, '_blank', 'noopener');
  return true;
};

export const formatPhoneForWhatsApp = (phone) => whatsappDigits(phone) || '';

const SITE_URL = process.env.REACT_APP_SITE_URL || 'https://www.nengoo.com';

/** Date ISO (2026-12-24) en toutes lettres courtes : « 24/12/2026 ». */
const shortDate = (iso) => (iso ? iso.split('-').reverse().join('/') : '…');

/**
 * Message d'une demande de location (bien ou véhicule) : dates choisies sur
 * la fiche (from, to), voyageurs, estimation. Sans dates : « … » à compléter.
 */
const rentalMessage = (product, productName, productUrl, request = {}) => {
  const offer = offerOf(product);
  const lines = [`Bonjour ! Je souhaite louer « ${productName} » sur Nengoo : ${productUrl}.`];
  if (offer === 'rent_month') {
    lines.push(`Entrée souhaitée : ${shortDate(request.from)}. Durée : …`);
  } else {
    const [start, end] = offer === 'rent_night' ? ['Arrivée', 'Départ'] : ['Début', 'Fin'];
    lines.push(`${start} : ${shortDate(request.from)} · ${end} : ${shortDate(request.to)}.`);
  }
  if (isProperty(product) && request.guests) lines.push(`Voyageurs : ${request.guests}.`);
  if (request.estimate) lines.push(`Estimation : ${request.estimate}.`);
  lines.push('Est-ce disponible ? Quelles sont les conditions (caution, horaires) ? Merci !');
  return lines.join('\n');
};

export const generateProductWhatsAppMessage = (product, language, request) => {
  const productName = typeof product.name === 'object' ? product.name[language] : product.name;
  const slug = product.slug || product.id;
  const productUrl = `${SITE_URL}/product/${slug}`;
  if (isListing(product)) {
    if (isRental(product)) return rentalMessage(product, productName, productUrl, request);
    const what = isProperty(product) ? 'ce bien' : 'ce véhicule';
    return `Bonjour ! ${what[0].toUpperCase()}${what.slice(1)} m'intéresse : « ${productName} » sur Nengoo : ${productUrl}. Est-il toujours disponible ? Quand pourrais-je ${isProperty(product) ? 'le visiter' : 'le voir'} ? Merci !`;
  }
  if (product.kind === 'meal') {
    return `Bonjour ! Je souhaite commander « ${productName} » sur Nengoo : ${productUrl}. Quantité : … Heure et lieu de livraison ou de retrait : … Merci !`;
  }
  if (product.kind === 'service') {
    return `Bonjour ! Je suis intéressé(e) par votre service "${productName}" sur Nengoo : ${productUrl}. Pourriez-vous me donner vos disponibilités et vos conditions ? Merci !`;
  }
  return `Bonjour! Je suis intéressé(e) par votre produit "${productName}" sur Nengoo: ${productUrl}. Pourriez-vous me donner plus d'informations? Merci!`;
};

/**
 * Contact du vendeur sur WhatsApp à propos d'une annonce : le clic est
 * enregistré (statistiques « Contacts WhatsApp » de l'admin) sans retarder
 * l'ouverture de WhatsApp.
 */
export const contactSellerOnWhatsApp = ({ product, whatsapp, sellerId, sellerName, language, request }) => {
  const productName = typeof product.name === 'object' ? product.name[language] : product.name;
  fetch(`${API_URL}/analytics/whatsapp-click`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      productId: product.id,
      productName,
      sellerId: sellerId || product.sellerId,
      sellerName: sellerName || product.sellerName,
    }),
  }).catch(() => {});
  const opened = openWhatsApp(whatsapp, generateProductWhatsAppMessage(product, language, request));
  // Conversion Google seulement si WhatsApp s'est vraiment ouvert (numéro valide)
  if (opened) trackContactSeller({ product: { ...product, sellerName: sellerName || product.sellerName } });
  return opened;
};

export const createSlug = (text) => {
  if (!text) return "";
  return text
    .toString()
    .toLowerCase()
    .normalize("NFD") // Remove accents
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .replace(/\s+/g, "-") // Replace spaces with -
    .replace(/[^\w-]+/g, "") // Remove all non-word chars
    .replace(/--+/g, "-"); // Replace multiple - with single -
};
