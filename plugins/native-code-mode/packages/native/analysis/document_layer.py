"""Build an offline, relocatable Python library from an audited source and the optional OCR asset."""
from pathlib import Path
import hashlib, json,re,os
from uuid import uuid4


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(p):
    if not p.is_absolute() or p.resolve()!=p or p.is_symlink():
        raise ValueError("Expected physical location: "+str(p))
    return p


def write_atomic(file, data):
    checked(file)
    temp = file.with_name(file.name+"."+uuid4().hex+".part")
    try:
        with temp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(file)
    finally:
        if temp.is_file():
            checked(temp).unlink()


def install_documents(python, model):
    base=checked(Path(python))
    source=Path(__file__).resolve().parent/"native_documents.py"
    text=source.read_text(encoding="utf8")
    rev=re.search(r'^__version__ = "(\d+\.\d+\.\d+)"',text,re.M)[1]
    expected=re.search(r'^_CYRILLIC = "([0-9a-f]{64})"',text,re.M)[1]
    if sha(model)!=expected:
        raise ValueError("Unexpected Cyrillic model")
    folder="documents-"+sha(source)[:16]
    layer=checked(base/"NativePacks"/folder)
    layer.mkdir(exist_ok=True,parents=True)
    meta=layer/f"native_documents-{rev}.dist-info"
    checked(meta).mkdir(exist_ok=True)
    files={layer/"native_documents.py":source.read_bytes(),
        layer/"ru-ocr.onnx":Path(model).read_bytes(),
        meta/"METADATA":("Metadata-Version: 2.1\nName: native-documents\nVersion: "+rev+"\nSummary: Local document extraction for Native\n\n").encode(),
        meta/"INSTALLER":b"Native\n",
        meta/"top_level.txt":b"native_documents\n"}
    for p, data in files.items():
        checked(p)
        if not p.exists():
            with p.open("xb") as f:
                f.write(data)
        if sha(p)!=hashlib.sha256(data).hexdigest():
            raise ValueError("File conflict: "+str(p))
    link=checked(base/"Lib/site-packages/native-documents.pth")
    link.parent.mkdir(exist_ok=True,parents=True)
    if link.exists() and not re.fullmatch(rb"\.\./\.\./NativePacks/documents-[0-9a-f]{16}\r?\n",link.read_bytes()):
        raise ValueError("Unexpected document pointer")
    write_atomic(link,("../../NativePacks/"+folder+"\n").encode("ascii"))
    return {"folder":folder,"version":rev,"hash":sha(source),"model":expected}
