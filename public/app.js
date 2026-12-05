// ─── Auth ─────────────────────────────────────────────────────────────────────

// Thrown by Auth.require() once it has started the redirect to sign-in. It
// stops the calling page's script, so nothing runs (or fails) with no user.
// It isn't a real error, so keep it out of the console.
const SIGN_IN_REDIRECT = new Error('Redirecting to sign in');
window.addEventListener('error', e => { if (e.error === SIGN_IN_REDIRECT) e.preventDefault(); });

const Auth = {
  getToken: () => localStorage.getItem('surface_token'),
  getUser:  () => { try { return JSON.parse(localStorage.getItem('surface_user')); } catch { return null; } },
  set(user, token) {
    localStorage.setItem('surface_token', token);
    localStorage.setItem('surface_user', JSON.stringify(user));
  },
  clear() {
    localStorage.removeItem('surface_token');
    localStorage.removeItem('surface_user');
  },
  // Sign-in lives in a popup on the homepage; /?login opens it.
  logout() { this.clear(); location.href = '/?login'; },
  require() {
    const user = this.getUser();
    if (!user || !this.getToken()) { location.href = '/?login'; throw SIGN_IN_REDIRECT; }
    return user;
  },
};

// ─── API client ───────────────────────────────────────────────────────────────

const api = {
  async request(method, path, body) {
    const headers = { 'Content-Type': 'application/json' };
    const token = Auth.getToken();
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(`/api${path}`, {
      method,
      headers,
      body: body != null ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && token) { Auth.logout(); throw data; }
    if (!res.ok) throw data;
    return data;
  },
  get(path)        { return this.request('GET',    path); },
  post(path, body) { return this.request('POST',   path, body); },
  put(path, body)  { return this.request('PUT',    path, body); },
  del(path, body)  { return this.request('DELETE', path, body); },
  async upload(path, formData) {
    const headers = {};
    const token = Auth.getToken();
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(`/api${path}`, { method: 'POST', headers, body: formData });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && token) { Auth.logout(); throw data; }
    if (!res.ok) throw data;
    return data;
  },
};

// ─── Avatar gradient map ──────────────────────────────────────────────────────

const HEADER_GRADIENTS = {
  ocean:    'linear-gradient(135deg,#86C0D6,#2E6E8E)',
  teal:     'linear-gradient(135deg,#7FB5C9,#2E7D97)',
  midnight: 'linear-gradient(135deg,#5B8FAA,#1B4D63)',
  slate:    'linear-gradient(135deg,#8FAABF,#4A6E89)',
  seafoam:  'linear-gradient(135deg,#9DC7C3,#3FA39B)',
  dusk:     'linear-gradient(135deg,#B8D0DA,#6E9BAD)',
};

function headerGradient(key) {
  return HEADER_GRADIENTS[key] || HEADER_GRADIENTS.ocean;
}

function avatarGradient(color) {
  const map = {
    '#0891b2': 'linear-gradient(135deg,#86C0D6,#2E6E8E)',
    '#0e7490': 'linear-gradient(135deg,#7FB5C9,#2E7D97)',
    '#1d4ed8': 'linear-gradient(135deg,#A9B6D6,#6E8CA8)',
    '#7c3aed': 'linear-gradient(135deg,#C4B0D6,#8B6EAA)',
    '#059669': 'linear-gradient(135deg,#9DC7C3,#4FA3A0)',
    '#b45309': 'linear-gradient(135deg,#E6CBA8,#C9A56F)',
    '#be185d': 'linear-gradient(135deg,#D6A9BE,#A86E8C)',
  };
  return map[color] || `linear-gradient(135deg,#86C0D6,#2E6E8E)`;
}

// ─── Format helpers ───────────────────────────────────────────────────────────

