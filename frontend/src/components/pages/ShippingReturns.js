import React from 'react';
import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router-dom';
import Header from '../layout/Header';
import Footer from '../layout/Footer';

// Engagements de Nengoo envers les acheteurs. Google Merchant Center les
// compare à ses propres réglages (livraison, retours) : changer une valeur ici
// demande de la changer aussi là-bas.
const DELIVERY_DAYS = '1 à 5 jours ouvrés';
const RETURN_DAYS = 7;
const REFUND_DAYS = 7;
const SELLER_REPLY_HOURS = 48;
const CONTACT_EMAIL = 'contact@nengoo.com';
const LAST_UPDATED = '2026-12-02';

const ShippingReturns = (props) => {
  const { language } = props;

  return (
    <>
      <Helmet>
        <title>Livraison et retours — Nengoo</title>
        <meta
          name="description"
          content={`Livraison à domicile ou retrait gratuit en point relais au Cameroun, paiement à la livraison, retour sous ${RETURN_DAYS} jours : comment se passent vos commandes sur Nengoo.`}
        />
        <link rel="canonical" href="https://www.nengoo.com/livraison-retours" />
      </Helmet>
      <div className="min-h-screen bg-gray-50 text-left">
        <Header {...props} />

        <main className="container mx-auto px-4 pt-8 sm:pt-12 pb-14">
          <article className="max-w-[72ch] mx-auto">
            <header className="pb-6 mb-8 border-b border-gray-200">
              <h1 className="font-display text-4xl sm:text-5xl text-purple-950">Livraison et retours</h1>
              <p className="mt-3 text-sm text-gray-500">
                Dernière mise à jour :{' '}
                <time dateTime={LAST_UPDATED}>
                  {/* midi : la date reste la même quel que soit le fuseau horaire */}
                  {new Date(`${LAST_UPDATED}T12:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}
                </time>
              </p>
            </header>

            <div className="policy-content">
              <p>
                Nengoo est une marketplace : chaque article est vendu et expédié par la boutique
                qui le propose, dont le nom figure sur la fiche produit. Nengoo met en relation
                acheteurs et vendeurs, suit les commandes et intervient en cas de litige.
              </p>

              <h2 id="livraison">Livraison</h2>
              <p>Nous livrons partout au Cameroun. À la commande, vous choisissez :</p>
              <ul>
                <li>
                  <strong>La livraison à domicile</strong>, assurée par le vendeur ou par un livreur
                  partenaire. Ses frais sont fixés par chaque vendeur et affichés dans votre panier
                  avant que vous ne validiez la commande. Une commande passée chez plusieurs
                  vendeurs arrive en plusieurs colis, chacun avec ses propres frais.
                </li>
                <li>
                  <strong>Le retrait en point de retrait</strong>, toujours gratuit. Consultez la{' '}
                  <Link to="/pickup-points">carte des points de retrait</Link> pour trouver le plus proche.
                </li>
              </ul>
              <p>
                Le vendeur confirme votre commande puis prépare le colis. Comptez en général{' '}
                {DELIVERY_DAYS} entre la confirmation et la remise du colis, selon la ville et le
                vendeur. Vous suivez chaque étape sur la page{' '}
                <Link to="/suivi-commande">Suivre ma commande</Link>.
              </p>
              <p>
                Pour chaque commande, vous recevez un code de retrait à 6 chiffres. Donnez-le au
                livreur ou au point de retrait au moment où vous recevez votre colis, pas avant.
              </p>

              <h2 id="paiement">Paiement</h2>
              <p>
                Vous payez à la livraison, en espèces, au moment où vous recevez votre colis.
                Ouvrez-le et vérifiez-le avant de payer : si l'article est abîmé ou ne correspond pas
                à la fiche, vous pouvez le refuser, sans rien payer.
              </p>

              <h2 id="retours">Retours</h2>
              <p>
                Vous disposez de {RETURN_DAYS} jours après la réception pour retourner un article
                acheté sur Nengoo, s'il n'a pas été utilisé et se trouve dans son emballage d'origine.
              </p>
              <ul>
                <li>
                  <strong>Article défectueux, abîmé ou différent de la fiche :</strong> le retour est
                  gratuit, le vendeur reprend l'article à ses frais et vous rembourse en totalité,
                  frais de livraison compris.
                </li>
                <li>
                  <strong>Vous avez changé d'avis :</strong> les frais de retour sont à votre charge
                  et l'article vous est remboursé, sans les frais de livraison de départ.
                </li>
              </ul>
              <p>Ne peuvent pas être retournés, sauf s'ils sont défectueux :</p>
              <ul>
                <li>les plats et les produits alimentaires ou périssables ;</li>
                <li>les produits d'hygiène et de beauté dont l'emballage a été ouvert ;</li>
                <li>les articles faits sur mesure ou personnalisés à votre demande ;</li>
                <li>les documents numériques une fois téléchargés.</li>
              </ul>
              <p>
                Les services, les biens immobiliers et les véhicules ne se commandent pas sur le site :
                leurs conditions se fixent directement avec le vendeur.
              </p>

              <h3>Demander un retour</h3>
              <ol>
                <li>
                  Écrivez au vendeur sur WhatsApp, depuis la fiche produit ou sa boutique, en donnant
                  votre numéro de commande et la raison du retour, avec une photo si l'article est abîmé.
                </li>
                <li>
                  Le vendeur vous indique comment lui rendre l'article : passage d'un livreur ou
                  dépôt dans un point de retrait.
                </li>
                <li>
                  Sans réponse du vendeur sous {SELLER_REPLY_HOURS} heures, écrivez-nous à{' '}
                  <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> : nous prenons le relais.
                </li>
              </ol>

              <h2 id="remboursement">Remboursement</h2>
              <p>
                Le remboursement est fait dans les {REFUND_DAYS} jours suivant la réception de
                l'article retourné par le vendeur, par Mobile Money (MTN MoMo ou Orange Money) ou en
                espèces si vous le préférez. Votre commande passe alors au statut « Remboursée ».
              </p>

              <h2 id="contact">Nous contacter</h2>
              <p>
                Pour toute question sur une livraison ou un retour, écrivez-nous à{' '}
                <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> en précisant votre numéro de commande.
              </p>
            </div>

            <p className="mt-12 pt-6 border-t border-gray-200">
              <Link to="/" className="font-semibold text-purple-700 hover:text-purple-900 hover:underline underline-offset-4">
                Retour à l'accueil
              </Link>
            </p>
          </article>
        </main>

        <Footer language={language} />
      </div>
    </>
  );
};

export default ShippingReturns;
