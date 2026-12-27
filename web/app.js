/* Letenky – frontend (vanilla JS, žiadne závislosti) */
(function () {
  'use strict';

  var DATA = window.LETENKY_DATA || {};
  var DEALS = Array.isArray(DATA.deals) ? DATA.deals.slice() : [];
  var WATCH = Array.isArray(DATA.watch) ? DATA.watch.slice() : [];
  var HISTORY = DATA.history || {};
  var CURRENCY = DATA.currency || 'EUR';

  var state = {
    origin: 'all',
    q: '',
    stops: 'any',
    maxPrice: null,
    sort: 'score'
  };

  var ALL_ORIGINS = [];
  DEALS.forEach(function (d) { if (d.origin && ALL_ORIGINS.indexOf(d.origin) === -1) ALL_ORIGINS.push(d.origin); });
  WATCH.forEach(function (w) { if (w.origin && ALL_ORIGINS.indexOf(w.origin) === -1) ALL_ORIGINS.push(w.origin); });
  ALL_ORIGINS.sort();

  var PRICE_CEIL = (function () {
    var max = 0;
    DEALS.forEach(function (d) { if (d.price > max) max = d.price; });
    WATCH.forEach(function (w) { if (w.max_price > max) max = w.max_price; });
    if (!max) max = 3000;
    return Math.ceil(max / 100) * 100;
  })();
  state.maxPrice = PRICE_CEIL;

  // ---------- helpers ----------
  function $(id) { return document.getElementById(id); }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function fmtPrice(value, withCurrency) {
    if (value === null || value === undefined || isNaN(Number(value))) return '–';
    var n = Math.round(Number(value));
    var s = String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f');
    return withCurrency === false ? s : s + '\u00a0€';
  }

  function fmtDate(value) {
    if (!value) return '';
    var m = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return String(value);
    return Number(m[3]) + '. ' + Number(m[2]) + '. ' + m[1];
  }

  function fmtDateTime(value) {
    if (!value) return '';
    var d = new Date(value);
    if (isNaN(d.getTime())) return '';
    var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
    return d.getDate() + '. ' + (d.getMonth() + 1) + '. ' + d.getFullYear() + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  function stopsLabel(stops) {
    var n = Number(stops || 0);
    if (n === 0) return 'priamy let';
    if (n === 1) return '1 prestup';
    return n + ' prestupy';
  }

  function nightsLabel(nights) {
    if (!nights && nights !== 0) return '';
    if (nights === 1) return '1 noc';
    if (nights >= 2 && nights <= 4) return nights + ' noci';
    return nights + ' nocí';
  }

  function initials(city, dest) {
    var s = String(city || dest || '??').trim();
    return s.slice(0, 2).toUpperCase();
  }

  // ---------- stats ----------
  function renderStats() {
    var bestDiscount = 0, cheapest = null;
    DEALS.forEach(function (d) {
      if (d.discount > bestDiscount) bestDiscount = d.discount;
      if (cheapest === null || d.price < cheapest) cheapest = d.price;
    });
    var hits = WATCH.filter(function (w) { return w.hit; }).length;

    $('stat-deals').textContent = DEALS.length;
    $('stat-discount').innerHTML = bestDiscount ? '−' + bestDiscount + '<small>%</small>' : '–';
    $('stat-cheapest').innerHTML = cheapest !== null ? fmtPrice(cheapest) : '–';
    $('stat-watch').innerHTML = hits + '<small>/ ' + WATCH.length + ' trás</small>';
  }

  // ---------- filters ----------
  function renderOriginChips() {
    var box = $('origin-chips');
    var html = '<button class="chip' + (state.origin === 'all' ? ' active' : '') + '" data-origin="all">Všetky</button>';
    ALL_ORIGINS.forEach(function (o) {
      html += '<button class="chip' + (state.origin === o ? ' active' : '') + '" data-origin="' + esc(o) + '">' + esc(o) + '</button>';
    });
    box.innerHTML = html;
    Array.prototype.forEach.call(box.querySelectorAll('.chip'), function (btn) {
      btn.addEventListener('click', function () {
        state.origin = btn.getAttribute('data-origin');
        renderOriginChips();
        renderDeals();
      });
    });
  }

  function visibleDeals() {
    var q = state.q.trim().toLowerCase();
    var list = DEALS.filter(function (d) {
      if (state.origin !== 'all' && d.origin !== state.origin) return false;
      if (state.stops !== 'any' && Number(d.stops || 0) > Number(state.stops)) return false;
      if (state.maxPrice !== null && Number(d.price) > state.maxPrice) return false;
      if (q) {
        var hay = [d.city, d.country, d.destination, d.origin, d.airline].join(' ').toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
    list.sort(function (a, b) {
      if (state.sort === 'price') return a.price - b.price;
      if (state.sort === 'discount') return (b.discount || 0) - (a.discount || 0);
      if (state.sort === 'date') return String(a.out_date || '').localeCompare(String(b.out_date || ''));
      return (b.score || 0) - (a.score || 0) || a.price - b.price;
    });
    return list;
  }

  // ---------- deal cards ----------
  function dealCard(d) {
    var disc = Number(d.discount || 0);
    var img = d.image
      ? '<img src="' + esc(d.image) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">'
      : '';
    var meta = [];
    if (d.airline) meta.push('<span>✈ ' + esc(d.airline) + '</span>');
    meta.push('<span>' + esc(stopsLabel(d.stops)) + '</span>');
    if (d.nights) meta.push('<span>' + esc(nightsLabel(d.nights)) + '</span>');
    if (d.flight_minutes) meta.push('<span>' + Math.floor(d.flight_minutes / 60) + ' h ' + (d.flight_minutes % 60 ? (d.flight_minutes % 60) + ' min' : '') + '</span>');

    var verdict = '';
    if (d.avg_price && d.price) {
      var ratio = d.price / d.avg_price;
      verdict = ratio <= 0.5 ? 'výborná cena' : (ratio <= 0.65 ? 'dobrá cena' : '');
    }

    return '' +
      '<article class="deal-card">' +
        '<div class="deal-media">' +
          '<span class="initials" aria-hidden="true">' + esc(initials(d.city, d.destination)) + '</span>' + img +
          (disc >= 10 ? '<span class="badge discount">−' + disc + ' %</span>' : '') +
          '<span class="badge score">skóre ' + esc(d.score == null ? '–' : d.score) + '</span>' +
        '</div>' +
        '<div class="deal-body">' +
          '<div class="deal-place"><span class="deal-city">' + esc(d.city || d.destination) + '</span>' +
            '<span class="deal-country">' + esc(d.country || '') + '</span></div>' +
          '<div class="deal-price-row">' +
            '<span class="deal-price">' + fmtPrice(d.price) + '</span>' +
            (d.avg_price ? '<span class="deal-avg">' + fmtPrice(d.avg_price) + '</span>' : '') +
          '</div>' +
          (verdict ? '<div class="deal-verdict">' + esc(verdict) + '</div>' : '') +
          '<div class="deal-dates">' + esc(fmtDate(d.out_date)) + (d.ret_date ? ' – ' + esc(fmtDate(d.ret_date)) : '') + '</div>' +
          '<div class="deal-meta">' + meta.join('') + '</div>' +
          '<div class="deal-route">' + esc(d.origin) + ' → ' + esc(d.destination) + ' · ' + esc((d.cabin || 'business').toUpperCase()) + '</div>' +
          '<a class="deal-btn" href="' + esc(d.link || '#') + '" target="_blank" rel="noopener">Otvoriť na Google Flights ↗</a>' +
        '</div>' +
      '</article>';
  }

  function renderDeals() {
    var list = visibleDeals();
    var grid = $('deals-grid');
    var empty = $('empty-deals');
    grid.innerHTML = list.map(dealCard).join('');
    grid.style.display = list.length ? '' : 'none';
    empty.hidden = list.length > 0;
    $('deals-count').textContent = list.length + ' z ' + DEALS.length + ' ponúk';
    $('price-value').textContent = 'do ' + fmtPrice(state.maxPrice);
  }

  // ---------- watchlist ----------
  function sparkline(points, threshold) {
    if (!points || points.length < 2) {
      return '<span class="no-trend">zatiaľ málo dát</span>';
    }
    var pts = points.slice(-24).map(function (p) { return Number(p[1]); });
    var min = Math.min.apply(null, pts);
    var max = Math.max.apply(null, pts);
    if (threshold && threshold > 0 && threshold >= min && threshold <= max) {
      // threshold sa zmestí do rozsahu
    } else {
      threshold = null;
    }
    var w = 140, h = 40, pad = 4;
    var lo = min, hi = max;
    if (threshold !== null) { lo = Math.min(lo, threshold); hi = Math.max(hi, threshold); }
    if (hi === lo) { hi = lo + 1; }
    var step = (w - pad * 2) / (pts.length - 1);
    var coords = pts.map(function (v, i) {
      var x = pad + i * step;
      var y = h - pad - ((v - lo) / (hi - lo)) * (h - pad * 2);
      return [x, y];
    });
    var poly = coords.map(function (c) { return c[0].toFixed(1) + ',' + c[1].toFixed(1); }).join(' ');
    var last = coords[coords.length - 1];
    var thr = '';
    if (threshold !== null) {
      var ty = h - pad - ((threshold - lo) / (hi - lo)) * (h - pad * 2);
      thr = '<line x1="' + pad + '" y1="' + ty.toFixed(1) + '" x2="' + (w - pad) + '" y2="' + ty.toFixed(1) + '" stroke="rgba(251,191,36,.55)" stroke-width="1" stroke-dasharray="3 3"></line>';
    }
    return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="Vývoj ceny">' +
      thr +
      '<polyline points="' + poly + '" fill="none" stroke="#5eead4" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></polyline>' +
      '<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="3" fill="#b7f36b"></circle>' +
      '</svg>';
  }

  function watchRow(w) {
    var key = w.origin + '>' + w.destination + '|' + (w.cabin || 'business');
    var entry = HISTORY[key] || {};
    var points = entry.points || [];
    var priceHtml = w.price
      ? '<span class="watch-price' + (w.hit ? ' hit' : '') + '">' + fmtPrice(w.price) + '</span>'
      : '<span class="watch-price">–</span>';
    var dates = w.out_date ? fmtDate(w.out_date) + (w.ret_date ? ' – ' + fmtDate(w.ret_date) : '') : 'zatiaľ nekontrolované';
    var checked = w.checked_at ? 'kontrola ' + fmtDateTime(w.checked_at) : '';
    return '' +
      '<div class="watch-row' + (w.hit ? ' hit' : '') + '">' +
        '<div>' +
          '<div class="watch-route"><span class="watch-code">' + esc(w.origin) + '</span><span class="watch-arrow">→</span>' +
            '<span class="watch-code">' + esc(w.destination) + '</span></div>' +
          '<div class="watch-label">' + esc(w.label || '') + ' · ' + esc(dates) + '</div>' +
        '</div>' +
        '<div class="watch-price-block">' + priceHtml +
          '<div class="watch-target">cieľ <b>≤ ' + fmtPrice(w.max_price) + '</b>' + (w.hit ? ' · <span style="color:var(--good);font-weight:700;">pod prahom</span>' : '') + '</div>' +
        '</div>' +
        '<div class="watch-trend">' + sparkline(points, w.max_price) + '</div>' +
        '<div class="watch-action">' +
          '<a class="watch-link" href="' + esc(w.link || '#') + '" target="_blank" rel="noopener">Google Flights ↗</a>' +
          (checked ? '<span class="watch-checked">' + esc(checked) + '</span>' : '') +
        '</div>' +
      '</div>';
  }

  function renderWatch() {
    var box = $('watch-list');
    if (!WATCH.length) {
      box.innerHTML = '<div class="empty">Watchlist je prázdny.</div>';
    } else {
      box.innerHTML = WATCH.map(watchRow).join('');
    }
    var hits = WATCH.filter(function (w) { return w.hit; }).length;
    $('watch-count').textContent = WATCH.length + ' trás · ' + hits + ' pod prahom';
  }

  // ---------- init ----------
  function bind() {
    var search = $('search');
    search.addEventListener('input', function () { state.q = search.value; renderDeals(); });

    $('stops').addEventListener('change', function (e) { state.stops = e.target.value; renderDeals(); });
    $('sort').addEventListener('change', function (e) { state.sort = e.target.value; renderDeals(); });

    var range = $('price-range');
    range.min = 0;
    range.max = PRICE_CEIL;
    range.step = 50;
    range.value = state.maxPrice;
    range.addEventListener('input', function () {
      state.maxPrice = Number(range.value);
      renderDeals();
    });
  }

  function init() {
    $('updated').textContent = DATA.updated_at ? 'aktualizované ' + fmtDateTime(DATA.updated_at) : 'bez dát';
    if (DATA.demo) $('demo-banner').classList.add('show');
    renderStats();
    renderOriginChips();
    bind();
    renderDeals();
    renderWatch();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    });
  }
})();
