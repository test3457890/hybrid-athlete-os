import { expect, test } from '@playwright/test'
import { enableChoices } from './privacy-helpers.js'

const modelSource = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task'

async function signInNewMember(page, request) {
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
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: `Welcome, ${username}.` })).toBeVisible()
  return { username, password }
}

test('choices start off and device pose inference stays on the app origin', async ({ page, context, request, baseURL }) => {
  // Download the published model in the test runner, separately from the app's browser traffic.
  test.setTimeout(60000)
  const modelResponse = await request.get(modelSource, { timeout: 20000 })
  expect(modelResponse.ok()).toBeTruthy()
  const model = await modelResponse.body()
  const offOrigin = []
  await context.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.pathname === '/pose/pose_landmarker_lite.task' && url.origin === new URL(baseURL).origin) {
      await route.fulfill({ contentType: 'application/octet-stream', body: model })
    } else if (url.origin === new URL(baseURL).origin) await route.continue()
    else {
      offOrigin.push(url.origin)
      await route.abort()
    }
  })
  await page.addInitScript(() => {
    window.blockedConnections = []
    window.addEventListener('securitypolicyviolation', event => {
      if (event.effectiveDirective === 'connect-src') window.blockedConnections.push(event.blockedURI)
    })
    Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
      value: async () => {
        const canvas = document.createElement('canvas')
        canvas.width = 320
        canvas.height = 240
        const context = canvas.getContext('2d')
        const stream = canvas.captureStream(10)
        window.testCameraTrack = stream.getVideoTracks()[0]
        let x = 0
        const timer = setInterval(() => {
          if (window.testCameraTrack.readyState === 'ended') { clearInterval(timer); return }
          context.fillRect(x++ % 320, 0, 1, 240)
        }, 80)
        return stream
      },
    })
  })
  await signInNewMember(page, request)
  await page.getByRole('button', { name: 'privacy center', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Optional processing' }).getByRole('checkbox')).toHaveCount(11)
  await expect(page.getByRole('group', { name: 'Optional processing' }).locator('input:checked')).toHaveCount(0)

  await page.getByRole('button', { name: 'nutrition', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Review choices in the Privacy Center' })).toBeVisible()
  await enableChoices(page, 'Nutrition and fueling logs')
  const choice = page.getByRole('checkbox', { name: /^Nutrition and fueling logs/ })
  const change = page.waitForResponse(response => response.request().method() === 'PUT' &&
    response.url().endsWith('/api/privacy/nutrition'))
  await choice.click()
  expect((await change).status()).toBe(200)
  await expect(choice).not.toBeChecked()

  await page.getByRole('button', { name: 'form lab', exact: true }).click()
  const poseRequest = page.waitForRequest(req => new URL(req.url()).pathname.startsWith('/pose/'))
  await page.getByRole('button', { name: 'Start live camera' }).click()
  expect(new URL((await poseRequest).url()).origin).toBe(new URL(baseURL).origin)
  await expect(page.getByRole('button', { name: 'Stop & clear' })).toBeVisible({ timeout: 20000 })
  await expect(page.getByText(/Visible frames: \d+ \/ [1-9]\d*/)).toBeVisible()
  await page.getByRole('button', { name: 'Stop & clear' }).click()
  await expect.poll(() => page.evaluate(() => window.testCameraTrack.readyState)).toBe('ended')
  expect(offOrigin).toEqual([])
  await expect.poll(() => page.evaluate(() => window.blockedConnections
    .some(uri => uri.startsWith('https://odml.pa.googleapis.com')))).toBe(true)
})


test('account deletion removes this browser’s queue for the authenticated user', async ({ page, request }) => {
  const { password } = await signInNewMember(page, request)
  const form = page.getByRole('region', { name: 'Offline entries' }).locator('form')
  await form.getByLabel('Private offline passphrase').fill('private offline testing phrase')
  await form.getByLabel('Store this entry encrypted on this device').check()
  await form.getByRole('button', { name: 'Save encrypted entry' }).click()
  await expect(page.getByRole('status')).toContainText('Encrypted entry saved')

  const queueSize = () => page.evaluate(() => new Promise((resolve, reject) => {
    const opening = indexedDB.open('athlete-offline-v1')
    opening.onerror = () => reject(opening.error)
    opening.onsuccess = () => {
      const db = opening.result
      const count = db.transaction('checkins').objectStore('checkins').count()
      count.onerror = () => { db.close(); reject(count.error) }
      count.onsuccess = () => { db.close(); resolve(count.result) }
    }
  }))
  expect(await queueSize()).toBe(1)
  await page.getByRole('button', { name: 'privacy center', exact: true }).click()
  await page.getByLabel('Current password to delete account').fill(password)
  await page.getByLabel('Permanently delete my account and its records').check()
  await page.getByRole('button', { name: 'Delete my account' }).click()
  await expect(page.getByText('Account deleted. Its queued entries on this device were removed.')).toBeVisible()
  expect(await queueSize()).toBe(0)
})
