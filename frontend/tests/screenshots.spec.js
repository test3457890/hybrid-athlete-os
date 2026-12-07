import { test, expect } from '@playwright/test'
import { enableChoices } from './privacy-helpers.js'

const destination = '../docs/screenshots'
async function showWorkspace(page) {
  await page.locator('nav[aria-label="Workspace sections"]').evaluate(element => {
    window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - 160)
  })
}

test('capture public demo screenshots from the running app', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Train with/ })).toBeVisible()
  await page.screenshot({ path: `${destination}/welcome.png`, animations: 'disabled' })

  await page.getByLabel('Username', { exact: true }).fill('admin')
  await page.getByLabel('Password', { exact: true }).fill(process.env.ATHLETE_ADMIN_PASSWORD)
  await page.locator('form').first().getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, admin.' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Exercise library & demonstrations' })).toBeVisible()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/training.png`, animations: 'disabled' })

  await page.getByRole('button', { name: 'form lab', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'See your movement.' })).toBeVisible()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/form-lab.png`, animations: 'disabled' })

  await page.getByRole('button', { name: 'plans', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Train on your terms.' })).toBeVisible()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/plans.png`, animations: 'disabled' })

  await enableChoices(page, 'Nutrition and fueling logs', 'Readiness check-ins')
  await page.getByRole('button', { name: 'nutrition', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Food log' })).toBeVisible()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/nutrition.png`, animations: 'disabled' })

  await page.getByRole('button', { name: 'readiness', exact: true }).click()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/readiness.png`, animations: 'disabled' })

  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'training', exact: true }).click()
  await showWorkspace(page)
  await page.screenshot({ path: `${destination}/mobile-training.png`, animations: 'disabled' })
})
