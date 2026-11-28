// Literal code-editor operations only. No regex, execution, or compiler mutations.
export const MAX_CODE_CHARS=40000
export function countLiteralMatches(source,query,{caseSensitive=false}={}){
 const text=String(source??''),needle=String(query??'')
 if(!needle||needle.length>100||text.length>MAX_CODE_CHARS)return 0
 const hay=caseSensitive?text:text.toLowerCase(),q=caseSensitive?needle:needle.toLowerCase()
 let n=0,pos=0
 while((pos=hay.indexOf(q,pos))!==-1&&n<500){n++;pos+=q.length}
 return n
}
export function replaceLiteral(source,query,replacement,{all=false,caseSensitive=false,start=0,end=0}={}){
 const text=String(source??''),needle=String(query??''),next=String(replacement??'')
 if(!needle||needle.length>100||next.length>1000||text.length>MAX_CODE_CHARS)throw Error('Invalid or oversized find/replace input.')
 const hay=caseSensitive?text:text.toLowerCase(),q=caseSensitive?needle:needle.toLowerCase()
 const a=Math.max(0,Math.min(text.length,Number(start)||0)),b=Math.max(a,Math.min(text.length,Number(end)||0))
 const occurrences=[]
 if(!all&&b-a===needle.length&&hay.slice(a,b)===q)occurrences.push(a)
 else if(!all){let at=hay.indexOf(q,b);if(at<0)at=hay.indexOf(q,0);if(at>=0)occurrences.push(at)}
 else{for(let at=0;at<hay.length;){at=hay.indexOf(q,at);if(at<0)break;occurrences.push(at);at+=q.length;if(occurrences.length>500)throw Error('More than 500 replacements: narrow your search first.')}}
 let result=text
 for(let i=occurrences.length-1;i>=0;i--){const at=occurrences[i];result=result.slice(0,at)+next+result.slice(at+needle.length)}
 if(result.length>MAX_CODE_CHARS)throw Error('Replacement would exceed the 40,000-character editor limit.')
 return {text:result,count:occurrences.length,caret:occurrences.length?occurrences[0]+next.length:a}
}
export function lineOffset(text,line,column=1){
 const rows=String(text??'').split('\n')
 const target=Number(line),col=Number(column)
 if(!Number.isSafeInteger(target)||target<1||target>rows.length)throw Error(`Choose a line between 1 and ${rows.length}.`)
 if(!Number.isSafeInteger(col)||col<1)throw Error('Column must be a positive integer.')
 let offset=0;for(let i=0;i<target-1;i++)offset+=rows[i].length+1
 return offset+Math.min(rows[target-1].length,col-1)
}
