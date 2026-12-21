/* PREPARATION ONLY: must replace the legacy head bootstrap before activation.
 * Does not certify GA4 Enhanced Measurement, automatic attribution or network payloads.
 */
(function (window, document) {
  'use strict';
  if (window.ipdAnalytics) return;
  var key = 'ipd_google_consent_v1';
  var id = 'G-BB9SWKE384';
  var origin = 'https://ibizaprivatedrivers.com';
  var granted = false;
  var configured = false;
  var pageSent = false;
  var pending = false;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  window.gtag('consent', 'default', {
    analytics_storage: 'denied', ad_storage: 'denied',
    ad_user_data: 'denied', ad_personalization: 'denied'
  });
  function readConsent() {
    try { return window.localStorage.getItem(key); } catch (error) { return null; }
  }
  function pageLocation() {
    var canonical = document.querySelector('link[rel="canonical"]');
    try {
      var parsed = new URL(canonical ? canonical.href : '/', origin);
      if (parsed.origin !== origin) return origin + '/';
      return parsed.origin + parsed.pathname;
    } catch (error) { return origin + '/'; }
  }
  function referrerOrigin() {
    try {
      var url = new URL(document.referrer);
      return /^https?:$/.test(url.protocol) ? url.origin + '/' : '';
    } catch (error) { return ''; }
  }
  function context() {
    return {page_location: pageLocation(), page_referrer: referrerOrigin(), page_title: document.title};
  }
  function emitPage() {
    if (!granted || pageSent) return;
    pageSent = true;
    window.gtag('event', 'page_view', context());
  }
  function start() {
    if (!granted) return;
    if (document.readyState === 'loading') {
      if (!pending) {
        pending = true;
        document.addEventListener('DOMContentLoaded', function () { pending = false; start(); }, {once: true});
      }
      return;
    }
    if (!configured) {
      configured = true;
      window.gtag('js', new Date());
      var options = context();
      options.send_page_view = false;
      options.allow_google_signals = false;
      options.allow_ad_personalization_signals = false;
      window.gtag('config', id, options);
      var script = document.createElement('script');
      script.id = 'ipd-google-tag';
      script.async = true;
      script.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
      document.head.appendChild(script);
    }
    emitPage();
  }
  function setConsent(choice) {
    granted = choice === 'granted';
    window.gtag('consent', 'update', {
      analytics_storage: granted ? 'granted' : 'denied', ad_storage: 'denied',
      ad_user_data: 'denied', ad_personalization: 'denied'
    });
    if (granted) start();
  }
  window.ipdAnalytics = {setConsent: setConsent, context: context};
  if (readConsent() === 'granted') setConsent('granted');
})(window, document);
