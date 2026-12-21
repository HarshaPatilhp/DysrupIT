// Writes Netlify `_redirects` into dist/ after `vite build`.
// If TOI_BACKEND_URL is set in the Netlify build environment, /api/* is proxied to the
// FastAPI backend (same-origin for the browser, so no CORS configuration is needed).
import { writeFileSync, existsSync } from 'node:fs'

const backend = (process.env.TOI_BACKEND_URL || '').trim().replace(/\/+$/, '')
const lines = []

if (backend) {
  if (!/^https?:\/\//i.test(backend)) {
    console.error(`[write-redirects] TOI_BACKEND_URL must start with http:// or https:// (got "${backend}")`)
    process.exit(1)
  }
  lines.push(`/api/*  ${backend}/api/:splat  200`)
  console.log(`[write-redirects] Proxying /api/* -> ${backend}/api/:splat`)
} else {
  console.warn(
    '[write-redirects] TOI_BACKEND_URL is not set. /api requests will 404 unless VITE_API_BASE_URL points at a deployed backend.'
  )
}

// React Router SPA fallback (must come after the API proxy rule)
lines.push('/*  /index.html  200')

if (!existsSync('dist')) {
  console.error('[write-redirects] dist/ not found. Run `vite build` first.')
  process.exit(1)
}
writeFileSync('dist/_redirects', lines.join('\n') + '\n')
console.log('[write-redirects] Wrote dist/_redirects')
