import { expect, test } from '@playwright/test'
import { enableChoices } from './privacy-helpers.js'

test('choices start off and exercise camera startup makes same-origin requests', async ({ page, context, request, baseURL }) => {
  const login = await request.post('/api/auth/login', {
    data: { username: 'admin', password: process.env.ATHLETE_ADMIN_PASSWORD },
  })
  const token = (await login.json()).access_token
  const invite = await request.post('/api/auth/invites', { headers: { Authorization: 'Bearer ' + token } })
  const username = 'privacy_test_' + Date.now()
  const password = 'test member password 123'
  await request.post('/api/auth/register', {
    data: { username, password, invite_code: (await invite.json()).invite_code },
  })
  const offOrigin = []
  await context.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.origin === new URL(baseURL).origin) await route.continue()
    else {
      offOrigin.push(url.origin)
      await route.abort()
    }
  })
  await page.addInitScript(() => {
    Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
      value: async () => Object.assign(document.createElement('canvas').captureStream(), {}),
    })
  })
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'privacy center', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Optional processing' }).getByRole('checkbox')).toHaveCount(11)
  await expect(page.getByRole('group', { name: 'Optional processing' }).locator('input:checked')).toHaveCount(0)

  await page.getByRole('button', { name: 'nutrition', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Review choices in the Privacy Center' })).toBeVisible()
  await enableChoices(page, 'Nutrition and fueling logs')
  const choice = page.getByRole('checkbox', { name: /^Nutrition and fueling logs/ })
  const change = page.waitForResponse(response => response.request().method() === 'PUT' &&
    response.url().endsWith('/api/privacy/nutrition'))
  await choice.uncheck()
  expect((await change).status()).toBe(200)
  await expect(choice).not.toBeChecked()

  await page.getByRole('button', { name: 'form lab', exact: true }).click()
  const poseRequest = page.waitForRequest(req => new URL(req.url()).pathname.startsWith('/pose/'))
  await page.getByRole('button', { name: 'Start live camera' }).click()
  expect(new URL((await poseRequest).url()).origin).toBe(new URL(baseURL).origin)
  await expect(page.getByText(/Camera or pose model unavailable/)).toBeVisible()
  expect(offOrigin).toEqual([])
})
