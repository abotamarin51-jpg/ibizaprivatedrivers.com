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
  // Stop collection immediately on withdrawal, including already loaded Google tags.
  window['ga-disable-' + id] = true;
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
  // Campaign labels must be managed without personal data; syntax is not a PII classifier.
  // Read only six standard UTM fields after consent. Never forward arbitrary query parameters.
  function campaignContext() {
    var mapping = {utm_source:'campaign_source', utm_medium:'campaign_medium',
      utm_campaign:'campaign_name', utm_id:'campaign_id',
      utm_content:'campaign_content', utm_term:'campaign_term'};
    var out = {};
    try {
      var params = new URLSearchParams(window.location.search);
      Object.keys(mapping).forEach(function (key) {
        var entries = params.getAll(key);
        if (entries.length !== 1) return;
        var value = entries[0].trim();
        if (!/^[\p{L}\p{N}][\p{L}\p{N}._ -]{0,99}$/u.test(value)) return;
        if (/(?:\p{N}[ .-]*){7}/u.test(value)) return;
        out[mapping[key]] = value;
      });
    } catch (error) {}
    return out;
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
      var campaign = campaignContext();
      Object.keys(campaign).forEach(function (name) { options[name] = campaign[name]; });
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
  // Preparation only. Remove this site's two observed GA cookies, never enquiry data.
  function eraseAnalyticsCookies() {
    var host = window.location.hostname.toLowerCase();
    var apex = 'ibizaprivatedrivers.com';
    if (host !== apex && host !== 'www.' + apex) return;
    var names = ['_ga', '_ga_' + id.slice(2)];
    var domains = ['', host, '.' + host, apex, '.' + apex];
    var paths = ['/'];
    var path = window.location.pathname || '/';
    var parts = path.split('/').filter(Boolean);
    var current = '';
    parts.slice(0, 20).forEach(function (part) {
      current += '/' + part;
      paths.push(current, current + '/');
    });
    names.forEach(function (name) {
      domains.forEach(function (domain) {
        paths.forEach(function (cookiePath) {
          try {
            document.cookie = name + '=; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT' +
              '; Path=' + cookiePath + (domain ? '; Domain=' + domain : '') +
              '; SameSite=Lax' + (window.location.protocol === 'https:' ? '; Secure' : '');
          } catch (error) { /* Storage restrictions must not break enquiries. */ }
        });
      });
    });
  }
  function setConsent(choice) {
    // Fail closed when this browser cannot persist/read the visitor's choice.
    // Keep bootstrap and contact-event gates aligned on the same stored consent.
    granted = choice === 'granted' && readConsent() === 'granted';
    window['ga-disable-' + id] = !granted;
    if (!granted) eraseAnalyticsCookies();
    window.gtag('consent', 'update', {
      analytics_storage: granted ? 'granted' : 'denied', ad_storage: 'denied',
      ad_user_data: 'denied', ad_personalization: 'denied'
    });
    if (granted) start();
  }
  // Withdrawal in another tab must not leave this document measuring under old consent.
  // Do not reload the other tab: preserve any enquiry draft the visitor is preparing.
  function syncWithdrawal() {
    if (readConsent() !== 'granted') setConsent('denied');
  }
  window.addEventListener('storage', function (event) {
    if (event.key === key || event.key === null) syncWithdrawal();
  });
  window.addEventListener('pageshow', syncWithdrawal);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') syncWithdrawal();
  });
  window.ipdAnalytics = {setConsent: setConsent, context: context};
  if (readConsent() === 'granted') setConsent('granted');
  else eraseAnalyticsCookies();
})(window, document);
