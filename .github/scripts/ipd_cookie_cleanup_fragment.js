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
