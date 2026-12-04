package com.faceoslab.identity

import org.junit.Test

class FrozenDiagnosticParityTest {
    @Test fun frozenReferenceAtEveryPrefix() {
        val stream = checkNotNull(javaClass.classLoader?.getResourceAsStream("m4-frozen-v1.csv"))
        stream.bufferedReader().use { SyntheticParity.compare(it.readLines(), ::println) }
    }
}
