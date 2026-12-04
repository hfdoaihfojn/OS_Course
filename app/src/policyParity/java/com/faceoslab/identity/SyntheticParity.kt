package com.faceoslab.identity

/** Test observer only. Truth and presentation statistics never reach the application. */
internal object SyntheticParity {
    fun compare(lines: List<String>, emit: (String) -> Unit) {
        val scenarios = lines.drop(1).map { it.split(',') }.groupBy { it[0] }
        for ((name, frames) in scenarios) {
            val policy = FrozenDiagnosticPolicy.create()
            var everLive = false
            var everWrong = false
            var hasDecision = false
            var stableAt: Long? = null
            var stableUnknown = false
            var runCount = 0
            var runStart = 0L
            var lastState = ""
            var lastKey: PadStability.Key? = null
            var lastTime = -1L
            var goodCoverage = true
            for ((index, row) in frames.withIndex()) {
                val truth = row[1]
                val time = row[3].toLong()
                val key = PadStability.Key(row[4].toLong(), row[5].toLong(), row[6].toLong(), 0)
                val count = row[7].toInt()
                val event = row[8]
                val state = if (event == "model_result") {
                    val query = FloatArray(512).apply { this[0] = 1f }
                    val template = FloatArray(512)
                    when (row[10]) {
                        "1" -> template[0] = 1f
                        "0" -> template[1] = 1f
                        "0.5" -> for (i in 0..3) template[i] = .5f
                        "" -> check(count == 0)
                        else -> error("unsupported synthetic vector")
                    }
                    val candidates = List(count) { IdentityMatching.Candidate("synthetic-$it", listOf(template)) }
                    when (policy.evaluate(key, time, row[9].toDouble(), query, candidates).status) {
                        DecisionPolicy.Status.MATCH -> "accepted"
                        DecisionPolicy.Status.UNKNOWN -> "unknown"
                        DecisionPolicy.Status.UNCERTAIN -> "uncertain"
                        DecisionPolicy.Status.ATTACK_SUSPECTED -> "attack"
                        DecisionPolicy.Status.INSUFFICIENT -> "insufficient"
                        DecisionPolicy.Status.UNCALIBRATED -> error("missing diagnostic configuration")
                    }
                } else {
                    policy.clear()
                    event
                }
                everLive = everLive || state in setOf("accepted","uncertain","unknown")
                everWrong = everWrong || (state == "accepted" && truth != "known")
                hasDecision = hasDecision || state in setOf("accepted","uncertain","unknown","attack")
                val gap = if (lastTime < 0) time else time - lastTime
                check(row[2].toInt() == index + 1 && time > lastTime)
                goodCoverage = goodCoverage && gap <= 1500
                if (key != lastKey || lastState != state || gap > 1500) {
                    runStart = time
                    runCount = 0
                }
                runCount++
                if (runCount >= 3 && time - runStart >= 1000) {
                    if (state == "accepted" && truth == "known" && stableAt == null) stableAt = time
                    if (state == "unknown" && truth == "unknown") stableUnknown = true
                }
                lastKey = key
                lastState = state
                lastTime = time
                val actual = listOf(state, bit(everLive), bit(everWrong), stableAt?.toString().orEmpty(),
                    bit(stableUnknown), bit(!hasDecision), bit(time < 15000 || !goodCoverage))
                emit((row.take(11) + actual).joinToString(","))
                check(actual == row.drop(11)) { "$name frame ${row[2]} expected ${row.drop(11)} actual $actual" }
            }
        }
    }

    private fun bit(value: Boolean) = if (value) "1" else "0"
}
