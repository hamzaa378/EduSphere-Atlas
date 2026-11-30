<script setup>
import { onMounted, onBeforeUnmount, ref, watch, nextTick, useId } from 'vue'
const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: 'Confirm action' },
  message: { type: String, default: 'Are you sure?' },
  confirmLabel: { type: String, default: 'Confirm' },
  cancelLabel: { type: String, default: 'Cancel' },
  tone: { type: String, default: 'primary' },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'cancel'])
const dialog=ref(null), cancelButton=ref(null), busyTarget=ref(null)
const titleId=useId(), messageId=useId()
function syncDialog(){
  const el=dialog.value
  if(!el)return
  if(props.open&&!el.open){
    el.showModal() // native modal: background inert, focus contained, restoration on close
    if(props.busy)busyTarget.value?.focus()
    else cancelButton.value?.focus()
  }else if(!props.open&&el.open)el.close()
}
function cancel(){if(!props.busy)emit('cancel')}
function backdrop(event){
  if(event.target!==dialog.value)return
  const r=dialog.value.getBoundingClientRect()
  if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)cancel()
}
onMounted(syncDialog)
watch(()=>props.open,syncDialog,{flush:'post'})
watch(()=>props.busy,async busy=>{
  await nextTick()
  if(props.open&&dialog.value?.open){if(busy&&props.busy)busyTarget.value?.focus();else if(!props.busy&&document.activeElement===busyTarget.value)cancelButton.value?.focus()}
})
onBeforeUnmount(()=>{if(dialog.value?.open)dialog.value.close()})
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" class="dialog-card atlas-native-dialog" :aria-labelledby="titleId" :aria-describedby="messageId" :aria-busy="busy" @cancel.prevent="cancel" @click="backdrop">
      <div class="dialog-icon" :class="`dialog-${tone}`" aria-hidden="true">!</div>
      <h3 :id="titleId" ref="busyTarget" tabindex="-1">{{ title }}</h3>
      <p :id="messageId">{{ message }}</p>
      <div class="dialog-actions">
        <button ref="cancelButton" type="button" class="btn btn-soft" :disabled="busy" @click="cancel">{{ cancelLabel }}</button>
        <button type="button" :class="['btn', tone === 'danger' ? 'btn-danger' : 'btn-primary']" :disabled="busy" @click="emit('confirm')">
          {{ busy ? 'Working…' : confirmLabel }}
        </button>
      </div>
    </dialog>
  </Teleport>
</template>
