package com.faceoslab.identity

/** Independent-test configuration; only the isolated diagnostic pipeline may use this factory. */
internal object FrozenDiagnosticPolicy {
    const val CONFIG_SHA = "bf43e4c071c92abbf429e5daba1c42a6648f15ae80ba85729c354c946a07e35b"

    fun create() = DecisionPolicy(
        IdentityMatching.Policy(threshold = 0.50, margin = null, version = CONFIG_SHA),
        PadStability.Policy(live = 0.95, attack = 0.20, samples = 3,
            maxGapMs = 1500, windowMs = 3000, version = CONFIG_SHA)
    )
}
