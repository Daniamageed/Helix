// Fails when text passed to t(), directly or through a labels table, has no Arabic translation.
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

const files = readdirSync('src', { recursive: true }).filter((f) => /\.tsx$/.test(f) && !f.includes('i18n')).map((f) => join('src', f))
const known = new Set([...readFileSync('src/ar.ts', 'utf8').matchAll(/^ {2}("(?:[^"\\]|\\.)*"):/gm)].map((m) => JSON.parse(m[1])))
const literal = /'((?:[^'\\\n]|\\.)+)'|"([^"\n]+)"/g
const missing = new Set()
for (const file of files) {
  const source = readFileSync(file, 'utf8')
  const direct = [...source.matchAll(/\bt\(((?:[^()]|\([^()]*\))*)\)/g)].flatMap((m) => [...m[1].matchAll(literal)].map((x) => x[1] ?? x[2]))
  const tables = [...source.matchAll(literal)].map((x) => x[1] ?? x[2]).filter((x) => /^[A-Z{][^<>=/]* /.test(x) && !/console|Could not (show|register)/.test(x))
  for (const text of [...direct.filter((x) => /^[A-Z{]|^every|^of |^running/.test(x)), ...tables]) if (!known.has(text)) missing.add(`${file}: ${text}`)
}
if (missing.size) {
  console.error([...missing].join('\n'))
  process.exit(1)
}
console.log(`All on-screen text is translated (${known.size} entries).`)
