// Fenetre de mise en page : reglages, apercu pagine (identique au PDF) et export.
const { parseTitle, parseText, buildItems, longestLen, paginate } = TabLayout;
const $ = (id) => document.getElementById(id);

const PAPERS = { A4: [595.28, 841.89], Letter: [612, 792] };
const MARGINS = { 'Étroites': 28, 'Normales': 42, 'Larges': 60 };
const SPACINGS = { 'Serré': 1.2, 'Normal': 1.35, 'Aéré': 1.6 };
const CHORD_COLORS = { Bleu: '#0d40a0', Rouge: '#bf1a1a', Vert: '#0d7333', Orange: '#d96600', Violet: '#7333a6', Noir: '#000000' };
// Polices MONOSPACE uniquement (sinon l'alignement accords/paroles saute)
const FONTS = {
  'Consolas': "Consolas", 'Courier New': "'Courier New'", 'Lucida Console': "'Lucida Console'",
  'Cascadia Mono': "'Cascadia Mono'", 'DejaVu Sans Mono': "'DejaVu Sans Mono'",
  'Menlo': "Menlo", 'Monospace (système)': "monospace",
};
const DEFAULTS = {
  font: 'Consolas', size: 'Auto', cols: '1', paper: 'A4', orient: 'Portrait', margin: 'Normales',
  spacing: 'Normal', chordColor: 'Bleu', bold: true, pnum: true, divider: true,
  hijack: false, autoDl: false,
};
const SELECTS = {
  font: Object.keys(FONTS), size: ['Auto', '6', '7', '8', '9', '10', '11', '12', '14'], cols: ['1', '2'],
  paper: Object.keys(PAPERS), orient: ['Portrait', 'Paysage'], margin: Object.keys(MARGINS),
  spacing: Object.keys(SPACINGS), chordColor: Object.keys(CHORD_COLORS),
};
const CHECKS = ['bold', 'pnum', 'divider', 'hijack', 'autoDl'];

let tabData = null, zoomMode = 'fit', zoom = 1, pageW = 595, timer = null;

function fillSelects() {
  for (const [id, values] of Object.entries(SELECTS)) {
    const el = $(id);
    values.forEach(v => el.add(new Option(v, v)));
  }
}
function readOpts() {
  const o = {};
  for (const id of Object.keys(SELECTS)) o[id] = $(id).value;
  for (const id of CHECKS) o[id] = $(id).checked;
  return o;
}
function applyOpts(o) {
  for (const id of Object.keys(SELECTS)) $(id).value = SELECTS[id].includes(o[id]) ? o[id] : DEFAULTS[id];
  for (const id of CHECKS) $(id).checked = !!o[id];
}
function measureRatio(family) {            // largeur d'un caractere / taille de police
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = `100px ${family}, 'Courier New', monospace`;
  return ctx.measureText('M'.repeat(20)).width / 2000;
}
const div = (cls, css) => { const d = document.createElement('div'); if (cls) d.className = cls; if (css) d.style.cssText = css; return d; };

function lineEl(l) {
  const row = div('ln');
  for (const s of l.segs) {
    if (s.chord) { const sp = document.createElement('span'); sp.className = 'ch'; sp.textContent = s.t; row.append(sp); }
    else row.append(document.createTextNode(s.t));
  }
  return row;
}

function render() {
  if (!tabData || tabData.error) return;
  const o = readOpts();
  chrome.storage.local.set({ settings: o });

  const [bw, bh] = PAPERS[o.paper];
  const land = o.orient === 'Paysage';
  const W = land ? bh : bw, H = land ? bw : bh;
  pageW = W;
  const mx = MARGINS[o.margin], gutter = 24, cols = Number(o.cols);
  const colW = (W - 2 * mx - gutter * (cols - 1)) / cols;
  const family = FONTS[o.font];

  const lines = parseText(tabData.text);
  const ratio = measureRatio(family);
  const longest = longestLen(lines);
  const size = o.size === 'Auto' ? Math.max(Math.min(10.5, colW / (longest * ratio)), 5.5) : Number(o.size);
  const overflow = longest * ratio * size > colW + 0.5;
  const lead = size * SPACINGS[o.spacing];

  const pages = paginate(buildItems(lines), { H, mx, cols, lead });

  // CSS dynamique : taille de page pour l'impression
  $('pagecss').textContent = `@page { size: ${o.paper === 'A4' ? 'A4' : 'letter'} ${land ? 'landscape' : 'portrait'}; margin: 0 }`;

  const root = $('pages');
  root.textContent = '';
  root.style.setProperty('--font', `${family}, 'Courier New', monospace`);
  root.style.setProperty('--fs', size + 'pt');
  root.style.setProperty('--lead', lead + 'pt');
  root.style.setProperty('--chord', CHORD_COLORS[o.chordColor]);
  root.style.setProperty('--chw', o.bold ? '700' : '400');

  const title = $('title').value.trim() || 'Sans titre';
  const artist = $('artist').value.trim();

  pages.forEach((pg, pi) => {
    const el = div('page', `width:${W}pt;height:${H - 0.6}pt`);
    if (pi === 0) {
      const head = div('head', `left:${mx}pt;top:${mx}pt;width:${W - 2 * mx}pt`);
      const h = document.createElement('h2'); h.textContent = title; head.append(h);
      if (artist) { const a = div('artist'); a.textContent = artist; head.append(a); }
      head.append(div('rule'));
      el.append(head);
    } else {
      const run = div('run', `left:${mx}pt;top:${Math.max(18, mx * 0.55) - 8}pt`);
      run.textContent = artist ? `${artist} - ${title}` : title;
      el.append(run);
    }
    if (o.pnum) {
      const n = div('num', `right:${mx}pt;bottom:${Math.max(14, mx * 0.5) - 3}pt`);
      n.textContent = String(pi + 1);
      el.append(n);
    }
    if (cols === 2 && o.divider) {
      const top = pg.start - 6, bottom = mx + 2;
      el.append(div('divider', `left:${mx + colW + gutter / 2}pt;top:${top}pt;height:${H - top - bottom}pt`));
    }
    const wrap = div('cols', `left:${mx}pt;top:${pg.start}pt;width:${W - 2 * mx}pt;gap:${gutter}pt`);
    for (const col of pg.cols) {
      const c = div('col', `width:${colW}pt`);
      for (const { item, extra } of col) {
        if (item.type === 'sec') {
          const s = div('sec', extra ? `margin-top:${extra}pt` : ''); s.textContent = item.lines[0].segs[0].t; c.append(s);
        } else if (item.type === 'blank') c.append(div('ln'));
        else item.lines.forEach(l => c.append(lineEl(l)));
      }
      wrap.append(c);
    }
    el.append(wrap);
    root.append(el);
  });

  document.title = fileBase();
  $('info').textContent = `${o.font} · ${size.toFixed(1)} pt · ${pages.length} page(s) · ${cols} col.` +
    (overflow ? ' · ⚠ lignes trop larges' : '');
  $('info').className = overflow ? 'warn' : '';
  applyZoom();
}

