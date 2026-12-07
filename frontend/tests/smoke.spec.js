import { test, expect } from '@playwright/test'
import { enableChoices } from './privacy-helpers.js'

test('Free plan exposes live Form Lab but gates uploaded video and checkout', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, admin.' })).toBeVisible()
  await page.getByRole('button', { name: 'form lab', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Start live camera' })).toBeVisible()
  await expect(page.locator('.upload-control input')).toBeDisabled()
  await page.getByRole('button', { name: 'plans', exact: true }).click()
  await expect(page.getByText('Current plan: free')).toBeVisible()
  await expect(page.getByText('Subscriptions are coming soon.')).toBeVisible()
})

test('signed-in user can download their coach export from settings', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'settings', exact: true }).click()
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download coach JSONL' }).click()
  const downloaded = await pending
  expect(downloaded.suggestedFilename()).toBe('athlete-coach.jsonl')
})

test('sign in, log a workout, and reject an unverified meal', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, admin.' })).toBeVisible()

  await page.getByRole('button', { name: 'upper', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Active workout' })).toBeVisible()
  await expect(page.getByLabel('Exercise', { exact: true })).toHaveValue(/\d+/)
  await page.getByRole('button', { name: 'Log set' }).click()
  await expect(page.getByText('Set saved. Rest timer started.')).toBeVisible()
  await page.getByRole('button', { name: 'Complete workout' }).click()
  await expect(page.getByText('Ups and downs')).toBeVisible()

  await enableChoices(page, 'Nutrition and fueling logs', 'Food photo processing')
  await page.getByRole('button', { name: 'nutrition', exact: true }).click()
  await page.getByLabel('Meal name').fill('Test meal')
  await page.getByLabel('Full ingredients').fill(process.env.ATHLETE_ADMIN_ALLERGENS.split(',')[0])
  await page.getByLabel('Calories from label').fill('300')
  await page.getByLabel(/I checked the full ingredient label/).check()
  await page.getByRole('button', { name: 'Save meal' }).click()
  await expect(page.getByRole('alert')).toContainText('Blocked allergens')
})

test('encrypted offline queue keeps a rejected meal and syncs the next check-in', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, admin.' })).toBeVisible()
  await enableChoices(page, 'Nutrition and fueling logs', 'Readiness check-ins')
  const form = page.getByRole('region', { name: 'Offline entries' }).locator('form')
  await form.getByLabel('Private offline passphrase').fill('private offline testing phrase')
  await form.getByLabel('Store this entry encrypted on this device').check()
  await form.getByLabel('Entry type').selectOption('food')
  await form.getByLabel('Meal name').fill('Meal that needs checking')
  await form.getByLabel('Full ingredients').fill(process.env.ATHLETE_ADMIN_ALLERGENS.split(',')[0])
  await form.getByLabel('Calories from label').fill('300')
  await form.getByLabel(/I checked the full ingredient label/).check()
  await form.getByRole('button', { name: 'Save encrypted entry' }).click()
  await expect(page.getByRole('status')).toContainText('Encrypted entry saved')

  await form.getByLabel('Entry type').selectOption('checkin')
  await form.getByLabel('Energy (1–10)').fill('7')
  await form.getByLabel('Store this entry encrypted on this device').check()
  await form.getByRole('button', { name: 'Save encrypted entry' }).click()
  await expect(page.getByRole('status')).toContainText('Encrypted entry saved')
  const stored = await page.evaluate(() => new Promise((resolve, reject) => {
    const request = indexedDB.open('athlete-offline-v1')
    request.onsuccess = () => {
      const db = request.result
      const rows = db.transaction('checkins').objectStore('checkins').getAll()
      rows.onsuccess = () => { db.close(); resolve(rows.result) }
      rows.onerror = () => reject(rows.error)
    }
    request.onerror = () => reject(request.error)
  }))
  expect(stored).toHaveLength(2)
  expect(JSON.stringify(stored)).not.toContain('Meal that needs checking')
  expect(JSON.stringify(stored)).not.toContain('energy_1_to_10')
  await page.getByRole('button', { name: 'Unlock and sync queued entries' }).click()
  await expect(page.getByRole('status')).toContainText('Synced 1 entry/entries. 1 rejected')
  await page.getByRole('button', { name: 'readiness', exact: true }).click()
  await expect(page.getByText(/Energy 7\/10/)).toBeVisible()
})

test('photo estimate requires a reviewed allergen-safe label before logging', async ({ page }) => {
  await page.route('**/api/nutrition/photo-scan', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ items: ['Unverified meal'], estimated: {
      calories_min: 600, calories_max: 900, fluid_ml: 300, protein_g: 20, carbs_g: 60, fat_g: 20,
    }, allergen_flag: true, requires_label_check: true }),
  }))
  await page.goto('/')
  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await enableChoices(page, 'Nutrition and fueling logs', 'Food photo processing')
  await page.getByRole('button', { name: 'nutrition', exact: true }).click()
  await page.locator('input[type=file][accept="image/png,image/jpeg"]').setInputFiles({
    name: 'food.png', mimeType: 'image/png', buffer: Buffer.from('89504e470d0a1a0a' + '00'.repeat(20), 'hex'),
  })
  await expect(page.getByText('Estimated calories: 600–900.')).toBeVisible()
  await page.getByLabel('Reviewed meal name').fill('Reviewed snack')
  await page.getByLabel('Full verified ingredients').fill(process.env.ATHLETE_ADMIN_ALLERGENS.split(',')[0])
  await page.getByLabel('Verified calories').fill('220')
  await page.getByLabel(/I checked the full ingredient label/).last().check()
  await page.getByRole('button', { name: 'Save reviewed meal' }).click()
  await expect(page.getByRole('alert')).toContainText('Blocked allergens')
  await page.getByLabel('Full verified ingredients').fill('white rice')
  await page.getByRole('button', { name: 'Save reviewed meal' }).click()
  await expect(page.getByText(/Reviewed snack · 220 kcal/)).toBeVisible()
})
