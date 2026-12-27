import { expect, test } from '@playwright/test'
import { baghdad, createUser, medicine, signIn } from './helpers'

interface Sent { to: string; template: { name: string; components: { parameters: { text: string }[] }[] } }

test('verify WhatsApp, then receive one reminder at the dose time', async ({ page, request }) => {
  test.setTimeout(150_000)
  const { email, auth } = await createUser(request)
  const local = `0770${String(Date.now()).slice(-7)}`
  const to = `+964${local.slice(1)}`
  const sent = async () => ((await (await request.get('http://127.0.0.1:8011/_calls')).json()).messages as Sent[]).filter((m) => m.to === to)

  await signIn(page, email)
  await expect(page).toHaveURL(/\/patient$/)
  await page.goto('/patient/notifications')
  await page.getByRole('textbox', { name: 'WhatsApp number' }).fill(local)
  await page.getByLabel('I agree', { exact: false }).check()
  await page.getByRole('button', { name: 'Send code' }).click()
  await expect(page.getByLabel('Code sent to', { exact: false })).toBeVisible()
  const code = (await sent())[0].template.components[0].parameters[0].text
  await page.getByLabel('Code sent to', { exact: false }).fill(code)
  await page.getByRole('button', { name: 'Verify number' }).click()
  await expect(page.getByRole('button', { name: 'Remove number' })).toBeVisible()

  await request.post('/api/medicines', { headers: auth, data: medicine('Aspirin', [baghdad(1)]) })
  await expect.poll(async () => (await sent()).length, { timeout: 90_000, intervals: [1000] }).toBe(2)
  const reminder = (await sent())[1].template
  expect(reminder.name).toBe('medication_reminder')
  expect(reminder.components[0].parameters[0].text).toContain('Aspirin')
  await expect(async () => {
    await page.reload()
    await expect(page.getByText('Delivered')).toBeVisible({ timeout: 2000 })
  }).toPass({ timeout: 15_000 })
  await expect(page.getByText('Time for Aspirin')).toBeVisible()
  expect((await sent()).length).toBe(2)
})
