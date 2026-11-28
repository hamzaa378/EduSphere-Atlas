// Export validated multi-file console projects as ordinary, source-only ZIPs.
// No compiled binaries, Docker files, secrets or dependencies are included.
import {encodeProject,decodeProject} from './projectBundle.js'
import {createSourceZip} from './zipStore.js'
const mainNames = {
  python:'main.py', c:'main.c', cpp:'main.cpp', java:'Main.java', go:'main.go',
  javascript:'main.js',typescript:'main.ts',ruby:'main.rb',php:'main.php',perl:'main.pl',
}
export function compilerSourceZip(language,main,filesText='{}') {
  if(!Object.hasOwn(mainNames,language))throw new Error('Unsupported compiler language.')
  // Use the same validation as the Docker project bundle to prevent unsafe filenames.
  const verified=encodeProject(language,main,filesText)
  const decoded=decodeProject(verified)
  const files=JSON.parse(decoded.filesText)
  const readme = `# EduSphere Code Studio export\n\nLanguage: ${language}\nMain source: ${mainNames[language]}\n\n`+
    'These are source files only. Build and run them using your own trusted tools and dependencies.\n'+
    'EduSphere has not bundled any database credentials, environment files or secret tests.\n'
  return createSourceZip({[mainNames[language]]:decoded.main,...files,'README.md':readme})
}
