// Portable scratch projects. Import is data-only: no execution, API call, or grade write.
import {encodeProject, PROJECT_MARKER} from './projectBundle.js'
import {validateLocalSuite} from './studioProjectTools.js'
export const CONSOLE_PROJECT_FORMAT='EDUSPHERE_CONSOLE_STUDIO_V1'
export const MAX_PROJECT_IMPORT_BYTES=420000
const bytes=text=>new TextEncoder().encode(text).length
const plain=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.getPrototypeOf(v)===Object.prototype
const supported=['python','c','cpp','java','go','javascript','typescript','ruby','php','perl']
const fields=['format','language','fileMode','main','files','stdin','runtimeProfile','cases']
export function validateConsoleProject(data){
 if(!plain(data)||Object.keys(data).length!==fields.length||fields.some(k=>!Object.hasOwn(data,k))||data.format!==CONSOLE_PROJECT_FORMAT)throw Error('Invalid console project format.')
 const {language,fileMode,main,files,stdin,runtimeProfile,cases}=data
 if(!supported.includes(language)||!['single','multi'].includes(fileMode))throw Error('Unsupported console language or layout.')
 if(typeof main!=='string'||main.startsWith(PROJECT_MARKER)||!plain(files))throw Error('Invalid main source or helper files.')
 if(fileMode==='single'&&Object.keys(files).length)throw Error('Single-file projects cannot contain helper files.')
 if(typeof stdin!=='string'||bytes(stdin)>4096)throw Error('Custom input exceeds 4096 bytes or is invalid.')
 if(!['standard','teaching-libraries',...(language==='python'?['data-science']:[])].includes(runtimeProfile))throw Error('Unsupported runtime profile for this language.')
 encodeProject(language,main,JSON.stringify(files))
 return {format:CONSOLE_PROJECT_FORMAT,language,fileMode,main,files:{...files},stdin,runtimeProfile,cases:validateLocalSuite(cases)}
}
export function exportConsoleProject(data){
 const text=JSON.stringify(validateConsoleProject(data),null,2)
 if(bytes(text)>MAX_PROJECT_IMPORT_BYTES)throw Error('Console project exceeds export limit.')
 return text
}
export function importConsoleProject(text){
 if(typeof text!=='string'||bytes(text)>MAX_PROJECT_IMPORT_BYTES)throw Error('Console project exceeds import limit.')
 return validateConsoleProject(JSON.parse(text))
}
// Portable teaching examples. All execution still uses the existing stdin/stdout judge.
const starters={
 python:['from helper import twice\nprint(twice(int(input())))\n',{'helper.py':'def twice(n):\n    return 2 * n\n'}],
 c:['#include <stdio.h>\n#include "helper.h"\nint main(void) { int n; if (scanf("%d", &n)==1) printf("%d\\n", twice(n)); return 0; }\n',{'helper.h':'int twice(int n);\n','helper.c':'#include "helper.h"\nint twice(int n) { return 2*n; }\n'}],
 cpp:['#include <iostream>\n#include "helper.hpp"\nint main() { int n; if (std::cin >> n) std::cout << twice(n) << "\\n"; }\n',{'helper.hpp':'int twice(int n);\n','helper.cpp':'#include "helper.hpp"\nint twice(int n) { return 2*n; }\n'}],
 java:['import java.util.Scanner;\npublic class Main { public static void main(String[] args) { Scanner s = new Scanner(System.in); if(s.hasNextInt()) System.out.println(Helper.twice(s.nextInt())); } }\n',{'Helper.java':'class Helper { static int twice(int n) { return 2*n; } }\n'}],
 go:['package main\nimport "fmt"\nfunc main() { var n int; if _, err := fmt.Scan(&n); err == nil { fmt.Println(twice(n)) } }\n',{'helper.go':'package main\nfunc twice(n int) int { return 2*n }\n'}],
 javascript:['const fs = require("fs");\nconst {twice} = require("./helper");\nconsole.log(twice(Number(fs.readFileSync(0,"utf8").trim())));\n',{'helper.js':'exports.twice = n => 2*n;\n'}],
 typescript:['const fs = require("fs");\nimport {twice} from "./helper";\nconsole.log(twice(Number(fs.readFileSync(0,"utf8").trim())));\n',{'helper.ts':'export function twice(n: number): number { return 2*n; }\n'}],
 ruby:['require_relative "helper"\nputs twice(Integer(STDIN.gets))\n',{'helper.rb':'def twice(n)\n  2*n\nend\n'}],
 php:['<?php\nrequire __DIR__ . "/helper.php";\necho twice((int)trim(fgets(STDIN))) . "\\n";\n',{'helper.php':'<?php\nfunction twice(int $n): int { return 2*$n; }\n'}],
 perl:['use strict; use warnings;\nuse FindBin; use lib $FindBin::Bin;\nuse Helper;\nmy $n = <STDIN>; chomp $n; print Helper::twice($n), "\\n";\n',{'Helper.pm':'package Helper;\nuse strict; use warnings;\nsub twice { return 2*$_[0]; }\n1;\n'}],
}
export function modularStarter(language){
 if(!Object.hasOwn(starters,language))throw Error('Unsupported starter language.')
 const [main,files]=starters[language]
 return validateConsoleProject({format:CONSOLE_PROJECT_FORMAT,language,fileMode:'multi',main,files,stdin:'5\n',runtimeProfile:'standard',cases:[5,0,-3].map(n=>({input:`${n}\n`,expected:`${2*n}\n`,comparison:'exact'}))})
}
// Display-only diagnostics; comparison still uses the complete judge stdout.
export function firstExactDifference(actual,expected){
 const normalize=s=>s.replace(/\r\n/g,'\n').replace(/\n+$/,'')
 if(typeof actual!=='string'||typeof expected!=='string')return null
 const a=normalize(actual),b=normalize(expected)
 if(a===b)return null
 let i=0;while(i<a.length&&i<b.length&&a[i]===b[i])i++
 const prefix=b.slice(0,i)
 return {line:prefix.split('\n').length,column:i-prefix.lastIndexOf('\n'),actual:i<a.length?a.slice(i,i+80):'',expected:i<b.length?b.slice(i,i+80):''}
}
