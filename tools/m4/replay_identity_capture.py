"""Bound offline decision replay. Never an activation command or real-world acceptance claim."""
import json,hashlib
from replay_pilot import sequence
from calibration import replay_pad
from anonymous_identity import top_correct
from identity_sequence import evaluate

def identity_verdict(candidates, cosine, gap, threshold, margin):
 if candidates==0:return 'unknown'
 if cosine is None:return 'no_result'
 if cosine<threshold:return 'unknown'
 separated=(candidates==1 and gap is None) or (gap is not None and gap>0 and gap>=margin)
 return 'accepted' if separated else 'uncertain'

def capture_binding(capture):
 b=dict(alignment=capture['alignment'],matcher='max-template-cosine-l2-512-v1',pad='minifas-v2-context2.7-softmax1-window-v1',preprocessing='m2-edge-rgb-normalized-pad-bgr-v1',detector_postprocess='scrfd640-letterbox-raw-nms-v1')
 for path,model in [('m3/spec.json','scrfd_500m_kps'),('m4/edgeface_xxs.json','edgeface_xxs'),('m4/minifas_v2.json','minifas_v2')]:
  spec=capture['assets'][path];b[model+'_onnx']=spec['onnx_sha256'];b[model+'_weights']=spec['weight_sha256']
 return b

def replay(raw_capture, raw_config, config_sha256, mapping, truth, rules, *, assets_sha256, allow_synthetic=False):
 digest=hashlib.sha256(raw_config).hexdigest()
 if digest!=config_sha256:raise ValueError('frozen configuration digest mismatch')
 capture=json.loads(raw_capture);config=json.loads(raw_config)
 seq=sequence(capture,allow_synthetic=allow_synthetic)
 if capture.get('contract_revision')!=2:raise ValueError('revision 2 required')
 if config.get('synthetic_only') is not capture['synthetic_only']:raise ValueError('synthetic provenance mismatch')
 actual=hashlib.sha256(json.dumps(capture['assets'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if actual!=assets_sha256:raise ValueError('capture asset digest mismatch')
 if config.get('schema')==1:
  if config.get('binding')!=capture_binding(capture):raise ValueError('formal artifact model/preprocessing binding mismatch')
 else:
  if config.get('capture_assets_sha256')!=actual:raise ValueError('frozen model assets mismatch')
  if config.get('alignment')!=capture['alignment']:raise ValueError('alignment mismatch')
 if truth.get('camera_session')!=capture['camera_session'] or truth.get('attempt')!=capture['attempt']:raise ValueError('truth binding mismatch')
 if mapping.get('camera_session')!=capture['camera_session'] or mapping.get('schema')!='m4-candidate-map-v1':raise ValueError('mapping mismatch')
 if truth.get('label') not in ('known','unknown') or (truth['label']=='known' and not truth.get('expected_template_id')) or (truth['label']=='unknown' and truth.get('expected_template_id') is not None):raise ValueError('explicit anonymous truth required')
 c=config['candidate'];t=config['temporal']
 if not (-1<=c['identity_threshold']<=1 and 0<c['margin']<=2 and 0<=c['attack']<c['live']<=1):raise ValueError('invalid thresholds')
 if type(t['samples']) is not int or t['samples']<2 or not 0<t['max_gap_ms']<=t['window_ms']:raise ValueError('invalid temporal rules')
 pad=replay_pad(seq,t,c['live'],c['attack'])
 decisions=[]
 for source,p,state in zip(capture['rows'],seq,pad['events']):
  result='insufficient';accepted=None
  if source['cosine'] is not None:top_correct(capture,source,mapping,truth)
  if source['outcome']!='MODEL_RESULT':result=source['outcome'].lower()
  elif state=='attack':result='attack'
  elif state=='live':
   result=identity_verdict(source['candidates'],source['cosine'],source['gap'],c['identity_threshold'],c['margin'])
   if result=='accepted':accepted=mapping['candidates'][source['top_candidate']]
  decisions.append(dict(time_ms=p['time_ms'],session=p['session'],epoch=p['epoch'],frame_id=p['frame_id'],target=p['target'],template_version=p['template_version'],config_version=digest,state=result,accepted_identity=accepted,pad_valid=state=='live',calibrated=True))
 metrics=evaluate(decisions,truth.get('expected_template_id'),capture_end_ms=capture.get('capture_end_ms'),stop_reason=capture['stop_reason'],**rules)
 return dict(metrics=metrics,synthetic_only=capture['synthetic_only'],capture_sha256=hashlib.sha256(raw_capture).hexdigest(),config_sha256=digest,assets_sha256=actual,formal_evaluation=False,production_activation=False,scope='Offline counterfactual replay only; synthetic candidate thresholds are not calibrated. Full manifest, split isolation, approved policy bindings and real evaluation remain required.')
