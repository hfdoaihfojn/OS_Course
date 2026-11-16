"""Join consented private candidate aliases to an explicit experiment truth roster.
No inference of identity from scores; never export the private mapping in reports.
"""
def top_correct(capture, row, mapping, truth):
 if capture.get('contract_revision') != 2: raise ValueError('revision 2 required')
 if row not in capture.get('rows',[]): raise ValueError('row not in capture')
 session=capture['camera_session']
 if mapping.get('schema')!='m4-candidate-map-v1' or mapping.get('camera_session')!=session: raise ValueError('mapping session mismatch')
 if truth.get('camera_session')!=session or truth.get('attempt')!=capture['attempt']: raise ValueError('truth attempt mismatch')
 if truth.get('template_version')!=row['template_version']: raise ValueError('truth template version mismatch')
 label=truth.get('label');expected=truth.get('expected_template_id')
 if label not in ('known','unknown') or (label=='known' and not isinstance(expected,str)) or (label=='unknown' and expected is not None): raise ValueError('explicit known/unknown truth required')
 alias=row.get('top_candidate')
 if row.get('cosine') is None:
  if alias is not None: raise ValueError('candidate without score')
  return None
 if alias not in mapping['candidates']: raise ValueError('unmapped candidate')
 return label=='known' and mapping['candidates'][alias]==expected
