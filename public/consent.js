// Cookie consent for Google Analytics.
//
// Google Analytics is not loaded at all until the visitor clicks Accept.
// Include on a page with:
//   <script src="/consent.js" data-analytics="G-XXXXXXX" defer></script>
// With data-analytics, the page shows the banner (until a choice is made) and
// loads Google Analytics once consent is given. Without it, the page never
// loads analytics but can still let people change their choice.
// Any element with [data-cookie-settings] reopens the banner.
(() => {
  const KEY = 'surface_analytics_consent';   // 'granted' | 'denied'
  const script = document.currentScript;
  const measurementId = script && script.dataset.analytics;

  const read = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
  const write = v => { try { localStorage.setItem(KEY, v); } catch {} };

  function loadAnalytics() {
    if (!measurementId || window.__surfaceAnalyticsLoaded) return;
    window.__surfaceAnalyticsLoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { dataLayer.push(arguments); };
    gtag('js', new Date());
    gtag('config', measurementId);
    const s = document.createElement('script');
    s.async = true;
    s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(measurementId);
    document.head.appendChild(s);
  }

  // Remove Google Analytics cookies (_ga, _ga_<id>) for this host and its parent domains.
  function clearAnalyticsCookies() {
    const names = document.cookie.split(';').map(c => c.split('=')[0].trim()).filter(n => /^_ga(_|$)/.test(n));
    const parts = location.hostname.split('.');
    const domains = [''];
    for (let i = 0; i < parts.length - 1; i++) domains.push('; domain=.' + parts.slice(i).join('.'));
    for (const n of names) for (const d of domains) document.cookie = `${n}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/${d}`;
  }

  const css = `
    .cc-banner { position: fixed; left: 16px; right: 16px; bottom: 16px; z-index: 1000; max-width: 560px; margin: 0 auto;
      background: #fff; color: #0B1418; border-radius: 16px; padding: 18px 20px; box-shadow: 0 20px 50px -12px rgba(11,20,24,0.35);
      border: 1px solid rgba(21,50,61,0.08); font-family: 'Geist', system-ui, sans-serif; animation: cc-rise .25s ease-out; }
    .cc-banner h2 { font-size: 15.5px; font-weight: 650; margin: 0 0 6px; letter-spacing: -0.01em; }
    .cc-banner p { font-size: 14px; line-height: 1.55; color: #4D6770; margin: 0; }
    .cc-banner a { color: #0A7EA0; }
    .cc-actions { display: flex; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
    .cc-actions button { flex: 1 1 140px; padding: 10px 16px; border-radius: 10px; font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
    .cc-reject { background: #fff; color: #0B1418; border: 1px solid #C9D2D6; }
    .cc-reject:hover { background: #F1F3F4; }
    .cc-accept { background: #0B1418; color: #fff; border: 1px solid #0B1418; }
    .cc-accept:hover { background: #1B262C; }
    .cc-banner button:focus-visible { outline: 3px solid rgba(10,126,160,0.4); outline-offset: 2px; }
    @keyframes cc-rise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
    @media (prefers-reduced-motion: reduce) { .cc-banner { animation: none; } }`;

  let banner = null;

  function showBanner() {
    if (banner) { banner.querySelector('.cc-reject').focus(); return; }
    if (!document.getElementById('cc-style')) {
      const style = document.createElement('style');
      style.id = 'cc-style';
      style.textContent = css;
      document.head.appendChild(style);
    }
    banner = document.createElement('section');
    banner.className = 'cc-banner';
    banner.setAttribute('role', 'region');
    banner.setAttribute('aria-label', 'Cookie consent');
    const current = read();
    banner.innerHTML = `
      <h2>Cookies on Surface</h2>
      <p>We'd like to use Google Analytics cookies on our homepage to understand how people find us. They're only set if you accept.
        ${current ? `You currently ${current === 'granted' ? 'allow' : 'don’t allow'} them. ` : ''}See our <a href="/privacy.html#cookies">privacy policy</a>.</p>
      <div class="cc-actions">
        <button type="button" class="cc-reject">Reject</button>
        <button type="button" class="cc-accept">Accept</button>
      </div>`;
    banner.querySelector('.cc-accept').onclick = () => choose('granted');
    banner.querySelector('.cc-reject').onclick = () => choose('denied');
    document.body.appendChild(banner);
  }

  function hideBanner() { if (banner) { banner.remove(); banner = null; } }

  function choose(value) {
    const before = read();
    write(value);
    hideBanner();
    if (value === 'granted') loadAnalytics();
    else {
      clearAnalyticsCookies();
      // Analytics already running on this page can't be unloaded; reload to stop it.
      if (before === 'granted' && window.__surfaceAnalyticsLoaded) location.reload();
    }
  }

  function init() {
    document.querySelectorAll('[data-cookie-settings]').forEach(el => el.addEventListener('click', e => {
      e.preventDefault();
      showBanner();
    }));
    const choice = read();
    if (choice === 'granted') loadAnalytics();
    else if (!choice && measurementId) showBanner();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
