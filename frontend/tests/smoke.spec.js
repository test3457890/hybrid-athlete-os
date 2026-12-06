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
