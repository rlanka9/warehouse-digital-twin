(function () {
  const items = [
    ['Studio', '/'],
    ['AI Spatial Builder', '/spatial-master'],
    ['Design', '/designer'],
    ['Simulate', '/simulation'],
    ['Replay', '/replay'],
    ['Runs', '/runs'],
    ['Experiments', '/experiments'],
    ['Data / SAP', '/data'],
    ['Analytics', '/analytics']
  ];
  const aliases = {
    '/travel-path-designer':'/designer','/network-simulation':'/simulation','/unified-studio':'/',
    '/experiment-studio':'/experiments','/padc':'/replay','/pa2-operational':'/analytics',
    '/lane-showcase':'/simulation','/python-des':'/simulation'
  };
  const current = aliases[location.pathname] || location.pathname;
  const nav = document.createElement('nav');
  nav.id = 'wdtProductNav';
  nav.setAttribute('aria-label', 'Warehouse Digital Twin navigation');
  nav.innerHTML = '<div class="wdt-brand">Warehouse Digital Twin <span id="wdtBuildVersion" class="wdt-version">…</span></div>' +
    '<div class="wdt-links">' + items.map(([label, href]) =>
      `<a href="${href}" class="${current === href ? 'active' : ''}">${label}</a>`
    ).join('') + '</div>';
  const style = document.createElement('style');
  style.textContent = `
    #wdtProductNav{position:fixed;left:0;right:0;top:0;height:44px;z-index:100000;display:flex;align-items:center;gap:18px;padding:0 14px;background:#061923;color:#e8f4fb;border-bottom:1px solid #155477;font:12px Segoe UI,Arial,sans-serif;box-shadow:0 2px 8px #0003}
    #wdtProductNav .wdt-brand{font-weight:800;letter-spacing:.2px;white-space:nowrap;color:#fff}
    #wdtProductNav .wdt-version{font-weight:600;color:#72d9ff;margin-left:5px}
    #wdtProductNav .wdt-links{display:flex;gap:4px;align-items:center;overflow-x:auto;white-space:nowrap;scrollbar-width:thin}
    #wdtProductNav a{color:#9fc6d9;text-decoration:none;padding:7px 10px;border-radius:5px;font-weight:700}
    #wdtProductNav a:hover{background:#0b3048;color:#fff}
    #wdtProductNav a.active{background:#0879bd;color:#fff}
    html{scroll-padding-top:48px} body{padding-top:44px!important}
    @media(max-width:760px){#wdtProductNav{gap:8px;padding:0 8px}.wdt-brand{display:none}}
  `;
  document.head.appendChild(style);
  document.body.prepend(nav);

  window.WDT_BUILD_VERSION = '';
  window.WDT_BUILD_NUMBER = '';
  window.WDT_BUILD_INFO_READY = fetch('/api/build-info', {cache:'no-store'})
    .then(r => { if (!r.ok) throw new Error('build info unavailable'); return r.json(); })
    .then(info => {
      window.WDT_BUILD_VERSION = info.build_version || '';
      window.WDT_BUILD_NUMBER = info.build_number || '';
      const badge=document.getElementById('wdtBuildVersion');
      if (badge) badge.textContent=window.WDT_BUILD_VERSION;
      document.querySelectorAll('[data-build-version]').forEach(el => el.textContent=window.WDT_BUILD_VERSION);
      document.querySelectorAll('[data-build-number]').forEach(el => el.textContent=window.WDT_BUILD_NUMBER);
      document.documentElement.dataset.buildVersion=window.WDT_BUILD_VERSION;
      return info;
    })
    .catch(() => {
      const badge=document.getElementById('wdtBuildVersion'); if (badge) badge.textContent='version unavailable';
      return null;
    });
})();
