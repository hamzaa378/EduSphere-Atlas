/* Angular source starters, NOT browser compilers. Historical versions are preserved
 * for teaching only; no remote script injection, npm install, or network access. */
export const ANGULAR_VERSIONS = [
  {value:'22',label:'Angular 22',support:'Active'},
  {value:'21',label:'Angular 21',support:'LTS'},
  {value:'20',label:'Angular 20',support:'LTS'},
  {value:'19',label:'Angular 19',support:'Legacy'},
  {value:'18',label:'Angular 18',support:'Legacy'},
  {value:'17',label:'Angular 17',support:'Legacy'},
  {value:'16',label:'Angular 16',support:'Legacy'},
  {value:'15',label:'Angular 15',support:'Legacy'},
  {value:'14',label:'Angular 14',support:'Legacy'},
  {value:'12',label:'Angular 12',support:'Legacy'},
  {value:'10',label:'Angular 10',support:'Legacy'},
  {value:'8',label:'Angular 8',support:'Legacy'},
  {value:'6',label:'Angular 6',support:'Legacy'},
  {value:'4',label:'Angular 4',support:'Legacy'},
  {value:'2',label:'Angular 2',support:'Legacy'},
  {value:'1.x',label:'AngularJS 1.x',support:'End of life'},
]
const MAIN_HTML='<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <title>EduSphere Angular Practice</title>\n</head>\n<body>\n  <app-root>Loading Angular application…</app-root>\n</body>\n</html>\n'
function modernFiles(version){
 const standalone=Number(version)>=16
 const component=standalone
  ? `import { Component } from '@angular/core';\n\n@Component({\n  selector: 'app-root',\n  standalone: true,\n  templateUrl: './app.component.html',\n  styleUrls: ['./app.component.css'],\n})\nexport class AppComponent {\n  title = 'EduSphere Angular ${version}';\n}\n`
  : `import { Component } from '@angular/core';\n\n@Component({\n  selector: 'app-root',\n  templateUrl: './app.component.html',\n  styleUrls: ['./app.component.css'],\n})\nexport class AppComponent {\n  title = 'EduSphere Angular ${version}';\n}\n`
 const files={
  'index.html':MAIN_HTML,
  'main.ts':standalone
   ? `import { bootstrapApplication } from '@angular/platform-browser';\nimport { AppComponent } from './app.component';\n\nbootstrapApplication(AppComponent).catch(console.error);\n`
   : `import { platformBrowserDynamic } from '@angular/platform-browser-dynamic';\nimport { AppModule } from './app.module';\n\nplatformBrowserDynamic().bootstrapModule(AppModule).catch(console.error);\n`,
  'app.component.ts':component,
  'app.component.html':'<main class="app">\n  <h1>{{ title }}</h1>\n  <p>Edit your component template and build it with a compatible Angular CLI outside this preview.</p>\n</main>\n',
  'app.component.css':'.app { font-family: system-ui, sans-serif; padding: 28px; }\nh1 { color: #2563eb; }\n',
  'styles.css':'html, body { margin: 0; }\n',
 }
 if(!standalone)files['app.module.ts']="import { NgModule } from '@angular/core';\nimport { BrowserModule } from '@angular/platform-browser';\nimport { AppComponent } from './app.component';\n\n@NgModule({\n  declarations: [AppComponent],\n  imports: [BrowserModule],\n  bootstrap: [AppComponent],\n})\nexport class AppModule {}\n"
 return {files,primary:'app.component.ts'}
}
function angularJsFiles(){
 return {primary:'app.js',files:{
  'index.html':'<!doctype html>\n<html lang="en" ng-app="practiceApp">\n<head><meta charset="utf-8"><title>AngularJS Practice</title></head>\n<body ng-controller="MainCtrl">\n  <h1>{{ message }}</h1>\n  <p>AngularJS 1.x is end of life. This template is source-only.</p>\n  <!-- Supply your own trusted, local AngularJS runtime when testing outside EduSphere. -->\n  <script src="angular.min.js"></script>\n  <script src="app.js"></script>\n</body>\n</html>\n',
  'app.js':"angular.module('practiceApp', []).controller('MainCtrl', function ($scope) {\n  $scope.message = 'Hello from AngularJS 1.x';\n});\n",
  'styles.css':'body { font-family: sans-serif; padding: 20px; }\n',
 }}
}
export function createAngularStarter(version){
 if(!ANGULAR_VERSIONS.some(x=>x.value===String(version)))throw new Error('Unsupported Angular starter version.')
 const output=version==='1.x'?angularJsFiles():modernFiles(version)
 return {framework:'angular',version:String(version),...output}
}
