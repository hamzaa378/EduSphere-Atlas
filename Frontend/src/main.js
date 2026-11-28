import { createApp } from 'vue'
import App from './App.vue'
import router from './router/index.js'
import { auth } from './stores/auth.js'
import { toast } from './stores/toast.js'
import { userMessage } from './utils/errors.js'
import './styles/main.css'

window.addEventListener('unhandledrejection', (event) => {
  const reason = event.reason
  if (reason?.kind === 'cancelled') return
  toast.error(userMessage(reason, 'An unexpected frontend error occurred.'))
})

await auth.bootstrap()

createApp(App)
  .use(router)
  .mount('#app')

// Only the non-sensitive offline fallback is cached, never API responses.
// Browsers require HTTPS or localhost for service worker installation.
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // Installability is optional; online LMS continues to operate normally.
    })
  })
}
