"""Round-trip native geometry, electrical data and local file formats on synthetic data."""
import sys
sys.dont_write_bytecode=True
import tempfile, json, hashlib, os, math, time
from pathlib import Path

def main():
    assert __debug__
    os.environ.update(MPLBACKEND="Agg",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.STEPControl import STEPControl_Writer, STEPControl_Reader, STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.IGESControl import IGESControl_Writer, IGESControl_Reader
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepCheck import BRepCheck_Analyzer
    checks=[]
    evidence={}
    def test(key,c,value=None):
        if not c:raise AssertionError((key,str(value)[:140]))
        checks.append(key)
        if value is not None:evidence[key]=value
    def size(shape):
        bounds=Bnd_Box()
        BRepBndLib.Add_s(shape,bounds)
        low,high=bounds.CornerMin(),bounds.CornerMax()
        return [round(high.Coord(i)-low.Coord(i),4)for i in (1,2,3)]
    def volume(shape):
        p=GProp_GProps()
        BRepGProp.VolumeProperties_s(shape,p)
        return p.Mass()
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]),prefix='geom-')as tmp:
        p=Path(tmp)
        shape=BRepPrimAPI_MakeBox(80.0,120.0,40.0).Shape()
        step=p/'panel.step'
        sw=STEPControl_Writer()
        test('step-transfer',sw.Transfer(shape,STEPControl_AsIs)==IFSelect_RetDone)
        test('step-write',sw.Write(str(step))==IFSelect_RetDone)
        sr=STEPControl_Reader()
        test('step-read',sr.ReadFile(str(step))==IFSelect_RetDone and sr.TransferRoots()==1)
        copy=sr.OneShape()
        test('step-valid',BRepCheck_Analyzer(copy).IsValid())
        test('box-mm',size(copy)==[80,120,40],size(copy))
        test('volume-mm3',math.isclose(volume(copy),80*120*40,rel_tol=1e-8),round(volume(copy),3))
        iges=p/'panel.igs'
        iw=IGESControl_Writer()
        test('iges-write',iw.AddShape(shape)and iw.Write(str(iges)))
        ir=IGESControl_Reader()
        test('iges-read',ir.ReadFile(str(iges))==IFSelect_RetDone and ir.TransferRoots()>0)
        dims=size(ir.OneShape())
        test('iges-mm',dims==[80,120,40],dims)
        import ezdxf
        doc=ezdxf.new('R2018')
        m=doc.modelspace()
        m.add_lwpolyline([(0,0),(80,0),(80,120),(0,120)],close=True)
        m.add_text("ЩСН-01")
        doc.saveas(p/'panel.dxf')
        m=ezdxf.readfile(p/'panel.dxf').modelspace()
        test('dxf-cyrillic',m.query('TEXT').first.dxf.text=="ЩСН-01")
        from shapely.geometry import Polygon
        poly=Polygon(m.query('LWPOLYLINE').first.get_points('xy'))
        test('drawing-area-mm2',poly.area==9600,poly.area)
        import ifcopenshell as ifc
        f=ifc.file(schema='IFC4')
        uid=ifc.guid.new()
        f.create_entity("IfcElectricDistributionBoard", GlobalId=uid, Name="ЩСН-01")
        f.write(str(p/'panel.ifc'))
        test('ifc-id',ifc.open(str(p/'panel.ifc')).by_guid(uid).Name=='ЩСН-01')
        import schemdraw,schemdraw.elements as elm
        d=schemdraw.Drawing(canvas='svg',show=False)
        d.add(elm.SourceV().up())
        d.add(elm.Resistor().right().label('R1'))
        d.add(elm.Resistor().down().label('R2'))
        d.add(elm.Line().left())
        img=d.get_imagedata('svg')
        test('electrical-svg',b'<svg'in img and len(img)>500,len(img))
        import networkx as nx
        graph=nx.Graph()
        graph.add_weighted_edges_from([('IN','QF',1),('QF','AUX',3),('IN','TR',3),('TR','AUX',2)])
        route=nx.shortest_path(graph,'IN','AUX',weight='weight')
        test('wiring-route',route==['IN','QF','AUX'],route)
        from pint import UnitRegistry
        u=UnitRegistry()
        r=(24*u.volt/(8*u.milliampere)).to(u.kiloohm)
        test('units-kohm',math.isclose(r.magnitude,3.0),r.magnitude)
        from sympy import symbols,solve
        v=symbols('v')
        ratio=solve((24-v)/20-v/10,v)
        test('symbolic-divider',ratio==[8],str(ratio[0]))
        import duckdb,polars as pl
        table=pl.DataFrame({'item':['QF','TR','QF'],'qty':[17,2,3]})
        data=p/'parts.parquet'
        table.write_parquet(data)
        with duckdb.connect(config={'threads':2,'autoinstall_known_extensions':False})as conn:
            count=conn.execute("select sum(qty) from read_parquet(?) where item='QF'",[str(data)]).fetchone()[0]
        test('parquet-sql',count==20,count)
        from rapidfuzz.fuzz import ratio
        test('matching',ratio('Автомат QF1','Автомат QF2')>80)
        import pefile
        binary=pefile.PE(sys.executable,fast_load=True)
        try:test('pe-local-header',binary.DOS_HEADER.e_magic==0x5A4D and binary.FILE_HEADER.NumberOfSections>0,binary.FILE_HEADER.NumberOfSections)
        finally:binary.close()
        from construct import Struct, Const, Int16ul, Array
        packet=Struct('head'/Const(b'KNS1'),'items'/Array(3,Int16ul))
        data=packet.build(dict(items=[18,55,144]))
        test('binary-layout',list(packet.parse(data)['items'])==[18,55,144])
        import bitstruct
        bits=bitstruct.pack('u5u3',17,3)
        test('bits',bitstruct.unpack('u5u3',bits)==(17,3))
        import filetype
        test('local-file-magic',filetype.guess(Path(sys.executable).read_bytes()[:512]).extension=='exe')
        import tree_sitter_python
        from tree_sitter import Language, Parser
        tree=Parser(Language(tree_sitter_python.language())).parse(b'print(42)\n')
        test('syntax-tree',tree.root_node.child_count==1 and not tree.root_node.has_error)
        import msg_parser, dissect.eventlog, dissect.regf, cascadio
        test('new-receivers',all(x.__file__ for x in (msg_parser,dissect.eventlog,dissect.regf,cascadio)))
    print('NATIVE_EVIDENCE '+json.dumps(dict(passed=checks,facts=evidence),ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':main()