const fmt = {
  staticTime(totalSecs) {
    const s = Math.round(totalSecs);
    return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, '0')}`;
  },
  diveValue(discipline, value) {
    return discipline === 'static' ? fmt.staticTime(value) : `${value}m`;
  },
  disciplineLabel(d) {
    return { static: 'Static', dynamic: 'Dynamic', depth: 'Depth' }[d] || d;
  },
  badge(d) {
    return `<span class="badge badge-${d}">${fmt.disciplineLabel(d)}</span>`;
  },
  timeAgo(dateStr) {
    const diff = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
    if (diff < 60)    return 'just now';
    if (diff < 3600)  return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  },
  date(dateStr) {
    return new Date(dateStr).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
  },
  avatar(username, color, size = 36, avatarUrl = null) {
    if (avatarUrl) {
      const br = Math.round(size * 0.29);
      return `<img src="${avatarUrl}" style="width:${size}px;height:${size}px;border-radius:${br}px;object-fit:cover;" alt="">`;
    }
    const fontSize = Math.round(size * 0.38);
    const br = Math.round(size * 0.29);
    const grad = avatarGradient(color);
    const initials = (username || '?').slice(0, 2).toUpperCase();
    return `<div class="avatar" style="width:${size}px;height:${size}px;background:${grad};font-size:${fontSize}px;border-radius:${br}px;">${initials}</div>`;
  },
};

// ─── Navbar ───────────────────────────────────────────────────────────────────

function renderNav(activePage) {
  const user = Auth.getUser();
  if (!user) return;
  const navEl = document.getElementById('nav');
  if (!navEl) return;

  const grad = avatarGradient(user.avatar_color);
  const initials = (user.username || '?').slice(0, 2).toUpperCase();
  const navAvatarHtml = user.avatar
    ? `<img src="${user.avatar}" style="width:30px;height:30px;border-radius:9px;object-fit:cover;" alt="">`
    : `<div class="avatar" style="width:30px;height:30px;border-radius:9px;background:${grad};font-size:11px;">${initials}</div>`;

  const inboxSvg = `<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M22 12h-6l-2 3h-4l-2-3H2"/>
    <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>
  </svg>`;
  const inboxBadge = (id) => `<span id="${id}" style="display:none;position:absolute;top:4px;right:5px;width:9px;height:9px;border-radius:50%;background:var(--accent-grad);border:2px solid var(--bg-solid);"></span>`;

  const brandSvg = `<svg width="19" height="19" viewBox="0 0 24 24" fill="none">
    <path d="M3 13c2.2 0 2.2-2 4.5-2s2.3 2 4.5 2 2.2-2 4.5-2 2.3 2 4.5 2" stroke="#fff" stroke-width="2" stroke-linecap="round"/>
    <path d="M3 18c2.2 0 2.2-2 4.5-2s2.3 2 4.5 2 2.2-2 4.5-2 2.3 2 4.5 2" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity="0.55"/>
  </svg>`;

  const ico = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  const ICONS = {
    feed:    ico('<path d="M4 6h16M4 12h16M4 18h10"/>'),
    buddies: ico('<circle cx="9" cy="8" r="3.2"/><path d="M3.5 19c.6-3 2.8-4.6 5.5-4.6s4.9 1.6 5.5 4.6"/><circle cx="17" cy="9" r="2.4"/><path d="M16.5 14.6c2.2.2 3.6 1.6 4 4.1"/>'),
    nearby:  ico('<path d="M12 21s7-5.6 7-11.2A7 7 0 0 0 5 9.8C5 15.4 12 21 12 21Z"/><circle cx="12" cy="10" r="2.5"/>'),
    events:  ico('<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>'),
    sun:     ico('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    moon:    ico('<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z"/>'),
  };
  const themeIcon = () => document.documentElement.getAttribute('data-theme') === 'dark' ? ICONS.sun : ICONS.moon;
  const isProfile = activePage === 'profile';

  navEl.innerHTML = `
    <nav>
      <div class="nav-inner">
        <a href="/feed.html" class="nav-brand">
          <div class="nav-brand-icon">${brandSvg}</div>
          Surface
        </a>

        <!-- Desktop: links + search + user menu -->
        <div class="nav-desktop">
          <div class="flex gap-2" style="margin-left:8px;">
            <a href="/feed.html"    class="nav-link ${activePage === 'feed'    ? 'active' : ''}">Feed</a>
            <a href="/buddies.html" class="nav-link ${activePage === 'buddies' ? 'active' : ''}">Find Buddies</a>
            <a href="/nearby.html"  class="nav-link ${activePage === 'nearby'  ? 'active' : ''}">Nearby</a>
            <a href="/events.html"  class="nav-link ${activePage === 'events'  ? 'active' : ''}">Events</a>
          </div>
          <div style="flex:1;max-width:220px;position:relative;margin-left:auto;">
            <input id="ns" type="text" class="input" style="padding:7px 12px;font-size:13px;border-radius:999px;" placeholder="Search divers…">
            <div id="nsr" class="card hidden" style="position:absolute;top:calc(100% + 6px);left:0;right:0;z-index:60;overflow:hidden;border-radius:16px;padding:6px 0;"></div>
          </div>
          <button class="nav-theme-btn" data-theme-toggle aria-label="Toggle dark mode" style="margin-left:8px;">${themeIcon()}</button>
          <a href="/inbox.html" class="nav-inbox-btn ${activePage === 'inbox' ? 'active' : ''}" aria-label="Inbox" style="margin-left:2px;">
            ${inboxSvg}
            ${inboxBadge('navInboxBadge')}
          </a>
          <div style="position:relative;margin-left:8px;">
            <button id="umBtn" style="display:flex;align-items:center;gap:8px;background:none;border:none;cursor:pointer;padding:6px 10px;border-radius:999px;transition:background .15s;" onmouseover="this.style.background='var(--accent-soft)'" onmouseout="this.style.background=''">
              ${navAvatarHtml}
              <span style="font-size:13.5px;font-weight:500;color:var(--text-2);">${user.username}</span>
              <svg width="13" height="13" fill="none" stroke="currentColor" style="color:var(--text-soft)" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/></svg>
            </button>
            <div id="um" class="card hidden" style="position:absolute;right:0;top:calc(100% + 6px);width:168px;overflow:hidden;z-index:60;padding:6px 0;border-radius:18px;">
              <a href="/profile.html?id=${user.id}" style="display:block;padding:10px 16px;font-size:14px;color:var(--text-2);text-decoration:none;transition:background .15s;" onmouseover="this.style.background='var(--fill)'" onmouseout="this.style.background=''">My Profile</a>
              <button id="logoutBtn" style="width:100%;text-align:left;padding:10px 16px;font-size:14px;color:var(--danger);background:none;border:none;cursor:pointer;font-family:inherit;transition:background .15s;" onmouseover="this.style.background='var(--danger-soft)'" onmouseout="this.style.background=''">Sign Out</button>
            </div>
          </div>
        </div>

        <!-- Mobile: inbox icon + hamburger button -->
        <a href="/inbox.html" class="nav-inbox-btn nav-inbox-mobile ${activePage === 'inbox' ? 'active' : ''}" aria-label="Inbox">
          ${inboxSvg}
          ${inboxBadge('navInboxBadgeIcon')}
        </a>
        <button id="navHamburger" class="nav-hamburger" aria-label="Account menu" aria-expanded="false">${navAvatarHtml}</button>
      </div>

      <!-- Mobile drawer -->
      <div id="navDrawer" class="nav-mobile-drawer">
        <div style="position:relative;margin-bottom:12px;">
          <input id="nsm" type="text" class="input" style="padding:7px 12px;font-size:13px;border-radius:999px;" placeholder="Search divers…">
          <div id="nsmr" class="card hidden" style="position:absolute;top:calc(100% + 6px);left:0;right:0;z-index:60;overflow:hidden;border-radius:16px;padding:6px 0;"></div>
        </div>
        <div class="nav-drawer-links">
          <a href="/feed.html"    class="nav-link nav-link-block ${activePage === 'feed'    ? 'active' : ''}">Feed</a>
          <a href="/buddies.html" class="nav-link nav-link-block ${activePage === 'buddies' ? 'active' : ''}">Find Buddies</a>
          <a href="/nearby.html"  class="nav-link nav-link-block ${activePage === 'nearby'  ? 'active' : ''}">Nearby</a>
          <a href="/events.html"  class="nav-link nav-link-block ${activePage === 'events'  ? 'active' : ''}">Events</a>
          <div style="border-top:1px solid var(--line);margin:10px 0;"></div>
        </div>
        <a href="/profile.html?id=${user.id}" style="display:flex;align-items:center;gap:10px;padding:8px 14px;border-radius:14px;text-decoration:none;color:var(--text-2);font-size:14px;font-weight:500;transition:background .15s;" onmouseover="this.style.background='var(--fill)'" onmouseout="this.style.background=''">
          ${navAvatarHtml}
          <span>${user.username}</span>
        </a>
        <button data-theme-toggle style="width:100%;display:flex;align-items:center;gap:10px;text-align:left;padding:8px 14px;font-size:14px;font-weight:500;color:var(--text-2);background:none;border:none;cursor:pointer;font-family:inherit;border-radius:14px;"><span class="theme-ico" style="display:flex;width:20px;height:20px;">${themeIcon()}</span><span class="theme-label">${document.documentElement.getAttribute('data-theme') === 'dark' ? 'Light mode' : 'Dark mode'}</span></button>
        <button id="logoutBtnM" style="width:100%;text-align:left;padding:8px 14px;font-size:14px;color:var(--danger);background:none;border:none;cursor:pointer;font-family:inherit;border-radius:14px;transition:background .15s;" onmouseover="this.style.background='var(--danger-soft)'" onmouseout="this.style.background=''">Sign Out</button>
      </div>
    </nav>
    <div class="tabbar" role="navigation" aria-label="Main">
      <a href="/feed.html"    class="${activePage === 'feed'    ? 'active' : ''}">${ICONS.feed}Feed</a>
      <a href="/buddies.html" class="${activePage === 'buddies' ? 'active' : ''}">${ICONS.buddies}Buddies</a>
      <a href="/nearby.html"  class="${activePage === 'nearby'  ? 'active' : ''}">${ICONS.nearby}Nearby</a>
      <a href="/events.html"  class="${activePage === 'events'  ? 'active' : ''}">${ICONS.events}Events</a>
      <a href="/profile.html?id=${user.id}" class="${isProfile ? 'active' : ''}"><span style="display:flex;width:22px;height:22px;border-radius:7px;overflow:hidden;${isProfile ? 'box-shadow:0 0 0 2px var(--accent);' : ''}">${navAvatarHtml.replace(/30px/g, '22px').replace('border-radius:9px', 'border-radius:7px').replace('font-size:11px', 'font-size:9px')}</span>Me</a>
    </div>
  `;
  document.body.classList.add('has-tabbar');

  navEl.querySelectorAll('[data-theme-toggle]').forEach(btn => btn.addEventListener('click', (e) => {
    e.stopPropagation();
    const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('surface_theme', next); } catch {}
    navEl.querySelectorAll('[data-theme-toggle]').forEach(b => {
      const ic = b.querySelector('.theme-ico'); const lb = b.querySelector('.theme-label');
      if (ic) { ic.innerHTML = themeIcon(); lb.textContent = next === 'dark' ? 'Light mode' : 'Dark mode'; }
      else b.innerHTML = themeIcon();
    });
  }));

  // Desktop user menu
  document.getElementById('umBtn').addEventListener('click', (e) => {
    e.stopPropagation();
    document.getElementById('um').classList.toggle('hidden');
  });
  document.addEventListener('click', () => document.getElementById('um')?.classList.add('hidden'));
  document.getElementById('logoutBtn').addEventListener('click', () => Auth.logout());

  // Mobile hamburger
  const hamburger = document.getElementById('navHamburger');
  const drawer    = document.getElementById('navDrawer');
  hamburger.addEventListener('click', (e) => {
    e.stopPropagation();
    const open = drawer.classList.toggle('open');
    hamburger.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  document.getElementById('logoutBtnM').addEventListener('click', () => Auth.logout());

  // Shared search — works for both desktop (#ns) and mobile (#nsm) inputs
  function attachSearch(inputId, dropdownId) {
    let timer;
    document.getElementById(inputId)?.addEventListener('input', (e) => {
      clearTimeout(timer);
      const q = e.target.value.trim();
      const dd = document.getElementById(dropdownId);
      if (!q) { dd.classList.add('hidden'); return; }
      timer = setTimeout(async () => {
        try {
          const results = await api.get(`/users/search?q=${encodeURIComponent(q)}`);
          if (!results.length) { dd.classList.add('hidden'); return; }
          dd.innerHTML = results.map(u => `
            <a href="/profile.html?id=${u.id}" style="display:flex;align-items:center;gap:10px;padding:10px 14px;text-decoration:none;color:var(--text-2);transition:background .15s;" onmouseover="this.style.background='var(--fill)'" onmouseout="this.style.background=''">
              ${fmt.avatar(u.username, u.avatar_color, 28, u.avatar || null)}
              <span style="font-size:13.5px;font-weight:500;">${u.username}</span>
            </a>
          `).join('');
          dd.classList.remove('hidden');
        } catch { dd.classList.add('hidden'); }
      }, 300);
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest(`#${inputId}`)) document.getElementById(dropdownId)?.classList.add('hidden');
    });
  }

  attachSearch('ns', 'nsr');
  attachSearch('nsm', 'nsmr');

  // Async unread badge — don't block render
  if (activePage !== 'inbox') {
    api.get('/inbox/unread').then(data => {
      if (data.count > 0) {
        const b1 = document.getElementById('navInboxBadge');
        const b2 = document.getElementById('navInboxBadgeIcon');
        if (b1) b1.style.display = '';
        if (b2) b2.style.display = '';
      }
    }).catch(() => {});
  }
}

