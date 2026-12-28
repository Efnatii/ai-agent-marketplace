// The fixture is shared by the report, the actual browser and runtime checks.
// Only the literal cases below are ever executed by the runtime check.
export const samples = {
  node:'const a=6,b=7;console.log(a*b);',
  typescript:'const a:number=6,b:number=7;console.log(a*b);',
  python:'def answer(a,b):return a*b\nprint(answer(6,7))',
  powershell:'$count=6;$factor=7;Write-Output ($count*$factor)',
  sql:'SELECT result FROM (SELECT 6*7 AS result) AS t WHERE result=42;',
  c:'#include <stdio.h>\nint main(void){int x=6;printf("%d\\n",x*7);return 0;}',
  cpp:'#include <iostream>\nint main(){int x=6;std::cout<<x*7<<std::endl;return 0;}',
  rust:'fn main(){let n=6;println!("{}",n*7);}',
  csharp:'int baseV=6;Console.WriteLine(baseV*7);',
  r:'x<-c(6,7);answer<-prod(x);cat(answer,"\\n") # keep;  text',
  julia:'v=[6,7];answer=prod(v);println(answer) # keep;  text',
  lua:'local a,b=6,7;local answer=a*b;print(answer) -- keep;  text',
  matlab:"a=[6 7];n=prod(a);fprintf('%d\\n',n); % keep;  text",
  octave:"a=[6 7];n=prod(a);fprintf('%d\\n',n); % keep;  text",
  wasm:'(module (func (export "main") (result i32) (i32.mul (i32.const 6) (i32.const 7))))',
};
export const literal = {
  r:'x<-r"(hello;  test)";print(x)',
  julia:'x=2; #= multi\n a;b\n =# println(x)',
  matlab:"a=[6 ...\n7];n=prod(a);",
  octave:'#\u007b\nExample;  test\n#\u007d\ndisp(6*7);',
  lua:'s=[==[a;b;c]==];print(s)',
  wasm:'(module (; a = b; ;) (func))',
  python:'s="""keep;  value""";print(s)',
  rust:'let s = r#"verbatim  text"#;a=2;',
  cpp:'#define VALUE(x) x*2\nint main(){return VALUE(0);}',
  powershell:'$s=@"\nabc;def\n"@\nWrite-Output $s',
  sql:'SELECT $$hello;  world$$ AS sample;',
};
