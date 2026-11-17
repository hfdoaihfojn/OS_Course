package com.faceoslab.ipc;
oneway interface ISlotCallback {
 void event(String session, long requestId, int slotId, long generation, String state, String digest, long sentNs, long eventNs, int pid, int tid, int mappings, int fdCount);
}
