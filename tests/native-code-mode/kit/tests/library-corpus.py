"""Read a real user-selected STEP and PDF corpus without loading a GUI or publishing their contents."""
import sys
sys.dont_write_bytecode=True
import hashlib, json, time, os
from pathlib import Path
def digest(p):
    with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def main():
    assert __debug__
    import psutil
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    import native_documents as d
    p=psutil.Process()
    out={'passed':[],'inputs':[]}
    def check(k,cond):
        if not cond:raise AssertionError(k)
        out['passed'].append(k)
    examples=map(Path,sys.argv[2:])
    def record(file):
        h=digest(file)
        t=time.perf_counter()
        item=dict(sha256=h,ext=file.suffix.lower(),bytes=file.stat().st_size)
        out['inputs'].append(item)
        if item['ext']=='.step':
            if file.stat().st_size>64*1024**2:
                check('capacity', psutil.virtual_memory().available>7*1024**3)
            reader=STEPControl_Reader()
            check('read-step',reader.ReadFile(str(file))==IFSelect_RetDone)
            item.update(roots=reader.NbRootsForTransfer(),entities=reader.Model().NbEntities())
            check('roots',item['roots']>=1 and item['entities']>item['roots'])
            if file.stat().st_size<10*1024**2:
                check('solid',reader.TransferRoots()>0)
                bb=Bnd_Box()
                BRepBndLib.Add_s(reader.OneShape(),bb)
                check('bounds',not bb.IsVoid() and all(bb.CornerMax().Coord(i)>bb.CornerMin().Coord(i)for i in (1,2,3)))
                item['geometry']=True
            else:item['geometry']=False
        elif item['ext']=='.pdf':
            pages=list(d.iter_sections(file,ocr='auto'))
            item.update(pages=len(pages),ocr=sum(t.get('extraction')=='ocr'for t in pages),chars=sum(len(t['text'])for t in pages))
            check('pdf-pages',item['pages']>=1 and item['chars']>0)
            check('pdf-anchors',[a['page']for a in pages]==list(range(1,item['pages']+1)))
            chunks=d.batches(file,limit=1024,ocr='auto')
            rebuilt=[]
            for v in chunks:
                check_page=(v['sha256']==h and sum(len(x['text']) for x in v['parts'])<=1024)
                if not check_page:raise AssertionError('page invariant')
                rebuilt.extend(x['text'] for x in v['parts'])
            check('pdf-exhaustion',''.join(rebuilt)==''.join(t['text']for t in pages))
        else:raise ValueError('Input type')
        check('unchanged',digest(file)==h)
        item.update(ms=round(1000*(time.perf_counter()-t),2),peak_mib=getattr(p.memory_info(),'peak_wset',p.memory_info().rss)>>20)
    for f in examples:record(f)
    check('formats',len(set(t['ext']for t in out['inputs']))==2)
    print('NATIVE_EVIDENCE '+json.dumps(out,separators=(',',':')))
if __name__=='__main__':main()
