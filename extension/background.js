// Ouvre la fenetre de mise en page avec les donnees d'une tab.
async function openViewer(data, tab, auto) {
  await chrome.storage.local.set({ lastTab: data });
  const url = chrome.runtime.getURL('viewer.html') + (auto ? '?auto=1' : '');
  chrome.tabs.create({ url, index: tab.index + 1 });
}

// Cette fonction est injectee DANS la page (elle doit etre autonome).
function extractTab() {
  const el = document.querySelector('.js-tab-text');
  if (!el) return { error: "Bloc .js-tab-text introuvable sur cette page. Ouvre d'abord une tab (accords) puis clique sur l'icone." };
  const c = el.cloneNode(true);
  // Marque chaque accord (\x01 ... \x02) pour pouvoir le colorer ensuite
  c.querySelectorAll('span[data-name]').forEach(s => {
    s.textContent = '\x01' + s.textContent + '\x02';
  });
  document.body.appendChild(c);            // innerText exige un noeud rendu
  c.style.cssText = 'position:absolute;left:-99999px;white-space:pre;';
  const text = c.innerText;
  c.remove();
  return { text, title: document.title, url: location.href };
}

// 1) Clic sur l'icone de l'extension : fonctionne sur n'importe quelle page
chrome.action.onClicked.addListener(async (tab) => {
  let data;
  try {
    const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: extractTab });
    data = res && res.result ? res.result : { error: 'Aucune donnee recuperee.' };
  } catch (e) {
    data = { error: 'Impossible de lire cette page : ' + e.message };
  }
  await openViewer(data, tab, false);
});

// 2) Clic sur le bouton PDF du site (intercepte par content.js)
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === 'open' && msg.data && sender.tab) {
    chrome.storage.local.get('settings').then(({ settings }) => {
      const auto = !!(settings && settings.autoDl) && !msg.data.error;
      return openViewer(msg.data, sender.tab, auto);
    }).then(() => sendResponse({ ok: true }), (e) => sendResponse({ ok: false, error: String(e) }));
    return true;                            // reponse asynchrone
  }
});
