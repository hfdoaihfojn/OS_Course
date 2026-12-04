package com.faceoslab.ipc

import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.atomic.AtomicReference

/** Producers enqueue only; the dedicated writer owns both JSONL streams. */
internal class TrialJournal(private val dir:File):AutoCloseable {
    private data class Entry(val seq:Int,val kind:String,val row:Map<String,Any>)
    private val queue=ArrayBlockingQueue<Entry>(1024)
    private val failure=AtomicReference<Throwable?>()
    private var seq=0
    @Volatile private var ending=false
    init { check(dir.mkdir()) }
    private val writer=kotlin.concurrent.thread(name="m5c-evidence") {
        try {
            File(dir,"events.jsonl").bufferedWriter().use { events ->
                File(dir,"samples.jsonl").bufferedWriter().use { samples ->
                    while(!ending || queue.isNotEmpty()) {
                        val item=queue.poll(50,java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
                        val out=if(item.kind=="sample")samples else events
                        out.write(JSONObject(item.row).put("record_seq",item.seq).put("kind",item.kind).toString())
                        out.newLine()
                    }
                }
            }
        } catch(t:Throwable){failure.compareAndSet(null,t)}
    }
    @Synchronized fun add(kind:String,row:Map<String,Any>) {
        if(ending || !queue.offer(Entry(++seq,kind,row)))
            failure.compareAndSet(null,IllegalStateException("journal closed or full"))
    }
    fun checkHealthy(){failure.get()?.let { throw IllegalStateException("journal failed",it) }}
    override fun close(){
        synchronized(this){ending=true}
        writer.join(5000)
        check(!writer.isAlive)
        checkHealthy()
        val hashes=JSONObject()
        for(name in listOf("events.jsonl","samples.jsonl")){
            val md=MessageDigest.getInstance("SHA-256")
            File(dir,name).inputStream().use { input ->
                val block=ByteArray(8192)
                while(true){val n=input.read(block);if(n<0)break;md.update(block,0,n)}
            }
            hashes.put(name,md.digest().joinToString(""){"%02x".format(it)})
        }
        File(dir,"seal.json").writeText(JSONObject().put("records",seq).put("sha256",hashes).toString())
    }
}
