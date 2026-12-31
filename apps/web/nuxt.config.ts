// Named by the API, in catalog.yaml, so the scan of the sources does not see them.
const catalogIcons = [
  'lucide:bot-message-square', 'lucide:cylinder', 'lucide:mail-open', 'lucide:notebook-pen',
  'lucide:table-2', 'simple-icons:actualbudget', 'simple-icons:adminer', 'simple-icons:directus',
  'simple-icons:freshrss', 'simple-icons:ghost', 'simple-icons:gitea', 'simple-icons:grafana',
  'simple-icons:mariadb', 'simple-icons:meilisearch', 'simple-icons:metabase', 'simple-icons:mongodb',
  'simple-icons:mysql', 'simple-icons:n8n', 'simple-icons:nextcloud', 'simple-icons:postgresql',
  'simple-icons:rabbitmq', 'simple-icons:redis', 'simple-icons:umami', 'simple-icons:uptimekuma',
  'simple-icons:vaultwarden', 'simple-icons:wordpress'
]

export default defineNuxtConfig({
  modules: ['@nuxt/eslint', '@nuxt/ui'],
  // SPA: the API serves the `nuxt generate` output, so there is no Node process in production.
  ssr: false,
  components: [{ path: '~/components', pathPrefix: false }],
  devtools: { enabled: true },
  app: { head: { htmlAttrs: { lang: 'en' }, title: 'AutoDeploy' } },
  css: ['~/assets/css/main.css'],
  ui: { eslint: { rules: { 'no-unknown-classes': 'error', 'no-conflicting-classes': 'error', 'no-palette-colors': 'error' } } },
  compatibilityDate: '2026-06-30',
  nitro: { devProxy: { '/api': { target: 'http://localhost:8000/api', changeOrigin: false } } },
  eslint: { config: { stylistic: { commaDangle: 'never', braceStyle: '1tbs' } } },
  // The panel must work without internet access: system fonts, icons bundled at build time.
  fonts: { providers: { google: false, bunny: false, fontshare: false, fontsource: false } },
  icon: { provider: 'none', clientBundle: { icons: catalogIcons, scan: { globInclude: ['app/**/*.{vue,ts}'] }, sizeLimitKb: 512 } }
})
