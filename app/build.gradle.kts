plugins {
    id("com.google.devtools.ksp") version "2.1.20-1.0.32"
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "com.faceoslab"
    compileSdk = 35
    buildToolsVersion = "35.0.0"
    defaultConfig {
        applicationId = "com.faceoslab"
        minSdk = 27
        targetSdk = 35
        versionCode = 1
        versionName = "0.3.0-m3"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    buildTypes {
        create("cameraLab") {
            initWith(getByName("debug"))
            applicationIdSuffix = ".diagnostic"
            matchingFallbacks += "debug"
        }
    }
    if (providers.gradleProperty("cameraLabTest").isPresent) testBuildType = "cameraLab"
    sourceSets.getByName("androidTest").assets.srcDir(rootProject.file(".local/m2/android-assets"))
    // Share the generated RGB test image with the ordinary APK's instrumentation suite.
    sourceSets.maybeCreate("androidTestDebug").assets.srcDir("src/androidTestCameraLab/assets")
    sourceSets.getByName("main").assets.srcDir(rootProject.file(".local/m3/assets"))
    sourceSets.getByName("test").resources.srcDir("src/policyParity/resources")
    sourceSets.getByName("androidTest").assets.srcDir("src/policyParity/resources")
    for (suite in listOf("test","androidTest")) sourceSets.getByName(suite).java.srcDir("src/policyParity/java")
    buildFeatures { compose = true; aidl = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    lint { abortOnError = true }
}

ksp { arg("room.schemaLocation", "$projectDir/schemas") }

dependencies {
    implementation("androidx.room:room-runtime:2.7.2")
    ksp("androidx.room:room-compiler:2.7.2")
    implementation("androidx.camera:camera-camera2:1.4.2")
    implementation("androidx.camera:camera-lifecycle:1.4.2")
    implementation("androidx.camera:camera-view:1.4.2")
    implementation(libs.onnxruntime.android)
    // The isolated diagnostic variant evaluates the whole newer AAR. Production adoption is pending.
    if (!providers.gradleProperty("m6Baseline120").isPresent) add("cameraLabImplementation", "com.microsoft.onnxruntime:onnxruntime-android:${libs.versions.onnxruntimeDiagnostic.get()}")
    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.androidx.test.ext.junit)
    implementation(libs.androidx.core)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime)
    implementation(libs.androidx.lifecycle.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.material3)
    implementation(libs.compose.ui)
    debugImplementation(libs.compose.tooling)
    testImplementation(libs.junit)
}
