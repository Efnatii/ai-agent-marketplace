"""Read STEP using installed Open CASCADE bindings and produce a bounded geometry receipt.

Run in a dedicated Native Python lane. Set the module search path only to your reviewed
CAD environment before running the example. The STEP file is never opened for writing.
"""
from pathlib import Path
import hashlib,sys,json,time,contextlib,os
def sha(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def triangulate(shape):
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    mesh=BRepMesh_IncrementalMesh(shape,0.45,False,0.34,False)
    if not mesh.IsDone():raise RuntimeError('triangulation failed')
    explorer=TopExp_Explorer(shape,TopAbs_FACE)
    vertices=[];faces=[]
    while explorer.More():
        face=TopoDS.Face_s(explorer.Current());pos=TopLoc_Location()
        t=BRep_Tool.Triangulation_s(face,pos)
        if t is None:raise RuntimeError('unmeshed face')
        first=len(vertices)-1
        for ix in range(1,t.NbNodes()+1):
            v=t.Node(ix).Transformed(pos.Transformation())
            vertices.append([round(n,5)for n in(v.X(),v.Y(),v.Z())])
        for it in range(1,t.NbTriangles()+1):
            inds=[first+i for i in t.Triangle(it).Get()]
            if face.Orientation()==TopAbs_REVERSED:inds.reverse()
            faces.append(inds)
        if len(faces)>340 or len(vertices)>990:return None
        explorer.Next()
    if not vertices or not faces:return None
    return dict(vertices=vertices,faces=faces)
def analyze(path,expected=None):
    import OCP
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    path=Path(path).resolve(strict=True);start=time.perf_counter()
    before=sha(path)
    if expected and expected!=before:raise ValueError('Версия STEP изменилась.')
    reader=STEPControl_Reader()
    if reader.ReadFile(str(path))!=IFSelect_RetDone:raise RuntimeError('Open CASCADE could not read STEP')
    reader.SetSystemLengthUnit(1.0)
    roots=reader.NbRootsForTransfer()
    if not roots or reader.TransferRoots()!=roots:raise RuntimeError('Incomplete root transfer')
    model=reader.OneShape()
    if model.IsNull():raise RuntimeError('No geometry')
    bb=Bnd_Box();BRepBndLib.Add_s(model,bb,False)
    exp=TopExp_Explorer(model,TopAbs_SOLID);n=0;part=None;index=None
    while exp.More():
        n+=1
        if part is None:
            part=triangulate(exp.Current())
            if part:index=n
        exp.Next()
    if n==0 or not part:raise RuntimeError('No solid for compact view')
    if sha(path)!=before:raise ValueError('STEP изменился во время анализа.')
    limits=bb.Get()
    return {'source':path.name,'hash':before,'reader':'Open CASCADE','bindings':getattr(OCP,'__version__',''),
            'roots':roots,'solid_occurrences':n,'bounds_mm':[round(x,4)for x in limits],
            'size_mm':[round(x-y,4)for x,y in zip(limits[3:],limits[:3])],
            'mesh_solid_index':index,'mesh':part,'elapsed':round(time.perf_counter()-start,4)}
if __name__=='__main__':
    result=analyze(sys.argv[1],sys.argv[2]if len(sys.argv)>2 else None)
    print(json.dumps(result,ensure_ascii=False,separators=(',',':')))