// ─── Dive Logger Modal ────────────────────────────────────────────────────────

function openDiveLogger(onLogged) {
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal">
      <div class="modal-header">
        <span class="modal-title">Log a dive</span>
        <button class="modal-close" id="dlClose">✕</button>
      </div>
      <div class="form-group">
        <label class="label">Discipline</label>
        <div class="flex gap-2">
          <button class="disc-btn" data-d="static">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="8.5" stroke="currentColor" stroke-width="1.9"/><path d="M12 8v4l2.5 1.5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>
            Static
          </button>
          <button class="disc-btn selected" data-d="dynamic">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M3 12h18m0 0-5-5m5 5-5 5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>
            Dynamic
          </button>
          <button class="disc-btn" data-d="depth">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M12 3v15m0 0-4-4m4 4 4-4" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>
            Depth
          </button>
        </div>
      </div>
      <div id="dlFields"></div>
      <div class="form-group">
        <label class="label">Date</label>
        <input class="input" type="date" id="dlDate" value="${new Date().toISOString().split('T')[0]}">
      </div>
      <div class="form-group">
        <label class="label">Location <span class="text-muted" style="font-weight:400;">(optional)</span></label>
        <input class="input" type="text" id="dlLoc" placeholder="e.g. Blue Hole, Dahab">
      </div>
      <div class="form-group">
        <label class="label">Notes <span class="text-muted" style="font-weight:400;">(optional)</span></label>
        <textarea class="input" id="dlNotes" rows="2" placeholder="How did it feel? Conditions, equalisation, mood…"></textarea>
      </div>
      <div id="dlErr"></div>
      <div class="flex gap-2 mt-3">
        <button class="btn btn-secondary flex-1" id="dlCancel">Cancel</button>
        <button class="btn btn-primary flex-1" id="dlSubmit">Save dive</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);

  let discipline = 'dynamic';

  function renderFields() {
    const el = overlay.querySelector('#dlFields');
    if (discipline === 'static') {
      el.innerHTML = `
        <div class="form-group">
          <label class="label">Breath-hold time</label>
          <div class="flex gap-2 items-center">
            <div class="flex-1">
              <input class="input" type="number" id="dlMins" min="0" placeholder="0" style="text-align:center">
              <div class="text-xs text-muted mt-1" style="text-align:center">minutes</div>
            </div>
            <span style="font-size:22px;color:var(--text-faint);padding-bottom:20px">:</span>
            <div class="flex-1">
              <input class="input" type="number" id="dlSecs" min="0" max="59" placeholder="00" style="text-align:center">
              <div class="text-xs text-muted mt-1" style="text-align:center">seconds</div>
            </div>
          </div>
        </div>`;
    } else {
      el.innerHTML = `
        <div class="form-group">
          <label class="label">${discipline === 'dynamic' ? 'Distance' : 'Depth'} (meters)</label>
          <input class="input" type="number" id="dlMeters" min="0.1" step="0.1" placeholder="${discipline === 'dynamic' ? 'e.g. 75' : 'e.g. 30'}">
        </div>`;
    }
  }

  renderFields();

  overlay.querySelectorAll('.disc-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      overlay.querySelectorAll('.disc-btn').forEach(b => b.classList.remove('selected'));
      btn.classList.add('selected');
      discipline = btn.dataset.d;
      renderFields();
    });
  });

  const closeModal = () => overlay.remove();
  overlay.querySelector('#dlClose').addEventListener('click', closeModal);
  overlay.querySelector('#dlCancel').addEventListener('click', closeModal);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) closeModal(); });

  overlay.querySelector('#dlSubmit').addEventListener('click', async () => {
    const errEl = overlay.querySelector('#dlErr');
    errEl.innerHTML = '';
    let value;
    if (discipline === 'static') {
      const m = parseInt(overlay.querySelector('#dlMins')?.value) || 0;
      const s = parseInt(overlay.querySelector('#dlSecs')?.value) || 0;
      value = m * 60 + s;
      if (value <= 0) { errEl.innerHTML = '<div class="alert-error">Enter a valid breath-hold time</div>'; return; }
    } else {
      value = parseFloat(overlay.querySelector('#dlMeters')?.value);
      if (!value || value <= 0) { errEl.innerHTML = '<div class="alert-error">Enter a valid distance in meters</div>'; return; }
    }
    const dive_date = overlay.querySelector('#dlDate').value;
    if (!dive_date) { errEl.innerHTML = '<div class="alert-error">Date is required</div>'; return; }

    const submitBtn = overlay.querySelector('#dlSubmit');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Saving…';
    try {
      const dive = await api.post('/dives', {
        discipline, value, dive_date,
        location: overlay.querySelector('#dlLoc').value,
        notes:    overlay.querySelector('#dlNotes').value,
      });
      onLogged && onLogged(dive);
      closeModal();
    } catch (e) {
      errEl.innerHTML = `<div class="alert-error">${e.error || 'Failed to log dive'}</div>`;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Save dive';
    }
  });
}

