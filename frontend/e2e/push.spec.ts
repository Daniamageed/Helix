import { expect, test } from '@playwright/test'
import { baghdad, createUser, mailsTo, medicine, signIn } from './helpers'

// A real subscription needs the servers of the browser maker, so the browser's part is made up here: a real key pair
// and an address on the stand-in service. Everything on our side is real.
function madeUpSubscription() {
  const text = (b: ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  const bytes = (s: string) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0)).buffer
  const load = () => {
    const saved = JSON.parse(localStorage.getItem('made-up') ?? 'null') as { endpoint: string; keys: Record<string, string>; server: string } | null
    return saved && ({
      endpoint: saved.endpoint,
      options: { applicationServerKey: bytes(saved.server) },
      toJSON: () => ({ endpoint: saved.endpoint, keys: saved.keys }),
      unsubscribe: () => { localStorage.removeItem('made-up'); return Promise.resolve(true) },
    } as unknown as PushSubscription)
  }
  PushManager.prototype.getSubscription = () => Promise.resolve(load())
  PushManager.prototype.subscribe = async (options) => {
    const pair = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits'])
    const keys = { p256dh: text(await crypto.subtle.exportKey('raw', pair.publicKey)), auth: text(crypto.getRandomValues(new Uint8Array(16)).buffer) }
    localStorage.setItem('made-up', JSON.stringify({ endpoint: `https://fcm.googleapis.com/fcm/send/${crypto.randomUUID()}`, keys, server: options?.applicationServerKey }))
    return load()!
  }
}

test('a new visitor turns notifications on, gets a test message, and signing out ends them', async ({ page, context, request }) => {
  await context.grantPermissions(['notifications'])
  await page.addInitScript(madeUpSubscription)
  const { email, auth } = await createUser(request)
  expect((await request.post('/api/medicines', { headers: auth, data: medicine('Metformin', [baghdad(60)]) })).status()).toBe(201)
  const browsers = async () => (await (await request.get('/api/notifications/settings', { headers: auth })).json()).push_browsers as number

  await signIn(page, email)
  await expect(page.getByRole('heading', { name: 'Get a message when a dose is due' })).toBeVisible()
  await page.getByRole('button', { name: 'Notify me on this device' }).click()
  await expect(page.getByRole('heading', { name: 'Reminders are on' })).toBeVisible()
  await page.getByRole('button', { name: 'Send a test message' }).click()
  await expect(page.getByText('Sent. Look at the notifications of your device.')).toBeVisible()
  const address = await page.evaluate(() => (JSON.parse(localStorage.getItem('made-up')!) as { endpoint: string }).endpoint)
  const received = ((await (await request.get('http://127.0.0.1:8011/_calls')).json()).pushes as { browser: string }[]).filter((p) => address.endsWith(p.browser))
  expect(received).toHaveLength(1)

  await page.goto('/patient/notifications')
  const toggle = page.getByRole('switch', { name: 'Notifications on this device' })
  await expect(toggle).toBeChecked()
  expect(await browsers()).toBe(1)
  await page.goto('/patient')
  await expect(page.getByRole('heading', { name: 'Metformin' }).or(page.getByText('Metformin').first())).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Get a message when a dose is due' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Sign out' }).first().click()
  await expect(page).toHaveURL(/\/login$/)
  expect(await browsers()).toBe(0)
  expect(await page.evaluate(() => localStorage.getItem('made-up'))).toBeNull()
})

test('a new visitor chooses email and gets a test message', async ({ page, request }) => {
  const { email } = await createUser(request)
  await signIn(page, email)
  await page.getByRole('button', { name: 'Remind me by email' }).click()
  await page.getByRole('button', { name: 'Send a test message' }).click()
  await expect(page.getByText('Sent to your email.', { exact: false })).toBeVisible()
  await expect.poll(() => mailsTo(email).filter((m) => m.includes('Healix test message')).length, { timeout: 20_000 }).toBe(1)
})
