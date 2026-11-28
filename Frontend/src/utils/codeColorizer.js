/* Deterministic, offline syntax highlighting. Vue interpolates tokens as TEXT;
 * student source is never treated as HTML. Not a full parser or compiler. */
const keywordGroups={
 python:'False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case',
 typescript:'abstract any as async await boolean break case catch class const constructor continue declare default delete do else enum export extends false finally for from function if implements import in infer instanceof interface keyof let module namespace never new null number object of private protected public readonly require return static string super switch symbol this throw true try type typeof undefined unknown var void while yield satisfies',
 javascript:'async await break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while yield',
 c:'auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while _Bool',
 cpp:'alignas auto bool break case catch char class const constexpr continue decltype default delete do double else enum explicit extern false float for friend if inline int long namespace new noexcept nullptr operator override private protected public return short signed sizeof static struct switch template this throw true try typedef typename union unsigned using virtual void volatile while',
 java:'abstract assert boolean break byte case catch char class const continue default do double else enum extends false final finally float for if implements import instanceof int interface long native new null package private protected public return short static strictfp super switch synchronized this throw throws transient true try void volatile while',
 go:'break case chan const continue default defer else fallthrough false for func go goto if import interface map nil package range return select struct switch true type var',
 ruby:'BEGIN END alias and begin break case class def defined do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield',
 php:'abstract and array as break callable case catch class clone const continue declare default do echo else elseif empty endfor endforeach endif endswitch endwhile eval exit extends final finally for foreach function global if implements include instanceof interface isset list namespace new null or print private protected public require return static switch throw trait true try unset use var while xor yield',
 perl:'continue do else elsif for foreach given goto if last local my next no our package redo require return state sub unless until use when while',
}
const keywords=Object.fromEntries(Object.entries(keywordGroups).map(([k,v])=>[k,new Set(v.split(' '))]))
const builtinGroups={
 python:'print input int float str bool len range enumerate zip map filter sum min max abs round sorted reversed list dict set tuple open isinstance issubclass super type object bytes bytearray property classmethod staticmethod id iter next help all any bin hex oct ord chr pow divmod getattr setattr hasattr dir globals locals repr slice __name__ __main__ ValueError TypeError Exception RuntimeError IndexError KeyError NotImplementedError',
 javascript:'console document window Math JSON Array Object String Number Boolean Promise Set Map Date Error RegExp Symbol BigInt parseInt parseFloat isNaN isFinite require process Buffer setTimeout setInterval clearTimeout fetch setState useState useEffect useMemo useCallback React ReactDOM',
 typescript:'console document window Math JSON Array Object String Number Boolean Promise Set Map Date Error RegExp Symbol BigInt parseInt parseFloat isNaN isFinite require process Buffer setTimeout setInterval clearTimeout fetch setState useState useEffect useMemo useCallback React ReactDOM',
 c:'printf scanf puts fgets fprintf sprintf snprintf malloc calloc realloc free strlen strcpy strcmp memcpy memset fopen fclose fread fwrite exit atoi atof',
 cpp:'std cout cin cerr endl string vector map unordered_map set sort begin end push_back size printf scanf',
 java:'System String Integer Double Math Arrays Collections List Map Set HashMap ArrayList Scanner println print printf',
 go:'fmt Println Printf Print Sprintf make append len cap new panic recover close copy delete',
 ruby:'puts print p gets Integer Float Array Hash String raise require attr_reader attr_accessor',
 php:'echo print printf strlen count array_map array_filter isset empty json_encode json_decode explode implode',
 perl:'print say warn die split join map grep scalar length push pop shift unshift'
}
const builtins=Object.fromEntries(Object.entries(builtinGroups).map(([k,v])=>[k,new Set(v.split(' '))]))
const typeGroups={python:'int float str bool list dict set tuple bytes object',javascript:'String Number Boolean Array Object Promise Map Set Date BigInt',typescript:'string number boolean any unknown never void undefined null Array Object Promise Map Set Date BigInt',c:'int long float double char void short size_t FILE',cpp:'int long float double char void short size_t std string vector',java:'int long float double char boolean byte short void String Integer Double',go:'int int64 float32 float64 string bool byte rune error',ruby:'String Integer Float Array Hash',php:'int float string bool array object',perl:'scalar'}
const types=Object.fromEntries(Object.entries(typeGroups).map(([k,v])=>[k,new Set(v.split(' '))]))
const literalKinds=new Set(['True','False','None','true','false','null','undefined','nil','nullptr'])
const jsLike=new Set(['javascript','typescript','java','c','cpp','go','php'])
const hashComments=new Set(['python','ruby','perl','php'])
const jsToken=/(\/\*[\s\S]*?(?:\*\/|$)|\/\/[^\n]*|#[^\n]*|"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|`(?:\\[\s\S]|[^`\\])*`?|\b(?:0x[\da-fA-F]+|0b[01]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b|\b[A-Za-z_$][\w$]*\b|(?:===|!==|=>|==|!=|<=|>=|&&|\|\||\?\.|::|->|\*\*|\+=|-=|\*=|\/=)|[+*/%=!<>?:&|^~-]|[(){}\[\],.;])/g
function push(list,kind,text){if(text)list.push({kind,text})}
function classifyCode(token,language,source,index){
 if(token.startsWith('/*')||(token.startsWith('//')&&jsLike.has(language))||(token.startsWith('#')&&hashComments.has(language)))return 'comment'
 if(token.startsWith('#')&&['c','cpp'].includes(language))return 'directive'
 if(/^['"`]/.test(token))return 'string'
 if(/^(?:\d|0x|0b)/.test(token))return 'number'
 if(literalKinds.has(token))return 'literal'
 if(keywords[language]?.has(token))return 'keyword'
 if(types[language]?.has(token))return 'type'
 if(builtins[language]?.has(token))return 'builtin'
 if(/^[A-Za-z_$]/.test(token)){
  const follows=source.slice(index+token.length).match(/^\s*\(/)
  if(follows)return 'function'
  return 'variable'
 }
 if(/^[(){}\[\],.;]$/.test(token))return 'punctuation'
 return 'operator'
}
export function colorizeCode(code,language){
 const source=String(code??'')
 if(source.length>40000)return [{kind:'plain',text:source}]
 const out=[];let last=0,match
 jsToken.lastIndex=0
 while((match=jsToken.exec(source))!==null){
  const token=match[0]
  // "#" is a code comment only in supported hash-comment languages;
  // C/C++ preprocessor directives receive their own color.
  push(out,'plain',source.slice(last,match.index))
  push(out,classifyCode(token,language,source,match.index),token)
  last=jsToken.lastIndex
 }
 push(out,'plain',source.slice(last))
 return out.length?out:[{kind:'plain',text:' '}]
}
function tokenizeHtmlTag(tag,out){
 const re=/(<\/?|\/?>|\s+|[A-Za-z_:][\w:.-]*|=|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s]+)/g
 let m,seenName=false
 while((m=re.exec(tag))!==null){
  const text=m[0]
  let kind='plain'
  if(/^<\/?$|^\/?>$/.test(text))kind='punctuation'
  else if(/^['"]/.test(text))kind='string'
  else if(text==='=')kind='operator'
  else if(/^[A-Za-z_:]/.test(text)){kind=seenName?'attribute':'tag';seenName=true}
  push(out,kind,text)
 }
}
function colorizeCss(source){
 const out=[]
 // Tokens include color literals, selectors, properties, strings and comments.
 const regex=/(\/\*[\s\S]*?(?:\*\/|$)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|#[\da-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|rem|em|vh|vw|%|s|ms)?\b|[.#:]?[A-Za-z_-][\w-]*|[{}();:,>+~])/g
 let match,last=0,inRules=false
 while((match=regex.exec(source))!==null){
  const item=match[0]
  push(out,'plain',source.slice(last,match.index))
  let kind='plain'
  if(item.startsWith('/*'))kind='comment'
  else if(/^['"]/.test(item))kind='string'
  else if(/^#(?:[\da-fA-F]{3,8})$/.test(item)||/^\d/.test(item))kind='number'
  else if(item==='{'){kind='punctuation';inRules=true}
  else if(item==='}'){kind='punctuation';inRules=false}
  else if(/^[{}();:,>+~]$/.test(item))kind='punctuation'
  else if(inRules && /^\s*:/.test(source.slice(regex.lastIndex)))kind='property'
  else kind='selector'
  push(out,kind,item);last=regex.lastIndex
 }
 push(out,'plain',source.slice(last))
 return out.length?out:[{kind:'plain',text:' '}]
}
function colorizeHtml(source){
 const out=[]
 const re=/(<!--[\s\S]*?(?:-->|$)|<\/?[A-Za-z][^>]*>|<![^>]*>)/g
 let m,last=0,embedded=''
 while((m=re.exec(source))!==null){
  const between=source.slice(last,m.index)
  if(embedded==='css')out.push(...colorizeCss(between))
  else if(embedded==='javascript'||embedded==='typescript')out.push(...colorizeCode(between,embedded))
  else push(out,'plain',between)
  const tag=m[0]
  if(tag.startsWith('<!--'))push(out,'comment',tag)
  else tokenizeHtmlTag(tag,out)
  if(/^<style\b/i.test(tag))embedded='css'
  else if(/^<script\b/i.test(tag))embedded=/\blang\s*=\s*['"]ts['"]/i.test(tag)?'typescript':'javascript'
  else if(/^<\/(style|script)\b/i.test(tag))embedded=''
  last=re.lastIndex
 }
 const rest=source.slice(last)
 if(embedded==='css')out.push(...colorizeCss(rest))
 else if(embedded==='javascript'||embedded==='typescript')out.push(...colorizeCode(rest,embedded))
 else push(out,'plain',rest)
 return out.length?out:[{kind:'plain',text:' '}]
}
function colorizeJson(source){
 const out=[];const re=/("(?:\\.|[^"\\])*"(?=\s*:)|"(?:\\.|[^"\\])*"|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|[{}\[\],:])/g
 let m,last=0
 while((m=re.exec(source))!==null){
  push(out,'plain',source.slice(last,m.index))
  const token=m[0]
  const kind=token.startsWith('"')?( /^\s*:/.test(source.slice(re.lastIndex))?'property':'string'):
    /^[-\d]/.test(token)?'number':/^(true|false|null)$/.test(token)?'literal':'punctuation'
  push(out,kind,token);last=re.lastIndex
 }
 push(out,'plain',source.slice(last))
 return out.length?out:[{kind:'plain',text:' '}]
}
function colorizeJsx(source,language){
 const out=[];const re=/(<\/?[A-Za-z][A-Za-z0-9_.:-]*(?:\s+(?:[^<>"']|"[^"]*"|'[^']*')*)?\s*\/?>)/g
 let m,last=0
 while((m=re.exec(source))!==null){
  if(m.index>last)out.push(...colorizeCode(source.slice(last,m.index),language))
  tokenizeHtmlTag(m[0],out);last=re.lastIndex
 }
 if(last<source.length)out.push(...colorizeCode(source.slice(last),language))
 return out.length?out:[{kind:'plain',text:' '}]
}
export function colorizeWebCode(value,language){
 const source=String(value??'')
 if(source.length>40000)return [{kind:'plain',text:source}]
 if(language==='json')return colorizeJson(source)
 if(['css','scss'].includes(language))return colorizeCss(source)
 if(['html','vue','svelte','astro','svg','xml'].includes(language))return colorizeHtml(source)
 if(['jsx','tsx'].includes(language))return colorizeJsx(source,language==='tsx'?'typescript':'javascript')
 if(['markdown','yaml','sql','graphql','rust','kotlin','shell','toml','python-source'].includes(language))return [{kind:'plain',text:source||' '}]
 return colorizeCode(source,language==='typescript'?'typescript':'javascript')
}