// ─── Popups: keyboard and focus ───────────────────────────────────────────────
// Every .modal-overlay on the signed-in pages behaves like the homepage popups:
// it is announced as a dialog, focus moves into it, Escape closes it, and focus
// returns to where it was when it closes.

(() => {
  const opener = new WeakMap();
  const focusable = 'input:not([type=hidden]):not([disabled]), textarea, select, button:not(.modal-close):not([disabled]), a[href]';
  new MutationObserver(records => {
    for (const r of records) {
      r.addedNodes.forEach(n => {
        if (!(n instanceof HTMLElement) || !n.classList.contains('modal-overlay')) return;
        const box = n.querySelector('.modal');
        if (box) {
          box.setAttribute('role', 'dialog');
          box.setAttribute('aria-modal', 'true');
          const title = box.querySelector('.modal-title');
          if (title) { title.id ||= 'modal-title-' + Math.random().toString(36).slice(2); box.setAttribute('aria-labelledby', title.id); }
        }
        opener.set(n, document.activeElement);
        requestAnimationFrame(() => (n.querySelector('[autofocus]') || n.querySelector(focusable))?.focus({ preventScroll: true }));
      });
      r.removedNodes.forEach(n => {
        if (n instanceof HTMLElement && n.classList.contains('modal-overlay')) {
          const el = opener.get(n);
          if (el && el.isConnected) el.focus({ preventScroll: true });
        }
      });
    }
  }).observe(document.body, { childList: true });

  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    const overlays = document.querySelectorAll('body > .modal-overlay');
    const top = overlays[overlays.length - 1];
    if (!top) return;
    e.preventDefault();
    // The popups close on a click on the backdrop or on their close/cancel button.
    const closeBtn = top.querySelector('.modal-close, [data-close]');
    if (closeBtn) closeBtn.click(); else top.click();
  });
})();

