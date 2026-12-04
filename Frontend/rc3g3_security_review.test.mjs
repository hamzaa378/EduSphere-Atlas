import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const view=readFileSync(new URL('./src/views/ProfileView.vue',import.meta.url),'utf8')
test('security review is nested under admin diagnostics',()=>{
 const admin=view.indexOf('v-if="auth.state.user?.role===\'ADMIN\'" title="Security diagnostics"')
 const review=view.indexOf('Security review queue'); assert.ok(admin>=0 && review>admin && review<view.indexOf('title="My display preferences"'))
})
test('review exposes status, capacity, bounded history and aggregate-only labels',()=>{
 for(const label of ['security_review.status','security_review.capacity_reached','security_review.truncated','item.peak_count','item.state','Aggregate signals only']) assert.ok(view.includes(label),label)
})
