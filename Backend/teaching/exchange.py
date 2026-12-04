"""Deliberately narrow, offline teaching exchange. No remote fetching or live publication."""
import io
import re
import html
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from core.exceptions import ValidationError, BusinessRuleError
from quiz.bulk_import import normalize_import
from learning.blueprints import validate_blueprint

QTI='http://www.imsglobal.org/xsd/imsqti_v2p1'
CC='http://www.imsglobal.org/xsd/imscv1p3/imscp_v1p1'
MATCH='http://www.imsglobal.org/question/qti_v2p1/rptemplates/match_correct'
IDENT=re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,79}')

def tag(ns,name):return f'{{{ns}}}{name}'
def child(parent,ns,name,text=None,**attrs):
    node=ET.SubElement(parent,tag(ns,name),attrs);node.text=text;return node

def xml_bytes(root):
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def qti_export(question):
    q=normalize_import({'questions':[question]})[0]
    if q['question_type'] not in ('MCQ_SINGLE','TRUE_FALSE'):
        raise ValidationError('QTI subset supports single-choice and true/false only.')
    opts=q.get('options') or [{'text':'True','correct':q['true_false_correct']=='YES'},{'text':'False','correct':q['true_false_correct']=='NO'}]
    root=ET.Element(tag(QTI,'assessmentItem'),{'identifier':'atlas_item','title':'Atlas question','adaptive':'false','timeDependent':'false'})
    dec=child(root,QTI,'responseDeclaration',identifier='RESPONSE',cardinality='single',baseType='identifier')
    correct=child(dec,QTI,'correctResponse')
    child(correct,QTI,'value',next('C'+str(i+1) for i,o in enumerate(opts) if o['correct']))
    child(root,QTI,'outcomeDeclaration',identifier='SCORE',cardinality='single',baseType='float')
    body=child(root,QTI,'itemBody');interaction=child(body,QTI,'choiceInteraction',responseIdentifier='RESPONSE',shuffle='false',maxChoices='1')
    child(interaction,QTI,'prompt',q['question_text'])
    for i,o in enumerate(opts):child(interaction,QTI,'simpleChoice',o['text'],identifier='C'+str(i+1))
    child(root,QTI,'responseProcessing',template=MATCH)
    result=xml_bytes(root).decode('utf8');parse_xml(result)
    return result

def parse_xml(raw,*,max_bytes=100000,max_nodes=100):
    if not isinstance(raw,str):raise ValidationError('UTF-8 XML text required.')
    try:
        if not 1<=len(raw.encode('utf8'))<=max_bytes or '<!' in raw or '\x00' in raw or re.search(r'<\?(?!xml\s)',raw,re.I):raise ValueError()
        if re.search(r'<\?xml[^>]*encoding\s*=\s*[\"\'](?!utf-8[\"\'])',raw,re.I):raise ValueError()
        root=ET.fromstring(raw)
        if sum(1 for _ in root.iter())>max_nodes:raise ValueError()
        return root
    except (ValueError,UnicodeError,ET.ParseError):raise ValidationError('Malformed or unsupported XML; DTDs and entities are prohibited.') from None

def qti_import(raw):
    root=parse_xml(raw)
    def exact(node,names):
        if [x.tag for x in node]!=[tag(QTI,n) for n in names]:raise ValidationError('Unsupported QTI structure.')
    def plain(node):
        if len(node) or node.attrib and node.tag!=tag(QTI,'simpleChoice') or node.text is None or not node.text.strip():raise ValidationError('Only nonempty plain-text QTI content supported.')
        return node.text
    if root.tag!=tag(QTI,'assessmentItem') or root.get('adaptive','false')!='false' or root.get('timeDependent','false')!='false' or set(root.attrib)-{'identifier','title','adaptive','timeDependent'}:raise ValidationError('Unsupported QTI item.')
    for n in root.iter():
        if n.tail and n.tail.strip():raise ValidationError('Mixed XML content is unsupported.')
        if len(n) and n.text and n.text.strip():raise ValidationError('Mixed XML content is unsupported.')
    exact(root,['responseDeclaration','outcomeDeclaration','itemBody','responseProcessing'])
    dec,out,body,proc=list(root)
    if dec.attrib!={'identifier':'RESPONSE','cardinality':'single','baseType':'identifier'} or out.attrib!={'identifier':'SCORE','cardinality':'single','baseType':'float'} or len(out) or proc.attrib!={'template':MATCH} or len(proc):raise ValidationError('Only exact-match single-choice scoring supported.')
    exact(dec,['correctResponse']);exact(dec[0],['value']);
    if dec[0].attrib or body.attrib:raise ValidationError('Unsupported XML attributes.')
    correct=plain(dec[0][0]);exact(body,['choiceInteraction']);inter=body[0]
    if inter.attrib!={'responseIdentifier':'RESPONSE','shuffle':'false','maxChoices':'1'} or not 3<=len(inter)<=13 or inter[0].tag!=tag(QTI,'prompt'):raise ValidationError('Unsupported choice interaction.')
    opts=[];ids=set()
    for choice in list(inter)[1:]:
        cid=choice.get('identifier','')
        if choice.tag!=tag(QTI,'simpleChoice') or set(choice.attrib)!={'identifier'} or not IDENT.fullmatch(cid) or cid in ids:raise ValidationError('Invalid choice identifier.')
        ids.add(cid);opts.append({'text':plain(choice),'correct':cid==correct})
    if correct not in ids:raise ValidationError('Correct response does not identify a choice.')
    return {'questions':normalize_import({'questions':[{'question_type':'MCQ_SINGLE','question_text':plain(inter[0]),'options':opts}]}),'draft_only':True,'note':'Private preview; import through the existing question-bank workflow. True/false maps to single choice.'}

