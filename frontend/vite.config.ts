import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import type { Plugin } from 'vite'
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

// Everything is served from our own origin, so production can use a strict policy.
// (Development needs inline scripts for hot reload, so it is added to builds only.)
const contentSecurityPolicy: Plugin = {
  name: 'csp',
  apply: 'build',
  transformIndexHtml: () => [
    {
      tag: 'meta',
      injectTo: 'head-prepend',
      attrs: {
        'http-equiv': 'Content-Security-Policy',
        content:
          "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'",
      },
    },
  ],
}

// While testing, the worker saves emails as files instead of sending them. The dev server (never a build)
// lists the newest ones at /test-inbox, so nobody has to look for the files.
const outbox = process.env.DEV_OUTBOX ?? join(import.meta.dirname, '../dev_outbox')
const settings = join(import.meta.dirname, '../.env')
const realEmail = existsSync(settings) && /^EMAIL_BACKEND\s*=\s*["']?(smtp|brevo|mailjet|gmail_script)/m.test(readFileSync(settings, 'utf8'))
const safe = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

const testInbox: Plugin = {
  name: 'test-inbox',
  apply: 'serve',
  config: () => ({ define: { 'import.meta.env.VITE_TEST_INBOX': JSON.stringify(!realEmail) } }),
  configureServer(server) {
    if (realEmail) return
    server.middlewares.use('/test-inbox', (_req, res) => {
      const files = existsSync(outbox) ? readdirSync(outbox).filter((f) => f.endsWith('.txt')).map((f) => join(outbox, f)) : []
      const mails = files.map((f) => ({ at: statSync(f).mtime, text: readFileSync(f, 'utf8') })).sort((a, b) => +b.at - +a.at).slice(0, 20)
      const body = mails.map(({ at, text }) => {
        const link = text.match(/https?:\/\/\S+/)?.[0] ?? ''
        const field = (name: string) => safe(text.match(new RegExp(`^${name}: (.*)$`, 'm'))?.[1].trim() ?? '')
        return `<article><h2>${field('Subject')}</h2><p>To ${field('To')}<br>${at.toLocaleString('en-GB')}</p><a href="${safe(link)}">Open this link</a></article>`
      }).join('')
      res.setHeader('Content-Type', 'text/html; charset=utf-8')
      res.setHeader('Cache-Control', 'no-store')
      res.end(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Test inbox</title>
<style>body{max-width:560px;margin:40px auto;padding:0 16px;font:16px/1.5 system-ui;background:#F6F8F5;color:#26342C}article{background:#fff;border:1px solid #E0E5E0;border-radius:12px;padding:20px;margin:16px 0}h2{margin:0;font-size:18px}article a{display:inline-block;padding:10px 18px;border-radius:8px;background:#345846;color:#fff;font-weight:600;text-decoration:none}</style>
<h1>Test inbox</h1><p>Newest first. Use the top one. If yours is missing, wait a few seconds and <a href="/test-inbox">refresh</a>.</p>${body || '<p>No emails yet.</p>'}`)
    })
  },
}

const proxy = { '/api': process.env.API_URL ?? 'http://127.0.0.1:8000' }
const port = Number(process.env.PORT ?? 3000)

export default defineConfig({
  plugins: [react(), contentSecurityPolicy, testInbox],
  server: { port, strictPort: true, proxy },
  preview: { port, strictPort: true, proxy },
})
