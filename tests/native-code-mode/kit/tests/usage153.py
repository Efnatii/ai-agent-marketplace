"""Real library use. Only run against a dedicated empty fixture with explicit read-only inputs."""
from pathlib import Path
import json, math, time, hashlib, re
from guest_live143 import script
from local_host import pack
from roundtrip import result

def cases(work, archive, checkout):
    # Each tuple names the task, the ground truth, and the actual script. The
    # runner compares the value outside the script, after the MCP round trip.
    def py(title, want, source):
        return (dict(language="python", mode="isolated", title=title, code=(
            "import sys, json, io, os\nfrom pathlib import Path\n"
            "sys.dont_write_bytecode = True\n"
            "def report(x):\n    print('VALUE:' + json.dumps(x, ensure_ascii=False))\n"
            + source.strip() + "\n")), want)
    def other(lang, title, want, source, **kw):
        return dict(language=lang, title=title, code=source.strip(), **kw), want

    return {
        "book": py("Записать книгу и сверить формулы, оформление и диаграмму", {
            "195": ["=B2+B3", "D1:E1", True], "196": [1, 42]
        }, r'''
import xlsxwriter, openpyxl
book = Path.cwd() / "check-native153.xlsx"
assert not book.exists()
with xlsxwriter.Workbook(str(book)) as w:
    s = w.add_worksheet("Inventory")
    s.write_row(0, 0, ["Panel", "Qty"])
    s.write_row(1, 0, ["A1", 17])
    s.write_row(2, 0, ["B2", 25])
    s.write_formula("B4", "=B2+B3", w.add_format({"bold":True}), 42)
    s.merge_range("D1:E1", "Test")
    chart = w.add_chart({"type":"column"})
    chart.add_series({"values":"=Inventory!$B$2:$B$3"})
    s.insert_chart("G1", chart)
wb = openpyxl.load_workbook(book)
s = wb["Inventory"]
cached = openpyxl.load_workbook(book, data_only=True)
report({"195":[s["B4"].value,str(s.merged_cells),s["B4"].font.bold],
        "196":[len(s._charts),cached["Inventory"]["B4"].value]})
wb.close()
cached.close()
'''),
        "excel": other("powershell", "Получить позиции Excel без запуска Office", {"197": [2, 42]}, r'''
$ErrorActionPreference = "Stop"
Import-Module -Name ImportExcel -ErrorAction Stop
$rows = @(Import-Excel -Path (Join-Path (Get-Location) 'check-native153.xlsx') -WorksheetName Inventory -EndRow 3)
$sum = ($rows | Measure-Object -Property Qty -Sum).Sum
[Console]::WriteLine("VALUE:" + (ConvertTo-Json -Compress -InputObject @{ "197"=@($rows.Count, $sum) }))
'''),
        "parquet": py("Сгруппировать 100 тысяч строк Parquet и сверить итоги двух движков", {
            "198":[[0, 50000, 2499950000], [1, 50000, 2500000000], True]
        }, r'''
import polars as pl
import duckdb
table = pl.DataFrame({"v":range(100000)}).with_columns((pl.col("v") % 2).alias("g"))
file = io.BytesIO()
table.write_parquet(file)
file.seek(0)
db = duckdb.connect(config={"threads":2})
import tempfile
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    location = Path(tmp) / "groups.parquet"
    location.write_bytes(file.getvalue())
    rows = db.execute("select g,count(*),sum(v) from read_parquet(?) group by g order by g", [str(location)]).fetchall()
    scan = pl.scan_parquet(location).group_by("g").agg(pl.len(),pl.sum("v")).sort("g")
    comparison = scan.collect(engine="streaming").rows()
    db.close()
report({"198":[*rows, rows == comparison]})
'''),
        "pdf": py("Получить PNG третьей страницы и восстановить таблицу по границам", {
            "199":[True,300,200],"200":[["ID","Qty"],["QF7","13"]]
        }, r'''
import pymupdf, pdfplumber
doc = pymupdf.open()
for i in range(3):
    page = doc.new_page(width=300, height=200)
    page.insert_text((24, 20), "PAGE " + str(i + 1))
for x in [20, 145, 270]:
    page.draw_line((x,40),(x,120))
for y in [40,80,120]:
    page.draw_line((20,y),(270,y))
for x,y,t in [(25,60,"ID"), (152,60,"Qty"), (25,100,"QF7"), (152,100,"13")]:
    page.insert_text((x,y),t)
stream = doc.tobytes()
doc.close()
with pymupdf.open(stream=stream, filetype="pdf") as f:
    p = f[2]
    img = p.get_pixmap()
    rendered = img.tobytes("png").startswith(b"\x89PNG") and "PAGE 3" in p.get_text()
with pdfplumber.open(io.BytesIO(stream)) as p:
    table = p.pages[2].extract_table()
report({"199":[rendered,img.width,img.height],"200":table})
'''),
        "office": py("Преобразовать презентацию в Markdown, записать и проверить таблицу Word", {
            "201":[True,True], "203":["Heading 1","KNS",2]
        }, r'''
import pptx, docx, tempfile
from markitdown import MarkItDown
pr = pptx.Presentation()
slide = pr.slides.add_slide(pr.slide_layouts[1])
slide.shapes.title.text = "Valve QF7"
slide.placeholders[1].text = "Panel quantity 42"
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    path = Path(tmp) / "panel.pptx"
    pr.save(str(path))
    text = MarkItDown(enable_plugins=False).convert(str(path)).text_content
w = docx.Document()
w.add_paragraph("Bill").style = "Heading 1"
t = w.add_table(2,2)
t.cell(1,0).text = "KNS"
b = io.BytesIO()
w.save(b)
b.seek(0)
out = docx.Document(b)
report({"201":["Valve QF7" in text, "Panel quantity 42" in text],
        "203":[out.paragraphs[0].style.name,out.tables[0].cell(1,0).text,len(out.tables[0].rows)]})
'''),
        "raster": py("Проверить OCR и найти два отдельных контура без обращения к сети", {
            "202":"47053", "223":[100,600]
        }, r'''
import cv2, numpy as np
from rapidocr import RapidOCR
canvas = np.full((120,460,3),255,np.uint8)
cv2.putText(canvas,"47053",(50,88),cv2.FONT_HERSHEY_SIMPLEX,3,(0,0,0),5,cv2.LINE_AA)
ocr = RapidOCR()
out = ocr(canvas, use_det=False, use_cls=False)
digits = ''.join(out.txts).strip()
m = np.zeros((100,120), dtype=np.uint8)
cv2.rectangle(m,(5,5),(15,15),255,-1)
cv2.rectangle(m,(50,20),(80,40),255,-1)
contours,_ = cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
report({"202":digits,"223":sorted(int(cv2.contourArea(c)) for c in contours)})
'''),
        "references": py("Разобрать опечатку в позиции и взвешенные связи схемы", {
            "204":["5SP-4416", True],"205":[["A","B","D"],5,False],"206":5
        }, r'''
from rapidfuzz import process, fuzz
import networkx as nx
from shapely import Polygon, box
item,score,_ = process.extractOne("5SP-44I6",["5SP-4416","K21","5SD-1911"],scorer=fuzz.ratio)
g = nx.DiGraph()
g.add_weighted_edges_from([("A","D",7),("A","B",2),("B","D",3)])
poly = Polygon([(0,0),(5,0),(5,5),(0,5)],holes=[[(2,2),(3,2),(3,3),(2,3)]])
report({"204":[item,score<100],
        "205":[nx.shortest_path(g,"A","D",weight="weight"),nx.shortest_path_length(g,"A","D",weight="weight"),nx.has_path(g,"D","A")],
        "206":poly.intersection(box(1,1,4,3)).area})
'''),
        "step": py("Сохранить и перечитать STEP, сверить объём прямоугольного тела", {"207":[1,120]}, r'''
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.STEPControl import STEPControl_Writer, STEPControl_Reader, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
import tempfile
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    f = str(Path(tmp) / "test.step")
    writer = STEPControl_Writer()
    assert writer.Transfer(BRepPrimAPI_MakeBox(4,5,6).Shape(),STEPControl_AsIs) == IFSelect_RetDone
    assert writer.Write(f) == IFSelect_RetDone
    reader = STEPControl_Reader()
    assert reader.ReadFile(f) == IFSelect_RetDone
    n = reader.TransferRoots()
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(reader.OneShape(),props)
    report({"207":[n,round(props.Mass(),6)]})
'''),
        "cad": py("Сверить слои DXF и найти незамкнутую сетку STL", {
            "208":["SCH", "Q7",1], "209":[True,False,24]
        }, r'''
import ezdxf, trimesh
d = ezdxf.new("R2010")
d.layers.add("SCH")
d.blocks.new("Q7").add_line((0,0),(2,4))
d.modelspace().add_blockref("Q7",(0,0),dxfattribs={"layer":"SCH"})
s = io.StringIO()
d.write(s)
s.seek(0)
check = ezdxf.read(s)
refs = list(check.modelspace().query("INSERT"))
mesh = trimesh.creation.box(extents=[2,3,4])
def reload_mesh(m):
    return trimesh.load(io.BytesIO(m.export(file_type="stl")),file_type="stl",force="mesh")
good = reload_mesh(mesh)
mesh.update_faces(list(range(1,len(mesh.faces))))
bad = reload_mesh(mesh)
report({"208":[refs[0].dxf.layer,refs[0].dxf.name,len(refs)],
        "209":[bool(good.is_watertight),bool(bad.is_watertight),round(float(good.volume),4)]})
'''),
        "math": py("Сверить размерность, спектр, разреженную систему и целочисленный минимум", {
            "212":[1.25, True], "213":[1,3], "214":[2,3], "215":[8,[0,4]], "230":True
        }, r'''
import numpy as np, pint, sympy
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import csc_matrix
from scipy.sparse.linalg import spsolve
u = pint.UnitRegistry()
rejected = False
try:
    (5*u.second).to("m")
except pint.DimensionalityError:
    rejected = True
eigs = np.linalg.eigvalsh([[2,1],[1,2]])
solution = spsolve(csc_matrix([[3.,1.],[1.,2.]]), [9.,8.])
opt = milp([5.,2.],integrality=[1,1],bounds=Bounds(0,10),constraints=LinearConstraint([2,1],4,np.inf))
assert opt.success
x = sympy.Symbol("x")
expr = sympy.diff((x**2+1)*sympy.sin(x), x)
report({"212":[(1250*u.mm).to("m").magnitude,rejected],
        "213":np.round(eigs,8).tolist(),"214":np.round(solution,8).tolist(),
        "215":[float(opt.fun),opt.x.tolist()],
        "230":sympy.simplify(expr-2*x*sympy.sin(x)-(x**2+1)*sympy.cos(x))==0})
'''),
        "parse": py("Отличить корректную функцию C++ от оборванного объявления без компиляции", {"221":[True,True]}, r'''
from tree_sitter import Language, Parser
import tree_sitter_cpp
p = Parser(Language(tree_sitter_cpp.language()))
tree = p.parse(b"int twice(int n) { return 2*n; }")
broken = p.parse(b"int main( {")
report({"221":[not tree.root_node.has_error and tree.root_node.children[0].type=="function_definition",broken.root_node.has_error]})
'''),
        "ffmpeg": py("Извлечь первый кадр двухцветного ролика и проверить его цвет", {"229":[64,48,True]}, r'''
import cv2, imageio_ffmpeg, numpy as np, subprocess as sp
exe = imageio_ffmpeg.get_ffmpeg_exe()
def video(*args, payload=None):
    return sp.run([exe,"-v","error","-nostdin",*args],shell=False,input=payload,
                  stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=15,
                  creationflags=sp.CREATE_NO_WINDOW).stdout
frames = bytes([255,0,0])*(64*48)+bytes([0,0,255])*(64*48)
clip = video("-f","rawvideo","-pix_fmt","rgb24","-s","64x48","-r","2","-i","pipe:0",
             "-c:v","ffv1","-threads","1","-f","matroska","pipe:1",payload=frames)
png = video("-i","pipe:0","-frames:v","1","-c:v","png","-f","image2pipe","pipe:1",payload=clip)
img = cv2.imdecode(np.frombuffer(png, np.uint8),cv2.IMREAD_COLOR)
b,g,r = map(int,img[5,5])
report({"229":[img.shape[1],img.shape[0],r>245 and max(g,b)<5]})
'''),
        "node": other("node", "Проверить JSON Schema, данные CSV и границы диапазона npm", {
            "218":[True,False,False],"219":[1,"a,b\nc","7",0],"220":[True,False,False]
        }, r'''
{
  const {default: Ajv} = await import("ajv");
  const {default: semver} = await import("semver");
  const {default: csv} = await import("papaparse");
  const check = new Ajv().compile({
    type: "object", required: ["count"], additionalProperties: false,
    properties: {count: {type:"integer", minimum:0}}
  });
  const parsed = csv.parse('label,qty\n"a,b\nc",7', {header:true});
  nodeRepl.write("VALUE:" + JSON.stringify({
    "218": [check({count:0}),check({count:"0"}),check({count:1,extra:true})],
    "219": [parsed.data.length,parsed.data[0].label,parsed.data[0].qty,parsed.errors.length],
    "220": ["2.3.1","3.0.0","2.4.0-rc.1"].map(v=>semver.satisfies(v,"^2.3.1"))
  }));
}
'''),
        "bun": other("bun", "Посчитать стоимость в TypeScript без округления промежуточных сумм", {
            "217":["70.40","1.01"]
        }, r'''
const {Decimal} = await import("decimal.js");
const entries: [number, string][] = [[3,"12.40"], [8,"4.15"]];
const sum = entries.reduce((s,[n,price])=>s.plus(new Decimal(price).times(n)),new Decimal(0));
console.log("VALUE:" + JSON.stringify({"217":[sum.toFixed(2),new Decimal("1.005").toFixed(2)]}))
''', source_type="typescript"),
        "powershell": other("powershell", "Проверить сценарий статически и прочитать сведения CIM", {
            "222":[True,True],"226":True
        }, r'''
$ErrorActionPreference = "Stop"
Import-Module PSScriptAnalyzer -ErrorAction Stop
$rule = 'PSAvoidUsingCmdletAliases'
$bad = @(Invoke-ScriptAnalyzer -ScriptDefinition 'gci -File' -IncludeRule $rule)
$good = @(Invoke-ScriptAnalyzer -ScriptDefinition 'Get-ChildItem -File' -IncludeRule $rule)
$os = Get-CimInstance -ClassName Win32_OperatingSystem -Property Version,BuildNumber
$value = @{
  "222" = @(($bad.Count -gt 0), ($good.Count -eq 0))
  "226" = ([version]$os.Version).Build -eq [int]$os.BuildNumber
}
[Console]::WriteLine("VALUE:" + (ConvertTo-Json -InputObject $value -Compress))
'''),
        "com": other("powershell", "Проверить версию только уже открытого экземпляра Excel", {
            "227":True
        }, r'''
$ErrorActionPreference = "Stop"
$app = $null
try {
  $app = [Runtime.InteropServices.Marshal]::GetActiveObject("Excel.Application")
  $major = ([version]$app.Version).Major
  [Console]::WriteLine("VALUE:" + (ConvertTo-Json -InputObject @{ "227" = ($major -gt 0) } -Compress))
} catch [Runtime.InteropServices.COMException] {
  if ($_.Exception.HResult -eq -2147221021) { [Console]::WriteLine("UNAVAILABLE:EXCEL_ROT") }
  else { throw }
} finally {
  if ($null -ne $app) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
}
''',mode='isolated'),
        "r": other("r", "Сгруппировать позиции в R с помощью data.table", {"228":[7,9]}, r'''
if (requireNamespace("data.table", quietly=TRUE)) {
  y <- data.table::data.table(panel=c("A","B","A","B"), qty=c(3,7,4,2))
  s <- y[, list(total=sum(qty)), by=panel][order(panel)]
  cat(sprintf('VALUE:{"228":[%d,%d]}\n',s$total[1],s$total[2]))
} else {cat("UNAVAILABLE:R_DATA_TABLE\n")}
''', mode="isolated"),
        "matlab": other("matlab", "Вычислить выход усилителя в несохранённой модели Simulink", {"216":42}, r'''
if isempty(ver('simulink')) || ~license('test','Simulink')
  fprintf('UNAVAILABLE:SIMULINK\n');
else
  [~,model] = fileparts(tempname);
  model = matlab.lang.makeValidName(model);
  new_system(model);
  closer = onCleanup(@() close_system(model,0));
  add_block('simulink/Sources/Constant',[model '/U'],'Value','7');
  add_block('simulink/Math Operations/Gain',[model '/K'],'Gain','6');
  add_block('simulink/Sinks/To Workspace',[model '/Data'],'VariableName','amp','SaveFormat','Array');
  add_line(model,'U/1','K/1');
  add_line(model,'K/1','Data/1');
  result = sim(model,'StopTime','1','ReturnWorkspaceOutputs','on');
  fprintf('VALUE:{"216":%.8g}\n',result.amp(end));
  clear closer
end
''', mode="isolated", timeout_ms=210000, yield_after_ms=12500),
        "files": other("node", "Найти точную строку ripgrep и сверить изменения Git без записи", {
            "224":[True,True], "225":[True,True]
        }, r'''
{
  const {promisify} = await import("node:util");
  const {execFile} = await import("node:child_process");
  const runFile = promisify(execFile);
  const invoke = async (program,args) => (await runFile(program,args,{
    shell:false,windowsHide:true,timeout:45000,maxBuffer:2097152
  })).stdout;
  const {paths,repo} = nativeValues;
  const common = ["--threads","2","--max-filesize","32M","-g","*.mjs","-g","*.py","-g","*.md","-g","*.txt","-g","*.json"];
  const list = x=>x.trim().split(/\r?\n/).filter(Boolean);
  const count = list(await invoke("rg",["--files",...common,...paths])).length;
  const hits = list(await invoke("rg",["-l","-F",...common,"--","mcp__native_js__js",...paths]));
  const diffs = await Promise.allSettled([
    invoke("git",["--no-optional-locks","-C",repo,"diff","--no-ext-diff","--name-only","--"]),
    invoke("git",["--no-optional-locks","-C",repo,"ls-files","--modified","--"])
  ]);
  if (diffs.some(s=>s.status!=="fulfilled")) throw Error("Неполный ответ Git");
  const [x,y] = diffs.map(s=>list(s.value).sort().join("\n"));
  nodeRepl.write("VALUE:" + JSON.stringify({"224":[count>=2000,hits.some(f=>/[\\/]roundtrip\.py$/i.test(f))],
    "225":[x===y,typeof x==="string"],"scanned":count,"hitCount":hits.length}));
}
''', inputs={"paths":[str(archive / n) for n in ("tests","docs","evidence")],"repo":str(checkout)})
    }


