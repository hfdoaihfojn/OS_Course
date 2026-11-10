"""Pinned official downloads. Weights remain in ignored .local; no public redistribution."""
import argparse, hashlib, json, time, urllib.request, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / '.local/m2'
LOCK = ROOT / 'docs/models/model-lock.json'
SOURCES = ROOT / 'docs/models/source-lock.json'
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def fetch(url, dest, expected=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and expected and digest(dest) == expected: return
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'FaceOSLab-M2'})
            with urllib.request.urlopen(req, timeout=90) as r, dest.with_suffix(dest.suffix+'.part').open('wb') as f:
                while chunk := r.read(1024*1024): f.write(chunk)
            dest.with_suffix(dest.suffix+'.part').replace(dest)
            if expected and digest(dest) != expected: raise ValueError('SHA256 mismatch: '+str(dest))
            return
        except Exception as e: last=e; time.sleep(attempt+1)
    raise RuntimeError(f'Download failed {url}: {last}')
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--record-initial-hashes',action='store_true');args=parser.parse_args()
    if not LOCK.exists() and not args.record_initial_hashes: raise RuntimeError('Missing committed lock')
    for source in json.loads(SOURCES.read_text(encoding='utf-8')):
        for f in source['source_files']:
            fetch(f"https://raw.githubusercontent.com/{source['repo']}/{source['commit']}/{f}", CACHE/'upstream'/source['id']/f, source.get('source_sha256',{}).get(f))
    hf='e710f4647ac4dde011c13f82224539d24800ab92'
    mini='b6d5f04ad78778917853b25c778acef6d5626d15'
    entries=[
      {'id':'scrfd_500m_kps','url':'https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_sc.zip','archive_member':'det_500m.onnx','file':'det_500m.onnx','license':'InsightFace pretrained models: non-commercial research only; code MIT; no model redistribution in this repository'},
      {'id':'edgeface_xxs','url':f'https://huggingface.co/Idiap/EdgeFace-XXS/resolve/{hf}/edgeface_xxs.pt','file':'edgeface_xxs.pt','license':'Weights: CC-BY-NC-SA-4.0 (Idiap model card); source: BSD-3-Clause'},
      {'id':'minifas_v2','url':f'https://raw.githubusercontent.com/minivision-ai/Silent-Face-Anti-Spoofing/{mini}/resources/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth','file':'2.7_80x80_MiniFASNetV2.pth','license':'Official repository Apache-2.0; no separate checkpoint exception found; retain notices; no weights committed'},
      {'id':'minifas_v1se_reference','url':f'https://raw.githubusercontent.com/minivision-ai/Silent-Face-Anti-Spoofing/{mini}/resources/anti_spoof_models/4_0_0_80x80_MiniFASNetV1SE.pth','file':'4_0_0_80x80_MiniFASNetV1SE.pth','license':'Official repository Apache-2.0; auxiliary fusion reference, not substitute for V2'}]
    previous={x['id']:x for x in json.loads(LOCK.read_text(encoding='utf-8'))['models']} if LOCK.exists() else {}
    for e in entries:
        old=previous.get(e['id'],{});target=CACHE/'weights'/e['file']
        if 'archive_member' in e:
            archive=CACHE/'downloads/buffalo_sc.zip';fetch(e['url'],archive,old.get('archive_sha256'))
            with zipfile.ZipFile(archive) as z:
                member=next(n for n in z.namelist() if n.split('/')[-1]==e['archive_member'])
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(member))
            e['archive_sha256']=digest(archive)
        else:fetch(e['url'],target,old.get('sha256'))
        e['sha256']=digest(target);e['bytes']=target.stat().st_size
        if old.get('sha256') and old['sha256']!=e['sha256']:raise ValueError('Weight changed: '+e['id'])
        print(e['id'],e['sha256'],e['bytes'],flush=True)
    if args.record_initial_hashes and not LOCK.exists():
        LOCK.write_text(json.dumps({'schema_version':1,'purpose':'local non-commercial educational research; no redistribution approval inferred','models':entries},ensure_ascii=False,indent=2),encoding='utf-8')
    license_dir=ROOT/'docs/models/licenses';license_dir.mkdir(parents=True,exist_ok=True)
    for name in ['edgeface','minifas','insightface']:
        src=CACHE/'upstream'/name/'LICENSE'
        if src.exists():(license_dir/(name+'-LICENSE.txt')).write_bytes(src.read_bytes())
    fetch(f'https://huggingface.co/Idiap/EdgeFace-XXS/resolve/{hf}/README.md',license_dir/'edgeface-weight-model-card.md')
    fetch(f'https://huggingface.co/Idiap/EdgeFace-XXS/resolve/{hf}/edgeface_xxs_checksum.txt',license_dir/'edgeface-publisher-checksum.txt')
    (license_dir/'insightface-README.md').write_bytes((CACHE/'upstream/insightface/README.md').read_bytes())
if __name__=='__main__':main()
