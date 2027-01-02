"""Native stdio acceptance using already installed parsers and synthetic inputs.
Only use a disposable prepared profile. No package installation or model calls.
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from live61 import Host, accepted, raw_text, ROOT, PLUGIN

TS_CHECK = r'''
import { API } from 'typescript/sync';
const target=process.argv.at(-1);
const api=new API();
try {
    const program=api.createProgram([target],{noEmit:true,skipLibCheck:true});
    try {
        const syntax=program.getSyntacticDiagnostics();
        const errors=program.getSemanticDiagnostics();
        if (syntax.length || errors.length!==1 || errors[0].code!==2322)
            throw Error('Expected the type mismatch 2322 only');
        console.log(JSON.stringify([typeof Bun==='undefined'?'TS7 Node':'TS7 Bun']));
    } finally {program.dispose();}
} finally {api.close();}
'''

PYTHON = r'''
import ast, csv, importlib, json, sys, tomllib
import xml.etree.ElementTree as xml
from io import StringIO
import sqlglot, yaml, html5lib, h5py
from tree_sitter import Language, Parser
from scipy.io import savemat, whosmat
from jsonschema import Draft202012Validator
from tempfile import TemporaryDirectory
from pathlib import Path

rows = []
def check(label, valid, invalid, test):
    assert test(valid), label
    try:
        assert not test(invalid), label
    except (SyntaxError, ValueError, csv.Error, xml.ParseError, yaml.YAMLError, sqlglot.errors.ParseError):
        pass
    rows.append(label)

def python(text):
    tree=ast.parse(text)
    compile(tree,'input','exec')
    return True

check('Python','raise RuntimeError("never execute")','x = (',python)
check('SQL', 'SELECT 1; SELECT 2','SELECT 1; SELECT * FROM',lambda v:len(sqlglot.parse(v,read='duckdb'))==2)
for key, source in [('c','int main(void){return 0;}'),('cpp','struct X {int v;};'),
                    ('c_sharp','class X {int v;}'),('rust','fn main(){panic!()}'),
                    ('javascript','throw Error("do not run")')]:
    grammar=importlib.import_module('tree_sitter_'+key)
    parser=Parser(Language(grammar.language()))
    check('tree-sitter-'+key,source,source+' {(',lambda v:not parser.parse(v.encode()).root_node.has_error)
check('JSON','{"count":42}','{"count":}',lambda v:bool(json.loads(v)))
check('JSON schema',{'count':42},{'count':'42'},Draft202012Validator(
    {'type':'object','required':['count'],'properties':{'count':{'type':'number'}}}).is_valid)
check('TOML','count = 42','count =',lambda v:bool(tomllib.loads(v)))
check('YAML','---\na: 42\n---\nb: 7','---\na: 42\n---\nb: [',lambda v:len(list(yaml.safe_load_all(v)))==2)
check('XML','<x/>','<x>',lambda v:xml.fromstring(v).tag=='x')
def html(v):
    parser=html5lib.HTMLParser()
    parser.parse(v)
    return not parser.errors
check('HTML','<!doctype html><title>42</title><p>ok</p>','<!doctype html><div></span>',html)
check('CSV','a,b\n1,2\n','a,b\n"1,2\n',lambda v:all(len(r)==2 for r in csv.reader(StringIO(v),strict=True)))
with TemporaryDirectory(dir=Path.cwd()) as d:
    p=Path(d)/'test.mat'
    savemat(p,{'samples':[[1,2],[3,4]]})
    assert whosmat(p)[0][:2]==('samples',(2,2))
    rows.append('MAT v5')
    with h5py.File(p,'w') as f:f.create_dataset('samples',shape=(2,4),dtype='f4')
    with h5py.File(p,'r') as f:assert f['samples'].shape==(2,4)
    rows.append('HDF5 layout')
print(json.dumps(rows))
'''

NODE = r'''
const {parse}=await import('@babel/parser');
const {default:postcss}=await import('postcss');
const {parseAllDocuments}=await import('yaml');
const jsonc=await import('jsonc-parser');
const cases=[];
function check(label,valid,bad,fn){
    if(!fn(valid))throw Error('valid '+label);
    let rejected=false;
    try{ rejected=!fn(bad); }catch(e){rejected=!!e.message}
    if(!rejected)throw Error('invalid '+label);
    cases.push(label);
}
check('JS','throw Error("never run")','const q = ;',s=>!!parse(s,{sourceType:'module'}));
check('JSX','const v=<div/>','const v=<div>',s=>!!parse(s,{plugins:['jsx']}));
check('CSS','a{color:red}','a{color:red',s=>!!postcss.parse(s));
check('YAML Node','a: 42\n---\nb: x','a: 42\n---\nb: [',s=>parseAllDocuments(s).every(d=>!d.errors.length));
check('JSONC','{/*ok*/"a":1}','{"bad":}',s=>{const e=[];jsonc.parse(s,e);return e.length===0});
console.log(JSON.stringify(cases));
'''
BUN = r'''
import {parse} from '@babel/parser';
import prettier from 'prettier';
const cases:string[]=[];
for(const [target,source,plugins] of [
    ['TS','const a: number = 42;',['typescript']],
    ['TSX','const a: unknown = <Panel/>;',['typescript','jsx']]
] as const){
    if(!parse(source,{plugins:[...plugins]}))throw Error(target);
    let fail=false;
    try {parse(source+'const x = ;',{plugins:[...plugins]})} catch {fail=true}
    if(!fail)throw Error(target);
    cases.push(target);
}
const formatted=await prettier.format('function ok(){return 42}',{parser:'typescript',tabWidth:4});
if(!formatted.includes('\n    return 42;'))throw Error('prettier');
cases.push('Prettier');
console.log(JSON.stringify(cases));
'''
PS = r'''
$ErrorActionPreference='Stop'
Import-Module PSScriptAnalyzer -ErrorAction Stop
$ok = 'throw "not executed"'
$bad = 'Write-Output ('
foreach ($pair in @(@{text=$ok; valid=$true},@{text=$bad; valid=$false})) {
    $tokens=$null
    $diagnostics=$null
    $null=[System.Management.Automation.Language.Parser]::ParseInput($pair.text,[ref]$tokens,[ref]$diagnostics)
    if (($diagnostics.Count -eq 0) -ne $pair.valid) { throw 'parser mismatch' }
    $issues=@(Invoke-ScriptAnalyzer -ScriptDefinition $pair.text | Where-Object { $_.Severity -eq 'ParseError' })
    if (($issues.Count -eq 0) -ne $pair.valid) { throw 'analyzer mismatch' }
}
[Console]::WriteLine('["ParseInput","PSScriptAnalyzer"]')
'''
WAT = r'''
const {default:factory}=await import('wabt');
const wabt=await factory();
function valid(s){
    let m;
    try {m=wabt.parseWat('sample.wat',s);m.resolveNames();m.validate();return true}
    catch{return false}
    finally{m?.destroy()}
}
if(!valid('(module (func $main unreachable) (start $main))')||valid('(module (func'))throw Error('parse');
console.log('["WAT"]');
'''

def require(condition,detail):
    if not condition:raise AssertionError(detail)

def main(home,packages,out):
    if not __debug__:raise RuntimeError('Run without -O')
    home=Path(home).resolve(strict=True)
    assert (home/'.release61-lab').read_text('utf8').strip()=='synthetic-61'
    base=Path(packages).resolve(strict=True)
    assert home!=base and not (home/'auth.json').exists()
    inventory=hashlib.sha256((ROOT/'inventory.json').read_bytes()).hexdigest()
    version=json.loads((PLUGIN/'plugin.json').read_bytes())['version']
    summary=dict(version=version,inventory=inventory,tests=[],catalog=[],external_requests=0)
    with tempfile.TemporaryDirectory(prefix='read62-',dir=home.parent) as folder, Host(home,work=folder) as c:
        w=c.chat()
        active=accepted(c.call(w,op='profile',inputs={'limit':0}))['connection']['active']
        assert active['version']==version
        summary['active']=active
        def choose(query,project=None):
            req=dict(query=query,project=str(project) if project else False)
            r=accepted(c.call(w,op='help',inputs=req))['selection']
            assert r['analysis']['execute'] is False and not r.get('file')
            summary['catalog'].append([r['analysis']['target'],r['language'],r.get('name'),r.get('environment')])
            return r
        def cell(label,code,expected,**launch):
            a=c.call(w,title='Проверить синтаксис · '+label,code=code,timeout_ms=140000,yield_after_ms=3000,**launch)
            if (a.get('structuredContent') or {}).get('state')=='running':
                i=c.request(w,dict(title='Получить проверку синтаксиса',output_format='raw',
                    job_id=a['structuredContent']['job_id'],wait_total_ms=135000))
                a=c.wait(i,timeout=145)
            s=accepted(a)
            output=raw_text(a)
            err=s.get('stderr',{}).get('text','')
            require(s.get('state') not in ('running','timeout') and not err.strip(),(label,err[-300:]))
            try:rows=json.loads(output.strip().splitlines()[-1])
            except Exception as e:raise AssertionError((label,output[-300:])) from e
            assert rows==expected,(label,rows)
            summary['tests']+=rows
            print(label,rows,flush=True)
        ps=choose('Проверить синтаксис файла estimate.ps1 без запуска',base/'powershell')
        assert ps.get('name')=='PSScriptAnalyzer'
        cell('PowerShell',PS,['ParseInput','PSScriptAnalyzer'],**ps['launch'])
        py=choose('Проверить синтаксис текста report.py без запуска')
        cell('Python',PYTHON,['Python','SQL','tree-sitter-c','tree-sitter-cpp','tree-sitter-c_sharp',
            'tree-sitter-rust','tree-sitter-javascript','JSON','JSON schema','TOML','YAML','XML','HTML','CSV',
            'MAT v5','HDF5 layout'],**py['launch'],interpreter=str(base/'python/Scripts/python.exe'),mode='isolated')
        for lang,filename,code,checks in [
            ('node','report.jsx',NODE,['JS','JSX','CSS','YAML Node','JSONC']),
            ('bun','report.tsx',BUN,['TS','TSX','Prettier'])]:
            pick=choose('Проверь синтаксис файла '+filename+' без запуска',base/lang)
            assert pick.get('name')=='@babel/parser' and pick['language']==lang and pick['environment']=='project',pick
            cell(lang,code,checks,**{**pick['launch'],'mode':'isolated'})
        amount=Path(folder)/'amount.ts'
        contents=b'const amount: number = "forty-two";\nthrow Error("source must not run");\n'
        amount.write_bytes(contents)
        for label,lang in [('Node','node'),('Bun','bun')]:
            host='Node.js' if lang=='node' else 'Bun'
            pick=choose('Проверь типы файла amount.ts через '+host,base/lang)
            assert pick['language']==lang and pick['name']=='typescript'
            assert pick['version'].startswith('7.') and pick['environment']=='project'
            assert 'typescript/sync' in pick['usage'] and 'getSemanticDiagnostics' in pick['advice']
            cell('Типы '+label,TS_CHECK,['TS7 '+label],**{**pick['launch'],'mode':'isolated','args':[str(amount)]})
            assert amount.read_bytes()==contents and not amount.with_suffix('.js').exists()
            assert not list(Path(folder).glob('*.tsbuildinfo'))
        summary['type_check']={'syntax':0,'type_code':2322,'emit':False,'unchanged':True}
        wat=choose('Проверить синтаксис report.wat без запуска')
        assert wat['preflight']['inputs']['languages']==['wasm','node']
        packages_dir=base/'analytics/1.0.21'
        assert (packages_dir/'node_modules/wabt/package.json').is_file()
        cell('WAT',WAT,['WAT'],language='node',mode='isolated',project=str(packages_dir))
        assert not (Path(folder)/'estimate.ps1').exists()
        assert len(set(summary['tests']))==len(summary['tests'])==29
    with Path(out).open('x',encoding='utf8',newline='\n') as result:
        json.dump(summary,result,indent=2,ensure_ascii=False)
        result.write('\n')

if __name__=='__main__':main(*sys.argv[1:])
