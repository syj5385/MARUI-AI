plugins {
    id("com.android.application") version "8.7.3"
}

android {
    namespace = "local.llmgateway.test"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    defaultConfig {
        applicationId = "local.llmgateway.marui"
        minSdk = 26
        targetSdk = 35
        versionCode = 23
        versionName = "2.12"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
