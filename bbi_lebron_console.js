// BBI LEBRON rows, saved from your own browser (2026-12-11). BBI's page has refused the headless scrape since 2026-12-10.
// 1. Open https://www.bball-index.com/nba with 2026-27 showing.
// 2. Press F12, open Console, paste this, press Enter (Chrome may ask you to type "allow pasting" first).
// 3. It scrolls the table to the end (about a minute) and downloads bbi_lebron_<season>.json.
// 4. Then: python bbi_lebron_scrape.py --from-json "/mnt/c/Users/gaber/Downloads/bbi_lebron_2026-27.json"
// It reads the rows the way bbi_lebron_scrape.py's ROWS_JS does, so the import runs the scrape's own parse and checks.
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const clear = document.querySelector('button[aria-label="Clear Rotation Role"]');
  if (clear) { clear.click(); await sleep(1500); }  // the page can open filtered to four rotation roles
  const grab = () => {
    const ths = [...document.querySelectorAll('thead tr:last-child th')].map(th => th.innerText.replace(/[▲▼]/g, '').trim());
    const rows = [...document.querySelectorAll('tbody tr')].map(tr => {
      const a = tr.querySelector('a[href*="/nba/player/"]'); const img = tr.querySelector('img');
      return {href: a && a.getAttribute('href'), team: img && img.alt, cells: [...tr.querySelectorAll('td')].map(td => td.innerText.trim())};
    });
    return {ths, rows};
  };
  let box = document.querySelector('table');
  while (box && !(box.scrollHeight > box.clientHeight + 5 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
  box = box || document.scrollingElement;
  box.scrollTop = 0; await sleep(800);
  const seen = {}; let ths = null;
  for (let i = 0; i < 1000; i++) {
    const g = grab(); ths = ths || g.ths;
    g.rows.forEach(r => { if (r.href) seen[r.href] = r; });
    const before = box.scrollTop; box.scrollTop += box.clientHeight * 0.7; await sleep(250);
    if (box.scrollTop === before) break;
  }
  await sleep(500); grab().rows.forEach(r => { if (r.href) seen[r.href] = r; });
  const sel = [...document.querySelectorAll('select')].find(s => s.options.length && [...s.options].every(o => /^\d{4}-\d{2}$/.test(o.value)));
  const out = {season: sel && sel.value, saved_at: new Date().toISOString(), ths, rows: Object.values(seen)};
  const a = Object.assign(document.createElement('a'), {href: URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'})),
                                                         download: `bbi_lebron_${out.season}.json`});
  a.click();
  console.log(`saved ${out.rows.length} players for ${out.season}`);
})();
