package com.faceoslab.ipc;
oneway interface ITestCallback {
 void onEvent(String session, long requestId, String state, int value, long sentNs, long eventNs, int pid, int tid);
}
