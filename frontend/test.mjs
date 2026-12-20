import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
const browser = await chromium.launch({ channel: 'chrome', headless: true })
const errors = []
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  page.setDefaultTimeout(20000)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.url() + ' ' + r.status())
  })
  await page.goto(process.env.TEST_URL || 'http://127.0.0.1:8797/')
  const work = page.locator('.workArea')
  await page.getByRole('button', { name: 'Plan relief transfers' }).waitFor()
  await page.getByRole('group', { name: /India supply map/ }).waitFor()
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: '../infra/build/national-desktop.png', fullPage: true })
  const nav = async (title) => page.locator('aside').getByRole('button', { name: title, exact: true }).click()
  const motion = work.getByRole('button', { name: /flow animation/ })
  const before = await motion.getAttribute('aria-label')
  await motion.click()
  assert.notEqual(await motion.getAttribute('aria-label'), before)
  await motion.click()
  await work.getByRole('button', { name: 'Districts', exact: true }).click()
  await work.getByRole('group', { name: /Districts supply map/ }).waitFor()
  await work.getByRole('button', { name: 'Facilities', exact: true }).click()
  await work.getByRole('group', { name: /Facilities supply map/ }).waitFor()
  await work.getByRole('button', { name: 'India', exact: true }).click()
  await work.getByRole('button', { name: /Odisha coastal cyclone/ }).click()
  await work.getByRole('button', { name: 'View affected facility' }).click()
  await work.getByText('Supply alternatives', { exact: true }).waitFor()
  await page.keyboard.press('Control+k')
  await page.getByLabel('Find a view or object').fill('District allocation')
  await page.keyboard.press('Enter')
  await page.getByText('Compare district', { exact: true }).waitFor()
  await nav('Allocation')
  await page.getByText('Compare district', { exact: true }).click()
  await page.getByText('Run a comparison to see the shared allocation.').waitFor({ state: 'hidden' })
  for (const [title, needle] of [
    ['Decisions', 'Review queue'],
    ['Cold chain', 'Shipment genealogy'],
    ['Forecast lab', 'Observed issues'],
    ['Planner', 'Operations agent'],
    ['Explorer', 'Object explorer'],
    ['Lineage', 'Source evidence'],
    ['Ontology', 'Object types'],
    ['Workshop', 'Configure a workspace artifact'],
    ['Governance', 'Audit trail'],
  ]) {
    await nav(title)
    if (title === 'Planner') await page.getByRole('region', { name: needle }).waitFor()
    else await work.getByText(needle, { exact: true }).first().waitFor()
    if (title === 'Ontology') {
      await page.getByRole('button', { name: 'Position tracks Batch', exact: true }).click()
      await page.getByText('Batch properties', { exact: true }).waitFor()
      await page.getByRole('button', { name: 'Batch identifies Product', exact: true }).click()
      await page.getByText('Product properties', { exact: true }).waitFor()
      await page.getByRole('button', { name: 'Previous object type' }).click()
      await page.getByText('Batch properties', { exact: true }).waitFor()
    }
    if (title === 'Forecast lab') {
      await page.getByRole('button', { name: 'Use notice' }).first().click()
      assert.match(await page.getByLabel('Demand hypothesis').inputValue(), /Puri outreach/)
      await page.getByRole('button', { name: 'Run comparison' }).click()
      await page.getByText('Recent comparisons', { exact: true }).waitFor()
      await page.getByText('7-day control', { exact: true }).waitFor()
      assert.equal(await page.getByRole('button', { name: 'Use steered' }).count(), 0)
    }
    if (title === 'Explorer') {
      await page.getByRole('button', { name: 'Block lane' }).first().click()
      await page.getByText('Destination disconnected', { exact: true }).waitFor()
      await page.getByRole('button', { name: /Reopen LN-/ }).click()
      await page.getByRole('button', { name: 'Block lane' }).first().waitFor()
    }
    console.log('Loaded', title)
  }
  await nav('Network')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.picks select').first().selectOption('18')
  await page.getByRole('group', { name: /India supply map/ }).waitFor()
  await page.waitForFunction(() => new URL(location.href).searchParams.get('state') === '18')
  await page.screenshot({ path: '../infra/build/national-phone.png' })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true)
  await page.getByRole('button', { name: 'Workspace menu' }).click()
  await nav('Allocation')
  await work.getByText('Compare district', { exact: true }).waitFor()
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
