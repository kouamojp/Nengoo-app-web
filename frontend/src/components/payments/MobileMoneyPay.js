import React, { useEffect, useRef, useState } from 'react';
import { api, formatFCFA, OPERATOR_STYLE } from '../../lib/documents';
import { BusyLabel } from '../ui/Spinner';

// Paiement Mobile Money en ligne (SasPay, backend/routers/mobile_payments.py) :
// le client choisit son opérateur et son numéro, reçoit la demande sur son
// téléphone et la valide avec son code secret. L'écran attend la confirmation.

const POLL_EVERY_MS = 4000;
const GIVE_UP_AFTER_MS = 3 * 60 * 1000;

export const MOBILE_PAY_TEXT = {
  fr: {
    operator: 'Opérateur',
    phone: 'Numéro Mobile Money',
    phoneHint: 'Le numéro qui va payer, par exemple 6XX XX XX XX.',
    pay: (amount) => `Payer ${amount}`,
    sending: 'Envoi de la demande…',
    waitingTitle: 'Validez le paiement sur votre téléphone',
    waitingText: (amount, op) => `Une demande de ${amount} a été envoyée sur votre téléphone (${op}). Composez votre code secret pour confirmer.`,
    orangeHint: 'Orange Money : si rien ne s\'affiche, ouvrez le menu Orange Money (#150#) pour voir la demande en attente.',
    mtnHint: 'MTN MoMo : si rien ne s\'affiche, ouvrez le menu MoMo (*126#) pour voir la demande en attente.',
    checkoutLink: 'Terminer le paiement',
    stillWaiting: 'Toujours aucune confirmation. Si vous avez validé, patientez encore un peu ; sinon, renvoyez la demande.',
    check: 'Vérifier',
    resend: 'Renvoyer la demande',
    paidTitle: 'Paiement confirmé',
    failedTitle: 'Paiement non abouti',
    review: 'Le montant reçu ne correspond pas : l\'équipe Nengoo vérifie et vous recontacte.',
    retry: 'Réessayer',
    changeNumber: 'Changer de numéro',
    secure: 'Paiement sécurisé par SasPay. Nengoo ne voit jamais votre code secret.',
  },
  en: {
    operator: 'Operator',
    phone: 'Mobile Money number',
    phoneHint: 'The number that will pay, for example 6XX XX XX XX.',
    pay: (amount) => `Pay ${amount}`,
    sending: 'Sending the request…',
    waitingTitle: 'Approve the payment on your phone',
    waitingText: (amount, op) => `A ${amount} request was sent to your phone (${op}). Enter your PIN to confirm.`,
    orangeHint: 'Orange Money: if nothing shows up, open the Orange Money menu (#150#) to see the pending request.',
    mtnHint: 'MTN MoMo: if nothing shows up, open the MoMo menu (*126#) to see the pending request.',
    checkoutLink: 'Finish the payment',
    stillWaiting: 'Still no confirmation. If you approved it, wait a little longer; otherwise, send the request again.',
    check: 'Check',
    resend: 'Send the request again',
    paidTitle: 'Payment confirmed',
    failedTitle: 'Payment not completed',
    review: 'The amount received does not match: the Nengoo team is checking and will contact you.',
    retry: 'Try again',
    changeNumber: 'Change number',
    secure: 'Secure payment by SasPay. Nengoo never sees your PIN.',
  },
};

const OPERATORS = [
  { id: 'mtn', short: 'MTN', label: 'MTN Mobile Money' },
  { id: 'orange', short: 'Orange', label: 'Orange Money' },
];

// 2376XXXXXXXX → 6XX XX XX XX (saisie locale)
const localNumber = (raw = '') => {
  const digits = raw.replace(/\D/g, '');
  const local = digits.startsWith('237') && digits.length === 12 ? digits.slice(3) : digits;
  return local.replace(/^(\d{3})(\d{2})(\d{2})(\d{2})$/, '$1 $2 $3 $4');
};

/** Le paiement en ligne est-il activé (clé SasPay présente côté serveur) ? */
export const useMobilePayConfig = () => {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    let live = true;
    api('/payments/mobile/config')
      .then((data) => live && setConfig(data))
      .catch(() => live && setConfig({ enabled: false, operators: [] }));
    return () => { live = false; };
  }, []);
  return config;
};

/**
 * startPath / startBody : route qui lance le paiement (ex. /orders/mobile-payment
 * avec { orderIds }). onPaid(payment) une fois confirmé.
 */
