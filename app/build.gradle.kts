plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "cl.den.descargadorhifi"
    compileSdk = 35

    defaultConfig {
        applicationId = "cl.den.descargadorhifi"
        minSdk = 26
        targetSdk = 35
        versionCode = 8
        versionName = "1.4-atmos-2"

        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    // La misma llave en los dos computadores (la de depuración del PC donde nació la app, SHA-256 22:63:04:BB:…:67:87),
    // para que la APK compilada en cualquiera se instale encima sin desinstalar
    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file("firma/debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("debug")
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        pip {
            // Wheel local de pydantic-core cp312 / Android arm64, parcheado para enlazar libpython3.12.so de Chaquopy
            install("libs/pydantic_core-2.46.5-1-cp312-cp312-android_24_arm64_v8a.whl")
            // pydantic 2.13.5 es la única versión que exige exactamente pydantic-core 2.46.5
            install("pydantic==2.13.5")

            // pycryptodome no tiene versión para Android: se instala un reemplazo vacío y motor.py usa pyaes
            install("libs/pycryptodome-3.24.1-py3-none-any.whl")
            install("pyaes")
            install("requests")
            install("mutagen")
            // Wheel local de msgpack (sin C) que exige tidal-wave para no compilar en Android
            install("libs/msgpack-1.2.4-py3-none-any.whl")

            // tidaler exige rich<15 y typer<0.21; qobuz-cli 0.0.2 no fija versiones y convive con tidaler.
            install("tidaler==0.1.8")
            install("qobuz-cli==0.0.2")

            // Motores extra para la secuencia Atmos:
            // 1.º tiddl 2.8.0 (CLI en cli), 2.º tidal-wave, 3.º tidaler (ya instalado arriba) y 4.º FLAC Hi-Res con tidaler.
            install("tiddl==2.8.0")
            // dataclass-wizard 1.0.0 es la que exige tidal-wave; el código parchea Pattern en tiempo de ejecución
            install("dataclass-wizard==1.0.0")
            install("tidal-wave")
        }
    }
}