// ---- zoom de l'apercu ----
function applyZoom() {
  if (zoomMode === 'fit') {
    const avail = $('main').clientWidth - 48;
    zoom = Math.min(2, Math.max(0.3, avail / (pageW * 96 / 72)));
  }
  $('pages').style.setProperty('--z', zoom);
  $('zval').textContent = Math.round(zoom * 100) + '%';
}
$('zin').onclick = () => { zoomMode = 'manual'; zoom = Math.min(2.5, zoom * 1.2); applyZoom(); };
$('zout').onclick = () => { zoomMode = 'manual'; zoom = Math.max(0.3, zoom / 1.2); applyZoom(); };
$('zfit').onclick = () => { zoomMode = 'fit'; applyZoom(); };
window.addEventListener('resize', () => { if (zoomMode === 'fit') applyZoom(); });

// ---- export ----
function fileBase() {
  const t = $('title').value.trim() || 'tab', a = $('artist').value.trim();
  return (a ? `${a} - ${t}` : t).replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim();
}
function status(msg, cls) { $('status').textContent = msg; $('status').className = cls || ''; }

async function downloadPdf() {
  status('Génération du PDF…');
  try {
    // Impression "Enregistrer en PDF" pilotee directement : un clic, pas de boite de dialogue.
    const tab = await chrome.tabs.getCurrent();
    const target = { tabId: tab.id };
    await chrome.debugger.attach(target, '1.3');
    let res;
    try {
      res = await chrome.debugger.sendCommand(target, 'Page.printToPDF', {
        preferCSSPageSize: true, printBackground: true, displayHeaderFooter: false,
        marginTop: 0, marginBottom: 0, marginLeft: 0, marginRight: 0,
      });
    } finally {
      try { await chrome.debugger.detach(target); } catch (_) {}
    }
    const bin = atob(res.data), arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([arr], { type: 'application/pdf' }));
    const a = document.createElement('a');
    a.href = url; a.download = fileBase() + '.pdf';
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    status('PDF téléchargé : ' + a.download, 'ok');
    return true;
  } catch (e) {
    status('Export direct indisponible (' + e.message + '). Ouverture de la boîte d\'impression : choisis « Enregistrer au format PDF ».', 'err');
    setTimeout(() => window.print(), 300);
    return false;
  }
}
$('dl').onclick = downloadPdf;
$('print').onclick = () => window.print();

// ---- demarrage ----
function schedule() { clearTimeout(timer); timer = setTimeout(render, 150); }

(async function init() {
  fillSelects();
  const { lastTab, settings } = await chrome.storage.local.get(['lastTab', 'settings']);
  applyOpts(Object.assign({}, DEFAULTS, settings || {}));
  for (const id of [...Object.keys(SELECTS), ...CHECKS, 'title', 'artist']) {
    $(id).addEventListener('input', schedule);
    $(id).addEventListener('change', schedule);
  }
  if (!lastTab || lastTab.error) {
    $('msg').hidden = false;
    $('msg').textContent = (lastTab && lastTab.error) || 'Aucune tab chargée. Clique sur l\'icône de l\'extension depuis la page d\'une tab.';
    $('dl').disabled = $('print').disabled = true;
    return;
  }
  tabData = lastTab;
  const { title, artist } = parseTitle(tabData.title);
  $('title').value = title;
  $('artist').value = artist;
  render();

  // Arrive depuis le bouton du site en mode "direct" : telecharge puis referme l'onglet
  if (new URLSearchParams(location.search).get('auto') === '1') {
    await new Promise(r => setTimeout(r, 400));
    if (await downloadPdf()) {
      const t = await chrome.tabs.getCurrent();
      setTimeout(() => chrome.tabs.remove(t.id), 1500);
    }
  }
})();
