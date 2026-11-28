// Deterministic, restricted instructor test-case generation. No eval(), user
// supplied commands, AI output, or imports. Always inspect before saving.
const KINDS = new Set(['sum', 'product', 'maximum'])
export function generateNumericCases({ kind = 'sum', seed = 42, count = 5 } = {}) {
  if (!KINDS.has(kind)) throw new Error('Unsupported arithmetic generator.')
  if (!Number.isInteger(seed) || seed < 0 || seed > 2147483647) throw new Error('Seed must be an integer between 0 and 2147483647.')
  if (!Number.isInteger(count) || count < 1 || count > 20) throw new Error('Generate between 1 and 20 tests.')
  let state = seed >>> 0
  const next = () => { state = (Math.imul(1664525, state) + 1013904223) >>> 0; return state }
  const used = new Set(), tests = []
  let guard = 0
  while (tests.length < count && guard++ < 400) {
    const a = (next() % 201) - 100
    const b = (next() % 201) - 100
    const key = `${a},${b}`
    if (used.has(key)) continue
    used.add(key)
    const expected = kind === 'sum' ? a + b : kind === 'product' ? a * b : Math.max(a,b)
    tests.push({input:`${a} ${b}\n`,expected_output:`${expected}\n`,weight:1,hidden:tests.length !== 0})
  }
  if (tests.length !== count) throw new Error('Could not generate enough distinct cases.')
  return tests
}
