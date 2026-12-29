assert not app7.Visible and app7.Documents.Count == 0
src=Path(read_paths[0])
h=hashlib.sha256(src.read_bytes()).hexdigest()
doc=open_document_read_only(str(src),visible=False)
d3=win32com.client.CastTo(doc,'IKompasDocument3D')
top=d3.TopPart
parts=top.Parts
data=[]
for i in range(parts.Count):
    item=parts.Part(i)
    data.append([str(item.Name),str(item.Marking)])
assert len(data)>0 and all(n or d for n,d in data)
result=dict(total=parts.Count,members=data,saved=not doc.Changed,matching=Path(doc.PathName).name==src.name,identical=h==hashlib.sha256(src.read_bytes()).hexdigest(),digest=h)
