import React, { useId, useState } from 'react';
import { byDistance } from '../../lib/pickupDistance';
import { PinIcon } from '../ui/Icons';

/**
 * Choix du point de retrait pour le tri « Près d'un point de retrait » : dans
 * la liste, ou le plus proche de la position du client. La position reste
 * dans le navigateur (comme sur la page des points de retrait).
 */
const PickupSortPicker = ({ points, value, onChange, t }) => {
  const id = useId();
  const [locating, setLocating] = useState(false);
  const [locateError, setLocateError] = useState(false);
  const current = points.find(p => p.id === value);

  const locate = () => {
    if (!navigator.geolocation) {
      setLocateError(true);
      return;
    }
    setLocating(true);
    setLocateError(false);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const nearest = byDistance(points, {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        })[0];
        if (nearest) onChange(nearest.id);
        setLocating(false);
      },
      () => {
        setLocating(false);
        setLocateError(true);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  };

  if (points.length === 0) {
    return <p className="mb-5 text-sm text-gray-600">{t.pickupSortNone}</p>;
  }

  return (
    <div className="mb-5 p-3 sm:p-4 bg-white rounded-xl border border-gray-200">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex-1 min-w-[14rem] text-sm" htmlFor={`${id}-point`}>
          <span className="block font-semibold text-gray-800 mb-1">{t.pickupSortLabel}</span>
          <select
            id={`${id}-point`}
            value={value || ''}
            onChange={(e) => onChange(e.target.value)}
            className="w-full h-10 pl-3 pr-8 rounded-lg border border-gray-300 bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-purple-500"
          >
            <option value="" disabled>{t.pickupSortChoose}</option>
            {points.map(p => (
              <option key={p.id} value={p.id}>{p.city ? `${p.name} — ${p.city}` : p.name}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={locate}
          disabled={locating}
          className="inline-flex items-center gap-2 h-10 px-4 rounded-full border border-purple-700 text-purple-800 text-sm font-semibold hover:bg-purple-50 disabled:opacity-60"
        >
          <PinIcon className="w-4 h-4" />
          {locating ? t.pickupSortLocating : t.pickupSortLocate}
        </button>
      </div>
      <p className="mt-2 text-sm text-gray-700" aria-live="polite">
        {locateError ? t.pickupSortLocateError : current ? t.pickupSortHint(current.name) : ''}
      </p>
    </div>
  );
};

export default PickupSortPicker;
