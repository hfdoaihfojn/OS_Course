"""Export pinned models; validate upstream -> desktop ORT; generate identical Android fixtures."""
from artifact_guard import publish,publish_validated
import subprocess
import sys,json,hashlib,importlib.util,shutil,datetime,platform
from pathlib import Path
import numpy as np
import torch,onnx,onnxruntime as ort,cv2
from contracts import prepare,softmax,metrics,crop_box,describe_contract
ROOT=Path(__file__).resolve().parents[2];LOCAL=ROOT/'.local/m2';EVIDENCE=ROOT/'docs/evidence/m2'/('desktop-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));APPROVED_ASSETS=LOCAL/'android-assets/m2';ASSETS=LOCAL/'staging'/EVIDENCE.name
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def session(path):
 o=ort.SessionOptions();o.intra_op_num_threads=1;o.inter_op_num_threads=1
 return ort.InferenceSession(str(path),o,providers=['CPUExecutionProvider'])
def load_torch(mid,weight):
 if mid=='edgeface_xxs':
  sys.path.insert(0,str(LOCAL/'upstream/edgeface'));from backbones import get_model
  model=get_model('edgeface_xxs')
 else:
  m=module('minifas_models',LOCAL/'upstream/minifas/src/model_lib/MiniFASNet.py')
  model=(m.MiniFASNetV2 if mid=='minifas_v2' else m.MiniFASNetV1SE)(conv6_kernel=(5,5))
 state=torch.load(weight,map_location='cpu',weights_only=True)
 state={k.removeprefix('module.'):v for k,v in state.items()}
 model.load_state_dict(state,strict=True);return model.eval()
def upstream_preprocess(mid,rgb,bbox):
 if mid=='edgeface_xxs':
  from torchvision import transforms
  from PIL import Image
  return transforms.Compose([transforms.ToTensor(),transforms.Normalize([.5]*3,[.5]*3)])(Image.fromarray(rgb))[None].numpy()
 if mid.startswith('minifas'):
  m=module('upstream_crop',LOCAL/'upstream/minifas/src/generate_patches.py')
  f=module('upstream_to_tensor',LOCAL/'upstream/minifas/src/data_io/functional.py')
  scale=2.7 if mid=='minifas_v2' else 4.
  return f.to_tensor(m.CropImage().crop(rgb[:,:,::-1].copy(),bbox,scale,80,80))[None].numpy()
 h,w,_=rgb.shape
 if h/w>1: nh=640;nw=int(nh/(h/w))
 else:nw=640;nh=int(nw*(h/w))
 bgr=np.zeros((640,640,3),np.uint8);bgr[:nh,:nw]=cv2.resize(rgb[:,:,::-1],(nw,nh))
 return cv2.dnn.blobFromImage(bgr,1/128,(640,640),(127.5,)*3,swapRB=True)
def main():
 torch.set_num_threads(1);torch.manual_seed(20261110);np.random.seed(20261110)
 ASSETS.mkdir(parents=True,exist_ok=True);EVIDENCE.mkdir(parents=True,exist_ok=True)
 policy=json.loads((ROOT/'docs/models/tolerances.json').read_text(encoding='utf-8-sig'));atol=policy['raw_fp32']['atol'];rtol=policy['raw_fp32']['rtol']
 lock=json.loads((ROOT/'docs/models/model-lock.json').read_text(encoding='utf-8'))
 specs=[];results=[];cases=[];raw={};pad_probs={};all_pass=True
 for entry in lock['models']:
  mid=entry['id'];weight=LOCAL/'weights'/entry['file'];assert sha(weight)==entry['sha256']
  dim=640 if mid=='scrfd_500m_kps' else 112 if mid=='edgeface_xxs' else 80
  model_path=ASSETS/(mid+'.onnx');model=None
  if mid=='scrfd_500m_kps':
   graph=onnx.load(weight)
   for d,n in zip(graph.graph.input[0].type.tensor_type.shape.dim,[1,3,640,640]):d.ClearField('dim_param');d.dim_value=n
   publish(model_path,entry.get('converted_onnx_sha256'),lambda temporary:onnx.save(graph,temporary))
  else:
   model=load_torch(mid,weight)
   def write_model(temporary):
    with torch.no_grad():torch.onnx.export(model,torch.zeros(1,3,dim,dim),str(temporary),opset_version=17,input_names=['input'],output_names=['embedding' if mid=='edgeface_xxs' else 'logits'],do_constant_folding=True,dynamo=False)
   publish(model_path,entry.get('converted_onnx_sha256'),write_model)
  graph=onnx.load(model_path);onnx.checker.check_model(graph);sess=session(model_path)
  inp=sess.get_inputs()[0];names=[o.name for o in sess.get_outputs()]
  if mid=='scrfd_500m_kps':assert len(names)==9,'KPS contract requires 9 outputs'
  spec={'id':mid,'weight_sha256':entry['sha256'],'onnx_sha256':sha(model_path),'onnx_bytes':model_path.stat().st_size,'input_name':inp.name,'input_shape':[1,3,dim,dim],'input_dtype':'float32','output_names':names,'output_metadata':[{'name':o.name,'shape':o.shape,'dtype':o.type} for o in sess.get_outputs()],'opset':[{ 'domain':o.domain,'version':o.version} for o in graph.opset_import],'ir_version':graph.ir_version,'operators':sorted(set(n.op_type for n in graph.graph.node)),'execution_provider':'CPUExecutionProvider','intra_threads':1,'reference':'official ONNX graph + official SCRFD reference (not PyTorch checkpoint)' if mid=='scrfd_500m_kps' else 'official PyTorch architecture; strict state_dict; eval; CPU FP32','onnx_contains_softmax':any(n.op_type=='Softmax' for n in graph.graph.node)}
  spec['preprocessing_and_postprocessing']=describe_contract(mid)
  spec['source_lock']='source-lock.json';spec['weight_lock']='model-lock.json#'+mid;spec['license']=entry['license']
  ref_session=session(weight) if mid=='scrfd_500m_kps' else None
  rng=np.random.default_rng(20261110)
  tensors=[('zero',np.zeros((1,3,dim,dim),np.float32)),('seeded',rng.uniform(0,255,(1,3,dim,dim)).astype(np.float32))]
  if not mid.startswith('minifas'):tensors[1]=(tensors[1][0],(tensors[1][1]/127.5-1).astype(np.float32))
  ih,iw=(112,112) if mid=='edgeface_xxs' else (240,320)
  yy,xx=np.mgrid[:ih,:iw];rgb=np.stack([(xx*3+yy)%256,(yy*5+17)%256,(xx+yy*7+93)%256],axis=-1).astype(np.uint8)
  image_file=mid+'-pattern.rgb';(ASSETS/image_file).write_bytes(rgb.tobytes())
  boxes=[('image_center',[120,80,48,60]),('image_edge',[0,0,35,45])] if mid.startswith('minifas') else [('image',None)]
  image_meta={}
  for label,box in boxes:
   portable=prepare(mid,rgb,box);official=upstream_preprocess(mid,rgb,box)
   pixel_error=float(np.abs(portable-official).max());bound=1/128+1e-7 if mid=='scrfd_500m_kps' else 1e-7 if mid=='edgeface_xxs' else 1.
   assert pixel_error<=bound+1e-7,(mid,pixel_error,bound)
   image_meta[label]={'image_file':image_file,'width':iw,'height':ih,'bbox':box,'preprocessing_upstream_max_abs':pixel_error,'preprocessing_bound':bound}
   if box:
    m=module('crop_check',LOCAL/'upstream/minifas/src/generate_patches.py');scale=2.7 if mid=='minifas_v2' else 4.
    assert crop_box(iw,ih,box,scale)==m.CropImage._get_new_box(iw,ih,box,scale)
   tensors.append((label,portable))
  for label,x in tensors:
   with torch.no_grad():reference=ref_session.run(None,{ref_session.get_inputs()[0].name:x}) if ref_session else [model(torch.from_numpy(x)).numpy()]
   actual=sess.run(names,{inp.name:x});measurement=[metrics(r,a,atol,rtol) for r,a in zip(reference,actual)]
   record={'model':mid,'case':label,'outputs':measurement,'pass':all(m['pass'] for m in measurement)}
   if mid=='edgeface_xxs':
    r,a=reference[0].ravel().astype(float),actual[0].ravel().astype(float)
    cosine=float(1-np.dot(r,a)/(np.linalg.norm(r)*np.linalg.norm(a)));record['cosine_difference']=cosine;record['pass'] &= abs(cosine)<=policy['embedding_cosine_difference_max'];assert r.size==512
   if mid.startswith('minifas'):
    rp,ap=softmax(reference[0]),softmax(actual[0]);record['probability']=metrics(rp,ap,atol,rtol);record['class_equal']=int(rp.argmax())==int(ap.argmax());record['pass'] &= record['probability']['pass'] and record['class_equal'];assert actual[0].shape==(1,3)
    if label.startswith('image'):pad_probs[mid,label]=ap.tolist()
   case_id=mid+'__'+label;input_file=case_id+'.f32';(ASSETS/input_file).write_bytes(x.astype('<f4').tobytes())
   outputs=[]
   for j,(name,r,a) in enumerate(zip(names,reference,actual)):
    out_file=case_id+f'__out{j}.f32';(ASSETS/out_file).write_bytes(a.astype('<f4').tobytes());outputs.append({'name':name,'shape':list(a.shape),'file':out_file,'sha256':sha(ASSETS/out_file)})
    raw[case_id+f'__reference_{j}']=r;raw[case_id+f'__ort_{j}']=a
   cases.append({'id':case_id,'model':mid,'input_file':input_file,'input_sha256':sha(ASSETS/input_file),'outputs':outputs,**image_meta.get(label,{})})
   results.append(record);all_pass &= record['pass'];print(mid,label,record,flush=True)
  specs.append(spec)
 fusion=[]
 for label in ['image_center','image_edge']:
  a=np.array(pad_probs['minifas_v2',label]);b=np.array(pad_probs['minifas_v1se_reference',label]);avg=(a+b)/2
  assert np.allclose(avg.sum(axis=-1),1.,atol=1e-6)
  assert np.allclose(avg,(a+b)*.5,atol=1e-12)
  fusion.append({'case':label,'v2_scale':2.7,'v1se_scale':4.,'single_v2':a.tolist(),'v1se':b.tolist(),'official_two_model_average':avg.tolist(),'single_class':int(a.argmax()),'fusion_class':int(avg.argmax()),'real_class_index':1,'accuracy_claim':None})
 (EVIDENCE/'desktop-report.json').write_text(json.dumps({'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'python':platform.python_version(),'torch':torch.__version__,'onnx':onnx.__version__,'ort':ort.__version__,'tolerances_sha256':sha(ROOT/'docs/models/tolerances.json'),'tolerances':policy,'model_lock':lock,'model_lock_sha256':sha(ROOT/'docs/models/model-lock.json'),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'git_diff':subprocess.check_output(['git','diff'],cwd=ROOT,text=True),'script_sha256':sha(Path(__file__)),'synthetic_only':True,'all_pass':all_pass,'cases':results,'fusion_reference':fusion},indent=2),encoding='utf-8')
 np.savez_compressed(EVIDENCE/'desktop-raw-outputs.npz',**raw)
 report_path=EVIDENCE/'desktop-report.json';report=json.loads(report_path.read_text());report['reference_npz']=str((EVIDENCE/'desktop-raw-outputs.npz').relative_to(ROOT));report['reference_npz_sha256']=sha(EVIDENCE/'desktop-raw-outputs.npz');report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')

 suite={'reference_npz':str((EVIDENCE/'desktop-raw-outputs.npz').relative_to(ROOT)).replace('\\','/'),'reference_npz_sha256':sha(EVIDENCE/'desktop-raw-outputs.npz'),'tolerances_sha256':sha(ROOT/'docs/models/tolerances.json'),'model_lock_sha256':sha(ROOT/'docs/models/model-lock.json'),'schema':1,'models':specs,'cases':cases,'atol':atol,'rtol':rtol,'synthetic_only':True}
 (ASSETS/'suite.json').write_text(json.dumps(suite,indent=2),encoding='utf-8');(EVIDENCE/'fixture-manifest.json').write_text(json.dumps(suite,indent=2),encoding='utf-8')
 publish_validated(all_pass,ASSETS,APPROVED_ASSETS,ROOT/'docs/models/ModelSpec.json',json.dumps(specs,indent=2).encode('utf-8'))
if __name__=='__main__':main()