// ─── Report ───────────────────────────────────────────────────────────────────

const REPORT_REASONS = [
  ['unsafe',     'Encourages unsafe diving'],
  ['harassment', 'Harassment or threats'],
  ['fake',       'Fake profile or false claims about training'],
  ['spam',       'Spam or scam'],
  ['privacy',    'Shares private information'],
  ['other',      'Something else'],
];
const REPORT_WHAT = { user: 'profile', post: 'post', comment: 'comment', message: 'message' };

// kind: 'user' | 'post' | 'comment' | 'message'; id: that object's id.
function openReport(kind, id, username) {
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal" style="max-width:440px;">
      <div class="modal-header">
        <span class="modal-title">Report ${REPORT_WHAT[kind]}</span>
        <button class="modal-close" type="button" aria-label="Close">✕</button>
      </div>
      <form id="reportForm">
        <p style="font-size:14px;color:var(--text-muted);margin:-8px 0 16px;line-height:1.5;">
          Tell us what's wrong with ${username ? `<strong style="color:var(--text);">${esc(username)}</strong>'s ` : 'this '}${REPORT_WHAT[kind]}. Reports are confidential: they won't know who reported them.</p>
        <fieldset style="border:0;padding:0;margin:0 0 14px;">
          <legend class="label">Reason</legend>
          ${REPORT_REASONS.map(([v, l]) => `<label style="display:flex;align-items:center;gap:9px;padding:7px 0;font-size:14.5px;color:var(--text-2);cursor:pointer;">
            <input type="radio" name="reason" value="${v}" required> ${l}</label>`).join('')}
        </fieldset>
        <div class="form-group">
          <label class="label" for="reportDetails">Anything else we should know? <span class="text-muted" style="font-weight:400;">(optional)</span></label>
          <textarea class="input" id="reportDetails" rows="3" maxlength="2000"></textarea>
        </div>
        <p style="font-size:12.5px;color:var(--text-quiet);margin:0 0 4px;">If someone is in danger, call your local emergency number first. You can also block them from their profile.</p>
        <div id="reportErr"></div>
        <div class="flex gap-2 mt-3">
          <button class="btn btn-secondary flex-1" type="button" data-close>Cancel</button>
          <button class="btn btn-primary flex-1" type="submit">Send report</button>
        </div>
      </form>
    </div>`;
  document.body.appendChild(overlay);
  const close = () => overlay.remove();
  overlay.querySelectorAll('.modal-close, [data-close]').forEach(b => b.onclick = close);
  overlay.addEventListener('click', e => { if (e.target === overlay) close(); });
  overlay.querySelector('#reportForm').addEventListener('submit', async e => {
    e.preventDefault();
    const btn = e.submitter || overlay.querySelector('[type=submit]');
    const err = overlay.querySelector('#reportErr');
    err.innerHTML = '';
    btn.disabled = true; btn.textContent = 'Sending…';
    try {
      await api.post('/reports', {
        kind, id,
        reason: new FormData(e.target).get('reason'),
        details: overlay.querySelector('#reportDetails').value,
      });
      overlay.querySelector('.modal').innerHTML = `
        <div class="modal-header"><span class="modal-title">Thanks for telling us</span><button class="modal-close" type="button" aria-label="Close">✕</button></div>
        <p style="font-size:14.5px;color:var(--text-2);line-height:1.55;margin:0 0 18px;">We'll review your report. If they break our <a href="/safety.html" style="color:var(--accent);">safety policy</a>, we'll remove the content or close their account.</p>
        <button class="btn btn-primary w-full" type="button" data-close>Done</button>`;
      overlay.querySelectorAll('.modal-close, [data-close]').forEach(b => b.onclick = close);
      overlay.querySelector('[data-close]').focus();
    } catch (ex) {
      err.innerHTML = `<div class="alert-error">${esc(ex.error || 'Could not send the report')}</div>`;
      btn.disabled = false; btn.textContent = 'Send report';
    }
  });
}
