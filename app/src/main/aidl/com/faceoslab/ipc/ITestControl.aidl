package com.faceoslab.ipc;
import com.faceoslab.ipc.ITestCallback;
oneway interface ITestControl {
 void hello(int version, String session, ITestCallback callback);
 void submit(String session, long requestId, int value, int delayMs, boolean injectFailure, long sentNs);
 void goodbye(String session);
}