const MobileMoneyPay = ({ amount, startPath, startBody = {}, defaultPhone = '', language = 'fr', onPaid, onBusyChange }) => {
  const t = MOBILE_PAY_TEXT[language] || MOBILE_PAY_TEXT.fr;
  const [operator, setOperator] = useState('mtn');
  const [phone, setPhone] = useState(localNumber(defaultPhone));
  const [payment, setPayment] = useState(null);
  const [step, setStep] = useState('form'); // form | waiting | paid | failed
  const [sending, setSending] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState('');
  const [slow, setSlow] = useState(false);
  const startedAt = useRef(0);
  const onPaidRef = useRef(onPaid);
  onPaidRef.current = onPaid;

  useEffect(() => { onBusyChange?.(sending || step === 'waiting'); }, [sending, step, onBusyChange]);

  const apply = (p) => {
    setPayment(p);
    if (p.status === 'paid') {
      setStep('paid');
      onPaidRef.current?.(p);
    } else if (p.status === 'failed' || p.status === 'review') {
      setStep('failed');
    }
  };

  // Attente de la confirmation : interroge le serveur, qui redemande à SasPay
  useEffect(() => {
    if (step !== 'waiting' || !payment) return undefined;
    let live = true;
    const timer = setInterval(async () => {
      if (Date.now() - startedAt.current > GIVE_UP_AFTER_MS) setSlow(true);
      try {
        const p = await api(`/payments/mobile/${payment.id}`);
        if (live) apply(p);
      } catch {
        // Réseau coupé un instant : on réessaie au tour suivant
      }
    }, POLL_EVERY_MS);
    return () => { live = false; clearInterval(timer); };
  }, [step, payment]);

  const start = async (e) => {
    e?.preventDefault();
    setSending(true);
    setError('');
    setSlow(false);
    try {
      const p = await api(startPath, { method: 'POST', body: { ...startBody, operator, phone } });
      startedAt.current = Date.now();
      setPayment(p);
      setStep(p.status === 'pending' ? 'waiting' : 'form');
      apply(p);
    } catch (err) {
      setError(err.message);
      if (err.status === 409 && /payée|paid|confirmé/i.test(err.message)) onPaidRef.current?.(null);
    } finally {
      setSending(false);
    }
  };

  const checkNow = async () => {
    setChecking(true);
    try {
      apply(await api(`/payments/mobile/${payment.id}`));
    } catch (err) {
      setError(err.message);
    } finally {
      setChecking(false);
    }
  };

  const inputClass = 'w-full h-12 px-3 rounded-lg border border-gray-300 focus:outline-none focus:ring-2 focus:ring-purple-500';
  const primary = 'h-12 px-6 rounded-full bg-purple-800 text-white font-semibold hover:bg-purple-900 disabled:opacity-60';
  const secondary = 'h-12 px-6 rounded-full border border-gray-300 font-semibold disabled:opacity-60';

  if (step === 'paid') {
    return (
      <div className="p-4 rounded-xl bg-green-50 border border-green-200" role="status">
        <p className="font-semibold text-green-900">{t.paidTitle}</p>
        <p className="mt-1 text-sm text-green-900">{formatFCFA(payment?.amount ?? amount)} · {payment?.operatorLabel}</p>
      </div>
    );
  }

  if (step === 'waiting') {
    return (
      <div className="space-y-3" aria-live="polite">
        <div className="p-4 rounded-xl bg-purple-50 border border-purple-200">
          <div className="flex items-start gap-3">
            <span className="mt-1 w-5 h-5 shrink-0 rounded-full border-2 border-purple-700 border-t-transparent animate-spin motion-reduce:animate-none" aria-hidden="true" />
            <div>
              <p className="font-semibold text-purple-950">{t.waitingTitle}</p>
              <p className="mt-1 text-sm text-gray-800">{t.waitingText(formatFCFA(payment.amount), payment.operatorLabel)}</p>
              <p className="mt-2 text-sm text-gray-700">{payment.operator === 'orange' ? t.orangeHint : t.mtnHint}</p>
              {payment.instructions && <p className="mt-2 text-sm text-gray-700 whitespace-pre-line">{payment.instructions}</p>}
              {payment.checkoutUrl && (
                <a href={payment.checkoutUrl} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block font-semibold text-purple-800 underline underline-offset-4">{t.checkoutLink}</a>
              )}
            </div>
          </div>
        </div>
        {slow && <p className="text-sm text-gray-700">{t.stillWaiting}</p>}
        {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={checkNow} disabled={checking} aria-busy={checking} className={secondary}>
            <BusyLabel busy={checking} busyText={t.check} tone="dark">{t.check}</BusyLabel>
          </button>
          {slow && <button type="button" onClick={start} disabled={sending} className={secondary}>{t.resend}</button>}
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={start} className="space-y-4">
      {step === 'failed' && payment && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200" role="alert">
          <p className="font-semibold text-red-800">{t.failedTitle}</p>
          <p className="mt-1 text-sm text-red-800">{payment.status === 'review' ? t.review : payment.failureReason}</p>
        </div>
      )}
      <fieldset>
        <legend className="text-sm font-semibold text-gray-900 mb-2">{t.operator}</legend>
        <div className="grid grid-cols-2 gap-2">
          {OPERATORS.map((o) => (
            <label key={o.id} className={`flex items-center gap-2 p-3 rounded-xl border-2 cursor-pointer ${operator === o.id ? 'border-purple-700 bg-purple-50' : 'border-gray-200'}`}>
              <input type="radio" name="mm-operator" value={o.id} checked={operator === o.id} onChange={() => setOperator(o.id)} className="accent-purple-700" />
              <span className={`px-2 py-0.5 rounded text-xs font-bold ${OPERATOR_STYLE[o.id]}`}>{o.short}</span>
              <span className="text-sm font-semibold">{o.label}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="block">
        <span className="block text-sm font-semibold text-gray-900 mb-1">{t.phone}</span>
        <div className="flex">
          <span className="inline-flex items-center px-3 rounded-l-lg border border-r-0 border-gray-300 bg-gray-50 text-gray-700">+237</span>
          <input type="tel" inputMode="tel" autoComplete="tel-national" value={phone} onChange={(e) => setPhone(e.target.value)}
                 required className={`${inputClass} rounded-l-none`} aria-describedby="mm-phone-hint" />
        </div>
        <span id="mm-phone-hint" className="block mt-1 text-xs text-gray-600">{t.phoneHint}</span>
      </label>
      {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
      <button type="submit" disabled={sending || !phone.trim()} aria-busy={sending} className={`${primary} w-full`}>
        <BusyLabel busy={sending} busyText={t.sending}>{step === 'failed' ? t.retry : t.pay(formatFCFA(amount))}</BusyLabel>
      </button>
      <p className="text-xs text-gray-500">{t.secure}</p>
    </form>
  );
};

export default MobileMoneyPay;
