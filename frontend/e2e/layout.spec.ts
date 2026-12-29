import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { baghdad, createUser, medicine, signIn } from './helpers'

const SIZES = { phone: [375, 812], tablet: [820, 1180], desktop: [1366, 850] } as const
const PAGES = ['', '/medicines', '/history', '/assistant', '/notifications', '/profile', '/account']

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForLoadState('networkidle')
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(wide, `${name} scrolls sideways`).toBeLessThanOrEqual(0)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage: true })
}

test('the privacy page can be opened and left', async ({ page }) => {
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  await page.goto('/')
  await page.locator('footer').getByRole('link', { name: 'Privacy policy' }).click()
  await expect(page).toHaveURL(/\/privacy$/)
  await page.goBack()
  await expect(page.locator('footer').getByRole('link', { name: 'Privacy policy' })).toBeVisible()
  expect(problems).toEqual([])
})

for (const language of ['en', 'ar']) {
  for (const [size, [width, height]] of Object.entries(SIZES)) {
    test(`pages fit: ${size}, ${language}`, async ({ page, request }) => {
      test.setTimeout(120_000) // it opens 11 pages
      const problems: string[] = []
      page.on('pageerror', (e) => problems.push(e.message))
      page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) problems.push(m.text()) })
      await page.setViewportSize({ width, height })
      const { email, auth } = await createUser(request)
      for (const m of [medicine('Metformin', [baghdad(3), baghdad(-120)]), medicine('Amoxicillin and clavulanate potassium', ['08:00', '14:00', '22:00'], { quantity: 4 })]) {
        expect((await request.post('/api/medicines', { headers: auth, data: m })).status()).toBe(201)
      }
      await signIn(page, email)
      await expect(page).toHaveURL(/\/patient$/)
      await page.evaluate((l) => localStorage.setItem('healix-language', l), language)
      for (const path of PAGES) {
        await page.goto(`/patient${path}`)
        await expect(page.locator('h1')).toBeVisible()
        await check(page, `${size}-${language}-patient${path.replace('/', '-')}`)
      }
      await page.context().clearCookies()
      for (const path of ['/', '/login', '/register', '/privacy']) {
        await page.goto(path)
        await expect(page.locator('h1')).toBeVisible()
        await check(page, `${size}-${language}-${path.slice(1) || 'landing'}`)
      }
      await expect(page.locator('html')).toHaveAttribute('dir', language === 'ar' ? 'rtl' : 'ltr')
      expect(problems).toEqual([])
    })
  }
}
