plugins {
    id("com.android.application") version "8.7.3"
    id("com.google.gms.google-services") version "4.4.3" apply false
}

val robolectricMavenCache = gradle.gradleUserHomeDir.resolve("caches/robolectric-maven")

android {
    namespace = "kr.marui.chat"
    compileSdk = 35
    buildToolsVersion = "35.0.0"
    defaultConfig {
        applicationId = "kr.marui.chat.nativeapp"
        minSdk = 26
        targetSdk = 35
        versionCode = 69
        versionName = "1.0.17"
    }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.systemProperty("robolectric.dependency.repo.url", "https://maven-central.storage-download.googleapis.com/maven2")
            it.systemProperty("maven.repo.local", robolectricMavenCache.absolutePath)
            it.maxHeapSize = "1400m"
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

val releaseVersionCode = providers.gradleProperty("maruiReleaseVersionCode").map(String::toInt)
val releaseVersionName = providers.gradleProperty("maruiReleaseVersionName")

androidComponents {
    onVariants(selector().withBuildType("release")) { variant ->
        variant.outputs.forEach { output ->
            if (releaseVersionCode.isPresent) output.versionCode.set(releaseVersionCode)
            if (releaseVersionName.isPresent) output.versionName.set(releaseVersionName)
        }
    }
}

dependencies {
    implementation("androidx.media3:media3-exoplayer:1.5.1")
    implementation("androidx.media3:media3-ui:1.5.1")
    implementation("io.noties.markwon:core:4.6.2")
    implementation("com.atlassian.commonmark:commonmark-ext-gfm-tables:0.13.0")
    implementation("io.noties.markwon:ext-strikethrough:4.6.2")
    implementation("androidx.exifinterface:exifinterface:1.3.7")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
    implementation("androidx.recyclerview:recyclerview:1.4.0")
    implementation("androidx.core:core:1.15.0")
}

if (file("google-services.json").isFile) {
    apply(plugin = "com.google.gms.google-services")
}

dependencies {
    implementation("com.google.firebase:firebase-messaging:24.1.2")
    implementation("androidx.work:work-runtime:2.10.1")
    implementation("net.zetetic:sqlcipher-android:4.6.1")
    implementation("androidx.sqlite:sqlite:2.4.0")
}
