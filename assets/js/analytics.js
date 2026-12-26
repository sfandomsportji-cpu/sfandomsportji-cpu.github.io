/* SFANDOM GA4 helpers. Safe if gtag is blocked. Works on Korean pages and /en/. */
(() => {
  'use strict';
  const pageLang = () => {
    const injected = ((window.SFANDOM || {}).ga || {}).page_lang;
    if (injected === 'en' || injected === 'ko') return injected;
    const htmlLang = String(document.documentElement.lang || '').toLowerCase();
    if (htmlLang.indexOf('en') === 0) return 'en';
    const path = location.pathname || '';
    if (path === '/en' || path.indexOf('/en/') === 0) return 'en';
    return 'ko';
  };
  const pageMeta = () => {
    const injected = ((window.SFANDOM || {}).ga || {});
    const meta = {
      page_lang: pageLang(),
      content_section: injected.content_section || '',
      content_type: injected.content_type || ''
    };
    if (injected.league) meta.league = injected.league;
    if (injected.sport) meta.sport = injected.sport;
    if (injected.team_name) meta.team_name = injected.team_name;
    return meta;
  };
  const clean = params => {
    const out = {};
    Object.keys(params || {}).forEach(key => {
      const value = params[key];
      if (value == null || value === '') return;
      out[key] = typeof value === 'string' ? value.slice(0, 100) : value;
    });
    return out;
  };
  const sfGaEvent = (name, params) => {
    try {
      if (!name || typeof window.gtag !== 'function') return;
      window.gtag('event', String(name).slice(0, 40), clean(Object.assign({}, pageMeta(), params || {})));
    } catch (_) {}
  };
  window.sfGaEvent = sfGaEvent;

  const applyLang = () => {
    try {
      if (typeof window.gtag !== 'function') return;
      const meta = pageMeta();
      window.gtag('set', meta);
    } catch (_) {}
  };
  applyLang();
  document.addEventListener('DOMContentLoaded', applyLang);

  const pathOf = href => {
    try { return new URL(href, location.origin).pathname; } catch (_) { return ''; }
  };
  const hostOf = href => {
    try { return new URL(href, location.origin).hostname; } catch (_) { return ''; }
  };
  const isInternal = href => {
    try {
      const u = new URL(href, location.origin);
      return u.origin === location.origin;
    } catch (_) { return false; }
  };

  if (location.pathname.replace(/\/+$/, '') === '/search') {
    const term = (new URLSearchParams(location.search).get('q') || '').trim();
    if (term) sfGaEvent('search', { search_term: term.slice(0, 80) });
  }

  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href]');
    if (a) {
      const href = a.getAttribute('href') || '';
      const path = pathOf(href);
      const lang = pageLang();
      const toEn = path === '/en' || path === '/en/' || path.indexOf('/en/') === 0;
      const fromEn = lang === 'en' || location.pathname.indexOf('/en') === 0;
      if (toEn && !fromEn) {
        sfGaEvent('lang_switch', { from_lang: lang, to_lang: 'en' });
      } else if (fromEn && path && path.indexOf('/en') !== 0) {
        sfGaEvent('lang_switch', { from_lang: 'en', to_lang: 'ko' });
      }
      if (a.matches('a[data-vid][data-inkey]')) {
        sfGaEvent('video_open', { video_kind: 'naver' });
      }
      if (a.classList.contains('footer-subscribe') || path === '/feed/') {
        sfGaEvent('feed_open', { link_path: path || '/feed/' });
      }
      if (/\.xml($|\?)/.test(path) && path.indexOf('/feed/') === 0) {
        sfGaEvent('rss_open', { link_path: path });
      }
      if (a.closest('.nc-thread')) {
        sfGaEvent('thread_click', { league: 'nba' });
      }
      if (a.closest('[data-chips]')) {
        sfGaEvent('channel_select', { channel: a.dataset.ch || 'all' });
      }
      if (!isInternal(href) && /^https?:/i.test(href)) {
        sfGaEvent('outbound_click', { link_domain: hostOf(href), link_url: href.slice(0, 100) });
      }
    }
    const tab = e.target.closest && e.target.closest('[data-score-tab]');
    if (tab) sfGaEvent('score_tab', { league: tab.dataset.scoreTab || '' });
    const teamEl = e.target.closest && e.target.closest('[data-team]');
    if (teamEl && teamEl.dataset.team) {
      sfGaEvent('team_logo_click', { team_name: teamEl.dataset.team, sport: teamEl.dataset.sport || '' });
    }
    const mute = e.target.closest && e.target.closest('.hero-mute-toggle');
    if (mute) {
      const video = document.querySelector('.hero-video');
      sfGaEvent('hero_sound', { sound_state: video && !video.muted ? 'on' : 'off', video_kind: 'hero' });
    }
    const save = e.target.closest && e.target.closest('.mint-save, #mint-saved');
    if (save) sfGaEvent('news_save', { save_state: save.id === 'mint-saved' ? 'shelf' : (save.getAttribute('aria-pressed') === 'true' ? 'saved' : 'removed') });
  });
})();
