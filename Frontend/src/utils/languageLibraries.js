// Phase 13: deterministic snippets for checking ACTUAL package availability through
// the existing authenticated Docker sandbox. No arbitrary installer or image IDs.
// Library names are an operator-documented expectation, NOT an availability claim.
export const RUNTIME_LIBRARY_GUIDE = Object.freeze({
  python: { standard:['math','statistics','json','csv','sqlite3'], optional:['numpy','pandas','scipy','scikit-learn','matplotlib','seaborn','statsmodels'],
    probeStandard:'import math, statistics, json, sqlite3\nprint("PY_STDLIB_OK", math.isqrt(81), statistics.mean([2, 4, 6]), json.dumps({"ok": True}), sqlite3.connect(":memory:").execute("select 4+5").fetchone()[0])',
    probeScience:'import numpy as np\nimport pandas as pd\nimport scipy, sklearn, matplotlib, seaborn, statsmodels.api as sm\nprint("PY_DS_OK", np.mean([1,2,3]), pd.Series([1,2,3]).sum())'},
  c: {standard:['stdio.h','stdlib.h','string.h','stdint.h'], probeStandard:'#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\nint main(void) { printf("C_STDLIB_OK %zu\\n", strlen("hello")); return 0; }'},
  cpp: {standard:['iostream','vector','algorithm','numeric','string'],probeStandard:'#include <iostream>\n#include <vector>\n#include <numeric>\nint main() { std::vector<int> n{1,2,3}; std::cout << "CPP_STDLIB_OK " << std::accumulate(n.begin(),n.end(),0) << "\\n"; }'},
  java: {standard:['java.util','java.time','java.io'],probeStandard:'import java.util.Arrays;\npublic class Main { public static void main(String[] args) { System.out.println("JAVA_STDLIB_OK " + Arrays.asList(1,2,3).size()); } }'},
  go: {standard:['fmt','strings','encoding/json','math'],probeStandard:'package main\nimport ("fmt"; "strings")\nfunc main() { fmt.Println("GO_STDLIB_OK", strings.ToUpper("hello")) }'},
  javascript: {standard:['node:assert','node:path','node:crypto','JSON'],probeStandard:'const assert = require("node:assert");\nassert.strictEqual([1,2,3].reduce((a,b)=>a+b,0),6);\nconsole.log("NODE_STDLIB_OK");'},
  typescript: {standard:['TypeScript ES2020 built-ins','Array','Map','Promise'],probeStandard:'const values: number[] = [1,2,3];\nconsole.log("TS_STDLIB_OK", values.reduce((a: number,b: number) => a+b, 0));'},
  ruby: {standard:['Array','Hash','Enumerable','Math'],probeStandard:'values = [1,2,3]\nputs "RUBY_CORE_OK #{values.sum}"'},
  php: {standard:['array','string','JSON','standard PHP functions'],probeStandard:'<?php $values = [1,2,3]; echo "PHP_CORE_OK ".array_sum($values)."\\n";'},
  perl: {standard:['strict','warnings','List::Util (core)'],probeStandard:'use strict; use warnings; use List::Util qw(sum);\nprint "PERL_CORE_OK ", sum(1,2,3), "\\n";'},
})
export function supportedLibraryProfile(language, profile) {
  return ['data-science','teaching-libraries'].includes(profile) ? profile : 'standard'
}
export function libraryProbe(language, profile='standard') {
  if(!Object.hasOwn(RUNTIME_LIBRARY_GUIDE,language))throw new Error('Unsupported language')
  if(!['standard','data-science','teaching-libraries'].includes(profile))throw new Error('Unsupported profile')
  if(profile==='data-science' && language!=='python')throw new Error('Data-science profile is Python-only')
  return profile==='data-science' ? RUNTIME_LIBRARY_GUIDE.python.probeScience : profile==='teaching-libraries' ? TEACHING_PROBES[language] : RUNTIME_LIBRARY_GUIDE[language].probeStandard
}

// These probes must run with the opt-in teaching image; none of the modules is
// promised in the base image. Go remains on its standard library in this profile.
export const TEACHING_PROBES = Object.freeze({
 python:'import sqlite3, json, math\nprint("PY_LIBRARIES_OK", sqlite3.sqlite_version)',
 c:'#include <stdio.h>\n#include <sqlite3.h>\nint main(void){ puts(sqlite3_libversion()); return 0; }',
 cpp:'#include <iostream>\n#include <sqlite3.h>\nint main(){ std::cout << sqlite3_libversion() << "\\n"; }',
 java:'import com.google.gson.Gson;\npublic class Main { public static void main(String[] args) { System.out.println("JAVA_GSON_OK " + new Gson().toJson(3)); } }',
 go:'package main\nimport ("fmt"; "encoding/json")\nfunc main(){ b,_:=json.Marshal(map[string]int{"value":3}); fmt.Println("GO_STANDARD_OK",string(b)) }',
 javascript:'const _ = require("lodash");\nconsole.log("NODE_LODASH_OK", _.sum([1,2,3]));',
 typescript:'const lodash: any = require("lodash");\nconsole.log("TS_LODASH_OK", lodash.sum([1,2,3]));',
 ruby:'require "json"\nputs "RUBY_JSON_OK #{JSON.generate({value: 3})}"',
 php:'<?php $db = new SQLite3(":memory:"); echo "PHP_SQLITE_OK ".$db->querySingle("select 3+4")."\\n";',
 perl:'use strict; use warnings; use JSON;\nprint "PERL_JSON_OK ", encode_json({value=>3}), "\\n";',
})
