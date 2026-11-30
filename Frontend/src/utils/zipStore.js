/* Small dependency-free ZIP writer (STORE method; no remote code execution).
   Used only for exporting validated flat source files, not for installing packages. */
const encoder = new TextEncoder()
const table = new Uint32Array(256)
for(let n=0;n<256;n++){
  let c=n
  for(let i=0;i<8;i++)c=(c&1)?(0xedb88320^(c>>>1)):(c>>>1)
  table[n]=c>>>0
}
function crc32(bytes){
  let c=0xffffffff
  for(const b of bytes)c=table[(c^b)&0xff]^(c>>>8)
  return (c^0xffffffff)>>>0
}
function u16(view,position,value){view.setUint16(position,value,true)}
function u32(view,position,value){view.setUint32(position,value,true)}
const fileName=/^[A-Za-z_][A-Za-z0-9_.-]{0,55}\.(?:html|css|scss|js|ts|jsx|tsx|vue|svelte|astro|json|svg|md|py|c|h|cpp|hpp|java|go|rb|php|pl|pm|txt|yaml|yml|xml|sql|graphql|gql|rs|kt|sh|toml)$/
export function createSourceZip(files){
  if(!files||typeof files!=='object'||Array.isArray(files))throw new Error('Invalid source package.')
  const entries=Object.entries(files).sort(([a],[b])=>a.localeCompare(b))
  if(entries.length<1||entries.length>15)throw new Error('Source package file limit exceeded.')
  const seen=new Set(),records=[];let total=0,offset=0
  for(const [name,content] of entries){
    if(!fileName.test(name)||name.includes('..')||seen.has(name.toLowerCase())||typeof content!=='string')throw new Error('Invalid ZIP source name or content.')
    seen.add(name.toLowerCase())
    const nameBytes=encoder.encode(name),body=encoder.encode(content)
    if(body.length>50000)throw new Error('Source file exceeds ZIP export limit.')
    total+=body.length
    if(total>160000)throw new Error('Source package exceeds ZIP export limit.')
    records.push({nameBytes,body,crc:crc32(body),offset})
    offset+=30+nameBytes.length+body.length
  }
  const localSize=offset
  const centralSize=records.reduce((size,r)=>size+46+r.nameBytes.length,0)
  const output=new Uint8Array(localSize+centralSize+22)
  const view=new DataView(output.buffer)
  let position=0
  for(const r of records){
    u32(view,position,0x04034b50);u16(view,position+4,20);u16(view,position+6,0x800)
    u16(view,position+8,0);u16(view,position+10,0);u16(view,position+12,0)
    u32(view,position+14,r.crc);u32(view,position+18,r.body.length);u32(view,position+22,r.body.length)
    u16(view,position+26,r.nameBytes.length);u16(view,position+28,0)
    position+=30;output.set(r.nameBytes,position);position+=r.nameBytes.length
    output.set(r.body,position);position+=r.body.length
  }
  if(position!==localSize)throw new Error('ZIP local directory mismatch.')
  for(const r of records){
    u32(view,position,0x02014b50);u16(view,position+4,20);u16(view,position+6,20)
    u16(view,position+8,0x800);u16(view,position+10,0)
    u16(view,position+12,0);u16(view,position+14,0)
    u32(view,position+16,r.crc);u32(view,position+20,r.body.length);u32(view,position+24,r.body.length)
    u16(view,position+28,r.nameBytes.length);u16(view,position+30,0);u16(view,position+32,0)
    u16(view,position+34,0);u16(view,position+36,0);u32(view,position+38,0)
    u32(view,position+42,r.offset)
    position+=46;output.set(r.nameBytes,position);position+=r.nameBytes.length
  }
  u32(view,position,0x06054b50);u16(view,position+4,0);u16(view,position+6,0)
  u16(view,position+8,records.length);u16(view,position+10,records.length)
  u32(view,position+12,centralSize);u32(view,position+16,localSize);u16(view,position+20,0)
  return output
}
