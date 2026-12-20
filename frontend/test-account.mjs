import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'

const browser = await chromium.launch({ channel: 'chrome', headless: true })
const email = 'account-test@example.invalid'
const calls = []
const errors = []
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 830 } })
  page.setDefaultTimeout(9000)
  page.on('pageerror', (e) => errors.push(e.message))
  const url = process.env.TEST_URL
  const config = {
    userPoolId: 'ap-southeast-2_Example',
    clientId: 'exampleclient',
    login: 'https://auth.example.invalid',
    apiUrl: 'https://example.invalid',
  }
  await page.route('**/config.json', (r) => r.fulfill({ json: config }))
  // Registration tests never send a message or persist a test identity.
  await page.route('https://cognito-idp.ap-southeast-2.amazonaws.com/**', async (r) => {
    const req = r.request()
    const action = req.headers()['x-amz-target']?.split('.').pop()
    const body = req.postDataJSON()
    calls.push(action)
    if (action === 'SignUp') {
      assert.equal(body.Username, 'account-test')
      assert.equal(body.Password.length, 8)
      assert.deepEqual(body.UserAttributes, [{ Name: 'email', Value: email }])
      return r.fulfill({
        json: {
          UserConfirmed: false,
          UserSub: 'example',
          CodeDeliveryDetails: { DeliveryMedium: 'EMAIL', Destination: email },
        },
      })
    }
    if (action === 'ConfirmSignUp') return r.fulfill({ json: {} })
    return r.abort()
  })
  await page.goto(url)
  await page.getByRole('button', { name: 'Create account', exact: true }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Sign in with Cognito' }).count(), 0)
  await page.screenshot({ path: '../infra/build/login-screen.png' })
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.getByText('At least 8 characters', { exact: false }).waitFor()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: '../infra/build/register-screen.png', fullPage: true })
  const panel = await page.locator('.accountPanel').boundingBox()
  assert.ok(panel.x >= 0 && panel.width >= 320 && panel.x + panel.width <= 390)
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.locator('[name=username]').fill('account-test')
  await page.locator('[name=email]').fill(email)
  await page.locator('[name=password]').fill('Ab2@xyz')
  await page.locator('[name=confirmPassword]').fill('Ab2@xyz')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  assert.deepEqual(calls, [])
  await page.locator('[name=password]').fill('Ab2@xyzz')
  await page.locator('[name=confirmPassword]').fill('Ab2@xyzz')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.getByLabel('Email verification code').fill('123456')
  await page.getByRole('button', { name: 'Verify email' }).click()
  await page.getByText('Email verified. Sign in with your username and password.', { exact: true }).waitFor()
  await page.getByRole('button', { name: 'Sign in', exact: true }).waitFor()
  assert.equal(await page.locator('[name=username]').inputValue(), 'account-test')
  assert.deepEqual(calls, ['SignUp', 'ConfirmSignUp'])
  assert.deepEqual(errors, [])
  console.log('Passed account UI, email confirmation, 7/8-character boundary and mobile width checks')
} finally {
  await browser.close()
}