def cartridge(blueprint):
    validate_blueprint({'dry_run':True,'blueprint':blueprint})
    root=ET.Element(tag(CC,'manifest'),{'identifier':'atlas_course'})
    md=child(root,CC,'metadata');child(md,CC,'schema','IMS Common Cartridge');child(md,CC,'schemaversion','1.3.0')
    orgs=child(root,CC,'organizations');org=child(orgs,CC,'organization',identifier='atlas_org',structure='rooted-hierarchy');top=child(org,CC,'item',identifier='atlas_root');child(top,CC,'title','Course teaching content')
    res=child(root,CC,'resources');out=io.BytesIO();count=0;size=0
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for i,m in enumerate(blueprint['modules']):
            item=child(top,CC,'item',identifier=f'M{i+1}');child(item,CC,'title',m['title'])
            for j,l in enumerate(m['lessons']):
                count+=1
                if count>200:raise BusinessRuleError('Cartridge subset limit is 200 lessons.')
                rid=f'R{i+1}_{j+1}';href=f'content/{rid}.html';entry=child(item,CC,'item',identifier=f'I{i+1}_{j+1}',identifierref=rid);child(entry,CC,'title',l['title'])
                rr=child(res,CC,'resource',identifier=rid,type='webcontent',href=href);child(rr,CC,'file',href=href)
                data=('<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>'+html.escape(l['title'])+'</title><h1>'+html.escape(l['title'])+'</h1><pre>'+html.escape(l.get('body',''))+'</pre></html>').encode('utf8');size+=len(data)
                if size>1000000:raise BusinessRuleError('Cartridge content exceeds 1 MB.')
                z.writestr(href,data)
        manifest=xml_bytes(root);parse_xml(manifest.decode('utf8'),max_bytes=200000,max_nodes=2000);z.writestr('imsmanifest.xml',manifest)
    return out.getvalue()

def escape_ics(s):
    return str(s).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')

def fold(line):
    result=[];chunk='';limit=75
    for c in line:
        if len((chunk+c).encode('utf8'))>limit:
            result.append(chunk);chunk=' ';limit=75
        chunk+=c
    result.append(chunk);return '\r\n'.join(result)

