// Optional native fullscreen with a CSS viewport fallback. Never locks the browser.
// A user gesture is required for the browser Fullscreen API; do not auto-enter it.
import { onMounted, onUnmounted, ref } from 'vue'

export function useWorkspaceFullscreen() {
  const target = ref(null)
  const active = ref(false)
  let nativeOwned = false
  function syncNative() {
    const own = Boolean(target.value && document.fullscreenElement === target.value)
    if (nativeOwned && !own) active.value = false
    nativeOwned = own
    if (own) active.value = true
  }
  function escapeFallback(event) {
    if (event.key === 'Escape' && active.value && document.fullscreenElement !== target.value) {
      active.value = false
    }
  }
  async function toggle() {
    if (active.value) {
      active.value = false
      if (document.fullscreenElement === target.value && document.exitFullscreen) {
        try { await document.exitFullscreen() } catch { /* CSS mode has already closed */ }
      }
      return
    }
    // CSS fallback is useful when the browser refuses native fullscreen.
    active.value = true
    if (typeof target.value?.requestFullscreen === 'function') {
      try {
        await target.value.requestFullscreen()
        nativeOwned = document.fullscreenElement === target.value
      } catch { /* Full-window workspace remains usable without native fullscreen */ }
    }
  }
  onMounted(() => {
    document.addEventListener('fullscreenchange', syncNative)
    document.addEventListener('keydown', escapeFallback)
  })
  onUnmounted(() => {
    document.removeEventListener('fullscreenchange', syncNative)
    document.removeEventListener('keydown', escapeFallback)
    if (document.fullscreenElement === target.value && document.exitFullscreen) {
      void document.exitFullscreen().catch(() => {})
    }
  })
  return { fullscreenTarget: target, fullscreenActive: active, toggleFullscreen: toggle }
}
