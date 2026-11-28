import {createAngularStarter} from './angularStarter.js'

/* Offline, untrusted source templates only; package manifests are never installed
 * or executed by EduSphere's browser preview. */
export const WEB_PROJECT_PRESETS=[
  {id:'vanilla',label:'HTML / CSS / JavaScript',preview:true},
  {id:'docs-static',label:'Static docs + Markdown / YAML / SQL notes',preview:true},
  {id:'typescript-web',label:'Browser TypeScript',preview:false},
  {id:'react-js',label:'React app (JSX)',preview:false},
  {id:'react-ts',label:'React app (TSX)',preview:false},
  {id:'jquery',label:'jQuery project',preview:false},
  {id:'bootstrap',label:'Bootstrap project',preview:false},
  {id:'angular',label:'Angular / AngularJS',preview:false},
  {id:'vue',label:'Vue component',preview:false},
  {id:'svelte',label:'Svelte component',preview:false},
  {id:'astro',label:'Astro page',preview:false},
]
const root=(name,entry)=>`<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>${name}</title></head><body><div id="root"></div><script type="module" src="/${entry}"></script></body></html>\n`
const styles='body { margin:0; padding:28px; font-family:system-ui; background:#f4f8ff; color:#17263f; }\nbutton { padding:8px 16px; cursor:pointer; }\n'
const SPA_NOTE='Packages and framework bundlers are NOT loaded by this isolated preview. Export the source and build with the compatible toolchain.'
function basics(){return {
 'index.html':'<main><h1>EduSphere Web Studio</h1><button id="hello">Click me</button><p id="result"></p></main>',
 'style.css':'body { font-family: system-ui; padding:24px; background:#eef7f5; color:#19334b; }\nh1 { color:#176b65; }',
 'script.js':`document.querySelector('#hello').addEventListener('click', () => {\n  document.querySelector('#result').textContent = 'Hello from the browser!';\n  console.log('Clicked');\n});`,
}}
function packageFile(dependencies,extras={}){
 return JSON.stringify({name:'edusphere-exported-project',private:true,version:'1.0.0',type:'module',scripts:{dev:'vite --host 127.0.0.1',build:'vite build',preview:'vite preview --host 127.0.0.1'},dependencies,devDependencies:{vite:'6.0.7',...extras}},null,2)+'\n'
}
const developmentNote='Export the project ZIP, extract it into a new folder, then install dependencies and run the local Vite development server. The EduSphere iframe does not load third-party packages.'
export function createWebStarter(id,angularVersion='22'){
 if(id==='angular')return {...createAngularStarter(angularVersion),preview:false,note:SPA_NOTE}
 if(id==='vanilla')return {files:basics(),primary:'index.html',preview:true,note:'Runs in the isolated, network-disabled browser preview.'}
 if(id==='docs-static')return {files:{...basics(),'README.md':'# Course overview\n\nReference-only Markdown documentation.\n','course.yaml':'title: Sample course\nstatus: draft\n','example.sql':'-- Reference only, never sent to the database\nSELECT 1;\n'},primary:'index.html',preview:true,note:'HTML/CSS/JS runs in the preview. Markdown, YAML and SQL sidecars are editing/export only; SQL is never executed.'}
 if(id==='typescript-web')return {files:{'index.html':root('Browser TypeScript','main.ts'),'main.ts':`import './style.css';\nconst message: string = 'Hello from TypeScript';\ndocument.querySelector('#root')!.textContent = message;\n`,'style.css':styles,'package.json':packageFile({}, {typescript:'5.7.3'})},primary:'main.ts',preview:false,note:developmentNote}
 if(id==='react-js'||id==='react-ts'){
  const ts=id==='react-ts',ext=ts?'tsx':'jsx',entry=ts?'main.tsx':'main.jsx'
  return {files:{'index.html':root('React practice',entry),[entry]:`import React from 'react';\nimport { createRoot } from 'react-dom/client';\nimport App from './App.${ext}';\nimport './style.css';\ncreateRoot(document.getElementById('root')).render(<App />);\n`,[`App.${ext}`]:ts?`import React from 'react';\nexport default function App(): React.JSX.Element {\n  return <h1>React + TypeScript</h1>;\n}\n`:`import React from 'react';\nexport default function App() {\n  return <h1>Hello from React</h1>;\n}\n`,'style.css':styles,'package.json':packageFile({react:'19.0.0','react-dom':'19.0.0'},ts?{typescript:'5.7.3','@types/react':'19.0.0','@types/react-dom':'19.0.0'}:{})},primary:`App.${ext}`,preview:false,note:developmentNote}
 }
 if(id==='jquery')return {files:{'index.html':'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>jQuery practice</title></head><body><button id="hello">Click me</button><p id="result"></p><script type="module" src="/app.js"></script></body></html>','app.js':`import $ from 'jquery';\nimport './style.css';\n$('#hello').on('click', () => $('#result').text('Hello from jQuery'));\n`,'style.css':styles,'package.json':packageFile({jquery:'3.7.1'})},primary:'app.js',preview:false,note:developmentNote}
 if(id==='bootstrap')return {files:{'index.html':'<!doctype html><html lang="en"><head><title>Bootstrap practice</title></head><body><main class="container mt-4"><h1 class="text-primary">Bootstrap starter</h1><button class="btn btn-primary">Hello</button></main><script type="module" src="/main.js"></script></body></html>','main.js':"import 'bootstrap/dist/css/bootstrap.min.css';\nimport 'bootstrap';\nimport './style.css';\n",'style.css':'/* Add your custom styles here. */\n','package.json':packageFile({bootstrap:'5.3.3'})},primary:'index.html',preview:false,note:developmentNote}
 if(id==='vue')return {files:{'index.html':root('Vue practice','main.ts'),'App.vue':'<script setup lang="ts">\nconst greeting = "Hello from Vue"\n</script>\n<template><h1>{{ greeting }}</h1></template>\n','main.ts':`import { createApp } from 'vue';\nimport App from './App.vue';\ncreateApp(App).mount('#root');\n`,'package.json':packageFile({vue:'3.5.13'}, {'@vitejs/plugin-vue':'5.2.1',typescript:'5.7.3'}),'vite.config.js':"import { defineConfig } from 'vite';\nimport vue from '@vitejs/plugin-vue';\nexport default defineConfig({ plugins: [vue()] });\n"},primary:'App.vue',preview:false,note:developmentNote}
 if(id==='svelte')return {files:{'index.html':root('Svelte practice','main.js'),'App.svelte':'<script lang="ts">\n  let count = 0;\n</script>\n<button on:click={() => count++}>Clicks: {count}</button>\n','main.js':"import { mount } from 'svelte';\nimport App from './App.svelte';\nmount(App, { target: document.getElementById('root') });\n",'package.json':packageFile({svelte:'5.15.0'},{'@sveltejs/vite-plugin-svelte':'5.0.0'}),'vite.config.js':"import { defineConfig } from 'vite';\nimport { svelte } from '@sveltejs/vite-plugin-svelte';\nexport default defineConfig({ plugins: [svelte()] });\n"},primary:'App.svelte',preview:false,note:developmentNote}
 if(id==='astro')return {files:{'index.html':'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Astro scaffold required</title></head><body>Move index.astro into src/pages/index.astro inside a compatible Astro project.</body></html>','index.astro':'---\nconst message = "Hello from Astro";\n---\n<h1>{message}</h1>\n','package.json':JSON.stringify({name:'edusphere-astro-starter',private:true,type:'module',scripts:{dev:'astro dev',build:'astro build'},dependencies:{astro:'5.0.0'}},null,2)+'\n'},primary:'index.astro',preview:false,note:'Astro starter requires an Astro project scaffold and moving index.astro to src/pages/index.astro; this flat source set is for editing only.'}
 throw new Error('Unknown web project template.')
}
