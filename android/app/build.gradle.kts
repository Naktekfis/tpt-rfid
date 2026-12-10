plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

fun prop(name: String) = providers.gradleProperty(name).get()

android {
    namespace = "id.my.labfabrikasiitb.tptrfid"
    compileSdk = 35

    defaultConfig {
        applicationId = "id.my.labfabrikasiitb.tptrfid"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
        buildConfigField("String", "APP_ORIGIN", "\"${prop("tpt.appOrigin")}\"")
        buildConfigField("String", "ACCESS_ORIGIN", "\"${prop("tpt.accessOrigin")}\"")
        buildConfigField("String", "START_PATH", "\"${prop("tpt.startPath")}\"")
    }

    buildFeatures { buildConfig = true }

    buildTypes {
        release { isMinifyEnabled = false }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("androidx.activity:activity-ktx:1.9.3")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
