import React, { useId } from 'react';
import { numberFormat } from '../../lib/numberFormat';
import { isProperty, offerOf, rentalCount } from '../../lib/productRules';

const formatPrice = (price) => numberFormat('fr-FR', {
  style: 'currency',
  currency: 'XAF',
  minimumFractionDigits: 0,
}).format(price);

const today = () => new Date().toISOString().slice(0, 10);

/**
 * Estimation d'une location (« 3 nuits · environ 75 000 FCFA »), ou '' tant
 * que les dates ne sont pas choisies. Reprise dans le message WhatsApp.
 */
export const rentalEstimate = (product, request, t) => {
  const count = rentalCount(product, request.from, request.to);
  if (!count) return '';
  const price = product.promoPrice > 0 ? product.promoPrice : product.price;
  return t.stayEstimate(count, t.perUnit[offerOf(product)], formatPrice(count * price));
};

/**
 * Dates d'une location (bien ou véhicule), et voyageurs pour un logement :
 * le client les choisit avant d'écrire au vendeur sur WhatsApp. Rien n'est
 * réservé sur Nengoo, le vendeur confirme lui-même.
 */
const RentalRequestFields = ({ product, value, onChange, t }) => {
  const id = useId();
  const offer = offerOf(product);
  const set = (field) => (e) => onChange({ ...value, [field]: e.target.value });
  const monthly = offer === 'rent_month';
  const [startLabel, endLabel] = offer === 'rent_night' ? [t.checkIn, t.checkOut] : [t.rentStart, t.rentEnd];
  const estimate = rentalEstimate(product, value, t);

  return (
    <div className="mt-3 space-y-3">
      <div className={`grid gap-2 ${monthly ? 'grid-cols-1 sm:grid-cols-2' : 'grid-cols-2'}`}>
        <label className="block text-sm" htmlFor={`${id}-from`}>
          <span className="block font-semibold text-gray-800 mb-1">{monthly ? t.moveIn : startLabel}</span>
          <input
            id={`${id}-from`}
            type="date"
            min={today()}
            value={value.from}
            onChange={set('from')}
            className="w-full h-11 px-3 rounded-lg border border-gray-300 bg-white"
          />
        </label>
        {!monthly && (
          <label className="block text-sm" htmlFor={`${id}-to`}>
            <span className="block font-semibold text-gray-800 mb-1">{endLabel}</span>
            <input
              id={`${id}-to`}
              type="date"
              min={value.from || today()}
              value={value.to}
              onChange={set('to')}
              className="w-full h-11 px-3 rounded-lg border border-gray-300 bg-white"
            />
          </label>
        )}
        {isProperty(product) && offer === 'rent_night' && (
          <label className="block text-sm col-span-2 sm:col-span-1" htmlFor={`${id}-guests`}>
            <span className="block font-semibold text-gray-800 mb-1">{t.guests}</span>
            <input
              id={`${id}-guests`}
              type="number"
              min="1"
              max="50"
              inputMode="numeric"
              value={value.guests}
              onChange={set('guests')}
              className="w-full h-11 px-3 rounded-lg border border-gray-300 bg-white"
            />
          </label>
        )}
      </div>
      {estimate && <p className="text-sm font-semibold text-green-950" aria-live="polite">{estimate}</p>}
    </div>
  );
};

export default RentalRequestFields;
