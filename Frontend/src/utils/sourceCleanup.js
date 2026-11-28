// Conservative whitespace cleanup, not a language-aware formatter.
// Never changes indentation depth, line content, quote spacing or semantics.
export function stripTrailingWhitespace(source){
  if(typeof source!=='string'||source.length>40000)throw new Error('Unsupported source size')
  return source.replace(/\r\n?/g,'\n').split('\n').map(line=>line.replace(/[\t ]+$/g,'')).join('\n')
}
