import {test} from 'node:test'
import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {parse, compileTemplate} from '@vue/compiler-sfc'

test('WorkspaceCommunityTab.vue parses and compiles its template',()=>{
  const filename='src/components/workspace/WorkspaceCommunityTab.vue'
  const source=readFileSync(new URL(filename,import.meta.url),'utf8')
  const parsed=parse(source,{filename})
  assert.deepEqual(parsed.errors,[], 'Vue SFC parsing must succeed')
  assert.ok(parsed.descriptor.template,'component template must exist')
  const compiled=compileTemplate({
    source:parsed.descriptor.template.content,
    filename,
    id:'workspace-community-regression'
  })
  assert.deepEqual(compiled.errors,[], 'Vue template compilation must succeed')
})
