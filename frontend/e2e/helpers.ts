import { expect } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

export const PASSWORD = 'correct horse battery'
const OUTBOX = join('..', 'dev_outbox', 'e2e')
const ORIGIN = { Origin: 'http://localhost:3010' }
let counter = 0
export const newEmail = () => `e2e.${Date.now()}.${process.pid}.${++counter}@example.com`

export const mailsTo = (to: string) =>
  readdirSync(OUTBOX).map((file) => readFileSync(join(OUTBOX, file), 'utf8').replace(/\r/g, '')).filter((text) => text.includes(`To: ${to}\n`))

/** The worker writes emails to files in development. Returns the path of the link inside the newest match. */
export async function emailLink(to: string, page: string): Promise<string> {
  let link = ''
  await expect.poll(() => {
    for (const file of readdirSync(OUTBOX)) {
      const text = readFileSync(join(OUTBOX, file), 'utf8').replace(/\r/g, '')
      const found = text.includes(`To: ${to}\n`) && text.match(new RegExp(`http://localhost:3010(/${page}#token=\\S+)`))
      if (found) link = found[1]
    }
    return link
  }, { timeout: 20_000 }).not.toBe('')
  return link
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

export async function createUser(request: APIRequestContext, role = 'patient', name = 'Amina Hassan') {
  const email = newEmail()
  const r = await request.post('/api/auth/register', { headers: ORIGIN, data: { email, password: PASSWORD, role, full_name: name } })
  expect(r.status()).toBe(202)
  const token = (await emailLink(email, 'verify-email')).split('token=')[1]
  expect((await request.post('/api/auth/verify-email', { headers: ORIGIN, data: { token } })).ok()).toBeTruthy()
  const login = await request.post('/api/auth/login', { headers: ORIGIN, data: { email, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const auth = { ...ORIGIN, Authorization: `Bearer ${(await login.json()).access_token}` }
  return { email, auth }
}

/** "HH:MM" in Baghdad, a number of minutes from now. */
export const baghdad = (minutes: number) =>
  new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Baghdad', hour: '2-digit', minute: '2-digit' }).format(Date.now() + minutes * 60_000)

export const medicine = (name: string, times: string[], extra = {}) =>
  ({ name, dose: '1 tablet', times, quantity: 30, instructions: 'After food', ...extra })
