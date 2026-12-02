import React, { useState, useEffect } from "react";

export const PLAY_STORE_URL =
  "https://play.google.com/store/apps/details?id=nengoo.com";
const PLAY_PACKAGE_ID = "nengoo.com";

// Visiteur parti vers le Play Store : on ne lui repropose pas l'app
const SENT_TO_STORE_KEY = "nengoo_play_store_clicked";

const isAndroidPhone = () =>
  /Android/i.test(navigator.userAgent) && /Mobile/i.test(navigator.userAgent);

// Déjà dans une app (PWA installée, ancienne app TWA) : rien à proposer
const isStandalone = () =>
  window.matchMedia("(display-mode: standalone)").matches;

// Chrome Android sait dire si l'app du Play Store est installée, à condition
// que manifest.json la déclare (related_applications) et que l'app déclare
// le site en retour (asset_statements). Ailleurs : on ne peut pas savoir.
const isPlayAppInstalled = async () => {
  if (!navigator.getInstalledRelatedApps) return false;
  try {
    const apps = await navigator.getInstalledRelatedApps();
    return apps.some(
      (app) => app.platform === "play" && app.id === PLAY_PACKAGE_ID
    );
  } catch {
    return false;
  }
};

/**
 * Propose l'app Android du Play Store aux visiteurs sur téléphone Android
 * qui ne l'ont pas encore installée. Le lien Play Store n'a pas de sens sur
 * iPhone ou ordinateur : rien n'y est affiché.
 */
const PWAInstallPrompt = () => {
  const [show, setShow] = useState(false);

  useEffect(() => {
    if (!isAndroidPhone() || isStandalone()) return;
    if (window.__nengooAppPromptDismissed) return;
    try {
      if (localStorage.getItem(SENT_TO_STORE_KEY)) return;
    } catch {
      // stockage indisponible (navigation privée) : on affiche quand même
    }

    let cancelled = false;
    isPlayAppInstalled().then((installed) => {
      if (!cancelled && !installed) setShow(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Fermé : ne pas reproposer au prochain passage sur l'accueil
  const dismiss = () => {
    window.__nengooAppPromptDismissed = true;
    setShow(false);
  };

  const openStore = () => {
    try {
      localStorage.setItem(SENT_TO_STORE_KEY, String(Date.now()));
    } catch {
      // ignoré
    }
    setShow(false);
  };

  if (!show) return null;

  return (
    <section
      aria-labelledby="app-prompt-title"
      // Juste au-dessus de la barre de navigation du bas (4rem + zone sûre) ;
      // en paysage la barre est masquée (md:hidden) : calée en bas, centrée.
      className="app-prompt-in fixed bottom-[calc(4.5rem+env(safe-area-inset-bottom))] left-3 right-3 z-[60] mx-auto max-w-md rounded-2xl border border-gray-200 bg-white text-gray-900 shadow-lg md:bottom-4"
    >
      <div className="flex items-start gap-3 p-4 pb-3">
        <img
          src="/icons/icon-v2-192x192.png"
          alt=""
          width="48"
          height="48"
          className="h-12 w-12 flex-shrink-0 rounded-xl ring-1 ring-gray-200"
        />
        <div className="min-w-0">
          <h2
            id="app-prompt-title"
            className="text-base font-semibold leading-snug"
          >
            L'app Nengoo sur Google Play
          </h2>
          <p className="mt-0.5 text-sm leading-snug text-gray-600">
            Recevez une notification quand un vendeur vous répond ou que
            votre commande avance.
          </p>
        </div>
      </div>
      <div className="flex items-center justify-end gap-2 px-2 pb-2">
        <button
          type="button"
          onClick={dismiss}
          className="h-12 whitespace-nowrap rounded-xl px-4 text-sm font-semibold text-gray-700 hover:bg-gray-100"
        >
          Plus tard
        </button>
        <a
          href={PLAY_STORE_URL}
          target="_blank"
          rel="noopener noreferrer"
          onClick={openStore}
          className="inline-flex h-12 items-center whitespace-nowrap rounded-xl bg-purple-700 px-5 text-sm font-semibold text-white hover:bg-purple-800"
        >
          Installer
        </a>
      </div>
    </section>
  );
};

export default PWAInstallPrompt;
