package com.faceoslab.ipc;
import android.os.SharedMemory;
import com.faceoslab.ipc.ISlotCallback;
oneway interface ISlotControl {
 void hello(int version, String session, ISlotCallback callback);
 void registerSlot(String session, int slotId, long generation, in SharedMemory memory, int capacity);
 void readSlot(String session, long requestId, int slotId, long generation, String format, int width, int height, int length, int delayMs, long sentNs);
 void unregisterSlot(String session, int slotId, long generation);
}
