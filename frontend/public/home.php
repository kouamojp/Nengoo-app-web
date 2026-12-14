<?php
// Accueil (/) : index.html avec la page déjà remplie et les réglages du
// carrousel dedans.
//
// Sans ce relais, le navigateur reçoit une page vide : rien ne s'affiche tant
// que le script de l'application n'est pas téléchargé et exécuté, puis les
// produits et catégories sont encore demandés à l'API. Ici, le backend
// (GET /api/seo/page?path=/, voir backend/prerender.py) fournit le HTML de
// l'accueil et les données qui ont servi à le produire : l'application
// démarre avec (window.__nengooPage, src/lib/pagePreload.js). La première
// image du carrousel, la plus grande de l'écran, est préchargée dès la
// lecture du HTML et Homepage.js lit les réglages sans appel réseau
// (window.__nengooHomeData).
//
// Page gardée 2 minutes en cache ; expirée, elle est encore servie pendant
// que la suivante se prépare. Backend en panne : dernière version connue,
// sinon les seuls réglages du carrousel, sinon index.html tel quel (la page
// fait alors les appels elle-même).

$backend = getenv('NENGOO_BACKEND') ?: 'https://backend.nengoo.com';
$ttl = 120;
$cacheFile = rtrim(sys_get_temp_dir(), '/\\') . '/nengoo-home-settings.json';
$pageCacheFile = rtrim(sys_get_temp_dir(), '/\\') . '/nengoo-home-page.json';

// Largeurs affichées du carrousel : identiques à HeroCarousel.js
$sizes = '(min-width: 1024px) 46vw, (min-width: 640px) 576px, calc(100vw - 2rem)';

$html = @file_get_contents(__DIR__ . '/index.html');
if ($html === false) {
    http_response_code(500);
    exit;
}

header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-cache');

function nengoo_fetch_settings($url, $timeout = 2)
{
    if (!function_exists('curl_init')) {
        return null;
    }
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 1,
        CURLOPT_TIMEOUT => $timeout,
        CURLOPT_USERAGENT => 'nengoo-home',
    ]);
    $body = curl_exec($ch);
    $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    if ($body === false || $code !== 200) {
        return null;
    }
    $data = json_decode($body, true);
    return is_array($data) ? $data : null;
}

// Fin de la réponse envoyée au visiteur avant la suite du script (LiteSpeed, PHP-FPM)
function nengoo_finish_request()
{
    if (function_exists('litespeed_finish_request')) {
        litespeed_finish_request();
        return true;
    }
    if (function_exists('fastcgi_finish_request')) {
        fastcgi_finish_request();
        return true;
    }
    return false;
}

// Page pré-remplie : { status, body, preload: { home: réglages, … } }
$page = null;
$pageSource = $backend . '/api/seo/page?path=%2F';
$pageCached = @file_get_contents($pageCacheFile);
$pageCachedData = $pageCached !== false ? json_decode($pageCached, true) : null;
if (!is_array($pageCachedData) || empty($pageCachedData['body'])) {
    $pageCachedData = null;
}
$canFinish = function_exists('litespeed_finish_request') || function_exists('fastcgi_finish_request');
if ($pageCachedData && @filemtime($pageCacheFile) > time() - $ttl) {
    $page = $pageCachedData;
} elseif ($pageCachedData && $canFinish) {
    // Version expirée servie tout de suite, remplacée une fois la page envoyée
    $page = $pageCachedData;
    register_shutdown_function(function () use ($pageSource, $pageCacheFile) {
        nengoo_finish_request();
        $fresh = nengoo_fetch_settings($pageSource, 6);
        if (is_array($fresh) && !empty($fresh['body'])) {
            @file_put_contents($pageCacheFile, json_encode($fresh), LOCK_EX);
        }
    });
} else {
    $fresh = nengoo_fetch_settings($pageSource, 4);
    if (is_array($fresh) && !empty($fresh['body'])) {
        @file_put_contents($pageCacheFile, json_encode($fresh), LOCK_EX);
        $page = $fresh;
    } else {
        $page = $pageCachedData; // ancienne version plutôt que rien
    }
}