def exercise(turn, work, archive, checkout, groups, save):
    all_cases = cases(work, archive, checkout)
    items = groups or list(all_cases)
    assert len(set(items)) == len(items) and all(k in all_cases for k in items)
    # The spreadsheet is read by another runtime. All other inputs are isolated.
    results = []
    for name in items:
        spec, expected = all_cases[name]
        row = dict(name=name, language=spec["language"], title=spec["title"],
                   code=hashlib.sha256(spec["code"].encode()).hexdigest(), expected=expected, ok=False)
        try:
            src = '// @exec: {"yield_time_ms":60000}\nconst specs=' + pack([spec]) + ';\n' + script.split('\n',1)[1]
            reply, calls, ms = turn(spec['title'], src)
            first = calls[0]['arguments']
            assert first['code'] == spec['code'] and first['language'] == spec['language']
            assert all('job_id' in c['arguments'] and 'code' not in c['arguments'] for c in calls[1:])
            v, = result(reply)
            row.update(ms=round(ms,1), calls=len(calls), waits=v.get("waits",0))
            assert len(calls) == row["waits"]+1 and not v.get("failed") and v.get("exit") in (0,None), str(v)[-600:]
            output = v["out"]
            signals = re.findall(r"UNAVAILABLE:([A-Z_]+)",output)
            if signals:
                assert (name,signals) in (("r",["R_DATA_TABLE"]), ("matlab",["SIMULINK"]), ("com",["EXCEL_ROT"]))
                row["unavailable"] = signals[0]
            else:
                decoded = json.loads(output.split("VALUE:")[-1])
                if name == "files":
                    row['filesScanned'] = decoded.pop('scanned')
                    row['filesMatched'] = decoded.pop('hitCount')
                row['observed'] = decoded
                row['ok'] = pack(dict(sorted(decoded.items()))) == pack(dict(sorted(expected.items())))
                if not row['ok'] and decoded == expected:
                    def values(x):
                        if isinstance(x,list): return [values(v) for v in x]
                        if isinstance(x,dict): return {k:values(v) for k,v in x.items()}
                        if type(x) in (int, float) and math.isfinite(x): return ('number',x)
                        return (type(x).__name__,x)
                    row['ok'] = values(decoded) == values(expected)
        except Exception as e:
            row['error'] = str(e)[-600:]
        results.append(row)
        save(row)
    return results
