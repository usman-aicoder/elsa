// Phone screenshots of an Elsa chat in a Telegram-style dark theme, from scenes.json.
//   node telegram.cjs <scenes.json> <out_dir>
const puppeteer = require('puppeteer-core')
const fs = require('fs')
const path = require('path')

const [scenesFile, outDir] = process.argv.slice(2)
const scenes = JSON.parse(fs.readFileSync(scenesFile, 'utf8'))
const NAMES = {
  A_morning_checkin: '01_morning_checkin',
  B_breakfast_plan: '02_breakfast_plan',
  C_breakfast_logged: '03_breakfast_logged',
  D_guide: '04_hi_elsa_guide',
  E_card: '05_card_coffee',
  F_card_saved: '06_card_saved',
  G_water_break: '07_water_and_break',
  H_water_logged: '08_water_logged',
  I_expense_saved: '09_expense_saved',
  J_money_month: '10_money_this_month',
  K_tomorrow: '11_whats_on_tomorrow',
  L_shopping_card: '12_shopping_card',
  M_shopping_list: '13_shopping_list',
  N_reminder: '14_reminder_due',
  O_report_card: '15_report_card',
}

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

function chat(msgs) {
  let html = '<div class="pill">Today</div>'
  msgs.forEach((m, i) => {
    const next = msgs[i + 1]
    const last = !next || next.who !== m.who || m.buttons.length
    const me = m.who === 'me'
    const time = `<span class="time">${m.at}${me ? '<svg viewBox="0 0 18 10" class="ticks"><path d="M1 5.5l3 3 6-7M7 8.5l1 0.5 7-8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>' : ''}</span>`
    const keys = m.buttons.length
      ? `<div class="keys">${m.buttons.map((row) => `<div class="row">${row.map(([t]) => `<div class="key"><span>${esc(t)}</span></div>`).join('')}</div>`).join('')}</div>`
      : ''
    html += `<div class="line ${me ? 'me' : 'elsa'}"><div class="wrap">
      <div class="bubble ${last ? 'tail' : ''}"><span class="text">${esc(m.text)}</span><span class="spacer"></span>${time}</div>${keys}</div></div>`
  })
  return html
}

// Long answers: show the question at the top, as when scrolled up a little
const START_AT = { D_guide: 'hi Elsa' }

