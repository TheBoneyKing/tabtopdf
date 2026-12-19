// Logique pure (sans DOM) : parsing, regroupement accords/paroles, pagination.
(function (root) {
  const CHORD_RE = /^[A-G][#b♯♭]?(?:maj|min|dim|aug|sus|add|m|M|°|ø|\+|-)?(?:\d+|[#b♯♭]\d+|sus[24]?|add\d+|\([^)]*\))*(?:\/[A-G][#b♯♭]?)?$/;
  const EXTRA_RE = /^(?:x\d+|N\.?C\.?|\||-|%|\/)$/i;

  function parseTitle(pageTitle) {
    const t = String(pageTitle || '').split('@')[0].trim();
    const m = t.match(/^(.+?)\s+(?:CHORDS|TAB|TABS|BASS|UKULELE|PRO|OFFICIAL)\b.*?\bby\s+(.+)$/i);
    let title = m ? m[1] : t, artist = m ? m[2] : '';
    if (title === title.toUpperCase()) {
      title = title.toLowerCase().replace(/(^|\s)(\p{L})/gu, (_, a, b) => a + b.toUpperCase());
    }
    return { title, artist };
  }

  // Texte brut (accords entre \x01 et \x02) -> lignes [{type, segs:[{t, chord}]}]
  function parseText(raw) {
    const hasMarkers = raw.indexOf('\x01') >= 0;
    const out = [];
    for (const line0 of raw.replace(/\r/g, '').split('\n')) {
      const line = line0.replace(/\s+$/, '');
      if (/^\s*\[[^\]]+\]\s*$/.test(line)) {
        out.push({ type: 'sec', segs: [{ t: line.trim(), chord: false }] });
        continue;
      }
      const segs = [];
      let buf = '', inChord = false;
      for (const ch of line) {
        if (ch === '\x01') { if (buf) segs.push({ t: buf, chord: false }); buf = ''; inChord = true; }
        else if (ch === '\x02') { segs.push({ t: buf, chord: true }); buf = ''; inChord = false; }
        else buf += ch;
      }
      if (buf) segs.push({ t: buf, chord: inChord });
      out.push({ type: segs.some(s => s.t.trim()) ? 'line' : 'blank', segs });
    }
    if (!hasMarkers) out.forEach(guessChords);
    return out;
  }

  // Secours si la page n'a pas fourni d'accords balises : detection par motif
  function guessChords(l) {
    if (l.type !== 'line') return;
    const text = l.segs.map(s => s.t).join('');
    const tokens = text.trim().split(/\s+/);
    if (!tokens.every(t => CHORD_RE.test(t) || EXTRA_RE.test(t))) return;
    l.segs = text.split(/(\s+)/).filter(x => x !== '').map(x => ({ t: x, chord: !/^\s+$/.test(x) }));
  }

  function isChordLine(l) {
    return l.type === 'line' && l.segs.some(s => s.chord) && l.segs.every(s => s.chord || !s.t.trim());
  }

  // Une ligne d'accords reste TOUJOURS collee a la ligne de paroles qui la suit.
  function buildItems(lines) {
    const items = [];
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i], nx = lines[i + 1];
      if (l.type === 'sec') items.push({ type: 'sec', lines: [l] });
      else if (l.type === 'blank') items.push({ type: 'blank', lines: [l] });
      else if (isChordLine(l) && nx && nx.type === 'line' && !isChordLine(nx)) {
        items.push({ type: 'pair', lines: [l, nx] });
        i++;
      } else items.push({ type: 'line', lines: [l] });
    }
    return items;
  }

  function longestLen(lines) {
    return lines.reduce((m, l) => Math.max(m, l.segs.reduce((n, s) => n + s.t.length, 0)), 1) || 1;
  }

  // Pagination : g = { H, mx, cols, lead }. Retourne [{ start, cols:[[{item, extra}]] }]
  function paginate(items, g) {
    const { H, mx, cols, lead } = g;
    const startOf = (p) => (p === 0 ? mx + 64 : mx + 14);
    const endY = H - mx - 6;
    const hOf = (it) => (it.type === 'pair' ? 2 * lead : lead);
    const pages = [{ start: startOf(0), cols: Array.from({ length: cols }, () => []) }];
    let p = 0, c = 0, y = 0;
    const cap = () => endY - pages[p].start;
    const advance = () => {
      c++;
      if (c >= cols) {
        p++; c = 0;
        pages.push({ start: startOf(p), cols: Array.from({ length: cols }, () => []) });
      }
      y = 0;
    };
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.type === 'blank') {
        if (y === 0) continue;                       // pas de ligne vide en haut de colonne
        if (y + lead > cap() + 0.01) { advance(); continue; }
        pages[p].cols[c].push({ item: it, extra: 0 });
        y += lead;
        continue;
      }
      let extra = it.type === 'sec' && y > 0 ? lead * 0.6 : 0;
      let need = extra + hOf(it);
      if (it.type === 'sec') {                       // un titre n'est jamais orphelin
        const nx = items[i + 1];
        if (nx && nx.type !== 'blank') need += hOf(nx);
      }
      if (y + need > cap() + 0.01 && y > 0) { advance(); extra = 0; }
      pages[p].cols[c].push({ item: it, extra });
      y += extra + hOf(it);
    }
    return pages;
  }

  root.TabLayout = { parseTitle, parseText, buildItems, longestLen, paginate, isChordLine, CHORD_RE };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.TabLayout;
})(typeof window !== 'undefined' ? window : globalThis);