$data = null;
if ($page && isset($page['preload']['home']) && is_array($page['preload']['home'])) {
    $data = $page['preload']['home'];
}
$cached = $data === null ? @file_get_contents($cacheFile) : false;
$cachedData = $cached !== false ? json_decode($cached, true) : null;
$fresh = is_array($cachedData) && @filemtime($cacheFile) > time() - $ttl;

if ($data !== null) {
    // Réglages venus avec la page
} elseif ($fresh) {
    $data = $cachedData;
} else {
    $data = nengoo_fetch_settings($backend . '/api/settings/homepage');
    if ($data !== null) {
        @file_put_contents($cacheFile, json_encode($data), LOCK_EX);
    } elseif (is_array($cachedData)) {
        $data = $cachedData; // ancienne version plutôt que rien
    }
}

if (!is_array($data)) {
    echo $html;
    exit;
}

$inject = '';

// Première image : préchargée en priorité haute, même choix de taille que la page
// (versions réduites de backend/image_variants.py : AVIF, sinon WebP, sinon l'originale)
$source = (isset($data['heroSources'][0]) && is_array($data['heroSources'][0])) ? $data['heroSources'][0] : [];
$original = (isset($data['heroImages'][0]) && is_string($data['heroImages'][0])) ? $data['heroImages'][0] : '';
$srcset = '';
$attrs = '';
if (!empty($source['avif']) && is_string($source['avif'])) {
    $srcset = $source['avif'];
    $attrs = ' type="image/avif"';
} elseif (!empty($source['webp']) && is_string($source['webp'])) {
    $srcset = $source['webp'];
}
if ($srcset !== '') {
    $inject .= '<link rel="preload" as="image" fetchpriority="high"' . $attrs
        . ' imagesrcset="' . htmlspecialchars($srcset, ENT_QUOTES) . '"'
        . ' imagesizes="' . htmlspecialchars($sizes, ENT_QUOTES) . '">';
} elseif (preg_match('#^https?://#', $original)) {
    $inject .= '<link rel="preload" as="image" fetchpriority="high" href="'
        . htmlspecialchars($original, ENT_QUOTES) . '">';
}

// Réglages lus par public/index.html puis Homepage.js (« < » échappé : pas de </script> possible)
$json = json_encode($data, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_UNESCAPED_SLASHES);
$inject .= '<script>window.__nengooHomeData=' . $json . ';</script>';

// Juste après <meta name="viewport"> : avant, le navigateur choisirait la
// taille de l'image pour un écran de 980 px de large (et <meta charset> doit
// rester dans les premiers octets du document)
$replacement = str_replace(['\\', '$'], ['\\\\', '\\$'], $inject);
$count = 0;
$out = preg_replace('#(<meta name="viewport"[^>]*>)#i', '$1' . $replacement, $html, 1, $count);
if (!$count) {
    $out = preg_replace('#(<meta charset="utf-8"\s*/?>)#i', '$1' . $replacement, $html, 1, $count);
}
if (!$count) {
    echo $html;
    exit;
}

// Accueil déjà rempli dans #root, avec ses données
if ($page) {
    $root = '<div id="root">' . (string) $page['body'] . '</div>';
    if (!empty($page['preload']) && is_array($page['preload'])) {
        $pageJson = json_encode($page['preload'], JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if ($pageJson !== false) {
            $root .= '<script>window.__nengooPage=' . $pageJson . ';</script>';
        }
    }
    $root = str_replace(['\\', '$'], ['\\\\', '\\$'], $root);
    $filled = preg_replace('#<div id="root">\s*</div>#i', $root, $out, 1);
    if (is_string($filled)) {
        $out = $filled;
    }
}
echo $out;
