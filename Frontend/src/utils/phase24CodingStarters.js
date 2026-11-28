// Editable scratch examples, NOT submitted to a quiz and never executed without user action.
const templates={
 python:{input:'n = int(input().strip())\nprint(n * 2)\n',function:'def solve(n):\n    return n * 2\n\nprint(solve(int(input())))\n'},
 c:{input:'#include <stdio.h>\nint main(void) { int n; if (scanf("%d", &n) != 1) return 0; printf("%d\\n", n * 2); return 0; }\n',function:'#include <stdio.h>\nint twice(int n) { return 2*n; }\nint main(void) { int n; if (scanf("%d", &n) == 1) printf("%d\\n",twice(n)); return 0; }\n'},
 cpp:{input:'#include <iostream>\nint main() { int n; if (std::cin >> n) std::cout << n * 2 << "\\n"; }\n',function:'#include <iostream>\nint twice(int n) { return n*2; }\nint main() { int n; if (std::cin >> n) std::cout << twice(n) << "\\n"; }\n'},
 javascript:{input:'const fs = require("fs");\nconst n = Number(fs.readFileSync(0,"utf8").trim());\nconsole.log(n * 2);\n',function:'function twice(n) { return n * 2; }\nconsole.log(twice(5));\n'},
 typescript:{input:'import * as fs from "fs";\nconst n: number = Number(fs.readFileSync(0,"utf8").trim());\nconsole.log(n * 2);\n',function:'function twice(n: number): number { return n * 2; }\nconsole.log(twice(5));\n'},
 java:{input:'import java.util.*;\nclass Main { public static void main(String[] args) { Scanner s = new Scanner(System.in); if(s.hasNextInt()) System.out.println(s.nextInt()*2); } }\n',function:'class Main { static int twice(int n) {return 2*n;} public static void main(String[] a) { System.out.println(twice(5)); } }\n'},
 go:{input:'package main\nimport "fmt"\nfunc main() { var n int; if _,err := fmt.Scan(&n); err==nil { fmt.Println(n*2) } }\n',function:'package main\nimport "fmt"\nfunc twice(n int) int {return n*2}\nfunc main() {fmt.Println(twice(5))}\n'},
}
export const starterKinds=[{value:'input',label:'Read standard input'},{value:'function',label:'Function example'}]
export function codingStarter(language,kind){return templates[String(language).toLowerCase()]?.[kind]||null}
