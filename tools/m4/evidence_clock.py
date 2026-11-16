"""Observation-time reference; historical capture without wall timestamps cannot reconstruct expiry."""
def observed_state(event,wall,expires,now,observed,age):
 if event!='MODEL_RESULT':return event
 if wall>=expires:return 'CONFIG_INVALID'
 if age<=0 or now<observed or now-observed>=age:return 'PAD_EXPIRED'
 return 'EVIDENCE_CURRENT'
