import {test} from 'node:test'
import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
for (const file of ['src/views/admin/AdminSemesterPlannerView.vue','src/views/admin/AdminOperationsView.vue']) {
  test(`${file} has a parseable JavaScript setup script`,()=>{
    const vue=readFileSync(new URL(file,import.meta.url),'utf8')
    const script=vue.match(/<script setup>([\s\S]*?)<\/script>/)?.[1]
    assert.ok(script,'missing setup script')
    const result=spawnSync(process.execPath,['--input-type=module','--check'],{input:script,encoding:'utf8'})
    assert.equal(result.status,0,result.stderr)
  })
}