def calendar(report,now=None):
    events=report['events'];now=now or datetime.now(timezone.utc)
    if report.get('truncated') or len(events)>250:raise BusinessRuleError('Incomplete calendar; select one course.')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//EduSphere Atlas//Academic Calendar//EN','CALSCALE:GREGORIAN'];seen=set()
    for e in events:
        uid=e['id']
        if not isinstance(uid,str) or not re.fullmatch(r'(ASSIGNMENT|QUIZ_OPEN|QUIZ_CLOSE|EXAM):[1-9][0-9]{0,14}',uid) or uid in seen:raise BusinessRuleError('Invalid calendar event.')
        seen.add(uid);dt=datetime.fromisoformat(e['at'])
        if dt.tzinfo is None and not (e['all_day'] and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',e['at'])):raise BusinessRuleError('Calendar timestamp lacks offset.')
        if any(ord(c)<32 and c not in '\r\n\t' for c in str(e['title'])+str(e['course_code'])):raise BusinessRuleError('Invalid calendar text.')
        lines+=['BEGIN:VEVENT','UID:'+uid.replace(':','-')+'@edusphere-atlas','DTSTAMP:'+now.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')]
        if e['all_day']:lines+=['DTSTART;VALUE=DATE:'+dt.strftime('%Y%m%d'),'DTEND;VALUE=DATE:'+(dt+timedelta(days=1)).strftime('%Y%m%d')]
        else:lines+=['DTSTART:'+dt.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')]
        lines+=['SUMMARY:'+escape_ics(str(e['course_code'])+' · '+str(e['title'])),'END:VEVENT']
    return '\r\n'.join(fold(line) for line in lines+['END:VCALENDAR'])+'\r\n'


def cartridge_preview(raw):
    """Import preview of our exact plain-text CC web-content profile. Never extract files."""
    if not isinstance(raw,bytes) or not 1<=len(raw)<=1200000:raise ValidationError('Cartridge ZIP must be at most 1.2 MB.')
    def exact(node,ns,names):
        if [c.tag for c in node]!=[tag(ns,n) for n in names]:raise ValidationError('Unsupported cartridge structure.')
    def only(node,attrs):
        if set(node.attrib)!=set(attrs):raise ValidationError('Unsupported cartridge attributes.')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if not 1<=len(names)<=201 or len(names)!=len(set(names)) or 'imsmanifest.xml' not in names or sum(i.file_size for i in infos)>1200000:raise ValidationError('Invalid cartridge inventory.')
            for i in infos:
                if (i.filename!='imsmanifest.xml' and not re.fullmatch(r'content/R[1-9][0-9]*_[1-9][0-9]*\.html',i.filename)) or i.orig_filename!=i.filename or i.flag_bits&1 or i.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or ((i.external_attr>>16)&0o170000) not in (0,0o100000):raise ValidationError('Unsupported archive entry.')
            manifest=parse_xml(z.read('imsmanifest.xml').decode('utf8'),max_bytes=200000,max_nodes=2000)
            if manifest.tag!=tag(CC,'manifest') or manifest.attrib!={'identifier':'atlas_course'}:raise ValidationError('Only Atlas plain-text CC profile supported.')
            exact(manifest,CC,['metadata','organizations','resources']);md,orgs,res=manifest
            exact(md,CC,['schema','schemaversion'])
            if [n.text for n in md]!=['IMS Common Cartridge','1.3.0']:raise ValidationError('Unsupported cartridge version.')
            exact(orgs,CC,['organization']);org=orgs[0]
            if org.attrib!={'identifier':'atlas_org','structure':'rooted-hierarchy'}:raise ValidationError('Unsupported course organization.')
            exact(org,CC,['item']);top=org[0]
            if top.attrib!={'identifier':'atlas_root'} or not len(top) or top[0].tag!=tag(CC,'title'):raise ValidationError('Unsupported course root.')
            resources={}
            for r in res:
                if r.tag!=tag(CC,'resource') or r.get('type')!='webcontent':raise ValidationError('Only plain web content supported.')
                only(r,('identifier','type','href'));rid=r.get('identifier');href=r.get('href')
                if rid in resources or href!=f'content/{rid}.html' or href not in names:raise ValidationError('Invalid cartridge resource.')
                exact(r,CC,['file']);
                if r[0].attrib!={'href':href} or len(r[0]):raise ValidationError('Invalid cartridge file reference.')
                resources[rid]=href
            modules=[];used=set()
            for i,m in enumerate(list(top)[1:],1):
                if m.tag!=tag(CC,'item') or m.attrib!={'identifier':f'M{i}'} or not len(m) or m[0].tag!=tag(CC,'title') or len(m[0]):raise ValidationError('Unsupported module item.')
                lessons=[]
                for j,l in enumerate(list(m)[1:],1):
                    rid=f'R{i}_{j}'
                    if l.tag!=tag(CC,'item') or l.attrib!={'identifier':f'I{i}_{j}','identifierref':rid} or rid not in resources or rid in used:raise ValidationError('Invalid lesson reference.')
                    exact(l,CC,['title']);lt=l[0].text or '';used.add(rid)
                    # Only the exact inert markup generated by cartridge() is accepted.
                    page=z.read(resources[rid]).decode('utf8');prefix='<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>'+html.escape(lt)+'</title><h1>'+html.escape(lt)+'</h1><pre>';suffix='</pre></html>'
                    if not page.startswith(prefix) or not page.endswith(suffix):raise ValidationError('Unsupported lesson HTML.')
                    escaped=page[len(prefix):-len(suffix)];body=html.unescape(escaped)
                    if html.escape(body)!=escaped:raise ValidationError('Unexpected markup or entity in lesson.')
                    lessons.append({'title':lt,'body':body})
                modules.append({'title':m[0].text or '', 'description':'','outcome_label':'','prerequisite_index':None,'lessons':lessons})
            if used!=set(resources) or set(names)!={'imsmanifest.xml',*resources.values()}:raise ValidationError('Unreferenced cartridge resources.')
            blueprint={'format':'edusphere-learning-blueprint-v1','modules':modules};validate_blueprint({'dry_run':True,'blueprint':blueprint})
            return {'blueprint':blueprint,'draft_only':True,'note':'Plain-text profile only. Prerequisites, schedules, outcome labels, module descriptions, resources and assessments are not exchanged.'}
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,ValueError,NotImplementedError,KeyError,OverflowError):raise ValidationError('Malformed or unsupported cartridge archive.') from None
