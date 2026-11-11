"""Fail closed; never overwrite an approved artifact before validating its replacement."""
import hashlib,os,tempfile
from pathlib import Path

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def verify(path,expected):
 if not expected or digest(path)!=expected:raise ValueError('missing or mismatched approved SHA-256')
def publish(destination,expected,writer):
 destination=Path(destination)
 if not expected:raise ValueError('missing approved SHA-256')
 fd,name=tempfile.mkstemp(prefix=destination.stem+'-',suffix='.onnx',dir=destination.parent);os.close(fd);temporary=Path(name)
 try:
  writer(temporary);verify(temporary,expected);os.replace(temporary,destination)
 finally:
  temporary.unlink(missing_ok=True)
