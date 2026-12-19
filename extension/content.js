// Injecte sur les pages de tabs. Option (desactivee par defaut) : un clic sur le bouton PDF du site ouvre TabToPDF.
(() => {
  if (window.__ttpLoaded) return;
  window.__ttpLoaded = true;

  const MAX_LABEL = 60;                      // ignore les gros conteneurs qui mentionnent "PDF"
  let hijack = false;                        // reglage lu a l'avance (le clic doit etre intercepte en synchrone)

  chrome.storage.local.get('settings').then(({ settings }) => {
    if (settings && settings.hijack === true) hijack = true;
  }).catch(() => {});
  chrome.storage.onChanged.addListener((ch, area) => {
    if (area === 'local' && ch.settings) {
      const v = ch.settings.newValue;
      hijack = !!(v && v.hijack === true);
    }
  });

  function extractTab() {
    const el = document.querySelector('.js-tab-text');
    if (!el) return { error: 'Bloc .js-tab-text introuvable sur cette page.' };
    const c = el.cloneNode(true);
    c.querySelectorAll('span[data-name]').forEach(s => { s.textContent = '\x01' + s.textContent + '\x02'; });
    document.body.appendChild(c);
    c.style.cssText = 'position:absolute;left:-99999px;white-space:pre;';
    const text = c.innerText;
    c.remove();
    return { text, title: document.title, url: location.href };
  }

  function toast(msg, isErr) {
    let t = document.getElementById('ttp-toast');
    if (!t) { t = document.createElement('div'); t.id = 'ttp-toast'; t.setAttribute('data-ttp', ''); document.body.append(t); }
    t.textContent = msg;
    t.style.cssText = 'position:fixed;top:16px;right:16px;z-index:2147483647;padding:10px 14px;border-radius:6px;' +
      'font:13px/1.3 system-ui,sans-serif;color:#fff;box-shadow:0 4px 16px rgba(0,0,0,.4);background:' + (isErr ? '#b91c1c' : '#2563eb');
    clearTimeout(t._t);
    t._t = setTimeout(() => t.remove(), 3000);
  }

  async function run() {
    const data = extractTab();
    if (data.error) { toast('TabToPDF : ' + data.error, true); return; }
    toast('TabToPDF : ouverture de la mise en page…');
    try {
      const r = await chrome.runtime.sendMessage({ type: 'open', data });
      if (r && r.ok === false) toast('TabToPDF : ' + r.error, true);
    } catch (e) {
      toast('TabToPDF : ' + e.message + ' (recharge la page)', true);
    }
  }

  const labelOf = (el) => [el.innerText || el.textContent || '', el.getAttribute('aria-label') || '', el.getAttribute('title') || '']
    .join(' ').replace(/\s+/g, ' ').trim();

  function isPdfControl(el) {
    if (!el || el.closest('[data-ttp]')) return false;
    const label = labelOf(el), href = el.getAttribute('href') || '';
    return (label.length <= MAX_LABEL && /\bpdf\b/i.test(label)) || /\.pdf(\?|$)/i.test(href);
  }

  // Phase de capture : on passe avant les gestionnaires du site
  document.addEventListener('click', (e) => {
    if (!hijack) return;
    const el = e.target && e.target.closest && e.target.closest('button, a, [role="button"], [role="menuitem"], [role="option"]');
    if (!isPdfControl(el)) return;
    if (!document.querySelector('.js-tab-text')) return;   // pas une page de tab : on ne touche a rien
    e.preventDefault();
    e.stopImmediatePropagation();
    run();
  }, true);

  // Secours : si aucun bouton PDF n'est reconnu sur la page, on ajoute le notre
  setTimeout(() => {
    if (!document.querySelector('.js-tab-text') || document.getElementById('ttp-fab')) return;
    if ([...document.querySelectorAll('button, a, [role="button"]')].some(isPdfControl)) return;
    const b = document.createElement('button');
    b.id = 'ttp-fab'; b.setAttribute('data-ttp', ''); b.type = 'button'; b.textContent = 'TabToPDF';
    b.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;padding:9px 14px;border:0;border-radius:6px;' +
      'background:#2563eb;color:#fff;font:600 13px system-ui,sans-serif;cursor:pointer;box-shadow:0 4px 16px rgba(0,0,0,.4)';
    b.addEventListener('click', run);
    document.body.append(b);
  }, 4000);
})();
