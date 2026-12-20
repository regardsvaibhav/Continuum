// Run against the disposable, loopback-only server in infra/test_workspace.py.
import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const url = new URL(process.env.TEST_URL)
assert.ok(['127.0.0.1', 'localhost'].includes(url.hostname), 'Use the local simulation only')
url.searchParams.set('view', 'Planner')
const browser = await chromium.launch({ channel: 'chrome', headless: true })
try {
  const page = await browser.newPage({ viewport: { width: 1430, height: 920 } })
  page.setDefaultTimeout(15000)
  const errors = []
  const questions = []
  const drafts = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (r) => {
    if (r.url().endsWith('/v2/ask')) questions.push(r.postDataJSON())
    if (r.url().endsWith('/v2/draft')) drafts.push(r.postDataJSON())
  })
  await page.goto(url.href)
  const panel = page.getByRole('region', { name: 'Operations agent' })
  const text = (name) => panel.getByText(name, { exact: true })
  const click = (name) => panel.getByRole('button', { name, exact: true }).click()
  const input = panel.getByLabel('Ask the operations agent')
  const snap = (name) => panel.screenshot({ path: '../infra/build/ops-agent-' + name + '.png' })

  await text('Plan relief transfers').waitFor()
  await snap('expanded')
  await click('Plan relief transfers')
  await text('Review proposal').waitFor()
  await panel.getByText(/Plan · .*steps/).click()
  await panel.getByText('Resolve linked objects').click()
  await text('inspect_objects').waitFor()
  assert.match(await panel.locator('.oa-path').first().innerText(), /Facility holds Position/)
  await snap('trace')
  await input.fill('What if shipments are delayed by 7 days? Recommend a plan.')
  await input.press('Enter')
  await text('Set extra delay to 7 days').waitFor()
  assert.equal(questions.length, 2)
  assert.match(questions[1].threadId, /^[0-9a-f]{32}$/)
  assert.equal(questions[1].steer, false)
  await click('Set extra delay to 7 days')
  await text('Set extra delay to 7 days').waitFor({ state: 'hidden' })
  await click('Review proposal')
  await text('Save draft').waitFor()
  assert.equal(drafts.length, 0)
  await click('Cancel')
  assert.equal(drafts.length, 0)
  await click('Review proposal')
  await click('Save draft')
  await text('Draft saved').waitFor()
  assert.equal(drafts.length, 1)
  assert.equal(drafts[0].delay, 7)
  assert.ok(drafts[0].previewId && drafts[0].requestId)
  await click('New thread')
  await click('Forecast demand')
  assert.equal(questions.length, 2)
  await click('Run forecast')
  await text('Local control').waitFor()
  assert.equal(questions[2].steer, true)
  assert.equal(questions[2].note, '')
  assert.equal(questions[2].threadId, undefined)
  await click('New thread')
  await text('Review disruptions across India').waitFor()
  await snap('dock')
  await click('Review disruptions across India')
  await panel.locator('.oa-inspect').first().waitFor()
  assert.equal(await text('Review proposal').count(), 0)
  await click('Expand agent')
  await page.setViewportSize({ width: 390, height: 820 })
  await snap('national-mobile')
  assert.ok(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth))
  await page.goto(url.href)
  await text('Plan relief transfers').waitFor()
  await click('Close agent')
  await panel.waitFor({ state: 'hidden' })
  await page.getByRole('button', { name: 'Toggle operations agent' }).click()
  await panel.waitFor({ state: 'visible' })
  // Emulate a job becoming ready after the real local control response.
  // Keep the status, source and tool-trace UI in sync without using AWS.
  let finished
  await page.route('**/v2/ask', async (route) => {
    const actual = await route.fetch()
    const response = await actual.json()
    finished = { ...response.run, status: 'ready' }
    const { result, ...record } = finished
    response.run = { ...record, status: 'queued' }
    response.answer = 'Chronos-3 forecast ' + record.id.slice(0, 8) + ' is queued for 7 days.'
    response.plan.find((step) => step.agent === 'Forecast').status = 'queued'
    return route.fulfill({ json: response })
  })
  await page.route('**/v2/forecast?id=*', (r) => r.fulfill({ json: finished }))
  await click('Forecast demand')
  await panel.getByLabel('Forecast horizon').selectOption('7')
  await click('Run forecast')
  await text('queued').waitFor()
  await text('ready').waitFor()
  assert.equal(await panel.getByText(/is queued for/).count(), 0)
  await panel.getByText('Forecast ready.', { exact: false }).waitFor()
  assert.deepEqual(errors, [])
  console.log('Passed agent plan, evidence, context, approval, forecast and disruption checks')
} finally {
  await browser.close()
}
