// Run from server/ with Playwright and the Gateway virtual environment.
const { chromium } = require('playwright')
const { execFileSync } = require('node:child_process')
const { readFileSync } = require('node:fs')
const assert = require('node:assert/strict')

const layout = execFileSync('.venv/bin/python', ['-c',
  'from app.reply_views import PREVIEW_LAYOUT; print(PREVIEW_LAYOUT.decode())'], {encoding:'utf8'})
const windows = 'MaruiWindowsNative/src/MaruiWindowsNative.Core/Assets/'
const hosts = {
  web: '<iframe style="width:100%;height:500px" sandbox="allow-scripts" srcdoc="__DOCUMENT__"></iframe>',
  android: readFileSync('MaruiAndroidNative/app/src/main/assets/preview.html', 'utf8'),
  windows: readFileSync(windows + 'preview.html', 'utf8'),
}
const escape = value => value.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;')

async function check(browser, platform, width) {
  const page = await browser.newPage({viewport:{width,height:640}})
  page.setDefaultTimeout(3000)
  const card = '<!doctype html><body><form class="marui-fields" style="overflow:hidden">' +
    '<input type="date"><input placeholder="메모 제목"><textarea></textarea><button>저장</button></form>' +
    layout + (platform === 'windows' ? '<script>' + readFileSync(windows+'card-input.js','utf8') + '</script>' : '')
  const theme = {type:'marui-card-theme', mode:'light', size:'16px', font:'sans-serif', colors:{accent:'#126478'}}
  await page.setContent(hosts[platform].replace('__INLINE__','true')
    .replace('__THEME__',escape(JSON.stringify(theme))).replace('__DOCUMENT__',()=>escape(card)))
  const frame = page.frameLocator('iframe')
  for (const mode of ['light','dark']) {
    theme.mode = mode
    if (platform === 'web' || mode === 'dark')
      await page.evaluate(t => document.querySelector('iframe').contentWindow.postMessage(t,'*'), theme)
    await frame.locator('html[data-marui-mode='+mode+']').waitFor()
    for (const selector of ['input[type=date]', 'input[placeholder]', 'textarea', 'button']) {
      const field = frame.locator(selector)
      await field.focus()
      const offset = await field.evaluate(el => getComputedStyle(el).outlineOffset)
      assert.equal(offset, selector === 'button' ? '2px' : '-2px', [platform,width,mode,selector].join(' '))
      assert.equal(await field.evaluate(el => getComputedStyle(el).outlineWidth), '2px')
    }
  }
  await page.close()
}

;(async () => {
  const browser = await chromium.launch()
  try {
    for (const platform of Object.keys(hosts))
      for (const width of [280, 844]) await check(browser, platform, width)
  } finally { await browser.close() }
})()
