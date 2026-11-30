import test from 'node:test'
import assert from 'node:assert/strict'
import {loadNavigationProfile,saveNavigationProfile,visibleNavigation} from './navigationProfile.js'
const links=[{to:'/admin/dashboard',label:'Dashboard',group:'Admin'},{to:'/admin/readiness',label:'Readiness',group:'Quality'},{to:'/university-center',label:'University operations',group:'Admin'}]
test('core defaults, keeping institutional entry point',()=>assert.deepEqual(visibleNavigation(links),[links[0],links[2]]))
test('all retains full role-scoped input',()=>assert.deepEqual(visibleNavigation(links,{profile:'all'}),links))
test('search finds hidden tool',()=>assert.deepEqual(visibleNavigation(links,{query:' QUALITY '}),[links[1]]))
test('active advanced page remains navigable',()=>assert.deepEqual(visibleNavigation(links,{path:'/admin/readiness'}),links))
test('account and role scoped preference',()=>{const data=new Map(), storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)};saveNavigationProfile('a','ADMIN','all',storage);assert.equal(loadNavigationProfile('a','ADMIN',storage),'all');assert.equal(loadNavigationProfile('b','ADMIN',storage),'core');assert.equal(loadNavigationProfile('a','STUDENT',storage),'core')})
test('storage failure and invalid profiles safe',()=>{const storage={getItem(){throw Error()},setItem(){throw Error()}};assert.equal(loadNavigationProfile('a','ADMIN',storage),'core');assert.equal(saveNavigationProfile('a','ADMIN','oops',storage),'core')})
