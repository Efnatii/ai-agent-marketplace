// Runs only inside an explicitly started Native C# session.
// The installed csi.exe supplies its matching Roslyn libraries.
#r "Microsoft.CodeAnalysis.dll"
#r "Microsoft.CodeAnalysis.Scripting.dll"
#r "Microsoft.CodeAnalysis.CSharp.Scripting.dll"
#r "System.Web.Extensions"
using System;
using System.IO;
using System.Text;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Scripting;
using Microsoft.CodeAnalysis.Scripting;
using System.Web.Script.Serialization;
using System.Collections.Generic;

var options=ScriptOptions.Default.AddImports("System", "System.Collections.Generic", "System.Linq", "System.IO", "System.Text")
  .AddReferences(typeof(object).Assembly,typeof(Enumerable).Assembly,typeof(JavaScriptSerializer).Assembly);
var original=Console.Out;
var errors=Console.Error;
var reader=Console.In;
var serializer=new JavaScriptSerializer{MaxJsonLength=16*1024*1024};
string line;
ScriptState<object> prev=null;
Func<string,string> b64 = x=>Convert.ToBase64String(Encoding.UTF8.GetBytes(x));
Func<string,string> decode = x=>Encoding.UTF8.GetString(Convert.FromBase64String(x));
while((line=reader.ReadLine())!=null){
    var fields=line.Split('\t');
    var stdout=new StringWriter();
    var stderr=new StringWriter();
    var status=0;
    try{
        var program=decode(fields[0]);
        var context=fields[1];
        // User data are decoded as JSON. Only the explicitly submitted code is compiled.
        var preamble="var NativeValues = new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(System.Text.Encoding.UTF8.GetString(System.Convert.FromBase64String(\""+context+"\")));\n";
        Console.SetIn(TextReader.Null);
        Console.SetOut(stdout);
        Console.SetError(stderr);
        var code=preamble+"#line 1 \"Native.csx\"\n"+program;
        var task=prev==null?CSharpScript.RunAsync(code,options):prev.ContinueWithAsync(code,options);
        var next=task.GetAwaiter().GetResult();
        if(next.Exception!=null)throw next.Exception;
        prev=next;
        if(next.ReturnValue!=null)stdout.WriteLine(next.ReturnValue);
    }catch(CompilationErrorException e){
        foreach(var d in e.Diagnostics)stderr.WriteLine(d.ToString());
        status=1;
    }catch(Exception e){
        stderr.WriteLine(e.ToString());
        status=1;
    }finally{
        Console.SetIn(reader);Console.SetOut(original);Console.SetError(errors);
    }
    original.WriteLine(status.ToString()+"\t"+b64(stdout.ToString())+"\t"+b64(stderr.ToString()));
    original.Flush();
}
