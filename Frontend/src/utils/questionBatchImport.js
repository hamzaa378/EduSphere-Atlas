/** Import up to 50 new questions. Never treat downloaded inventory as an answer key. */
export const MCQ_IMPORT_HEADERS = ['question_text','topic','option_a','option_b','option_c','option_d','correct_option']

export function parseQuotedCsv(text) {
  if (typeof text !== 'string' || text.length > 250_000) throw new Error('CSV must be under 250 KB.')
  const rows = [], row = []
  let field = '', quoted = false
  const src = text.replace(/^\uFEFF/, '')
  for (let i = 0; i < src.length; i++) {
    const c = src[i]
    if (c === '"') {
      if (quoted && src[i+1] === '"') {field += '"'; i++}
      else if (quoted) quoted = false
      else if (!field.length) quoted = true
      else throw new Error(`Unexpected quote at character ${i+1}.`)
    } else if (quoted) field += c
    else if (c === ',') {row.push(field); field = ''}
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && src[i+1] === '\n') i++
      row.push(field); field = ''
      if (row.some(x => x.trim())) rows.push([...row])
      row.length = 0
    } else field += c
  }
  if (quoted) throw new Error('CSV contains an unclosed quoted field.')
  if (row.length || field) {row.push(field);if (row.some(x=>x.trim())) rows.push([...row])}
  if (!rows.length) throw new Error('CSV is empty.')
  return rows
}

export function parseQuestionImport(filename, content, {allowInvalidRows=false}={}) {
  if (typeof content !== 'string' || content.length > 250_000) throw new Error('Question file must be under 250 KB.')
  let questions
  if (/\.json$/i.test(filename)) {
    const data = JSON.parse(content.replace(/^\uFEFF/, ''))
    questions = Array.isArray(data) ? data : data?.questions
    if (!Array.isArray(questions)) throw new Error('JSON must be an array or contain a questions array.')
  } else if (/\.csv$/i.test(filename)) {
    const rows = parseQuotedCsv(content)
    const keys = rows.shift().map(x=>x.trim().toLowerCase())
    const optionKeys=keys.filter(k=>/^option_[a-l]$/.test(k)).sort()
    if (new Set(keys).size!==keys.length || !keys.includes('question_text') || !keys.includes('correct_option')) throw new Error('CSV headers need question_text and correct_option; topic and option_a through option_l are optional.')
    questions = rows.map((row, i) => {
      try {
      if (row.length !== keys.length) throw new Error(`CSV row ${i+2} has an incorrect number of columns.`)
      const entry = Object.fromEntries(keys.map((key, n) => [key, row[n].trim()]))
      const answer=entry.correct_option.toUpperCase()
      if (['TRUE','FALSE','YES','NO'].includes(answer) && !optionKeys.some(k=>entry[k])) return {question_type:'TRUE_FALSE',question_text:entry.question_text,topic:entry.topic||'',true_false_correct:['TRUE','YES'].includes(answer)?'YES':'NO'}
      const letters=answer.split(/[\s,;|]+/).filter(Boolean)
      const available=optionKeys.filter(k=>entry[k])
      if (!letters.length || new Set(letters).size!==letters.length || letters.some(l=>!available.includes('option_'+l.toLowerCase()))) throw new Error(`CSV row ${i+2}: correct_option must identify populated options (A, B or A;C).`)
      return {question_type:letters.length>1?'MCQ_MULTI':'MCQ_SINGLE',question_text:entry.question_text,topic:entry.topic||'',options:available.map(k=>({text:entry[k],correct:letters.includes(k.slice(-1).toUpperCase())}))}
      }catch(e){if(!allowInvalidRows)throw e;return {question_text:row[keys.indexOf('question_text')]||'',import_row_error:e.message}}
    })
  } else throw new Error('Use a .csv (objective) or .json (static questions) file.')
  if (questions.length < 1 || questions.length > 50) throw new Error('Import 1–50 questions per file.')
  return {questions}
}

export function exampleQuestionImport() {
  return JSON.stringify({questions:[
    {question_type:'MCQ_SINGLE',question_text:'Which data structure is FIFO?',topic:'Data structures',options:[
      {text:'Stack',correct:false},{text:'Queue',correct:true},{text:'Tree',correct:false},{text:'Set',correct:false}]},
    {question_type:'MCQ_MULTI',question_text:'Select both even numbers.',options:[{text:'2',correct:true},{text:'3',correct:false},{text:'4',correct:true}]},
    {question_type:'TRUE_FALSE',question_text:'An empty set has no members.',true_false_correct:'YES'},
    {question_type:'NUMERICAL',question_text:'What is the value of pi to two decimals?',numeric_rule:{expected_value:'3.14',tolerance:'0.01'}},
    {question_type:'ORDERING',question_text:'Order the numbers from smallest to largest.',ordered_items:['1','2','3']},
    {question_type:'MATCHING',question_text:'Match each term with its definition.',pairs:[{left:'RAM',right:'Volatile memory'},{left:'SSD',right:'Persistent storage'}]},
    {question_type:'SHORT_TEXT',question_text:'What does CPU stand for?',keywords:['central processing unit']},
    {question_type:'FILL_BLANK',question_text:'Fill the two blanks: 1, __, __, 4.',keywords:['2','3']},
    {question_type:'LONG_TEXT',question_text:'Explain normalization in your own words.'},
    {question_type:'CODING',question_text:'Print the value of the integer provided on standard input.',topic:'Input output',
      coding_config:{languages:['python'],tests:[{input:'4',expected_output:'4',weight:1,hidden:false},{input:'10',expected_output:'10',weight:1,hidden:true}]}}
  ]},null,2)
}

/** Ready-to-edit template for four-choice MCQ spreadsheets. */
export function exampleQuestionCsv() {
  return [MCQ_IMPORT_HEADERS.join(','),
    '"Which data structure is FIFO?","Data structures","Stack","Queue","Tree","Set","B"',
    '"What is 2 + 2?","Arithmetic","3","5","4","6","C"'].join('\r\n')+'\r\n'
}
