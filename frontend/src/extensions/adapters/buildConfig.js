import path from 'node:path'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { reckonAdapterPlugin } from './vitePlugin.js'
import { hostPackageLoader } from './hostPackages.js'

// All knowledge of the host build stack lives beside the source adapter.
// Dependencies come from the installed CRM frontend, retaining its Vue version.
export async function createBuildConfig({ crmFrontend, appRoot, outDir, base }) {
  const load = hostPackageLoader(crmFrontend)
  const [{ default: vue }, { default: vueJsx }, { default: frappeui, lucideIcons },
    { VitePWA }, { default: tailwindcss }, { default: autoprefixer }] = await Promise.all([
    load('@vitejs/plugin-vue'), load('@vitejs/plugin-vue-jsx'), load('frappe-ui/vite'),
    load('vite-plugin-pwa'), load('tailwindcss'), load('autoprefixer'),
  ])
  if (typeof lucideIcons !== 'function') {
    throw new Error('This CRM build needs an adapter for its older Frappe UI icon plugin.')
  }
  // Only use the icon resolver. The auto-import plugins generate files in the host tree.
  const icons = lucideIcons().flat(Infinity).filter((plugin) => plugin.name === 'frappe-ui-lucide-icons')
  if (icons.length !== 1) throw new Error('Unsupported Frappe UI icon plugin layout')
  // Tailwind's loader handles its extensionless CommonJS/ESM plugin imports.
  const requireCRM = createRequire(path.join(crmFrontend, 'package.json'))
  let leaflet, leafletCss
  try {
    // Leaflet is a declared CRM frontend dependency. Alias it explicitly because
    // Reckon source is outside CRM's node_modules resolution ancestry.
    leaflet = requireCRM.resolve('leaflet')
    leafletCss = requireCRM.resolve('leaflet/dist/leaflet.css')
  } catch {
    throw new Error('CRM frontend dependency leaflet is missing. Run yarn install in apps/crm, then rebuild Reckon CRM.')
  }
  // Two resolvers that belong to the CRM frontend, used rather than copied so this build
  // resolves exactly what CRM's own vite.config.js does:
  // - whatsappUISource: `@whatsapp/ui` is CRM's optional dependency and CRM always builds
  //   its WhatsApp screens; the resolver finds a sibling apps/whatsapp checkout, or clones
  //   and caches the release CRM pins. Duplicating it here would pin a second version.
  // - frameworkUIExportAliases: aliasing `@framework/ui` to a folder bypasses that
  //   package's `exports` map, so its exact subpaths need their own aliases or an import
  //   of `@framework/ui/FormLayout` looks for a file that is not there.
  const [{ whatsappUISource }, { frameworkUIExportAliases }] = await Promise.all([
    import(pathToFileURL(path.join(crmFrontend, 'whatsapp-ui.js')).href),
    import(pathToFileURL(path.join(crmFrontend, 'framework-ui.js')).href),
  ])

  const loadTailwindConfig = requireCRM('tailwindcss/loadConfig')
  const tailwindConfig = loadTailwindConfig(path.join(crmFrontend, 'tailwind.config.js'))
  const content = tailwindConfig.content.map((glob) => path.resolve(crmFrontend, glob).replaceAll('\\', '/'))
  content.push(path.join(appRoot, 'frontend/src/**/*.{vue,js}').replaceAll('\\', '/'))

  return {
    configFile: false,
    root: crmFrontend,
    base,
    publicDir: false,
    plugins: [
      reckonAdapterPlugin(crmFrontend),
      ...frappeui({ lucideIcons: false, frappeProxy: false, buildConfig: false, jinjaBootData: true }),
      ...icons, vue(), vueJsx(),
      VitePWA({
        registerType: 'autoUpdate',
        workbox: {
          maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
          // No authenticated HTML/API data in an offline cache.
          navigateFallback: null,
          globPatterns: ['**/*.{js,css,woff,woff2}'],
          runtimeCaching: [],
        },
        manifest: {
          name: 'Reckon CRM', short_name: 'Reckon CRM', display: 'standalone',
          start_url: '/crm', scope: '/crm', theme_color: '#172824', background_color: '#ffffff',
          icons: [192, 512].map((size) => ({
            src: `/assets/crm/manifest/manifest-icon-${size}.maskable.png`,
            sizes: `${size}x${size}`, type: 'image/png', purpose: 'any maskable',
          })),
        },
      }),
    ],
    resolve: {
      alias: [
        { find: /^leaflet\/dist\/leaflet\.css$/, replacement: leafletCss },
        { find: /^leaflet$/, replacement: leaflet },
        { find: '@', replacement: path.join(crmFrontend, 'src') },
        { find: '@reckon', replacement: path.join(appRoot, 'frontend/src') },
        // ahead of '@framework/ui': the exact subpaths its package.json exports
        ...frameworkUIExportAliases(),
        // point at the package src dir (not index.ts) so subpath imports like
        // `@whatsapp/ui/components/Messages` resolve to a real file
        { find: '@whatsapp/ui', replacement: whatsappUISource() },
        // ahead of '@framework/ui': the island lives outside ui/src (mirrors crm/frontend/vite.config.js)
        { find: '@framework/ui/island', replacement: path.resolve(crmFrontend, '../../frappe/ui/island') },
        { find: '@framework/ui', replacement: path.resolve(crmFrontend, '../../frappe/ui/src') },
      ],
      // CRM's own list, mirrored: @framework/ui and @whatsapp/ui are aliased to folders
      // outside this build root, and a bench build never installs apps/frappe/ui/node_modules,
      // so their direct dependencies have to resolve to the CRM frontend's single copy.
      // reka-ui and the editor packages must not be duplicated either: reka-ui passes state
      // through provide/inject, and two copies of prosemirror-model throw on mention insert.
      dedupe: [
        'vue', 'vue-router', 'frappe-ui', 'reka-ui', '@vueuse/core', 'dompurify',
        'cropperjs', 'leaflet', 'leaflet-draw', 'leaflet.locatecontrol', 'jsbarcode',
        'vuedraggable', '@tiptap/core', '@tiptap/pm', '@tiptap/vue-3',
        'prosemirror-model', 'prosemirror-state', 'prosemirror-view', 'prosemirror-transform',
        '@codemirror/state', '@codemirror/view', '@codemirror/autocomplete',
        '@codemirror/commands', '@codemirror/language', '@codemirror/search',
        'marked', 'lowlight',
      ],
    },
    css: { postcss: { plugins: [tailwindcss({ ...tailwindConfig, content }), autoprefixer()] } },
    build: {
      outDir, emptyOutDir: true, sourcemap: false,
      commonjsOptions: { include: [/tailwind.config.js/, /node_modules/] },
    },
  }
}