const page = (msgs, top = 0) => `<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500&family=Noto+Color+Emoji&display=block" rel="stylesheet">
<style>
*{box-sizing:border-box}
html,body{margin:0;width:412px;height:892px;overflow:hidden;background:#0e1621}
body{font-family:Roboto,'Noto Color Emoji','Segoe UI',sans-serif;color:#fff;position:relative;
 background:radial-gradient(500px 420px at 85% 15%,#16283a 0%,transparent 70%),
 radial-gradient(520px 480px at 10% 85%,#132233 0%,transparent 70%),#0e1621}
.status{position:absolute;top:0;left:0;right:0;height:34px;display:flex;align-items:center;
 justify-content:space-between;padding:0 20px 0 24px;font-size:14.5px;font-weight:500;z-index:3}
.status svg{height:13px;margin-left:6px;fill:#fff}
.head{position:absolute;top:40px;left:8px;right:8px;height:56px;display:flex;gap:8px;z-index:3}
.pillhead{flex:1;display:flex;align-items:center;background:rgba(28,40,52,.94);border-radius:28px;
 padding:0 12px 0 10px;box-shadow:0 2px 10px rgba(0,0,0,.25)}
.back{width:34px;height:34px;display:flex;align-items:center;justify-content:center;margin-right:4px}
.avatar{width:42px;height:42px;border-radius:50%;background:linear-gradient(135deg,#0ea5e9,#0369a1);
 display:flex;align-items:center;justify-content:center;font-size:21px;font-weight:500;margin-right:12px}
.name{font-size:18px;font-weight:500;line-height:1.15}
.sub{font-size:14px;color:#8a9bab}
.dots{width:56px;background:rgba(28,40,52,.94);border-radius:28px;display:flex;align-items:center;
 justify-content:center;box-shadow:0 2px 10px rgba(0,0,0,.25)}
.chat{position:absolute;top:100px;bottom:78px;left:0;right:0;display:flex;flex-direction:column;
 justify-content:flex-end;padding:0 8px 6px;overflow:hidden}
.pill{align-self:center;background:rgba(10,18,26,.55);color:#cfd8e0;font-size:13.5px;font-weight:500;
 padding:4px 11px;border-radius:12px;margin:8px 0}
.line{display:flex;margin-top:4px}
.line.me{justify-content:flex-end}
.wrap{display:inline-flex;flex-direction:column;max-width:86%}
.line.me .wrap{max-width:80%}
.bubble{position:relative;background:#1d2a37;border-radius:16px;padding:7px 11px 7px 12px;
 font-size:16px;line-height:1.36;white-space:pre-wrap;word-wrap:break-word}
.line.me .bubble{background:#2b5278}
.line.elsa .bubble.tail{border-bottom-left-radius:5px}
.line.me .bubble.tail{border-bottom-right-radius:5px}
.spacer{display:inline-block;width:46px}
.line.me .spacer{width:64px}
.time{position:absolute;right:10px;bottom:5px;font-size:12.5px;color:#7f93a6;display:flex;align-items:center}
.line.me .time{color:#8db4dc}
.ticks{width:17px;height:10px;margin-left:3px}
.keys{margin-top:4px;display:flex;flex-direction:column;gap:4px}
.row{display:flex;gap:4px}
.key{flex:1;min-width:0;background:rgba(32,46,60,.92);border-radius:12px;height:44px;display:flex;
 align-items:center;justify-content:center;padding:0 8px;font-size:15.5px;font-weight:500;
 white-space:nowrap}
.key span{overflow:hidden;text-overflow:ellipsis;max-width:100%}
.chat.top{justify-content:flex-start;padding-top:8px}
.input{position:absolute;left:8px;right:8px;bottom:14px;height:54px;display:flex;gap:8px;align-items:center}
.field{flex:1;height:54px;background:#1c2834;border-radius:27px;display:flex;align-items:center;
 padding:0 16px;color:#7f8f9e;font-size:17px}
.gif{border:2px solid #7f8f9e;border-radius:6px;font-size:11px;font-weight:500;padding:1px 4px;margin-right:14px}
.mic{width:54px;height:54px;border-radius:50%;background:#3d8fd6;display:flex;align-items:center;justify-content:center}
</style></head><body>
<div class="status"><span>${msgs.length ? msgs[msgs.length - 1].at : '09:41'}</span><span>
<svg viewBox="0 0 16 12"><path d="M8 11.5L.5 4a10.6 10.6 0 0 1 15 0z"/></svg>
<svg viewBox="0 0 16 12"><rect x="0" y="8" width="3" height="4"/><rect x="4.3" y="5.5" width="3" height="6.5"/><rect x="8.6" y="3" width="3" height="9"/><rect x="12.9" y="0" width="3" height="12"/></svg>
<svg viewBox="0 0 26 12"><rect x="0.5" y="0.5" width="22" height="11" rx="3" fill="none" stroke="#fff"/><rect x="2" y="2" width="15" height="8" rx="1.5"/><rect x="23.5" y="4" width="2" height="4" rx="1"/></svg></span></div>
<div class="chat${top ? ' top' : ''}">${chat(top ? msgs.slice(top) : msgs)}</div>
<div class="head"><div class="pillhead">
<div class="back"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M20 12H5m6-7l-7 7 7 7" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
<div class="avatar">E</div><div><div class="name">Elsa</div><div class="sub">bot</div></div></div>
<div class="dots"><svg width="6" height="22" viewBox="0 0 6 22"><circle cx="3" cy="3" r="2.4" fill="#fff"/><circle cx="3" cy="11" r="2.4" fill="#fff"/><circle cx="3" cy="19" r="2.4" fill="#fff"/></svg></div></div>
<div class="input"><div class="field"><span class="gif">GIF</span>Message<span style="flex:1"></span>
<svg width="24" height="24" viewBox="0 0 24 24"><path d="M16.5 6.5l-7.8 7.8a2 2 0 0 0 2.8 2.8l7.8-7.8a4 4 0 0 0-5.6-5.6L5.9 11.5a6 6 0 0 0 8.5 8.5l6.4-6.4" fill="none" stroke="#7f8f9e" stroke-width="1.8" stroke-linecap="round"/></svg></div>
<div class="mic"><svg width="24" height="24" viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3" fill="#fff"/><path d="M6 11a6 6 0 0 0 12 0M12 17v4" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/></svg></div></div>
</body></html>`

;(async () => {
  fs.mkdirSync(outDir, { recursive: true })
  const b = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: true,
  })
  const p = await b.newPage()
  await p.setViewport({ width: 412, height: 892, deviceScaleFactor: 3 })
  for (const [key, msgs] of Object.entries(scenes)) {
    const name = NAMES[key] || key
    const top = START_AT[key] ? msgs.map((m) => m.text).lastIndexOf(START_AT[key]) : 0
    await p.setContent(page(msgs, Math.max(top, 0)), { waitUntil: 'load', timeout: 60000 })
    await p.evaluate(async () => {
      await document.fonts.load('400 16px Roboto')
      await document.fonts.load('500 16px Roboto')
      const all = [...document.body.innerText].filter((c) => c.codePointAt(0) > 0x2000).join('')
      await document.fonts.load('16px "Noto Color Emoji"', all || '😀')
      await document.fonts.ready
    })
    await new Promise((r) => setTimeout(r, 150))
    await p.screenshot({ path: path.join(outDir, `${name}.png`) })
    console.log(name)
  }
  await b.close()
})()
