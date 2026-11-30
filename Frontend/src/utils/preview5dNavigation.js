// Keep keyboard traversal inside the visible navigation drawer.
export function drawerTabTarget(controls, active, backwards) {
  if (!controls.length) return null
  const index=controls.indexOf(active)
  if(index<0) return backwards?controls.at(-1):controls[0]
  if(backwards&&index===0)return controls.at(-1)
  if(!backwards&&index===controls.length-1)return controls[0]
  return null
}
export function visibleDrawerControls(root){
  return root?[...root.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex="0"]')].filter(el=>el.tabIndex>=0&&el.getClientRects().length>0):[]
}
