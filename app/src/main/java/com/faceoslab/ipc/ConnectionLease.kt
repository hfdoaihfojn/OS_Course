package com.faceoslab.ipc

/** One explicit bind attempt. Invalid leases can never become connected/ready again. */
internal class ConnectionLease {
 var valid = true; private set
 var connected = false; private set
 var ready = false; private set
 fun connected(): Boolean { if (!valid || connected) return false; connected = true; return true }
 fun ready(version: Int): Boolean { if (!valid || !connected || version != TestProtocol.VERSION) return false; ready = true; return true }
 fun invalidate() { valid = false; connected = false; ready = false }
 fun canSubmit() = valid && connected && ready
}
