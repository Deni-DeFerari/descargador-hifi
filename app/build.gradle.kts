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
        versionCode = 6
        versionName = "1.4-atmos"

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

            // Fijar cotas compatibles entre tidaler, tiddl y tidal-wave
            install("rich>=13.7.0,<15")
            install("typer>=0.12.0,<0.21")

            // pycryptodome no tiene versión para Android: se instala el wheel vacío y motor.py usa pyaes
            install("libs/pycryptodome-3.24.1-py3-none-any.whl")
            install("pyaes")
            install("requests")
            install("mutagen")

            // Motores de descarga
            install("tidaler==0.1.8")
            install("qobuz-cli==0.0.2")
            install("tiddl==2.8.0")
            // msgpack (lo pide tidal-wave) solo se publica con código en C, que Chaquopy no compila: wheel local de la 1.2.4
            // oficial, generado con MSGPACK_PUREPYTHON=1 (Python puro, mismo formato). Va antes de tidal-wave para que pip use este
            install("libs/msgpack-1.2.4-py3-none-any.whl")
            install("tidal-wave")
 

        }
    }
}
