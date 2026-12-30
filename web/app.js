/* BizzRadar – frontend (vanilla JS, žiadne závislosti) */
(function () {
  'use strict';

  var DATA = window.LETENKY_DATA || {};
  var DEALS = (Array.isArray(DATA.deals) ? DATA.deals : []).filter(function (d) { return isDealValid(d); });
  var WATCH = Array.isArray(DATA.watch) ? DATA.watch.slice() : [];
  var HISTORY = DATA.history || {};
  var CURRENCY = DATA.currency || 'EUR';
  var SETTINGS = DATA.settings || {};
  var REPO_URL = 'https://github.com/renchomova/bizzradar';

  var state = {
    origin: 'all',
    continent: 'any',
    q: '',
    stops: 'any',
    maxPrice: null,
    sort: 'score',
    verdict: 'any',
    airline: 'any',
    alliance: 'any',
    cabinMix: 'any'
  };

  var PAGE_SIZE = 12;
  var shownDeals = PAGE_SIZE;

  var ALL_ORIGINS = [];
  (SETTINGS.origins && SETTINGS.origins.length ? SETTINGS.origins : []).forEach(function (o) {
    if (ALL_ORIGINS.indexOf(o) === -1) ALL_ORIGINS.push(o);
  });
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

  var PLANE_SVG = '<svg class="ico-plane" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>';

  // ---------- helpers ----------
  function $(id) { return document.getElementById(id); }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function normText(value) {
    return String(value == null ? '' : value).toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/\u0131/g, 'i').replace(/\u0142/g, 'l').replace(/\u00df/g, 'ss');
  }

  // Slovenské názvy krajín → ako ich píše Google (Türkiye, Greece…)
  var COUNTRY_ALIASES = {
    'turecko': 'turkiye', 'grecko': 'greece', 'nemecko': 'germany', 'francuzsko': 'france',
    'spanielsko': 'spain', 'taliansko': 'italy', 'rakusko': 'austria', 'svajciarsko': 'switzerland',
    'anglicko': 'united kingdom', 'holandsko': 'netherlands', 'belgicko': 'belgium',
    'dansko': 'denmark', 'norsko': 'norway', 'svedsko': 'sweden', 'finsko': 'finland',
    'polsko': 'poland', 'madarsko': 'hungary', 'cesko': 'czechia', 'chorvatsko': 'croatia',
    'srbsko': 'serbia', 'rusko': 'russia', 'cina': 'china', 'japonsko': 'japan',
    'thajsko': 'thailand', 'juzna korea': 'south korea', 'korea': 'south korea',
    'emiraty': 'united arab emirates', 'usa': 'united states', 'kanada': 'canada',
    'egypt': 'egypt', 'maroko': 'morocco', 'tunisko': 'tunisia', 'alzirsko': 'algeria',
    'island': 'iceland', 'portugalsko': 'portugal', 'irsko': 'ireland',
    'maledivy': 'maldives', 'filipiny': 'philippines', 'indonezia': 'indonesia',
    'malajzia': 'malaysia', 'singapur': 'singapore', 'vietnam': 'vietnam', 'indie': 'india',
    'mexiko': 'mexico', 'brazilia': 'brazil', 'argentina': 'argentina', 'australia': 'australia',
    'novy zeland': 'new zealand', 'katar': 'qatar', 'kuvajt': 'kuwait', 'kazachstan': 'kazakhstan',
    'jordan': 'jordan', 'saudska arabia': 'saudi arabia', 'oman': 'oman', 'taiwan': 'taiwan'
  };

  function daysUntil(iso) {
    if (!iso) return null;
    var m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return null;
    var target = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    var now = new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.round((target - today) / 86400000);
  }

  function urgencyLabel(days) {
    if (days <= 0) return 'odlet dnes';
    if (days === 1) return 'odlet zajtra';
    if (days >= 2 && days <= 4) return 'odlet o ' + days + ' dni';
    return 'odlet o ' + days + ' dní';
  }

  function levelLabel(level) {
    var l = String(level || '').toLowerCase();
    if (l === 'low') return 'nízka cena';
    if (l === 'high') return 'vysoká cena';
    if (l === 'typical') return 'typická cena';
    return '';
  }

  function levelClass(level) {
    var l = String(level || '').toLowerCase();
    return l === 'low' ? 'lvl-low' : (l === 'high' ? 'lvl-high' : 'lvl-typical');
  }

  // Google price_history: [[timestamp, price], ...] → mini SVG graf (~60 dní)
  function priceHistorySvg(points) {
    if (!Array.isArray(points) || points.length < 3) return '';
    var pts = points.slice(-60).map(function (p) { return Number(p[1]); }).filter(function (v) { return v > 0; });
    if (pts.length < 3) return '';
    var min = Math.min.apply(null, pts);
    var max = Math.max.apply(null, pts);
    var w = 240, h = 54, padX = 6, padY = 7;
    var lo = min, hi = max;
    if (hi === lo) hi = lo + 1;
    var step = (w - padX * 2) / (pts.length - 1);
    var coords = pts.map(function (v, i) {
      return (padX + i * step).toFixed(1) + ',' + (h - padY - ((v - lo) / (hi - lo)) * (h - padY * 2)).toFixed(1);
    }).join(' ');
    var area = 'M' + padX + ',' + (h - padY) + ' L' + coords.replace(/ /g, ' L') + ' L' + (w - padX) + ',' + (h - padY) + ' Z';
    return '<div class="gspark"><svg viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="Google história ceny">' +
      '<path d="' + area + '" fill="rgba(94,234,212,.10)"/>' +
      '<polyline points="' + coords + '" fill="none" stroke="#5eead4" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
      '</svg>' +
      '<div class="gspark-meta"><span>min ' + fmtPrice(min) + '</span><span>max ' + fmtPrice(max) + '</span><span>teraz ' + fmtPrice(pts[pts.length - 1]) + '</span></div></div>';
  }

  // Blok „Google cenový kontext“: typické rozpätie, hladina ceny, ~60-dňová história
  function insightsBlock(item) {
    var low = Number(item.typical_low || 0);
    var high = Number(item.typical_high || 0);
    var rawLevel = String(item.price_level || item.level || '').toLowerCase();
    var level = levelLabel(rawLevel);
    var hist = Array.isArray(item.price_history) ? item.price_history : [];
    var range = '';
    if (low && high) {
      range = '<div class="ins-row"><span class="ins-label">Google typicky na tieto dátumy</span>' +
        '<b>' + fmtPrice(low) + ' – ' + fmtPrice(high) + '</b>' +
        (level ? '<span class="lvl ' + levelClass(rawLevel) + '">Google: ' + esc(level) + '</span>' : '') +
        (item.google_lowest ? '<span class="ins-note">najnižšie videné ' + fmtPrice(item.google_lowest) + '</span>' : '') +
        '</div>';
    } else if (level) {
      range = '<div class="ins-row"><span class="lvl ' + levelClass(rawLevel) + '">Google: ' + esc(level) + '</span></div>';
    }
    var spark = priceHistorySvg(hist);
    if (!range && !spark) return '';
    return '<div class="dates-block insights-block"><div class="dates-title">Google cenový kontext</div>' +
      range + (spark ? '<div class="ins-spark">' + spark + '</div>' : '') + '</div>';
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

  function fmtClock(value) {
    if (!value) return '';
    var m = String(value).match(/(\d{2}):(\d{2})/);
    return m ? m[1] + ':' + m[2] : String(value);
  }

  function fmtDuration(minutes) {
    var m = Number(minutes || 0);
    if (!m) return '';
    var h = Math.floor(m / 60);
    var rest = m % 60;
    return h + ' h' + (rest ? ' ' + rest + ' min' : '');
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

  function todayIso() {
    var n = new Date();
    return n.getFullYear() + '-' + String(n.getMonth() + 1).padStart(2, '0') + '-' + String(n.getDate()).padStart(2, '0');
  }

  function isDealValid(d) {
    if (!d || !d.out_date) return false;
    // odlet dnes alebo v minulosti = už neplatná letenka
    if (String(d.out_date) <= todayIso()) return false;
    if (d.ret_date && String(d.ret_date) <= String(d.out_date)) return false;
    return true;
  }

  function initials(city, dest) {
    var s = String(city || dest || '??').trim();
    return s.slice(0, 2).toUpperCase();
  }

  function cabinKey(cabin) {
    return String(cabin || '').toLowerCase().replace(/\s+/g, '_').replace(/_class$/, '');
  }

  function cabinLabel(cabin) {
    var map = { business: 'Business', economy: 'Economy', premium_economy: 'Premium economy', first: 'First' };
    return map[cabinKey(cabin)] || (cabin ? String(cabin) : 'Business');
  }

  var CABIN_MIX_LABELS = {
    eco_feeder_business: 'Economy prípoj + Business',
    premium_mix: 'Mix s Premium Economy',
    first_mix: 'First + Business',
    long_eco_mix: 'Hlavný let Economy',
    mixed_other: 'Mixed cabin'
  };
  var CABIN_MIX_SHORT = {
    eco_feeder_business: 'BUSINESS + ECONOMY PRÍPOJ',
    premium_mix: 'BUSINESS + PREMIUM ECONOMY',
    first_mix: 'FIRST + BUSINESS',
    long_eco_mix: 'ECONOMY + BUSINESS',
    mixed_other: 'MIX KABÍN'
  };

  function mixLabel(m) {
    if (!m) return '';
    if (m.type === 'first_mix') {
      return (m.lower_classes && m.lower_classes.length) ? 'Mix s First' : 'First + Business';
    }
    return CABIN_MIX_LABELS[m.type] || 'Mixed cabin';
  }

  function cabinKeyOfClass(ts) {
    var c = String(ts || '').toLowerCase();
    if (c.indexOf('business') !== -1) return 'business';
    if (c.indexOf('premium') !== -1) return 'premium_economy';
    if (c.indexOf('first') !== -1) return 'first';
    if (c.indexOf('economy') !== -1 || c.indexOf('coach') !== -1) return 'economy';
    return '';
  }

  function classifyCabinMix(segs) {
    var items = [];
    (segs || []).forEach(function (s) {
      var k = cabinKeyOfClass(s.travel_class || s.travelClass || s.cabin);
      if (k) items.push({ key: k, dur: Number(s.duration) || 0, dir: s.dir || '' });
    });
    if (!items.length) return null;
    var total = 0, mins = { business: 0, economy: 0, premium_economy: 0, first: 0 };
    items.forEach(function (x) { total += x.dur; mins[x.key] += x.dur; });
    var lower = items.filter(function (x) { return x.key === 'economy' || x.key === 'premium_economy'; });
    var longestKey = items.slice().sort(function (a, b) { return b.dur - a.dur; })[0].key;
    var ecoSegs = items.filter(function (x) { return x.key === 'economy'; });
    var ecoShort = ecoSegs.length > 0 && ecoSegs.every(function (x) {
      return x.dur <= 180 || (total && x.dur / total <= 0.25);
    });
    var typ = 'pure_business';
    var hasFirst = mins.first > 0;
    var hasOther = (mins.business + mins.economy + mins.premium_economy) > 0;
    if (hasFirst && !hasOther) {
      typ = 'pure_first';
    } else if (hasFirst) {
      typ = 'first_mix';
    } else if (lower.length) {
      if (longestKey === 'business' && mins.economy > 0 && ecoShort && mins.economy >= mins.premium_economy) {
        typ = 'eco_feeder_business';
      } else if (longestKey === 'business' && mins.premium_economy > 0) {
        typ = 'premium_mix';
      } else if (longestKey === 'economy') {
        typ = 'long_eco_mix';
      } else {
        typ = 'mixed_other';
      }
    } else if (!mins.business && mins.first > 0 && longestKey === 'first') {
      typ = 'pure_first';
    }
    var lowerKeys = [];
    lower.forEach(function (x) { if (lowerKeys.indexOf(x.key) === -1) lowerKeys.push(x.key); });
    var dirItems = lower.concat(hasFirst && hasOther ? items.filter(function (x) { return x.key === 'first'; }) : []);
    return {
      type: typ,
      business_minutes: mins.business,
      economy_minutes: mins.economy,
      premium_minutes: mins.premium_economy,
      first_minutes: mins.first,
      total_minutes: total,
      lower_classes: lowerKeys,
      outbound_mixed: dirItems.some(function (x) { return x.dir === 'out'; }),
      return_mixed: dirItems.some(function (x) { return x.dir === 'ret'; })
    };
  }

  function cabinMixOf(item) {
    var detail = (item && item.detail) || {};
    if (detail.cabin_mix && detail.cabin_mix.type) return detail.cabin_mix;
    if (item && item.cabin_mix && item.cabin_mix.type) return item.cabin_mix;
    var segs = [];
    (detail.segments || []).forEach(function (s) {
      segs.push({ travel_class: s.travel_class, duration: s.duration, dir: 'out' });
    });
    (detail.return_segments || []).forEach(function (s) {
      segs.push({ travel_class: s.travel_class, duration: s.duration, dir: 'ret' });
    });
    if (!segs.length) return null;
    return classifyCabinMix(segs);
  }

  function isMixedCabin(mix) {
    return !!mix && mix.type && mix.type !== 'pure_business' && mix.type !== 'pure_first';
  }

  function mixTitle(m) {
    if (!m) return '';
    if (m.type === 'eco_feeder_business') return 'Dlhý let v Business, krátky prípoj v Economy';
    if (m.type === 'premium_mix') return 'Časť letu je v Premium Economy';
    if (m.type === 'first_mix') return 'Časť letu je v First triede (vyššia kabína ako Business)';
    if (m.type === 'long_eco_mix') return 'Hlavný let je v Economy, len kratší úsek v Business';
    return 'Kombinácia kabín';
  }

  function cabinWarnHtml(mix) {
    if (!isMixedCabin(mix)) return '';
    var dirs = [];
    if (mix.outbound_mixed) dirs.push('tam');
    if (mix.return_mixed) dirs.push('späť');
    var where = dirs.length ? ' (' + dirs.join(' a ') + ')' : '';
    if (mix.type === 'eco_feeder_business') {
      return '<div class="cabin-warn cabin-warn-mix">⚠ <b>Mix kabín:</b> dlhý let v Business (' +
        esc(fmtDuration(mix.business_minutes)) + ') + krátky úsek v Economy (' +
        esc(fmtDuration(mix.economy_minutes)) + ')' + esc(where) +
        '. Cena je nižšia než čistý business – over batožinu a služby na economy úseku.</div>';
    }
    if (mix.type === 'premium_mix') {
      return '<div class="cabin-warn cabin-warn-mix">⚠ <b>Mix kabín:</b> časť letu je v Premium Economy' +
        esc(where) + ' – over batožinu a služby.</div>';
    }
    if (mix.type === 'first_mix') {
      return '<div class="cabin-warn cabin-warn-first">✨ <b>First + Business:</b> časť letu je v First triede (' +
        esc(fmtDuration(mix.first_minutes)) + ')' +
        (mix.business_minutes ? ' + Business (' + esc(fmtDuration(mix.business_minutes)) + ')' : '') +
        esc(where) + ' – vyššia kabína, over úseky pri rezervácii.</div>';
    }
    if (mix.type === 'long_eco_mix') {
      return '<div class="cabin-warn cabin-warn-danger">⚠ <b>Pozor:</b> hlavný let je v Economy, len kratší úsek je Business' +
        esc(where) + ' – nejde o plnohodnotnú business letenku.</div>';
    }
    return '<div class="cabin-warn cabin-warn-mix">⚠ <b>Mix kabín:</b> časť letu je v nižšej kabíne' +
      esc(where) + ' – over podmienky, kým zaplatíš.</div>';
  }

  var ALLIANCES = {
    'Star Alliance': ['lufthansa', 'austrian', 'swiss', 'lot', 'united', 'all nippon', 'ana', 'singapore airlines',
      'turkish', 'air china', 'egyptair', 'ethiopian', 'thai', 'aegean', 'air canada', 'brussels airlines',
      'croatia airlines', 'sas', 'tap air portugal', 'asiana', 'eva air', 'air new zealand', 'south african',
      'avianca', 'copa', 'shenzhen', 'air india'],
    'SkyTeam': ['air france', 'klm', 'delta', 'korean air', 'china airlines', 'vietnam airlines', 'saudia',
      'tarom', 'kenya airways', 'middle east airlines', 'xiamen', 'garuda', 'aerolineas', 'aeromexico',
      'china eastern', 'shanghai airlines', 'czech airlines', 'ita airways'],
    'Oneworld': ['qatar airways', 'british airways', 'iberia', 'finnair', 'american airlines', 'japan airlines',
      'malaysia airlines', 'royal jordanian', 'sri lankan', 'qantas', 'cathay pacific', 'alaska airlines',
      'royal air maroc', 'oman air']
  };

  var CONTINENT_LABELS = { eu: 'Európa', as: 'Ázia', af: 'Afrika', na: 'Severná Amerika', sa: 'Južná Amerika', oc: 'Oceánia' };
  var CONTINENT_ORDER = ['eu', 'as', 'af', 'na', 'sa', 'oc'];
  var COUNTRY_CONTINENT = {
    "afghanistan": "as", "albania": "eu", "algeria": "af", "american samoa": "oc", "andorra": "eu", "angola": "af",
    "anguilla": "na", "antigua and barbuda": "na", "argentina": "sa", "armenia": "as", "aruba": "na", "australia": "oc",
    "austria": "eu", "azerbaijan": "as", "bahamas": "na", "bahrain": "as", "bangladesh": "as", "barbados": "na",
    "belarus": "eu", "belgium": "eu", "belize": "na", "benin": "af", "bermuda": "na", "bhutan": "as",
    "bolivia": "sa", "bosnia": "eu", "bosnia and herzegovina": "eu", "botswana": "af", "brazil": "sa", "british indian ocean territory": "as",
    "british virgin islands": "na", "brunei": "as", "brunei darussalam": "as", "bulgaria": "eu", "burkina faso": "af", "burma": "as",
    "burundi": "af", "cabo verde": "af", "cambodia": "as", "cameroon": "af", "canada": "na", "cape verde": "af",
    "caribbean netherlands": "na", "cayman islands": "na", "central african republic": "af", "chad": "af", "chile": "sa", "china": "as",
    "christmas island": "as", "cocos (keeling) islands": "as", "colombia": "sa", "comoros": "af", "congo": "af", "cook islands": "oc",
    "costa rica": "na", "croatia": "eu", "cuba": "na", "curaçao": "na", "cyprus": "eu", "czech republic": "eu",
    "czechia": "eu", "côte d'ivoire": "af", "democratic republic of the congo": "af", "denmark": "eu", "djibouti": "af", "dominica": "na",
    "dominican republic": "na", "ecuador": "sa", "egypt": "af", "el salvador": "na", "equatorial guinea": "af", "eritrea": "af",
    "estonia": "eu", "eswatini": "af", "ethiopia": "af", "falkland islands": "sa", "faroe islands": "eu", "fiji": "oc",
    "finland": "eu", "france": "eu", "french guiana": "sa", "french polynesia": "oc", "french southern and antarctic lands": "af", "gabon": "af",
    "gambia": "af", "georgia": "as", "germany": "eu", "ghana": "af", "gibraltar": "eu", "greece": "eu",
    "greenland": "na", "grenada": "na", "guadeloupe": "na", "guam": "oc", "guatemala": "na", "guernsey": "eu",
    "guinea": "af", "guinea-bissau": "af", "guyana": "sa", "haiti": "na", "heard and mcdonald islands": "oc", "herzegovina": "eu",
    "honduras": "na", "hong kong": "as", "hungary": "eu", "iceland": "eu", "india": "as", "indonesia": "as",
    "iran": "as", "iraq": "as", "ireland": "eu", "isle of man": "eu", "israel": "as", "italy": "eu",
    "ivory coast": "af", "jamaica": "na", "japan": "as", "jersey": "eu", "jordan": "as", "kazakhstan": "as",
    "kenya": "af", "kiribati": "oc", "korea": "as", "kosovo": "eu", "kuwait": "as", "kyrgyzstan": "as",
    "laos": "as", "latvia": "eu", "lebanon": "as", "lesotho": "af", "liberia": "af", "libya": "af",
    "liechtenstein": "eu", "lithuania": "eu", "luxembourg": "eu", "macao": "as", "macau": "as", "macedonia": "eu",
    "madagascar": "af", "malawi": "af", "malaysia": "as", "maldives": "as", "mali": "af", "malta": "eu",
    "marshall islands": "oc", "martinique": "na", "mauritania": "af", "mauritius": "af", "mayotte": "af", "mexico": "na",
    "micronesia": "oc", "moldova": "eu", "monaco": "eu", "mongolia": "as", "montenegro": "eu", "montserrat": "na",
    "morocco": "af", "mozambique": "af", "myanmar": "as", "namibia": "af", "nauru": "oc", "nepal": "as",
    "netherlands": "eu", "new caledonia": "oc", "new zealand": "oc", "nicaragua": "na", "niger": "af", "nigeria": "af",
    "niue": "oc", "norfolk island": "oc", "north korea": "as", "north macedonia": "eu", "northern mariana islands": "oc", "norway": "eu",
    "oman": "as", "pakistan": "as", "palau": "oc", "palestine": "as", "palestinian territory": "as", "panama": "na",
    "papua new guinea": "oc", "paracel islands (disputed)": "as", "paraguay": "sa", "peru": "sa", "philippines": "as", "pitcairn": "oc",
    "poland": "eu", "portugal": "eu", "puerto rico": "na", "qatar": "as", "republic of korea": "as", "republic of the congo": "af",
    "romania": "eu", "russia": "eu", "rwanda": "af", "réunion": "af", "saint barthélemy": "na", "saint helena, ascension and tristan da cunha": "af",
    "saint kitts and nevis": "na", "saint lucia": "na", "saint martin": "na", "saint pierre and miquelon": "na", "saint vincent and the grenadines": "na", "samoa": "oc",
    "san marino": "eu", "saudi arabia": "as", "senegal": "af", "serbia": "eu", "seychelles": "af", "sierra leone": "af",
    "singapore": "as", "sint maarten": "na", "slovakia": "eu", "slovenia": "eu", "solomon islands": "oc", "somalia": "af",
    "south africa": "af", "south korea": "as", "south sudan": "af", "spain": "eu", "sri lanka": "as", "sudan": "af",
    "suriname": "sa", "swaziland": "af", "sweden": "eu", "switzerland": "eu", "syria": "as", "são tomé and principe": "af",
    "taiwan": "as", "tajikistan": "as", "tanzania": "af", "thailand": "as", "timor-leste": "as", "togo": "af",
    "tokelau": "oc", "tonga": "oc", "trinidad and tobago": "na", "tunisia": "af", "turkey": "eu", "turkmenistan": "as",
    "turks and caicos islands": "na", "tuvalu": "oc", "türkiye": "eu", "u.s. virgin islands": "na", "uae": "as", "uganda": "af",
    "uk": "eu", "ukraine": "eu", "united arab emirates": "as", "united kingdom": "eu", "united states": "na", "united states minor outlying islands": "oc",
    "united states of america": "na", "unknown or unassigned country": "af", "uruguay": "sa", "usa": "na", "uzbekistan": "as", "vanuatu": "oc",
    "vatican city": "eu", "venezuela": "sa", "viet nam": "as", "vietnam": "as", "wallis and futuna": "oc", "western sahara (disputed territory)": "af",
    "yemen": "as", "zambia": "af", "zimbabwe": "af"
  };
  function continentOf(item) {
    var c = String((item && item.country) || '').trim().toLowerCase();
    if (!c) return '';
    return COUNTRY_CONTINENT[c] || '';
  }
  function continentLabel(code) { return CONTINENT_LABELS[code] || ''; }

  function isPreferredName(name) {
    var prefer = SETTINGS.prefer_airlines || [];
    var names = String(name || '').split(' + ');
    for (var i = 0; i < names.length; i++) {
      var n = names[i].trim().toLowerCase();
      if (!n) continue;
      for (var j = 0; j < prefer.length; j++) {
        var p = String(prefer[j] || '').trim().toLowerCase();
        if (!p) continue;
        if (n === p || p.indexOf(n + ' ') === 0 || n.indexOf(p + ' ') === 0) return true;
      }
    }
    return false;
  }

  function patternMatch(airline, pat) {
    if (airline === pat) return true;
    if (airline.indexOf(pat + ' ') === 0) return true;
    if (airline.indexOf(' ' + pat + ' ') !== -1) return true;
    return false;
  }

  function allianceOf(airline) {
    var a = String(airline || '').toLowerCase().trim();
    if (!a) return '';
    for (var name in ALLIANCES) {
      if (!Object.prototype.hasOwnProperty.call(ALLIANCES, name)) continue;
      var list = ALLIANCES[name];
      for (var i = 0; i < list.length; i++) {
        if (patternMatch(a, list[i])) return name;
      }
    }
    return '';
  }

  function verdictOf(d) {
    if (d && d.verdict && d.verdict.label) return d.verdict;
    if (d && d.avg_price && d.price) {
      var r = d.price / d.avg_price;
      if (r <= 0.6) return { code: 'buy', label: 'kúpiť teraz', reason: Math.round((1 - r) * 100) + ' % pod bežnou cenou' };
      if (r <= 0.85) return { code: 'watch', label: 'sledovať', reason: Math.round((1 - r) * 100) + ' % pod bežnou cenou' };
      return { code: 'wait', label: 'počkať', reason: 'cena je nad bežnou úrovňou' };
    }
    return null;
  }

  function nightsBetween(a, b) {
    if (!a || !b) return null;
    var d1 = new Date(String(a).slice(0, 10) + 'T00:00:00Z');
    var d2 = new Date(String(b).slice(0, 10) + 'T00:00:00Z');
    var n = Math.round((d2 - d1) / 86400000);
    return isFinite(n) && n > 0 ? n : null;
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
    var lastByOrigin = {};
    DEALS.forEach(function (d) {
      if (!d.origin || !d.found_at) return;
      if (!lastByOrigin[d.origin] || d.found_at > lastByOrigin[d.origin]) lastByOrigin[d.origin] = d.found_at;
    });
    var html = '<button class="chip' + (state.origin === 'all' ? ' active' : '') + '" data-origin="all">Všetky</button>';
    ALL_ORIGINS.forEach(function (o) {
      var tip = lastByOrigin[o] ? ' title="Naposledy skontrolované: ' + esc(fmtDateTime(lastByOrigin[o])) + '"' : '';
      html += '<button class="chip' + (state.origin === o ? ' active' : '') + '" data-origin="' + esc(o) + '"' + tip + '>' + esc(o) + '</button>';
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

  function renderContinentChips() {
    var box = $('continent-chips');
    if (!box) return;
    var counts = {};
    DEALS.forEach(function (d) {
      var c = continentOf(d);
      if (c) counts[c] = (counts[c] || 0) + 1;
    });
    var html = '<button class="chip' + (state.continent === 'any' ? ' active' : '') + '" data-continent="any">Všetky' +
      '<span class="chip-count">' + DEALS.length + '</span></button>';
    CONTINENT_ORDER.forEach(function (c) {
      if (!counts[c]) return;
      html += '<button class="chip' + (state.continent === c ? ' active' : '') + '" data-continent="' + esc(c) + '">' +
        esc(continentLabel(c)) + '<span class="chip-count">' + counts[c] + '</span></button>';
    });
    var unknown = DEALS.filter(function (d) { return !continentOf(d); }).length;
    if (unknown) {
      html += '<button class="chip' + (state.continent === 'other' ? ' active' : '') + '" data-continent="other">Iné' +
        '<span class="chip-count">' + unknown + '</span></button>';
    }
    box.innerHTML = html;
    Array.prototype.forEach.call(box.querySelectorAll('.chip'), function (btn) {
      btn.addEventListener('click', function () {
        state.continent = btn.getAttribute('data-continent');
        renderContinentChips();
        renderDeals();
      });
    });
  }

  function visibleDeals() {
    var q0 = normText(state.q.trim());
    var qAlias = COUNTRY_ALIASES[q0] || '';
    var list = DEALS.filter(function (d) {
      if (!isDealValid(d)) return false;
      if (state.origin !== 'all' && d.origin !== state.origin) return false;
      if (state.continent !== 'any') {
        var cont = continentOf(d);
        if (state.continent === 'other' ? !!cont : cont !== state.continent) return false;
      }
      if (state.stops !== 'any' && Number(d.stops || 0) > Number(state.stops)) return false;
      if (state.maxPrice !== null && Number(d.price) > state.maxPrice) return false;
      if (state.verdict !== 'any') {
        var vd = verdictOf(d);
        if (!vd || vd.code !== state.verdict) return false;
      }
      if (state.airline !== 'any') {
        var parts = String(d.airline || '').split(' + ').map(function (s) { return s.trim(); });
        if (parts.indexOf(state.airline) === -1) return false;
      }
      if (state.alliance !== 'any') {
        var al = allianceOf(d.airline);
        if (state.alliance === 'none' ? al !== '' : al !== state.alliance) return false;
      }
      if (state.cabinMix !== 'any') {
        var mx = cabinMixOf(d);
        var mt = mx ? mx.type : '';
        if (state.cabinMix === 'pure') {
          if (mt !== 'pure_business') return false;
        } else if (state.cabinMix === 'eco_feeder') {
          if (mt !== 'eco_feeder_business') return false;
        } else if (state.cabinMix === 'first') {
          if (mt !== 'pure_first' && !(d.cabin === 'first' && !mx)) return false;
        } else if (state.cabinMix === 'first_mix') {
          if (mt !== 'first_mix') return false;
        } else if (state.cabinMix === 'mixed') {
          if (!mt || mt === 'pure_business' || mt === 'pure_first') return false;
        }
      }
      if (q0) {
        var hay = normText([d.city, d.country, continentLabel(continentOf(d)), d.destination, d.origin, d.airline, d.aircraft_summary].join(' '));
        if (hay.indexOf(q0) === -1 && (!qAlias || hay.indexOf(qAlias) === -1)) return false;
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
    if (d.airline) {
      meta.push('<span>' + (d.preferred ? '<span class="pref-star" title="Preferovaná aerolinka">★</span>' : '') + PLANE_SVG + esc(d.airline) + '</span>');
    } else if (Array.isArray(d.airlines) && d.airlines.length) {
      meta.push('<span>' + PLANE_SVG + esc(d.airlines.join(' + ')) + '</span>');
    } else {
      meta.push('<span class="no-airline">' + PLANE_SVG + 'aerolinka neuvedená</span>');
    }
    meta.push('<span>' + esc(stopsLabel(d.stops)) + '</span>');
    if (d.nights) meta.push('<span>' + esc(nightsLabel(d.nights)) + '</span>');
    if (d.flight_minutes) meta.push('<span>' + esc(fmtDuration(d.flight_minutes)) + '</span>');
    var du = daysUntil(d.out_date);
    if (du !== null && du >= 0 && du <= 7) meta.push('<span class="urgent">' + esc(urgencyLabel(du)) + '</span>');
    if (d.typical_low && d.typical_high) meta.push('<span class="typ">typicky ' + fmtPrice(d.typical_low) + '–' + fmtPrice(d.typical_high) + '</span>');

    var verdict = verdictOf(d);
    var mix = cabinMixOf(d);
    var isFirstDeal = (mix && mix.type === 'pure_first') || d.cabin === 'first';
    var mixBadge = '';
    if (isMixedCabin(mix)) {
      mixBadge = '<div class="deal-mix mix-' + esc(mix.type) + '" title="' + esc(mixTitle(mix)) + '">' +
        (mix.type === 'first_mix' ? '✨ ' : '⚠ ') +
        esc(mixLabel(mix)) +
        (mix.return_mixed && !mix.outbound_mixed ? ' (spiatočná)' : '') + '</div>';
    }
    var firstBadge = isFirstDeal && !isMixedCabin(mix)
      ? '<div class="deal-first" title="Celá letenka vo First triede">👑 First trieda</div>'
      : '';
    var routeCabin = isMixedCabin(mix)
      ? esc(CABIN_MIX_SHORT[mix.type] || 'MIX KABÍN')
      : (isFirstDeal ? 'FIRST' : esc(cabinLabel(d.cabin).toUpperCase()));
    var aircraft = d.aircraft_summary
      ? '<div class="deal-aircraft">' + PLANE_SVG + '<span>' + esc(d.aircraft_summary) + '</span></div>'
      : '';

    return '' +
      '<article class="deal-card">' +
        '<div class="deal-media">' +
          '<span class="initials" aria-hidden="true">' + esc(initials(d.city, d.destination)) + '</span>' + img +
          (d.error_fare ? '<span class="badge errfare" title="Cena je podozrivo nízka oproti typickej – možná chybná cena">🔥 možná chybná cena</span>' : '') +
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
          (verdict ? '<div class="deal-verdict-row"><span class="vbadge v-' + esc(verdict.code) + '">' + esc(verdict.label) + '</span>' +
            (verdict.reason ? '<span class="v-reason">' + esc(verdict.reason) + '</span>' : '') + '</div>' : '') +
          '<div class="deal-dates">' + esc(fmtDate(d.out_date)) + (d.ret_date ? ' – ' + esc(fmtDate(d.ret_date)) : '') + '</div>' +
          '<div class="deal-meta">' + meta.join('') + '</div>' +
          aircraft +
          mixBadge + firstBadge +
          '<div class="deal-route">' + esc(d.origin) + ' → ' + esc(d.destination) + ' · ' + routeCabin + '</div>' +
          '<div class="deal-actions">' +
            '<button type="button" class="deal-btn secondary" data-detail="' + esc(d.id) + '">Detaily letu</button>' +
            '<a class="deal-btn" href="' + esc(d.link || '#') + '" target="_blank" rel="noopener">Google Flights ↗</a>' +
          '</div>' +
        '</div>' +
      '</article>';
  }

  function renderDeals(reset) {
    if (reset !== false) shownDeals = PAGE_SIZE;
    var list = visibleDeals();
    var part = list.slice(0, shownDeals);
    var grid = $('deals-grid');
    var empty = $('empty-deals');
    grid.innerHTML = part.map(dealCard).join('');
    grid.style.display = list.length ? '' : 'none';
    empty.hidden = list.length > 0;
    $('deals-count').textContent = list.length + ' z ' + DEALS.length + ' ponúk';
    $('price-value').textContent = 'do ' + fmtPrice(state.maxPrice);
    var wrap = $('load-more-wrap');
    if (wrap) {
      var rest = list.length - part.length;
      wrap.hidden = rest <= 0;
      if (rest > 0) {
        $('load-more').textContent = 'Zobraziť ďalších ' + Math.min(PAGE_SIZE, rest);
        $('load-more-count').textContent = 'zobrazených ' + part.length + ' z ' + list.length;
      }
    }
    var nd = $('nav-deals-count');
    if (nd) nd.textContent = DEALS.length;
    updateFiltersCount();
  }

  function activeFilterCount() {
    var n = 0;
    if (state.origin !== 'all') n++;
    if (state.continent !== 'any') n++;
    if (state.q && state.q.trim()) n++;
    if (state.verdict !== 'any') n++;
    if (state.airline !== 'any') n++;
    if (state.alliance !== 'any') n++;
    if (state.stops !== 'any') n++;
    if (state.maxPrice !== null && state.maxPrice < PRICE_CEIL) n++;
    if (state.sort !== 'score') n++;
    if (state.cabinMix !== 'any') n++;
    return n;
  }

  function updateFiltersCount() {
    var el = $('filters-count');
    if (!el) return;
    var n = activeFilterCount();
    el.textContent = n ? String(n) : '';
    el.hidden = !n;
    var bar = $('filters-active');
    var txt = $('filters-active-text');
    var topBtn = $('reset-filters-top');
    var emptyBtn = $('reset-filters');
    if (bar) bar.hidden = !n;
    if (txt && n) {
      txt.textContent = n === 1 ? '1 aktívny filter' : (n >= 5 ? n + ' aktívnych filtrov' : n + ' aktívne filtre');
    }
    if (topBtn) topBtn.textContent = n ? 'Zrušiť filtre (' + n + ')' : 'Zrušiť filtre';
    if (emptyBtn) emptyBtn.textContent = n ? 'Zrušiť filtre (' + n + ')' : 'Zrušiť filtre';
  }

  function resetFilters() {
    state.origin = 'all';
    state.continent = 'any';
    state.q = '';
    state.stops = 'any';
    state.maxPrice = PRICE_CEIL;
    state.sort = 'score';
    state.verdict = 'any';
    state.airline = 'any';
    state.alliance = 'any';
    state.cabinMix = 'any';
    $('search').value = '';
    $('stops').value = 'any';
    $('sort').value = 'score';
    $('verdict').value = 'any';
    $('airline').value = 'any';
    $('alliance').value = 'any';
    if ($('cabin-mix')) $('cabin-mix').value = 'any';
    $('price-range').value = PRICE_CEIL;
    renderOriginChips();
    renderContinentChips();
    renderDeals();
  }

  function setupFiltersToggle() {
    var toggle = $('filters-toggle');
    var panel = $('filters-panel');
    if (!toggle || !panel) return;
    function setOpen(open) {
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      panel.classList.toggle('collapsed', !open);
    }
    var isMobile = window.matchMedia('(max-width: 820px)').matches;
    setOpen(!isMobile);
    toggle.addEventListener('click', function () {
      setOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });
  }

  // ---------- watchlist ----------
  function sparkline(points, threshold) {
    if (!points || points.length < 2) {
      return '<span class="no-trend">zatiaľ málo dát</span>';
    }
    var pts = points.slice(-24).map(function (p) { return Number(p[1]); });
    var min = Math.min.apply(null, pts);
    var max = Math.max.apply(null, pts);
    if (!(threshold && threshold > 0 && threshold >= min && threshold <= max)) {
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

  function variantPrice(v) {
    return v && Number(v.price) ? Number(v.price) : null;
  }

  function variantDay(v) {
    return v && v.at ? fmtDate(String(v.at).slice(0, 10)) : '';
  }

  function variantLinksHtml(val) {
    var links = val && val.links ? val.links : null;
    if (links && (links.outbound || links.return)) {
      var out = [];
      if (links.outbound) out.push('<a href="' + esc(links.outbound) + '" target="_blank" rel="noopener">tam ↗</a>');
      if (links.return) out.push('<a href="' + esc(links.return) + '" target="_blank" rel="noopener">späť ↗</a>');
      return '<span class="var-links">' + out.join(' ') + '</span>';
    }
    if (val && val.link) {
      return '<a class="var-link" href="' + esc(val.link) + '" target="_blank" rel="noopener">Google Flights ↗</a>';
    }
    return '';
  }

  function watchVariantsBlock(item) {
    var wv = item.variants || {};
    var has = !(item.out_date && String(item.out_date) <= todayIso()) &&
      (variantPrice(wv.business_ow) || variantPrice(wv.business_economy) || variantPrice(wv.business_premium));
    if (!has) return '';
    function row(label, sub, val) {
      var p = variantPrice(val);
      var at = val && val.at ? ' · overené ' + variantDay(val) : '';
      return '<div class="var-row' + (p ? '' : ' empty') + '">' +
        '<div class="var-info"><b>' + esc(label) + '</b><span>' + esc(sub) + esc(at) + '</span></div>' +
        '<div class="var-right"><b class="var-price">' + (p ? fmtPrice(p) : '—') + '</b>' +
          (p ? variantLinksHtml(val) : '') + '</div>' +
      '</div>';
    }
    return '<div class="dates-block variants-block"><div class="dates-title">Cenové varianty (business tam + iná kabína späť)</div>' +
      row('Business tam + späť', 'roundtrip, hlavná ponuka', { price: item.price, at: item.checked_at, link: item.link }) +
      row('Business tam + Economy späť', 'dve samostatné jednosmerné letenky', wv.business_economy) +
      row('Business tam + Premium economy späť', 'dve samostatné jednosmerné letenky', wv.business_premium) +
      row('Len tam Business', 'one-way, bez spiatočnej cesty', wv.business_ow) +
      '<div class="var-note">Varianty sú orientačné (Google Flights, jedna trieda na úsek). Pri kombinácii ide o súčet dvoch jednosmerných leteniek – over dostupnosť a podmienky pri rezervácii.</div>' +
      '</div>';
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
    var planeBits = [];
    if (w.airline) planeBits.push(esc(w.airline));
    if (w.aircraft_summary) planeBits.push(esc(w.aircraft_summary));
    var aircraft = planeBits.length
      ? '<span class="watch-aircraft">' + PLANE_SVG + planeBits.join(' · ') + '</span>'
      : '';
    var altList = Array.isArray(w.airline_options) ? w.airline_options.filter(function (a) {
      return a && a.airline && a.airline !== w.airline && Number(a.price) !== Number(w.price);
    }).slice(0, 5) : [];
    var altsHtml = altList.length
      ? '<div class="watch-alts"><b class="alts-lead">aj:</b>' + altList.map(function (a) {
          var pref = a.preferred || isPreferredName(a.airline);
          var isCheapest = w.picked_preferred && Number(a.price) === Number(w.cheapest_price);
          return '<span class="alt-air' + (isCheapest ? ' cheapest' : '') + '">' +
            (pref ? '<span class="star" aria-hidden="true">★</span> ' : '') +
            esc(a.airline) + ' <b>' + fmtPrice(a.price) + '</b>' +
            (isCheapest ? ' <em>najlacnejšie</em>' : '') +
            '</span>';
        }).join('') + '</div>'
      : '';
    var wLevel = String(w.price_level || w.level || '').toLowerCase();
    var wLevelText = levelLabel(wLevel);
    var wLevelHtml = (wLevelText || (w.typical_low && w.typical_high))
      ? '<div class="watch-level">' +
        (wLevelText ? '<span class="lvl ' + levelClass(wLevel) + '">Google: ' + esc(wLevelText) + '</span>' : '') +
        (w.typical_low && w.typical_high ? ' <span>typicky ' + fmtPrice(w.typical_low) + '–' + fmtPrice(w.typical_high) + '</span>' : '') +
        '</div>'
      : '';
    var wv = verdictOf(w);
    var datesList = (Array.isArray(w.dates) ? w.dates : []).filter(function (x) {
      return x && x.out_date && String(x.out_date) > todayIso();
    });
    var cheapest = datesList.length
      ? '<div class="watch-cheapest">najlacnejšie z dát: ' + esc(fmtDate(datesList[0].out_date)) + ' · ' + fmtPrice(datesList[0].price) +
        (datesList.length > 1 ? ' <span>· ' + datesList.length + ' dátumy v mriežke</span>' : '') + '</div>'
      : '';
    var wMix = cabinMixOf(w);
    var wMixHtml = isMixedCabin(wMix)
      ? '<div class="deal-mix mix-' + esc(wMix.type) + '">' + (wMix.type === 'first_mix' ? '✨ ' : '⚠ ') + esc(mixLabel(wMix)) + '</div>'
      : ((wMix && wMix.type === 'pure_first') || w.cabin === 'first'
        ? '<div class="deal-first">👑 First trieda</div>' : '');
    var wVar = w.variants || {};
    var wExpired = !!w.out_date && String(w.out_date) <= todayIso();
    var hasVars = !wExpired && !!(variantPrice(wVar.business_ow) || variantPrice(wVar.business_economy) || variantPrice(wVar.business_premium));
    var wVarsHtml = '';
    if (hasVars) {
      function vcell(label, val, active, title) {
        var p = variantPrice(val);
        return '<div class="wv-cell' + (active ? ' active' : '') + (p ? '' : ' empty') + '" title="' + esc(title || '') + '">' +
          '<span class="wv-label">' + esc(label) + '</span>' +
          '<b class="wv-price">' + (p ? fmtPrice(p) : '—') + '</b>' +
        '</div>';
      }
      function vtitle(base, val) {
        return base + (val && val.at ? ' · overené ' + variantDay(val) : '');
      }
      wVarsHtml = '<div class="watch-variants" aria-label="Cenové varianty">' +
        vcell('Business tam+späť', { price: w.price, at: w.checked_at }, true, vtitle('Roundtrip business tam aj späť', { at: w.checked_at })) +
        vcell('Business tam + Economy späť', wVar.business_economy, false, vtitle('Business tam + Economy späť (dve jednosmerné letenky)', wVar.business_economy)) +
        vcell('Business tam + Premium späť', wVar.business_premium, false, vtitle('Business tam + Premium economy späť (dve jednosmerné letenky)', wVar.business_premium)) +
        vcell('Len tam Business', wVar.business_ow, false, vtitle('Jednosmerná business letenka tam', wVar.business_ow)) +
      '</div>';
    }
    return '' +
      '<div class="watch-row' + (w.hit ? ' hit' : '') + '">' +
        '<div>' +
          '<div class="watch-route"><span class="watch-code">' + (w.any_origin ? 'ANY' : esc(w.origin)) + '</span><span class="watch-arrow">→</span>' +
            '<span class="watch-code">' + esc(w.destination) + '</span>' +
            (w.any_origin ? ' <span class="watch-any" title="Odlet z ktoréhokoľvek letiska">odkiaľkoľvek</span>' : '') +
            (wv ? ' <span class="vbadge v-' + esc(wv.code) + '">' + esc(wv.label) + '</span>' : '') +
            (w.error_fare ? ' <span class="err-tag" title="Podozrivo nízka cena oproti typickej – možná chybná cena">🔥 chybná cena?</span>' : '') + '</div>' +
          '<div class="watch-label">' + esc(w.label || '') + ' · ' + esc(dates) + '</div>' +
          aircraft + wMixHtml + altsHtml + cheapest +
        '</div>' +
        '<div class="watch-price-block">' + priceHtml +
          '<div class="watch-target">cieľ <b>≤ ' + fmtPrice(w.max_price) + '</b>' + (w.hit ? ' · <span style="color:var(--good);font-weight:700;">pod prahom</span>' : '') + '</div>' +
          wLevelHtml +
          (w.picked_preferred && w.cheapest_airline
            ? '<div class="watch-picked" title="Hlavná ponuka je preferovaná aerolinka; najlacnejšie celkovo ' + esc(w.cheapest_airline) + ' ' + fmtPrice(w.cheapest_price) + '"><span class="star" aria-hidden="true">★</span> vybraná preferovaná aerolinka</div>'
            : '') +
        '</div>' +
        '<div class="watch-trend">' + sparkline(points, w.max_price) + '</div>' +
        '<div class="watch-action">' +
          '<button type="button" class="watch-link watch-detail" data-watch-detail="' + esc(w.id) + '">Detail letu</button>' +
          '<a class="watch-link" href="' + esc(w.link || '#') + '" target="_blank" rel="noopener">Google Flights ↗</a>' +
          '<button type="button" class="watch-remove" data-remove="' + esc(w.id) + '" title="Odstrániť destináciu z watchlistu" aria-label="Odstrániť destináciu z watchlistu">✕<span class="rm-label"> Odstrániť</span></button>' +
          (checked ? '<span class="watch-checked">' + esc(checked) + '</span>' : '') +
        '</div>' +
        wVarsHtml +
      '</div>';
  }

  function renderWatch() {
    var box = $('watch-list');
    if (!WATCH.length) {
      box.innerHTML = '<div class="empty">Watchlist je prázdny. Pridaj mesto cez „+ Pridať mesto“.</div>';
    } else {
      box.innerHTML = WATCH.map(watchRow).join('');
    }
    var hits = WATCH.filter(function (w) { return w.hit; }).length;
    $('watch-count').textContent = WATCH.length + ' trás · ' + hits + ' pod prahom';
    var nw = $('nav-watch-count');
    if (nw) nw.textContent = WATCH.length;
  }

  // ---------- detail modal ----------
  function findDeal(id) {
    for (var i = 0; i < DEALS.length; i++) { if (DEALS[i].id === id) return DEALS[i]; }
    return null;
  }
  function findWatch(id) {
    for (var i = 0; i < WATCH.length; i++) { if (WATCH[i].id === id) return WATCH[i]; }
    return null;
  }

  var SEAT_AIRLINE_EXCEPTIONS = [
    { airline: /emirates/i, plane: /b?777/i, key: '232', label: '2-3-2 (Emirates 777)' },
    { airline: /turkish/i, plane: /b?777/i, key: '232', label: '2-3-2 (Turkish 777)' },
    { airline: /qatar/i, plane: /b?777/i, key: '222', label: '2-2-2 (Qatar 777)' },
    { airline: /air china/i, plane: /b?777|b?787/i, key: '222', label: '2-2-2 (Air China)' },
    { airline: /royal jordanian|ethiopian|china southern|egyptair/i, plane: /b?787/i, key: '222', label: '2-2-2 (podľa aerolinky)' },
    { airline: /condor/i, plane: /a330/i, key: '121', label: '1-2-1 (Condor A330neo)' }
  ];

  var SEAT_ROWS = {
    '121': [[1, -1, 1, 1, -1, 1], [1, -1, 1, 1, -1, 1], [1, -1, 1, 1, -1, 1], [1, -1, 1, 1, -1, 1]],
    '222': [[1, 1, -1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, -1, 1, 1]],
    '232': [[1, 1, -1, 1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, 1, -1, 1, 1], [1, 1, -1, 1, 1, 1, -1, 1, 1]],
    '22': [[1, 1, -1, 1, 1], [1, 1, -1, 1, 1], [1, 1, -1, 1, 1], [1, 1, -1, 1, 1]]
  };

  function seatLayout(airline, airplane) {
    var a = String(airplane || '').toLowerCase();
    var al = String(airline || '').toLowerCase();
    if (!a) return null;
    for (var i = 0; i < SEAT_AIRLINE_EXCEPTIONS.length; i++) {
      var ex = SEAT_AIRLINE_EXCEPTIONS[i];
      if (ex.airline.test(al) && ex.plane.test(a)) return { key: ex.key, label: ex.label };
    }
    if (/a380/.test(a)) return { key: '121', label: '1-2-1' };
    if (/a350/.test(a)) return { key: '121', label: '1-2-1' };
    if (/b?787/.test(a)) return { key: '121', label: '1-2-1 (typicky)' };
    if (/b?777/.test(a)) return { key: '121', label: '1-2-1 (typicky)' };
    if (/b?767/.test(a)) return { key: '121', label: '1-2-1 (typicky)' };
    if (/a330|a340/.test(a)) return { key: '222', label: '2-2-2 (typicky)' };
    if (/(a319|a320|a321|a220|e190|e195|e175|embraer|b?737|atr|crj)/.test(a)) return { key: '22', label: '2-2' };
    return null;
  }

  function seatMapHtml(layout) {
    if (!layout) return '';
    var rows = SEAT_ROWS[layout.key] || SEAT_ROWS['121'];
    var html = rows.map(function (row) {
      return '<div class="sm-row">' + row.map(function (v) {
        return v === -1 ? '<span class="sm-aisle"></span>' : '<span class="sm-seat"></span>';
      }).join('') + '</div>';
    }).join('');
    return '<div class="seatmap" aria-label="Orientačný layout business kabíny">' + html + '</div>';
  }

  function aircraftKey(airplane) {
    var s = normText(airplane || '').replace(/\([^)]*\)/g, ' ').replace(/passenger/g, ' ').replace(/sharklets/g, ' ');
    s = s.replace(/737\s*max/g, '737 max').replace(/embraer 19(\d)/g, 'embraer e19$1');
    return s.replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  }

  function matchAircraftSlug(airplane, slugs) {
    if (!airplane || !Array.isArray(slugs) || !slugs.length) return '';
    var key = aircraftKey(airplane);
    if (!key) return '';
    if (slugs.indexOf(key) !== -1) return key;
    var cands = [key];
    if (/neo$/.test(key)) cands.push(key.replace(/neo$/, ''));
    if (/-e2$/.test(key)) cands.push(key.replace(/-e2$/, ''));
    for (var i = 0; i < cands.length; i++) {
      var p = cands[i];
      var hits = slugs.filter(function (s) { return s.indexOf(p) === 0 || (p.indexOf(s) === 0 && s.length >= 8); });
      if (hits.length === 1) return hits[0];
    }
    return '';
  }

  function seatmapsLink(airline, airplane, cabin) {
    var data = window.SEATMAPS_LINKS || {};
    var airlines = data.airlines || {};
    var fleet = data.fleet || {};
    var hashes = data.business_hashes || {};
    var ck = cabinKeyOfClass(cabin) || 'business';
    var cabinHashes = (ck === 'premium_economy' && data.premium_hashes) ||
      (ck === 'economy' && data.economy_hashes) || hashes;
    var first = String(airline || '').split('+')[0].trim();
    var path = airlines[normText(first)];
    if (!path) return null;
    var base = 'https://seatmaps.com/airlines/' + path + '/';
    var slug = matchAircraftSlug(airplane, fleet[path] || []);
    if (!slug) return { href: base, business: false, matched: false, cabin: ck, label: 'Seat mapa na SeatMaps.com ↗' };
    var hash = cabinHashes[path + '/' + slug] || hashes[path + '/' + slug] || '';
    var label = ck === 'premium_economy'
      ? 'Premium economy seat mapa ↗'
      : (ck === 'economy' ? 'Economy seat mapa ↗'
        : (ck === 'first' ? 'First seat mapa ↗' : 'Business seat mapa ↗'));
    if (!hash) label = 'Seat mapa na SeatMaps.com ↗';
    return {
      href: base + slug + '/' + (hash ? '#' + hash : ''),
      business: ck === 'business' && !!hash,
      matched: !!hash,
      cabin: ck,
      label: label
    };
  }

  var BAG_ICONS = {
    personal: '<svg viewBox="0 0 24 24"><path d="M8 8V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><rect x="5" y="8" width="14" height="12" rx="2"/><path d="M9 12v4M15 12v4"/></svg>',
    carry_on: '<svg viewBox="0 0 24 24"><rect x="6" y="3" width="12" height="18" rx="2"/><path d="M9 7v10M15 7v10M9 21v-1M15 21v-1"/></svg>',
    checked: '<svg viewBox="0 0 24 24"><rect x="4" y="7" width="16" height="13" rx="2"/><path d="M9 7V4h6v3M8 20v1M16 20v1"/></svg>'
  };
  var BAG_CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';
  var BAG_ALERT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8v5M12 16h.01"/><circle cx="12" cy="12" r="9"/></svg>';
  var BAG_Q = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2.5-3 4M12 17h.01"/><circle cx="12" cy="12" r="9"/></svg>';
  var BAG_DEFS = [
    { key: 'personal', label: 'Osobná vec' },
    { key: 'carry_on', label: 'Príručná' },
    { key: 'checked', label: 'Podaná' }
  ];

  function bagsOfSegment(seg) {
    if (seg && seg.bags) return seg.bags;
    return { personal: { state: 'unknown' }, carry_on: { state: 'unknown' }, checked: { state: 'unknown' } };
  }

  function bagTileHtml(def, info) {
    var st = (info && info.state) || 'unknown';
    var count = info && info.count;
    var feeText = (info && (info.fee_text || info.checked_fee_text)) || '';
    var cls = st === 'included' ? 'inc' : (st === 'fee' ? 'fee' : 'unk');
    var icon = st === 'included' ? BAG_CHECK : (st === 'fee' ? BAG_ALERT : BAG_Q);
    var stateLabel = st === 'included' ? 'v cene' : (st === 'fee' ? 'za príplatok' : 'neznáme');
    var main, detail, note = '';
    if (st === 'included') {
      main = (count ? count + ' × ' : '') + 'v cene';
      detail = count ? 'váha a rozmery neuvedené' : 'počet, váha ani rozmery nie sú v dátach';
    } else if (st === 'fee') {
      main = (count ? count + ' × ' : '') + 'za príplatok';
      detail = feeText ? 'cena podľa Google: ' + feeText : 'váha a rozmery neuvedené';
      note = feeText ? 'Cenu a rozmery over pri rezervácii.' : 'Cenu príplatku over pri rezervácii (v dátach nie je).';
    } else {
      main = '—';
      detail = 'množstvo, váha ani rozmery nie sú v dátach';
      note = 'Over u aerolinky / OTA pred platbou – nedopĺňame odhadom.';
    }
    return '<div class="bag-tile ' + cls + '">' +
      '<div class="bag-ico" aria-hidden="true">' + BAG_ICONS[def.key] + '</div>' +
      '<div class="bag-body"><div class="bag-name">' + def.label + '</div>' +
      '<div class="bag-main">' + esc(main) + '</div>' +
      '<div class="bag-detail">' + esc(detail) + '</div>' +
      '<div class="bag-state">' + icon + esc(stateLabel) + '</div>' +
      (note ? '<div class="bag-note">' + esc(note) + '</div>' : '') +
      '</div></div>';
  }

  function translateBagString(text) {
    var s = String(text || '').trim();
    var m;
    if ((m = s.match(/^(\d+)\s+free\s+carry[-\s]?on/i))) return m[1] + '× príručná v cene';
    if ((m = s.match(/^(\d+)\s+free\s+checked\s+bag(?:gage)?s?/i))) return m[1] + '× podaná v cene';
    if ((m = s.match(/^(\d+)(?:st|nd|rd|th)?\s+checked\s+bag\s+free$/i))) return m[1] + '. podaná v cene';
    if (/^no\s+free\s+carry[-\s]?on/i.test(s)) return 'príručná za príplatok';
    if (/^no\s+free\s+checked\s+bag/i.test(s)) return 'podaná za príplatok';
    if ((m = s.match(/^(\d+)(?:st|nd|rd|th)?\s+checked\s+bag:\s*(.+)$/i))) return m[1] + '. podaná za príplatok: ' + m[2];
    return s;
  }

  function translateFareCondition(text) {
    var s = String(text || '').trim();
    if (!s) return '';
    if (/^no refunds?$/i.test(s)) return 'bez refundácie';
    if (/^(fully\s+)?refundable$/i.test(s)) return 'refundovateľná';
    if (/^ticket changes for a fee$/i.test(s) || /^changes? (allowed )?for a fee$/i.test(s)) return 'zmena letenky za poplatok';
    if (/^free (ticket )?changes$/i.test(s) || /^changes? (allowed )?free$/i.test(s)) return 'zmena letenky zdarma';
    if (/^seat selection for a fee$/i.test(s)) return 'výber sedadla za poplatok';
    if (/^seat selection included$/i.test(s)) return 'výber sedadla v cene';
    if (/^standard seat$/i.test(s)) return 'štandardné sedadlo';
    if (/^checked bag(gage)? for a fee$/i.test(s)) return 'podaná batožina za príplatok';
    if (/^priority boarding$/i.test(s)) return 'prioritný nástup';
    if (/^free change, possible fare difference$/i.test(s)) return 'zmena zdarma (možný doplatok)';
    if (/^full refunds?$/i.test(s)) return 'plná refundácia';
    if (/^partial refund$/i.test(s)) return 'čiastočná refundácia';
    if (/^mileage counted$/i.test(s)) return 'míle sa počítajú';
    return s;
  }

  function baggageSummaryHtml(detail) {
    var bag = detail.baggage || {};
    var blocks = [];
    if (bag.together) blocks.push({ label: '', p: bag.together });
    if (bag.departing) blocks.push({ label: 'Tam (odlet)', p: bag.departing });
    if (bag.returning) blocks.push({ label: 'Späť (návrat)', p: bag.returning });
    if (!blocks.length) blocks.push({ label: '', p: null });
    var h = '<div class="bag-summary">';
    blocks.forEach(function (b) {
      h += '<div class="bag-block">' +
        (b.label ? '<div class="bag-block-label">' + esc(b.label) + '</div>' : '') +
        '<div class="bags-grid">' + BAG_DEFS.map(function (d) {
          return bagTileHtml(d, b.p ? b.p[d.key] : null);
        }).join('') + '</div></div>';
    });
    if (detail.baggage_prices) {
      h += '<div class="bag-source">Zdroj: Google Flights Booking options – hodnoty platia pre najlacnejšiu ponuku; iní predajcovia môžu mať inú batožinu (viď Ponuky a tarify).</div>';
    }
    h += '</div>';
    return h;
  }

  function fareOptionsHtml(options) {
    var cheapest = null;
    options.forEach(function (o) {
      if (o.price != null && (cheapest === null || Number(o.price) < cheapest)) cheapest = Number(o.price);
    });
    var h = '<div class="fare-options"><div class="fare-options-title">Ponuky a tarify (Booking options)</div>';
    options.slice(0, 7).forEach(function (o) {
      var isCheapest = o.price != null && Number(o.price) === cheapest;
      h += '<div class="fare-opt' + (isCheapest ? ' best' : '') + '">' +
        '<div class="fare-opt-head">' +
          '<span class="fare-seller">' + esc(o.seller || '—') + '</span>' +
          (o.airline ? '<span class="fare-tag airline">priamo aerolinka</span>' : '<span class="fare-tag">agentúra / OTA</span>') +
          (o.separate_tickets ? '<span class="fare-tag danger">samostatné letenky</span>' : '') +
          (o.title ? '<span class="fare-tag brand">' + esc(o.title) + '</span>' : '') +
          '<span class="fare-price">' + (o.price != null ? esc(String(o.price)) + ' €' : '—') + '</span>' +
        '</div>';
      var bits = [];
      (o.baggage_prices || []).forEach(function (b) {
        var t = translateBagString(b);
        if (t) bits.push('<span class="fare-bag-chip">' + esc(t) + '</span>');
      });
      (o.extensions || []).forEach(function (e) {
        var t = translateFareCondition(e);
        if (t) bits.push('<span class="fare-cond-chip">' + esc(t) + '</span>');
      });
      if (bits.length) h += '<div class="fare-opt-bits">' + bits.join('') + '</div>';
      h += '</div>';
    });
    h += '<div class="fare-options-note">Ceny a podmienky podľa Google Booking options; pred rezerváciou ich over u predajcu.</div></div>';
    return h;
  }

  function translateExtra(text) {
    var s = String(text || '').trim();
    if (!s) return '';
    var m;
    if (/^wi-?fi for a fee$/i.test(s)) return 'Wi-Fi za poplatok';
    if (/^free wi-?fi$/i.test(s)) return 'Wi-Fi zadarmo';
    if (/^in-seat power & usb outlets$/i.test(s)) return 'Zásuvka a USB';
    if (/^in-seat power outlet$/i.test(s)) return 'Zásuvka';
    if (/^in-seat usb outlet$/i.test(s)) return 'USB';
    if (/^on-demand video$/i.test(s)) return 'Video na požiadanie';
    if (/^stream media to your device$/i.test(s)) return 'Stream do zariadenia';
    if (/^lie[-\s]?flat seat$/i.test(s)) return 'Sedadlo v polohe ležadla (lie-flat)';
    if (/^extra reclining seat$/i.test(s)) return 'Sedadlo s väčším sklopením';
    if (/^reclining seat$/i.test(s)) return 'Sklopné sedadlo';
    if (/^no recline$/i.test(s)) return 'Bez sklopenia';
    if ((m = s.match(/^(?:average|above average|below average|extra)?\s*legroom \((\d+) in\)$/i))) return 'Priestor na nohy ' + m[1] + ' in';
    if (/^carbon emissions estimate/i.test(s)) return '';
    if (/^checked bag(gage)? for a fee$/i.test(s)) return '';
    if (/^bag and fare conditions depend on the return flight$/i.test(s)) return '';
    if (/^separate tickets booked together$/i.test(s)) return '';
    return s;
  }

  function fareInfoHtml(detail) {
    detail = detail || {};
    var flags = detail.flags || {};
    var exts = Array.isArray(detail.extensions) ? detail.extensions : [];
    var fareOpts = Array.isArray(detail.fare_options) ? detail.fare_options : [];
    var hasBags = !!detail.baggage;
    var loaded = exts.length > 0 || hasBags || fareOpts.length > 0;
    var extras = [];
    exts.forEach(function (e) {
      var t = translateExtra(e);
      if (t && extras.indexOf(t) === -1) extras.push(t);
    });
    var selfTransfer = !!flags.self_transfer || fareOpts.some(function (o) { return o.separate_tickets; });
    var html = '<div class="dates-block fare-block"><div class="dates-title">Batožina, tarifa a podmienky</div>';
    if (selfTransfer) {
      html += '<div class="fare-alert red"><b>Samostatné letenky (self-transfer) — batožina sa neprepája automaticky</b>' +
        'Vyzdvihni batožinu a odbav sa znova. Over čas na prestup: ak prvý let mešká, druhý prepadá. Batožinové podmienky platia pre každú letenku zvlášť.</div>';
    }
    if (detail.booking_stale) {
      var bdate = detail.booking_fetched_at ? fmtDate(String(detail.booking_fetched_at).slice(0, 10)) : '';
      html += '<div class="fare-alert info">Watchlist denne kontroluje len cenu — batožina a tarify sú z poslednej plnej kontroly' +
        (bdate ? ' (' + esc(bdate) + ')' : '') + '. Pred rezerváciou ich over u predajcu.</div>';
    }
    html += baggageSummaryHtml(detail);
    var brand = detail.fare_brand || '';
    html += '<div class="fare-row">' +
      (brand ? '<span class="lvl lvl-typical">tarifa: ' + esc(brand) + '</span>'
             : '<span class="lvl lvl-typical">tarifa: neuvedená v dátach</span>') +
      '<span class="fare-note">' +
      (brand ? 'Názov tarify je z Google Booking options.' : 'Google Flights fare brand pri tomto lete neuviedol.') +
      ' Presné podmienky (batožina, zmeny, refundácia, lounge) over u aerolinky alebo OTA pri rezervácii — business môže byť aj „light / promo“ tarifa bez niektorých výhod.</span></div>';
    if (flags.fare_conditions_vary) {
      html += '<div class="fare-alert amber">Batožinové a tarifné podmienky sa môžu líšiť pri spiatočnej ceste (podľa Google).</div>';
    }
    if (fareOpts.length) {
      html += fareOptionsHtml(fareOpts);
    }
    if (extras.length) {
      html += '<div class="fare-extras"><span class="fare-extras-label">Výbava / poznámky z Google:</span>' +
        extras.map(function (e) { return '<span class="fare-chip">' + esc(e) + '</span>'; }).join('') + '</div>';
    }
    if (!loaded) {
      html += '<div class="fare-alert info">Batožinové a tarifné údaje k tomuto letu ešte neboli načítané (doplní sa pri najbližšom obnovení detailu) — nič nedopĺňame odhadom.</div>';
    }
    html += '<div class="bags-legend"><span><i class="sw inc"></i>v cene</span><span><i class="sw fee"></i>za príplatok</span><span><i class="sw unk"></i>neznáme (nedopĺňame odhadom)</span></div>';
    html += '</div>';
    return html;
  }

  function segmentHtml(seg) {
    var cls = seg.travel_class ? String(seg.travel_class) : '';
    var ck = cabinKeyOfClass(cls) || 'business';
    var isBusiness = ck === 'business';
    // náš orientačný layout je len pre business; pre economy/premium economy ho neukazujeme
    var layout = isBusiness ? seatLayout(seg.airline, seg.airplane) : null;
    var sm = seg.airplane ? seatmapsLink(seg.airline, seg.airplane, ck) : null;
    var seatCabinQuery = isBusiness ? 'business' : (ck === 'premium_economy' ? 'premium economy' : (ck === 'first' ? 'first class' : 'economy'));
    var seatQuery = encodeURIComponent([seg.airline || '', seg.airplane || '', seatCabinQuery, 'seat map'].join(' ').trim());
    var seatHref = (sm && sm.href) || ('https://www.google.com/search?q=' + seatQuery);
    var seatFallbackLabel = isBusiness ? 'Business seat mapa ↗' : (ck === 'premium_economy' ? 'Premium economy seat mapa ↗' : (ck === 'first' ? 'First seat mapa ↗' : 'Economy seat mapa ↗'));
    var seatLabel = sm ? sm.label : seatFallbackLabel;
    var seatTitle = sm ? ('SeatMaps.com – otvorí verziu lietadla' + (sm.matched ? ' s kabínou ' + cabinLabel(ck) : '')) : 'Hľadať seat mapu';
    var seatLink = seg.airplane
      ? '<div class="seg-seatrow">' +
          (layout ? '<span class="seg-layout">Layout ' + esc(layout.label) + ' <em>orientačne</em></span>' : '') +
          '<a class="seg-seatlink" href="' + esc(seatHref) + '" target="_blank" rel="noopener" title="' + esc(seatTitle) + '">' + esc(seatLabel) + '</a>' +
        '</div>' + (layout ? seatMapHtml(layout) : '')
      : '';
    return '' +
      '<div class="flight-seg">' +
        '<div class="seg-col">' +
          '<div class="seg-time">' + esc(fmtClock(seg.departure)) + '</div>' +
          '<div class="seg-code">' + esc(seg.from || '') + '</div>' +
          '<div class="seg-airport">' + esc(seg.from_name || '') + '</div>' +
        '</div>' +
        '<div class="seg-mid">' +
          '<div class="seg-dur">' + esc(fmtDuration(seg.duration)) + '</div>' +
          '<div class="seg-track" aria-hidden="true"><span></span></div>' +
          '<div class="seg-airline">' + esc(seg.airline || '') + (seg.flight_number ? ' · ' + esc(seg.flight_number) : '') + '</div>' +
          (seg.airplane ? '<div class="seg-plane">' + PLANE_SVG + esc(seg.airplane) + '</div>' : '') +
          (cls ? '<div class="seg-class' + (cabinKeyOfClass(cls) && cabinKeyOfClass(cls) !== 'business' ? ' lower' : '') + '">' + esc(cabinLabel(cls)) + '</div>' : '') +
          seatLink +
        '</div>' +
        '<div class="seg-col right">' +
          '<div class="seg-time">' + esc(fmtClock(seg.arrival)) + '</div>' +
          '<div class="seg-code">' + esc(seg.to || '') + '</div>' +
          '<div class="seg-airport">' + esc(seg.to_name || '') + '</div>' +
        '</div>' +
      '</div>';
  }

  function detailHtml(item, isWatch) {
    var detail = item.detail || {};
    var segs = detail.segments || [];
    var layovers = detail.layovers || [];
    var mix = cabinMixOf(item);
    var mixed = isMixedCabin(mix);
    var header = '' +
      '<div class="modal-head">' +
        '<div class="modal-eyebrow">' + (isWatch ? 'Watchlist · ' : 'Deal radar · ') +
          (mixed ? esc(mixLabel(mix)) : (item.cabin === 'first' || (mix && mix.type === 'pure_first')
            ? 'First trieda' : esc(cabinLabel(item.cabin)) + ' trieda')) + '</div>' +
        '<h3 id="modal-title">' + esc(item.city || item.label || item.destination) +
          (item.country ? ' <span>' + esc(item.country) + '</span>' : '') + '</h3>' +
        '<div class="modal-sub">' + esc(item.origin) + ' → ' + esc(item.destination) + ' · ' +
          esc(fmtDate(item.out_date)) + (item.ret_date ? ' – ' + esc(fmtDate(item.ret_date)) : '') +
          (item.nights ? ' · ' + esc(nightsLabel(item.nights)) : '') + '</div>' +
        '<button type="button" class="modal-share-inline" id="modal-share-inline" aria-label="Zdieľať túto ponuku">Zdieľať ponuku</button>' +
      '</div>';

    var priceBlock = '' +
      '<div class="modal-price-row">' +
        '<div class="modal-price">' + fmtPrice(item.price) + '</div>' +
        (item.avg_price ? '<div class="modal-avg">bežne ' + fmtPrice(item.avg_price) + '</div>' : '') +
        (item.discount ? '<div class="modal-disc">−' + Number(item.discount) + ' %</div>' : '') +
        (isWatch
          ? '<div class="modal-score">cieľ ≤ ' + fmtPrice(item.max_price) + '</div>'
          : '<div class="modal-score">skóre ' + esc(item.score == null ? '–' : item.score) + '</div>') +
      '</div>';

    var body = '';
    if (segs.length) {
      var timeline = [];
      for (var i = 0; i < segs.length; i++) {
        timeline.push(segmentHtml(segs[i]));
        if (i < layovers.length) {
          var l = layovers[i];
          timeline.push('<div class="layover">' + (l.overnight ? 'Nocľah v ' : 'Prestup v ') + esc(l.id || '') +
            (l.name ? ' · ' + esc(l.name) : '') + (l.duration ? ' · ' + esc(fmtDuration(l.duration)) : '') + '</div>');
        }
      }
      body = '<div class="segs">' + timeline.join('') + '</div>';
    } else {
      body = '<div class="modal-pending">Detaily letu (typ lietadla, časy, prestupy) sa doplnia pri najbližšom behu scrapera.</div>';
    }

    var rsegs = detail.return_segments || [];
    if (rsegs.length) {
      var rlay = detail.return_layovers || [];
      var rtimeline = [];
      for (var j = 0; j < rsegs.length; j++) {
        rtimeline.push(segmentHtml(rsegs[j]));
        if (j < rlay.length) {
          var rl = rlay[j];
          rtimeline.push('<div class="layover">' + (rl.overnight ? 'Nocľah v ' : 'Prestup v ') + esc(rl.id || '') +
            (rl.name ? ' · ' + esc(rl.name) : '') + (rl.duration ? ' · ' + esc(fmtDuration(rl.duration)) : '') + '</div>');
        }
      }
      body += '<div class="ret-title">Späť (návrat)' +
        (detail.return_duration ? ' <span>· ' + esc(fmtDuration(detail.return_duration)) + '</span>' : '') + '</div>' +
        '<div class="segs segs-return">' + rtimeline.join('') + '</div>';
    }

    var meta = [];
    if (item.airline) {
      meta.push('<span>' + (item.preferred ? '<span class="pref-star" title="Preferovaná aerolinka">★</span>' : '') + PLANE_SVG + esc(item.airline) + '</span>');
    } else if (Array.isArray(item.airlines) && item.airlines.length) {
      meta.push('<span>' + PLANE_SVG + esc(item.airlines.join(' + ')) + '</span>');
    } else {
      meta.push('<span class="no-airline">' + PLANE_SVG + 'aerolinka neuvedená</span>');
    }
    if (item.stops !== null && item.stops !== undefined) meta.push('<span>' + esc(stopsLabel(item.stops)) + '</span>');
    if (detail.total_duration) meta.push('<span>spolu ' + esc(fmtDuration(detail.total_duration)) + '</span>');
    if (detail.carbon_kg) meta.push('<span>CO₂ ' + esc(detail.carbon_kg) + ' kg</span>');

    var cabinNote = mixed
      ? '<div class="cabin-note"><strong>Mix kabín</strong> – rôzne kabíny na úsekoch, na každej platia iné pravidlá (batožina, zmena, sedadlo). Podmienky skontroluj pri rezervácii.</div>'
      : (item.cabin === 'first' || (mix && mix.type === 'pure_first')
        ? '<div class="cabin-note"><strong>First trieda</strong> – najvyššia kabína na celom itinerári, spravidla najviac súkromia a služieb. Podmienky skontroluj pri rezervácii.</div>'
        : '<div class="cabin-note">' +
          '<strong>Business trieda</strong> – pohodlné sedadlo, prioritný nástup a batožina podľa tarify. ' +
          'Podmienky (batožina, zmena, refundácia) skontroluj pri rezervácii.</div>');
    var cabinWarn = cabinWarnHtml(mix);

    var v = verdictOf(item);
    var verdictBlock = v
      ? '<div class="modal-verdict mv-' + esc(v.code) + '"><b>' + esc(v.label) + '</b>' + (v.reason ? ' · ' + esc(v.reason) : '') + '</div>'
      : '';
    var variantsBlock = isWatch ? watchVariantsBlock(item) : '';
    var pickNote = (isWatch && item.picked_preferred && item.cheapest_airline)
      ? '<div class="pick-note"><span class="star" aria-hidden="true">★</span> Hlavná ponuka je najlacnejšia preferovaná aerolinka (jedna spoločnosť). Najlacnejšie celkovo: ' +
        esc(item.cheapest_airline) + ' ' + fmtPrice(item.cheapest_price) + '.</div>'
      : '';
    var datesHtml = '';
    if (isWatch && Array.isArray(item.dates) && item.dates.length) {
      var wdates = item.dates.filter(function (x) { return x && x.out_date && String(x.out_date) > todayIso(); });
      if (wdates.length) {
        var drows = wdates.map(function (x) {
          var nn = nightsBetween(x.out_date, x.ret_date);
          return '<div class="drow"><span>' + esc(fmtDate(x.out_date)) + ' – ' + esc(fmtDate(x.ret_date)) +
            (nn ? ' · ' + esc(nightsLabel(nn)) : '') + '</span><b>' + fmtPrice(x.price) + '</b></div>';
        }).join('');
        datesHtml = '<div class="dates-block"><div class="dates-title">Cenová mriežka – najlacnejšie dátumy z našich kontrol</div>' + drows + '</div>';
      }
    }
    var altsBlock = '';
    if (isWatch && Array.isArray(item.airline_options) && item.airline_options.length) {
      var altRows = item.airline_options.filter(function (a) {
        return a.airline && a.airline !== item.airline && Number(a.price) !== Number(item.price);
      });
      if (altRows.length) {
        altsBlock = '<div class="dates-block alts-block"><div class="dates-title">Ďalšie aerolinky z tejto kontroly (rovnaké dátumy)</div>' +
          altRows.map(function (a) {
            var pref = a.preferred || isPreferredName(a.airline);
            var isCheapest = item.picked_preferred && Number(a.price) === Number(item.cheapest_price);
            return '<div class="drow' + (isCheapest ? ' cheapest' : '') + '"><span>' + (pref ? '<span class="pref-star">★</span> ' : '') +
              esc(a.airline) + (a.stops === 0 ? ' · priamy let' : (a.stops ? ' · ' + esc(stopsLabel(a.stops)) : '')) +
              (isCheapest ? ' · najlacnejšie' : '') +
              '</span><b>' + fmtPrice(a.price) + '</b></div>';
          }).join('') + '</div>';
      }
    }

    return header + priceBlock + verdictBlock + cabinWarn + pickNote + variantsBlock +
      insightsBlock(item) +
      '<div class="modal-meta">' + meta.join('') + '</div>' +
      cabinNote +
      body +
      fareInfoHtml(detail) +
      altsBlock +
      datesHtml +
      '<div class="modal-actions">' +
        '<a class="deal-btn" href="' + esc(item.link || '#') + '" target="_blank" rel="noopener">Otvoriť na Google Flights ↗</a>' +
        (isWatch
          ? '<button type="button" class="btn-danger" data-remove="' + esc(item.id) + '">✕ Odstrániť z watchlistu</button>'
          : '') +
      '</div>' +
      '<div class="modal-hint">Cena je orientačná z Google Flights v čase behu – nie je to rezervácia.</div>';
  }

  var lastFocus = null;
  var currentModalItem = null;

  function appShareUrl() { return location.origin + location.pathname; }

  function showToast(msg) {
    var t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(function () { t.hidden = true; }, 2400);
  }

  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
    showToast(ok ? 'Skopírované do schránky' : 'Odkaz: ' + appShareUrl());
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        function () { showToast('Skopírované do schránky'); },
        function () { fallbackCopy(text); }
      );
    } else {
      fallbackCopy(text);
    }
  }

  function shareLink(title, text, url) {
    // vždy najprv skopírujeme (fallback pre desktop aj staršie prehliadače) + toast
    copyText(text + ' ' + url);
    if (navigator.share) {
      try { navigator.share({ title: title, text: text, url: url }).catch(function () {}); } catch (e) {}
    }
  }

  function shareApp() {
    shareLink('BizzRadar – business deal radar',
      'BizzRadar – výhodné business class letenky z VIE/BUD/PRG/KSC, watchlist cien a batožina/tarify.',
      appShareUrl());
  }

  function shareCurrentItem() {
    var it = currentModalItem;
    if (!it) return;
    var city = it.city || it.label || it.destination || '';
    var route = (it.origin || '') + ' → ' + (it.destination || '');
    var when = (it.out_date ? fmtDate(it.out_date) : '') + (it.ret_date ? ' – ' + fmtDate(it.ret_date) : '');
    var text = city + ' · ' + fmtPrice(it.price) + ' · ' + route +
      (when ? ' · ' + when : '') + (it.airline ? ' · ' + it.airline : '');
    shareLink('BizzRadar – ' + city, text, appShareUrl());
  }

  function openModal(item, isWatch) {
    var modal = $('modal');
    lastFocus = document.activeElement;
    currentModalItem = item;
    $('modal-content').innerHTML = detailHtml(item, isWatch);
    modal.hidden = false;
    document.body.classList.add('modal-open');
    var closeBtn = modal.querySelector('.modal-close');
    if (closeBtn) closeBtn.focus();
  }

  function closeModal() {
    var modal = $('modal');
    if (modal.hidden) return;
    modal.hidden = true;
    currentModalItem = null;
    document.body.classList.remove('modal-open');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  // ---------- add to watchlist (GitHub issue) ----------
  var airportsCache = null;
  var aliasesCache = {};
  var airportsLoading = null;
  var selectedAirport = null;

  function loadAirports() {
    if (airportsCache) return Promise.resolve(airportsCache);
    if (airportsLoading) return airportsLoading;
    airportsLoading = Promise.all([
      fetch('./airports.json').then(function (r) { if (!r.ok) throw new Error('airports'); return r.json(); }),
      fetch('./airport_aliases.json').then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
    ]).then(function (res) {
      airportsCache = res[0];
      var rawAliases = res[1] || {};
      var normAliases = {};
      Object.keys(rawAliases).forEach(function (k) { normAliases[normText(k)] = rawAliases[k]; });
      aliasesCache = normAliases;
      return airportsCache;
    }).catch(function () { airportsLoading = null; return []; });
    return airportsLoading;
  }

  function haystack(a) {
    return normText((a.city || '') + ' ' + (a.name || '') + ' ' + (a.country || '') + ' ' + a.iata);
  }

  function findByIata(list, code) {
    code = String(code || '').toUpperCase();
    for (var i = 0; i < list.length; i++) { if (list[i].iata === code) return list[i]; }
    return null;
  }

  function capFirst(s) {
    s = String(s || '');
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function searchAirports(list, query) {
    var q = normText(String(query || '').trim());
    if (!q) return [];
    var tokens = q.split(/[\s,]+/).filter(Boolean);
    var out = [];
    var seen = {};
    function push(a, label) {
      if (!a || seen[a.iata]) return;
      seen[a.iata] = true;
      var copy = {};
      for (var k in a) { if (Object.prototype.hasOwnProperty.call(a, k)) copy[k] = a[k]; }
      if (label) copy._label = label;
      out.push(copy);
    }
    if (aliasesCache[q]) {
      push(findByIata(list, aliasesCache[q]), capFirst(q));
    }
    // prefix aliasov (napr. „bal“ → Bali/DPS) má prednosť pred IATA kódom BAL (Batman)
    Object.keys(aliasesCache).sort().forEach(function (k) {
      if (k.length > q.length && k.indexOf(q) === 0) {
        push(findByIata(list, aliasesCache[k]), capFirst(k));
      }
    });
    if (/^[a-z]{3}$/.test(q)) {
      push(findByIata(list, q.toUpperCase()), null);
    }
    tokens.forEach(function (t) {
      if (aliasesCache[t]) push(findByIata(list, aliasesCache[t]), capFirst(t));
    });
    if (out.length) return out.slice(0, 7);

    var hits = list.filter(function (a) {
      var h = haystack(a);
      return tokens.every(function (t) { return h.indexOf(t) !== -1; });
    });
    hits.sort(function (a, b) {
      var ac = (a.city || '').toLowerCase().indexOf(q) === 0 ? 0 : 1;
      var bc = (b.city || '').toLowerCase().indexOf(q) === 0 ? 0 : 1;
      return ac - bc || (a.city || '').length - (b.city || '').length || a.iata.localeCompare(b.iata);
    });
    hits.slice(0, 7).forEach(function (a) { push(a, null); });
    return out;
  }

  function setSelectedAirport(a) {
    selectedAirport = a || null;
    var input = $('add-destination');
    var hint = $('add-resolve');
    if (a) {
      input.value = (a._label || a.city || a.name) + ' (' + a.iata + ')';
      hint.textContent = '✓ ' + a.iata + ' – ' + a.name + (a.country ? ', ' + a.country : '');
    } else {
      hint.textContent = '';
    }
  }

  function hideSuggestions() {
    $('add-suggestions').hidden = true;
    $('add-destination').setAttribute('aria-expanded', 'false');
  }

  function setupAddForm() {
    var originSel = $('add-origin');
    var originList = (SETTINGS.watchlist_origins && SETTINGS.watchlist_origins.length)
      ? SETTINGS.watchlist_origins : ALL_ORIGINS;
    originSel.innerHTML = '<option value="ANY" title="VIE/BUD/PRG/KSC">kdekoľvek</option>' +
      originList.map(function (o) { return '<option value="' + esc(o) + '">' + esc(o) + '</option>'; }).join('');

    var input = $('add-destination');
    var box = $('add-suggestions');
    var debounce = null;

    input.addEventListener('input', function () {
      selectedAirport = null;
      $('add-resolve').textContent = '';
      clearTimeout(debounce);
      var q = input.value;
      if (!q || q.length < 2) { hideSuggestions(); return; }
      debounce = setTimeout(function () {
        loadAirports().then(function (list) {
          var hits = searchAirports(list, q);
          if (!hits.length) {
            box.innerHTML = '<div class="combo-empty">Nič som nenašiel – skús iný názov alebo IATA kód.</div>';
          } else {
            box.innerHTML = hits.map(function (a, idx) {
              return '<button type="button" class="combo-item" role="option" data-idx="' + idx + '">' +
                '<b>' + esc(a.iata) + '</b><span>' + esc(a.city || a.name) + ', ' + esc(a.country) + '</span>' +
                '<em>' + esc(a.name) + '</em></button>';
            }).join('');
            Array.prototype.forEach.call(box.querySelectorAll('.combo-item'), function (btn) {
              btn.addEventListener('click', function () {
                setSelectedAirport(hits[Number(btn.getAttribute('data-idx'))]);
                hideSuggestions();
                input.focus();
              });
            });
          }
          box.hidden = false;
          input.setAttribute('aria-expanded', 'true');
        });
      }, 160);
    });

    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') hideSuggestions();
    });

    document.addEventListener('click', function (e) {
      if (!box.hidden && !box.contains(e.target) && e.target !== input) hideSuggestions();
    });

    $('add-panel').addEventListener('submit', function (e) {
      e.preventDefault();
      var note = $('add-note');
      var origin = originSel.value;
      var iata = selectedAirport ? selectedAirport.iata : '';
      if (!iata) {
        var raw = input.value.trim().toUpperCase();
        var codeMatch = raw.match(/\(([A-Z]{3})\)\s*$/);
        if (codeMatch) iata = codeMatch[1];
        else if (/^[A-Z]{3}$/.test(raw)) iata = raw;
      }
      if (!iata) {
        note.textContent = 'Vyber mesto alebo letisko zo zoznamu (alebo napíš 3-písmenový kód letiska).';
        note.classList.add('warn');
        input.focus();
        return;
      }
      var price = parseInt($('add-price').value, 10);
      var nMin = parseInt($('add-nights-min').value, 10);
      var nMax = parseInt($('add-nights-max').value, 10);
      if (!(price >= 100)) { note.textContent = 'Zadaj cieľovú cenu aspoň 100 €.'; note.classList.add('warn'); return; }
      if (!(nMin >= 1) || !(nMax >= nMin)) { note.textContent = 'Noci musia byť min ≥ 1 a max ≥ min.'; note.classList.add('warn'); return; }

      var label = selectedAirport
        ? (selectedAirport._label || (selectedAirport.city || selectedAirport.name || iata).split(',')[0])
        : iata;
      var originTxt = origin === 'ANY' ? 'kdekoľvek' : origin;
      var title = '[watchlist] ' + originTxt + ' → ' + iata + ' – ' + label;
      var bodyLines = [
        'origin: ' + origin,
        'destination: ' + iata,
        'label: ' + label,
        'max_price: ' + price,
        'trip_nights: ' + nMin + ',' + nMax
      ];
      var url = REPO_URL + '/issues/new?title=' + encodeURIComponent(title) +
        '&body=' + encodeURIComponent(bodyLines.join('\n'));
      note.textContent = 'Otváram GitHub issue – tam klikni „Submit new issue“.';
      note.classList.remove('warn');
      window.open(url, '_blank', 'noopener');
    });
  }

  function openRemoveIssue(w) {
    var title = '[watchlist-remove] ' + w.origin + ' → ' + w.destination + ' – ' + (w.label || w.destination);
    var body = ['action: remove', 'id: ' + w.id, 'remove: ' + (w.any_origin ? 'ANY' : w.origin),
                'destination: ' + w.destination, 'label: ' + (w.label || '')].join('\n');
    var url = REPO_URL + '/issues/new?title=' + encodeURIComponent(title) + '&body=' + encodeURIComponent(body);
    window.open(url, '_blank', 'noopener');
  }

  function setupAddToggle() {
    var btn = $('toggle-add');
    var panel = $('add-panel');
    btn.addEventListener('click', function () {
      var open = panel.hidden;
      panel.hidden = !open;
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.textContent = open ? '× Zavrieť' : '+ Pridať mesto';
      if (open) {
        loadAirports();
        $('add-destination').focus();
      }
    });
  }

  // ---------- init ----------
  function populateAirlineFilters() {
    var airlines = {};
    function eachAirline(name) {
      String(name || '').split(' + ').forEach(function (a) {
        a = a.trim();
        if (a) airlines[a] = true;
      });
    }
    DEALS.forEach(function (d) { eachAirline(d.airline); });
    WATCH.forEach(function (w) { eachAirline(w.airline); });
    var list = Object.keys(airlines).sort();
    $('airline').innerHTML = '<option value="any">všetky</option>' +
      list.map(function (a) { return '<option value="' + esc(a) + '">' + esc(a) + '</option>'; }).join('');
    $('alliance').innerHTML = '<option value="any">všetky</option>' +
      '<option value="Star Alliance">Star Alliance</option>' +
      '<option value="SkyTeam">SkyTeam</option>' +
      '<option value="Oneworld">Oneworld</option>' +
      '<option value="none">bez aliancie</option>';
  }

  function setupMobileNav() {
    var nav = $('mobile-nav');
    if (!nav) return;
    var views = ['watch', 'deals', 'info'];
    var btns = Array.prototype.slice.call(nav.querySelectorAll('[data-view]'));
    function setView(view, scrollTop) {
      if (views.indexOf(view) === -1) view = WATCH.length ? 'watch' : 'deals';
      document.body.setAttribute('data-view', view);
      btns.forEach(function (b) {
        var on = b.getAttribute('data-view') === view;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      if (scrollTop) window.scrollTo(0, 0);
    }
    var initial = WATCH.length ? 'watch' : 'deals';
    var hash = String(location.hash || '').replace('#', '');
    if (views.indexOf(hash) !== -1) initial = hash;
    setView(initial, false);
    btns.forEach(function (b) {
      b.addEventListener('click', function () {
        var v = b.getAttribute('data-view');
        setView(v, true);
        if (window.history && history.replaceState) history.replaceState(null, '', '#' + v);
      });
    });
  }

  function bind() {
    var search = $('search');
    search.addEventListener('input', function () { state.q = search.value; renderDeals(); });

    $('stops').addEventListener('change', function (e) { state.stops = e.target.value; renderDeals(); });
    var mixSel = $('cabin-mix');
    if (mixSel) mixSel.addEventListener('change', function (e) { state.cabinMix = e.target.value; renderDeals(); });
    $('sort').addEventListener('change', function (e) { state.sort = e.target.value; renderDeals(); });
    $('verdict').addEventListener('change', function (e) { state.verdict = e.target.value; renderDeals(); });
    $('airline').addEventListener('change', function (e) { state.airline = e.target.value; renderDeals(); });
    $('alliance').addEventListener('change', function (e) { state.alliance = e.target.value; renderDeals(); });

    var range = $('price-range');
    range.min = 0;
    range.max = PRICE_CEIL;
    range.step = 50;
    range.value = state.maxPrice;
    range.addEventListener('input', function () {
      state.maxPrice = Number(range.value);
      renderDeals();
    });

    $('deals-grid').addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('[data-detail]') : null;
      if (!btn) return;
      var deal = findDeal(btn.getAttribute('data-detail'));
      if (deal) openModal(deal, false);
    });
    var resetBtn = $('reset-filters');
    if (resetBtn) resetBtn.addEventListener('click', resetFilters);
    var resetTop = $('reset-filters-top');
    if (resetTop) resetTop.addEventListener('click', resetFilters);
    var shareAppBtn = $('share-app');
    if (shareAppBtn) shareAppBtn.addEventListener('click', shareApp);

    var moreBtn = $('load-more');
    if (moreBtn) moreBtn.addEventListener('click', function () {
      shownDeals += PAGE_SIZE;
      renderDeals(false);
    });

    $('watch-list').addEventListener('click', function (e) {
      var rm = e.target.closest ? e.target.closest('[data-remove]') : null;
      if (rm) {
        var rw = findWatch(rm.getAttribute('data-remove'));
        if (rw) openRemoveIssue(rw);
        return;
      }
      var btn = e.target.closest ? e.target.closest('[data-watch-detail]') : null;
      if (!btn) return;
      var w = findWatch(btn.getAttribute('data-watch-detail'));
      if (w) openModal(w, true);
    });

    var modal = $('modal');
    modal.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('#modal-share-inline')) {
        shareCurrentItem();
        return;
      }
      var rm = e.target.closest ? e.target.closest('[data-remove]') : null;
      if (rm) {
        var rw = findWatch(rm.getAttribute('data-remove'));
        if (rw) openRemoveIssue(rw);
        closeModal();
        return;
      }
      if (e.target.hasAttribute && e.target.hasAttribute('data-close')) closeModal();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeModal(); return; }
      if (e.key !== 'Tab') return;
      var modal = $('modal');
      if (modal.hidden) return;
      var nodes = modal.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
      var list = Array.prototype.filter.call(nodes, function (el) {
        return !el.disabled && el.getClientRects().length > 0;
      });
      if (!list.length) return;
      var first = list[0];
      var last = list[list.length - 1];
      if (!modal.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
        return;
      }
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    });
  }

  function renderUpdated() {
    var el = $('updated');
    if (!DATA.updated_at) { el.textContent = 'bez dát'; return; }
    el.textContent = 'aktualizované ' + fmtDateTime(DATA.updated_at);
    var ts = Date.parse(DATA.updated_at);
    var ageH = isFinite(ts) ? (Date.now() - ts) / 3600000 : 0;
    var badge = $('stale-badge');
    if (badge) {
      var stale = ageH > 14;
      badge.hidden = !stale;
      if (stale) badge.title = 'Dáta sú staršie ako 14 h (naposledy ' + fmtDateTime(DATA.updated_at) + ').';
    }
  }

  function init() {
    renderUpdated();
    if (DATA.demo) $('demo-banner').classList.add('show');
    renderStats();
    renderOriginChips();
    renderContinentChips();
    populateAirlineFilters();
    bind();
    setupFiltersToggle();
    setupMobileNav();
    renderDeals();
    renderWatch();
    setupAddForm();
    setupAddToggle();
    var usage = DATA.usage || {};
    if (usage.month) {
      var cap = SETTINGS.monthly_requests || 245;
      $('usage-line').textContent = 'SerpApi ' + usage.month + ': ' + (usage.requests || 0) + ' / ' + cap + ' vyhľadávaní';
    }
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
