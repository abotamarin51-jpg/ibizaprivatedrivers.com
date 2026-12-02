/* Russian and Simplified Chinese homepages only. Same consent key and GA4 property as the existing site.
 * Basic consent mode: no Google tag is requested until affirmative analytics consent.
 */
(function () {
  'use strict';
  var lang = document.documentElement.lang;
  if (lang !== 'ru' && lang !== 'zh-Hans') return;
  var key = 'ipd_google_consent_v1';
  var measurement = 'G-BB9SWKE384';
  var started = false;
  var copy = lang === 'ru' ? {
    text: 'Мы используем Google Analytics только с вашего согласия для измерения посещений и переходов к контактам.',
    privacy: 'Политика конфиденциальности (EN)', accept: 'Разрешить аналитику', reject: 'Только необходимые', label: 'Согласие на аналитику'
  } : {
    text: '只有在您同意后，我们才会使用 Google Analytics 统计访问量及联系方式点击情况。',
    privacy: '隐私政策（英文）', accept: '同意分析统计', reject: '仅必要功能', label: '分析统计同意设置'
  };
  function choice() {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function save(value) {
    try { window.localStorage.setItem(key, value); } catch (e) {}
  }
  function start() {
    if (started || choice() !== 'granted') return;
    started = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('consent', 'default', {ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied'});
    window.gtag('consent', 'update', {ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'granted'});
    window.gtag('js', new Date());
    window.gtag('config', measurement, {send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false});
    window.gtag('event','page_view',{page_location:window.location.href,page_title:document.title});
    var script = document.createElement('script');
    script.async = true;
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + measurement;
    document.head.appendChild(script);
  }
  function banner() {
    if (choice() || document.getElementById('ipd-consent')) return;
    var el = document.createElement('aside');
    el.id = 'ipd-consent';
    el.setAttribute('role','dialog');
    el.setAttribute('aria-label',copy.label);
    var p = document.createElement('p');
    p.appendChild(document.createTextNode(copy.text+' '));
    var privacy = document.createElement('a');
    privacy.href = '/privacy/'; privacy.hreflang = 'en'; privacy.textContent = copy.privacy;
    p.appendChild(privacy); el.appendChild(p);
    var actions = document.createElement('div'); actions.className='ipd-consent-actions';
    [['denied',copy.reject],['granted',copy.accept]].forEach(function (item) {
      var b = document.createElement('button'); b.type='button'; b.dataset.consent=item[0]; b.textContent=item[1];
      b.addEventListener('click',function () {save(item[0]); el.remove(); if (item[0]==='granted') start();});
      actions.appendChild(b);
    });
    el.appendChild(actions); document.body.appendChild(el);
  }
  document.addEventListener('click',function (event) {
    var reset = event.target.closest('[data-locale-consent-reset]');
    if (reset) {
      event.preventDefault();
      if (started && typeof window.gtag==='function') window.gtag('consent','update',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied'});
      try { window.localStorage.removeItem(key); } catch (e) {}
      window.location.reload();
      return;
    }
    var a = event.target.closest('a[href]');
    if (!a || !started || choice()!=='granted' || typeof window.gtag!=='function') return;
    var href = a.getAttribute('href') || '';
    var type = /^mailto:/i.test(href) ? 'email' : /^tel:/i.test(href) ? 'phone' : /^https:\/\/wa\.me\//i.test(href) ? 'whatsapp' : '';
    if (!type) return;
    window.gtag('event',type+'_click',{event_category:'lead',lead_type:type,service_intent:'general_private_transport',link_url:href.split('?')[0],page_path:window.location.pathname,page_title:document.title,transport_type:'beacon'});
  });
  if (choice()==='granted') start(); else banner();
})();
