// Display-only parsing of bounded, untrusted compiler output. Never evaluate or render as HTML.
const MAX_DIAGNOSTIC_TEXT = 16000
const MAX_DIAGNOSTIC_LINE = 5000
function safeFile(value) {
  const file = String(value || '').replaceAll('\\', '/').split('/').pop()
  return /^[A-Za-z_][A-Za-z0-9_.-]{0,48}\.[A-Za-z0-9]{1,5}$/.test(file) ? file : null
}
function severityOf(type, message) {
  const value = String(type || message || '').toLowerCase()
  return /warning/.test(value) ? 'warning' : /note|info/.test(value) ? 'note' : /traceback/.test(value) ? 'traceback' : 'error'
}
function asDiagnostic(file, line, column, severity, message) {
  const n = Number(line), c = Number(column)
  return {
    file: safeFile(file),
    line: Number.isSafeInteger(n) && n >= 1 && n <= MAX_DIAGNOSTIC_LINE ? n : null,
    column: column != null && Number.isSafeInteger(c) && c >= 1 && c <= 10000 ? c : null,
    severity: severityOf(severity, message),
    message: String(message || '').replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, '').slice(0, 350),
  }
}
export function parseCompilerDiagnostics(stderr, maxItems = 12) {
  const text = String(stderr || '').slice(0, MAX_DIAGNOSTIC_TEXT)
  const rows = []
  const limit = Math.min(20, Math.max(0, Number(maxItems) || 0))
  for (const raw of text.split(/\r?\n/)) {
    if (rows.length >= limit) break
    const row = raw.trim()
    if (!row) continue
    // TypeScript tsc: src/main.ts(4,12): error TS2322: ...
    const ts = row.match(/(?:^|\s)([^\s()]+\.tsx?)\((\d+),(\d+)\):\s*(error|warning)\s*(?:TS\d+:)?\s*(.+)$/i)
    // GCC, Clang, Java, Go, Node, Ruby, PHP: main.cpp:4:7: error: ...
    const gcc = row.match(/(?:^|\s)([^\s:]+\.(?:c|cc|cpp|h|hpp|java|go|rb|php|js|jsx|ts|tsx|py|pl|pm)):(\d+)(?::(\d+))?:\s*(?:(error|warning|note):\s*)?(.+)/i)
    // Python traceback: File "main.py", line 5
    const python = row.match(/^File ["']([^"']+)["'], line (\d+)(?:, in .*)?$/)
    if (ts) rows.push(asDiagnostic(ts[1], ts[2], ts[3], ts[4], ts[5]))
    else if (gcc) rows.push(asDiagnostic(gcc[1], gcc[2], gcc[3], gcc[4], gcc[5]))
    else if (python) rows.push(asDiagnostic(python[1], python[2], null, 'traceback', row))
    else if (/^(?:error|warning|syntaxerror|referenceerror|typeerror|nameerror|indentationerror|taberror|valueerror|exception):/i.test(row)) {
      rows.push(asDiagnostic(null, null, null, row.split(':')[0], row))
    }
  }
  return rows
}
export function outputsMatch(actual, expected) {
  // Deliberately ignore line-ending differences and trailing final newlines only.
  // Do NOT ignore intermediate whitespace: output judges usually care about it.
  const normalize = value => String(value ?? '').replace(/\r\n?/g, '\n').replace(/\n+$/, '')
  return normalize(actual) === normalize(expected)
}
