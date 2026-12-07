import { expect } from '@playwright/test'

export async function enableChoices(page, ...labels) {
  await page.getByRole('button', { name: 'privacy center', exact: true }).click()
  for (const label of labels) {
    const choice = page.getByRole('checkbox', { name: new RegExp('^' + label) })
    await expect(choice).toBeEnabled()
    if (await choice.isChecked()) continue
    const response = page.waitForResponse(result => result.request().method() === 'PUT' &&
      result.url().includes('/api/privacy/'))
    await choice.click()
    expect((await response).status()).toBe(200)
    await expect(choice).toBeChecked()
  }
}
