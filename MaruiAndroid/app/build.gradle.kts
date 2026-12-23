plugins {
    id("com.android.application") version "8.7.3"
    id("com.google.gms.google-services") version "4.4.3" apply false
}

android {
    namespace = "local.llmgateway.test"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    defaultConfig {
        applicationId = "local.llmgateway.marui"
        minSdk = 26
        targetSdk = 35
        versionCode = 27
        versionName = "2.16"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

if (file("google-services.json").isFile) {
    apply(plugin = "com.google.gms.google-services")
}

dependencies {
    implementation("com.google.firebase:firebase-messaging:24.1.2")
    implementation("androidx.work:work-runtime:2.10.1")
}

android.testOptions.unitTests.isIncludeAndroidResources = true
dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
}
