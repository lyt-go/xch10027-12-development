/* bio_m22 全流程 UI 回放：在干净数据库上通过页面完成合审提交、底栖补报、
   北站回执、南站更正、报告详情页继续原申请，并逐项断言。
   Playwright 包安装在 /tmp/ui-smoke（与脚本目录分离），用 createRequire 显式解析。 */
const { createRequire } = require('module')
const fs = require('fs')
const path = require('path')

const requireUi = createRequire('/tmp/ui-smoke/package.json')
const { chromium } = requireUi('playwright')

const BASE_UI = 'http://127.0.0.1:5173'
const SHOT_DIR = '/workspace/task_scripts/ui-shots'
fs.mkdirSync(SHOT_DIR, { recursive: true })

const assertions = []
const consoleErrors = []
function check(name, ok, detail = '') {
  assertions.push({ name, ok: !!ok, detail: String(detail).slice(0, 500) })
  console.log(`[${ok ? 'PASS' : 'FAIL'}] ${name} :: ${String(detail).slice(0, 200)}`)
}

async function text(locator) {
  return (await locator.innerText().catch(() => '')) || ''
}

async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: '/workspace/task_scripts/chrome-headless-wrapper.sh',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
  })
  const page = await browser.newPage({ viewport: { width: 1440, height: 950 } })
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 300))
  })
  page.on('pageerror', (err) => consoleErrors.push('PAGEERROR: ' + err.message))

  // ── 1. 合审工作台：携带 report=5 进入，核对范围 ──────────
  await page.goto(`${BASE_UI}/joint-review?report=5`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-testid="joint-create-form"]', { timeout: 15000 })
  await page.locator('[data-testid="joint-sea-area"]').selectOption({ value: '青澜湾' })
  await page.waitForSelector('[data-testid="joint-scope-table"]', { timeout: 10000 })
  await page.locator('[data-testid="joint-period"]').selectOption({ value: '2026年12月' })
  await page.click('[data-testid="preview-scope"]')
  await page.waitForResponse((r) => r.url().includes('/api/joint-review/scope') && r.ok(), { timeout: 10000 })
  await page.waitForSelector('[data-testid^="scope-station-"]', { timeout: 10000 })

  const scopeText = await text(page.locator('[data-testid="joint-scope-box"]'))
  check('范围表含北站 Shannon 2.1', scopeText.includes('北站') && scopeText.includes('2.1'), scopeText.replace(/\s+/g, ' ').slice(0, 300))
  check('范围表含南站初评 Shannon 1.4', scopeText.includes('南站') && scopeText.includes('1.4'), '')
  const excludedText = await text(page.locator('[data-testid="joint-excluded"]'))
  check('排除区显示上月南站 2026年11月 Shannon 3.0', excludedText.includes('2026年11月') && excludedText.includes('3.0'), excludedText.replace(/\s+/g, ' ').slice(0, 300))
  check('单号默认 bio_m22 且报告 id 已从查询参数带入',
    await page.inputValue('[data-testid="joint-code"]') === 'bio_m22'
    && await page.inputValue('[data-testid="joint-report-id"]') === '5',
    `code=${await page.inputValue('[data-testid="joint-code"]')} report=${await page.inputValue('[data-testid="joint-report-id"]')}`)
  await page.screenshot({ path: path.join(SHOT_DIR, '01-joint-scope.png'), fullPage: true })

  // ── 2. 审核员整单提交 bio_m22（无站点勾选）─────────────────
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/joint-review/applications') && r.request().method() === 'POST', { timeout: 15000 }),
    page.click('[data-testid="submit-joint-application"]'),
  ])
  await page.waitForSelector('[data-testid="application-detail"]', { timeout: 15000 })
  await page.waitForSelector('[data-testid="joint-message"].ok', { timeout: 10000 })
  const detailText1 = await text(page.locator('[data-testid="application-detail"]'))
  check('提交后展示原申请 bio_m22 且状态已发出', detailText1.includes('bio_m22') && detailText1.includes('已发出'), '')
  check('详情同时包含北站、南站范围', detailText1.includes('detail-station-北站') || (await page.locator('[data-testid="detail-station-北站"]').count()) === 1
    && (await page.locator('[data-testid="detail-station-南站"]').count()) === 1, '')
  await page.screenshot({ path: path.join(SHOT_DIR, '02-bio-m22-submitted.png'), fullPage: true })

  // ── 3. 底栖生物调查页：南站补报漏记物种组（杨底栖）────────
  await page.goto(`${BASE_UI}/benthos_survey`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-module="benthos_survey"]', { timeout: 15000 })
  await page.click('[data-testid="open-create"]')
  await page.waitForSelector('[data-testid="create-modal"]')
  await page.fill('[data-testid="create-调查站点"]', '南站')
  await page.fill('[data-testid="create-底质类型"]', '泥质粉砂')
  await page.fill('[data-testid="create-采样工具"]', '箱式采样器0.1m²+补采拖网')
  await page.fill('[data-testid="create-物种组成"]', '补报原漏记底栖物种组11种：缢蛏、菲律宾蛤仔、凹线蛤蜊、日本蜉、脊尾白虾、编织纹蟹、沙蚕、海仙人掌、薄壳乌蛤、镜蛤、焦河蓝蛤')
  await page.fill('[data-testid="create-生物量"]', '63.8g/m²')
  await page.fill('[data-testid="create-调查人"]', '杨底栖')
  await page.fill('[data-testid="create-调查日期"]', '2026-12-03')
  await page.fill('[data-testid="create-备注说明"]', '[bio_m22-南站底栖补报] bio_m22 合审期间补报南站原来漏记的一组底栖物种，由杨底栖补报并鉴定')
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/api/benthos_survey') && r.request().method() === 'POST', { timeout: 15000 }),
    page.click('[data-testid="submit-create"]'),
  ])
  await page.waitForSelector('[data-testid="create-modal"]', { state: 'detached', timeout: 10000 })
  await page.waitForSelector('[data-testid="row-8"]', { timeout: 10000 })
  const suppRow = await text(page.locator('[data-testid="row-8"]'))
  check('南站补报底栖记录入库（id=8，调查人杨底栖）', suppRow.includes('南站') && suppRow.includes('杨底栖') && suppRow.includes('补报'), suppRow.replace(/\s+/g, ' ').slice(0, 300))
  await page.screenshot({ path: path.join(SHOT_DIR, '03-south-benthos-supplement.png'), fullPage: true })

  // ── 4. 回到原申请：南站版本不一致，北站先出回执 ────────────
  await page.goto(`${BASE_UI}/joint-review?code=bio_m22`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-testid="application-detail"]', { timeout: 15000 })
  await page.locator('[data-testid="drift-南站"]').filter({ hasText: '版本不一致' }).waitFor({ timeout: 10000 })
  const northDrift = await text(page.locator('[data-testid="drift-北站"]'))
  check('补报后南站材料显示版本不一致，北站一致', northDrift.includes('一致') && !northDrift.includes('不一致'), northDrift)
  await page.click('[data-testid="accept-station-bio_m22-北站"]')
  await page.waitForSelector('[data-testid="joint-message"].ok', { timeout: 15000 })
  await page.waitForSelector('[data-testid="receipt-bio_m22-北站"]', { timeout: 10000 })
  const northReceipt = await text(page.locator('[data-testid="receipt-bio_m22-北站"]'))
  check('北站取得可继续审回执 HZ-bio_m22-北站-01（站点初审）',
    northReceipt.includes('HZ-bio_m22-北站-01') && northReceipt.includes('可继续审') && northReceipt.includes('站点初审'),
    northReceipt.replace(/\s+/g, ' ').slice(0, 300))
  await page.screenshot({ path: path.join(SHOT_DIR, '04-north-receipt.png'), fullPage: true })

  // ── 5. 生物多样性评估页：把南站当月 1.4 整条更正为 2.4 ─────
  await page.goto(`${BASE_UI}/biodiversity_index`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-testid="row-6"]', { timeout: 15000 })
  await page.click('[data-testid="edit-6"]')
  await page.waitForSelector('[data-testid="create-modal"]')
  const oldShannon = await page.inputValue('[data-testid="create-Shannon指数"]')
  check('更正弹窗预填南站当前 Shannon=1.4', oldShannon === '1.4', `prefill=${oldShannon}`)
  await page.fill('[data-testid="create-Shannon指数"]', '2.4')
  await page.fill('[data-testid="create-Simpson指数"]', '0.63')
  await page.fill('[data-testid="create-物种丰富度"]', '43种')
  await page.fill('[data-testid="create-均匀度指数"]', '0.61')
  await page.fill('[data-testid="create-评估日期"]', '2026-12-03')
  await page.fill('[data-testid="create-备注说明"]', '[bio_m22-南站本轮更正v2] 漏记底栖物种组补报后按完整调查结果整条重新评估，不拼合新旧版本')
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/biodiversity_index/6') && r.request().method() === 'PUT', { timeout: 15000 }),
    page.click('[data-testid="submit-create"]'),
  ])
  await page.waitForSelector('[data-testid="create-modal"]', { state: 'detached', timeout: 10000 })
  await page.waitForFunction(() => {
    const el = document.querySelector('[data-testid="row-6"]')
    return !!el && el.textContent.includes('2.4')
  }, { timeout: 10000 })
  const southRowAfter = await text(page.locator('[data-testid="row-6"]'))
  check('工作台南站行已显示更正后 Shannon 2.4', southRowAfter.includes('2.4'), southRowAfter.replace(/\s+/g, ' ').slice(0, 260))
  await page.screenshot({ path: path.join(SHOT_DIR, '05-south-corrected-24.png'), fullPage: true })

  // ── 6. 评价报告列表 → 报告详情页 → 原申请继续提交 ─────────
  await page.goto(`${BASE_UI}/assessment_report`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-testid="report-detail-5"]', { timeout: 15000 })
  await page.click('[data-testid="report-detail-5"]')
  await page.waitForURL('**/assessment_report/5', { timeout: 10000 })
  await page.waitForSelector('[data-testid="report-detail-page"]', { timeout: 15000 })
  await page.waitForSelector('[data-testid="report-sources"]', { timeout: 10000 })
  const sourceRowsBefore = await page.locator('[data-testid^="source-row-"]').count()
  const southBefore = await text(page.locator('[data-testid="source-shannon-南站"]'))
  const northBefore = await text(page.locator('[data-testid="source-shannon-北站"]'))
  check('报告详情来源栏初始两行（北站2.1、南站旧快照1.4）',
    sourceRowsBefore === 2 && northBefore.trim() === '2.1' && southBefore.trim() === '1.4',
    `rows=${sourceRowsBefore} north=${northBefore.trim()} south=${southBefore.trim()}`)
  await page.screenshot({ path: path.join(SHOT_DIR, '06-report-detail-before-continue.png'), fullPage: true })

  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/applications/bio_m22/continue') && r.request().method() === 'POST', { timeout: 15000 }),
    page.click('[data-testid="continue-original-bio_m22"]'),
  ])
  await page.waitForSelector('[data-testid="report-page-message"].ok', { timeout: 15000 })
  await page.waitForFunction(() => {
    const el = document.querySelector('[data-testid="source-shannon-南站"]')
    return !!el && el.textContent.trim() === '2.4'
  }, { timeout: 10000 })
  const sourceRowsAfter = await page.locator('[data-testid^="source-row-"]').count()
  const southAfter = await text(page.locator('[data-testid="source-shannon-南站"]'))
  const northAfter = await text(page.locator('[data-testid="source-shannon-北站"]'))
  const southReceiptCard = await text(page.locator('[data-testid="report-receipt-南站"]'))
  const northReceiptCard = await text(page.locator('[data-testid="report-receipt-北站"]'))
  const sourcesText = await text(page.locator('[data-testid="report-sources-card"]'))
  check('继续提交后来源栏仍为两行且指数为 北站2.1 / 南站2.4（无两份北站）',
    sourceRowsAfter === 2 && northAfter.trim() === '2.1' && southAfter.trim() === '2.4'
    && !sourcesText.includes('source-duplicate'),
    `rows=${sourceRowsAfter} north=${northAfter.trim()} south=${southAfter.trim()}`)
  check('报告页可见南站整单回执（HZ-bio_m22-南站-01 可继续审）与北站原回执',
    southReceiptCard.includes('HZ-bio_m22-南站-01') && southReceiptCard.includes('可继续审')
    && northReceiptCard.includes('HZ-bio_m22-北站-01') && northReceiptCard.includes('站点初审'),
    `south=${southReceiptCard.replace(/\s+/g,' ').slice(0,200)} | north=${northReceiptCard.replace(/\s+/g,' ').slice(0,200)}`)
  check('来源核对通过提示无重复', (await text(page.locator('[data-testid="source-unique-ok"]'))).includes('无重复站点来源'), '')
  await page.screenshot({ path: path.join(SHOT_DIR, '07-report-detail-after-continue.png'), fullPage: true })

  // ── 7. 工作台“多站合审”入口按钮可跳转 ────────────────────
  await page.goto(`${BASE_UI}/biodiversity_index`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[data-testid="open-joint-review"]', { timeout: 10000 })
  await page.click('[data-testid="open-joint-review"]')
  await page.waitForURL('**/joint-review', { timeout: 10000 })
  check('生物多样性评估页“多站合审”入口跳转到合审工作台', page.url().includes('/joint-review'), page.url())

  await browser.close()

  const pageErrors = consoleErrors.filter((e) => !/favicon|Failed to load resource|404/.test(e))
  const result = {
    ok: assertions.every((a) => a.ok) && pageErrors.length === 0,
    assertions,
    console_errors: consoleErrors,
    page_errors_filtered: pageErrors,
    screenshots: fs.readdirSync(SHOT_DIR).map((f) => path.join(SHOT_DIR, f)),
  }
  fs.writeFileSync('/workspace/task_scripts/ui_replay_result.json', JSON.stringify(result, null, 2), 'utf-8')
  console.log(`\nUI replay: ${assertions.filter((a) => a.ok).length}/${assertions.length} assertions passed; console errors=${consoleErrors.length}; filtered=${pageErrors.length}`)
  if (pageErrors.length) console.log('PAGE CONSOLE ERRORS:\n' + pageErrors.join('\n'))
  process.exit(result.ok ? 0 : 1)
}

run().catch((err) => {
  fs.writeFileSync('/workspace/task_scripts/ui_replay_result.json',
    JSON.stringify({ ok: false, fatal: String(err && err.stack || err), assertions }, null, 2), 'utf-8')
  console.error('UI REPLAY FATAL:', err)
  process.exit(2)
})
