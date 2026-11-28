// Phase 18: offline fallback ONLY. Never store API, tokens, grades, course pages,
// assessments, or other authenticated data in the Service Worker cache.
const CACHE_NAME='edusphere-public-offline-v1'
const OFFLINE='/offline.html'
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache=>cache.add(OFFLINE)))
  self.skipWaiting()
})
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key!==CACHE_NAME).map(key=>caches.delete(key)))))
  self.clients.claim()
})
self.addEventListener('fetch', event => {
  const request=event.request
  if(request.mode!=='navigate'||request.method!=='GET')return
  const url=new URL(request.url)
  if(url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return
  event.respondWith(fetch(request).catch(()=>caches.match(OFFLINE)))
})
