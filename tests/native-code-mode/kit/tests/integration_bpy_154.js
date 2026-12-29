const ask=async opts=>{
 const call=params=>tools.mcp__native_js__js({output_format:"raw",...params});
 let r=await call(opts);
 while(r.structuredContent?.state==="running")
   r=await call({title:"Дождаться проверки выделения",job_id:r.structuredContent.job_id,wait_ms:15000});
 if(r.isError) throw Error((r.structuredContent?.stderr?.text||r.content?.[0]?.text||'ошибка').slice(-320));
 return r.structuredContent;
};
const plan=await ask({title:"Найти среду проекта со встроенным Blender",op:"help",inputs:{query:"bpy",project}});
const pick=plan.selection;
const proof={version:plan.version,kind:pick?.kind,package:pick?.name,language:pick?.launch?.language,fields:Object.keys(pick?.launch??{})};
if(pick?.launch?.interpreter && pick.launch.interpreter.replaceAll('\\','/').toLowerCase()===expected.toLowerCase()) {
 const call=(title,code)=>ask({...pick.launch,title,code,session_id:"fixture54"});
 const first=await call("Выделить один объект в тестовой сцене",`import sys
sys.dont_write_bytecode = True
import bpy
assert bpy.app.background and not bpy.data.filepath
bpy.ops.object.select_all(action="DESELECT")
item54 = bpy.data.objects.new("Probe54", None)
bpy.context.scene.collection.objects.link(item54)
bpy.context.view_layer.update()
item54.select_set(True)
bpy.context.view_layer.objects.active=item54
print(bpy.app.version_string, bpy.context.active_object.name)`);
 const again=await call("Прочитать выделение в том же процессе, снять и проверить",`assert bpy.context.selected_objects[:] == [item54]
print([o.name for o in bpy.context.selected_objects])
item54.select_set(False)
print(len(bpy.context.selected_objects), bool(bpy.data.filepath))`);
 proof.a=first.stdout.text.trim();proof.b=again.stdout.text.trim().split(/\r?\n/);
 proof.exact=first.executable.replaceAll('\\','/').toLowerCase()===expected.toLowerCase() && first.executable===again.executable;
}
text(JSON.stringify(proof))
