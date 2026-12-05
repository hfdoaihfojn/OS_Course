package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.*
class RequestLedgerTest {
 @Test fun fullQueueRetainsExpectedFramesAndActiveOwnership() {
  for((capacity,dropNew) in listOf(1 to false,2 to false,2 to true)) {
   val events=mutableListOf<RequestLedger.Event>()
   val ledger=RequestLedger(1,capacity,16,dropNew,events::add)
   fun offer()=ledger.offer(byteArrayOf(1))!!
   offer();val active=ledger.take()!!
   val waiting=List(capacity){offer()}
   val extra=offer()
   val dropped=if(dropNew)extra else waiting.first()
   assertEquals(dropped,events.single{it.state.startsWith("DROPPED")}.request)
   ledger.cancel(active.id);assertNull(ledger.take())
   assertFalse(ledger.released(active.id,active.slot,2))
   assertTrue(ledger.released(active.id,active.slot,1))
   assertEquals((if(dropNew)waiting else waiting.drop(1)+extra).first(),ledger.take()!!.id)
  }
 }

 @Test fun kOneAndTwoAreBoundedAndInputsIsolated(){
  for(k in 1..2){val ev=mutableListOf<RequestLedger.Event>();val l=RequestLedger(k,2,ev::add)
   val input=byteArrayOf(9);repeat(k){l.offer(input);val w=l.take()!!;input[0]=7;assertEquals(if(it==0)9.toByte() else 7.toByte(),w.data[0])}
   repeat(100){l.offer(byteArrayOf(it.toByte()))};assertNull(l.take());assertEquals(2,l.snapshot().queued)
   assertEquals(98,ev.count{it.state=="DROPPED_QUEUED"});assertEquals(0,l.snapshot().physicalFree)
  }
 }
 @Test fun timeoutReturnsOnlyLogicalPermitAndLateDuplicateAckCannotFreeNewWork(){
  val l=RequestLedger(1,1);l.offer(byteArrayOf(1));val w=l.take()!!;l.offer(byteArrayOf(2))
  assertTrue(l.terminal(w.id,w.slot,w.generation,"TIMEOUT"));assertEquals(1,l.snapshot().logicalFree);assertEquals(0,l.snapshot().physicalFree);assertNull(l.take())
  assertFalse(l.released(w.id,w.slot,99));assertFalse(l.terminal(w.id,w.slot,1,"RESULT"))
  assertTrue(l.released(w.id,w.slot,1));val n=l.take()!!;assertFalse(l.released(w.id,w.slot,1));assertEquals(0,l.snapshot().physicalFree)
  l.terminal(n.id,n.slot,1,"RESULT");l.released(n.id,n.slot,1);assertEquals(1,l.snapshot().physicalFree)
 }
 @Test fun concurrentCloseCancellationAndDuplicateCompletionConservePermits(){
  val l=RequestLedger(2,2);repeat(2){l.offer(byteArrayOf(1));l.take()};val works=l.activeWork();repeat(2){l.offer(byteArrayOf(1))}
  val pool=Executors.newFixedThreadPool(4)
  val jobs=(0..99).map{i->pool.submit{val w=works[i%2];when(i%4){0->l.close();1->l.cancel(w.id);2->l.terminal(w.id,w.slot,1,"RESULT");else->l.released(w.id,w.slot,1)}}}
  jobs.forEach{it.get(5,TimeUnit.SECONDS)};pool.shutdown();l.close();works.forEach{l.released(it.id,it.slot,1)}
  assertEquals(2,l.snapshot().logicalFree);assertEquals(2,l.snapshot().physicalFree);assertEquals(0,l.snapshot().queued);assertNull(l.offer(byteArrayOf(1)))
 }
 @Test fun observerFailureAndMissingResultDoNotLeak(){val l=RequestLedger(1,1){throw IllegalStateException()};l.offer(byteArrayOf(1));val w=l.take()!!;assertTrue(l.released(w.id,w.slot,1));assertEquals(1,l.snapshot().logicalFree)}
 @Test fun failureAndCancelTerminalsHoldPhysicalExecutionUntilAck(){
  for(state in listOf("FAILED_RUN","FAILED_EXECUTOR","SEND_FAILED","CANCELLED")){
   val l=RequestLedger(1,1);l.offer(byteArrayOf(1));val w=l.take()!!;l.offer(byteArrayOf(2))
   assertTrue(l.terminal(w.id,w.slot,w.generation,state));assertFalse(l.terminal(w.id,w.slot,w.generation,state))
   assertEquals(1,l.snapshot().logicalFree);assertEquals(0,l.snapshot().physicalFree);assertNull(l.take())
   assertTrue(l.released(w.id,w.slot,w.generation));assertNotNull(l.take())
  }
 }

}
