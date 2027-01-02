plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.compose.compiler)
}

// Snapshot the source at build time. A private comparison build may live inside a
// different checkout, so never walk up from a source copy looking for .git.
val hasRepository = rootProject.file(".git").exists()
fun sourceGit(vararg args: String): String? = runCatching {
    val output = providers.exec {
        workingDir(rootProject.projectDir)
        commandLine("git", *args)
        isIgnoreExitValue = true
    }
    if (output.result.get().exitValue == 0) output.standardOutput.asText.get().trim() else null
}.getOrNull()

val sourceRevision = (if (hasRepository) sourceGit("rev-parse", "--verify", "HEAD")
    else providers.environmentVariable("SAC_BUILD_REVISION").orNull)
    ?.takeIf { it.matches(Regex("[a-fA-F0-9]{12}([a-fA-F0-9]{28})?")) }
    ?.lowercase()?.take(12) ?: "unknown"
val sourceTree = when {
    sourceRevision == "unknown" -> "unknown"
    hasRepository -> sourceGit("status", "--porcelain")?.let { if (it.isEmpty()) "clean" else "dirty" }
    else -> providers.environmentVariable("SAC_BUILD_TREE").orNull?.takeIf { it in setOf("clean", "dirty") }
} ?: "unknown"

android {
    namespace = "com.example.picospatialdemo.pa7f3c912"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.example.picospatialdemo.pa7f3c912"
        minSdk = 35
        targetSdk = 35
        versionCode = 36
        versionName = "6.1.0"
        buildConfigField("String", "SOURCE_REVISION", "\"$sourceRevision\"")
        buildConfigField("String", "SOURCE_TREE", "\"$sourceTree\"")

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk { abiFilters.add("arm64-v8a") }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    kotlinOptions {
        jvmTarget = "11"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    androidResources {
        ignoreAssetsPattern = "gemini_avatar.glb:gemini_avatar.usdz" +
            if (providers.gradleProperty("originalDragon").orNull == "true") ":dragon-portrait.glb" else ""
        noCompress += listOf(".glb", ".usdz")
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(platform(libs.spatial.bom))
    implementation(libs.spatial.core)
    implementation(libs.spatial.ui.platform)
    implementation(libs.spatial.ui.foundation)
    implementation(libs.spatial.ui.design)
    implementation(libs.spatial.ui.sense)
    implementation(libs.spatial.ui.tracking)
    implementation(libs.androidx.ui.tooling)
    implementation(libs.androidx.annotation)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.okhttp)
    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    debugImplementation(libs.androidx.ui.tooling.preview)
}

configurations.all {
    resolutionStrategy {
        exclude("androidx.compose.ui", "ui")
        exclude("androidx.compose.ui", "ui-graphics")
        exclude("androidx.compose.ui", "ui-text")
        exclude("androidx.compose.foundation", "foundation")
    }
}
