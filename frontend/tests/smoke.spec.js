import { test, expect } from '@playwright/test'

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
