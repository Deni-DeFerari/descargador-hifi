pluginManagement {
    repositories {
        google()
        // Copia de Maven Central que mantiene Google: respaldo cuando Maven Central falla en GitHub Actions
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        // Copia de Maven Central que mantiene Google: respaldo cuando Maven Central falla en GitHub Actions
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        mavenCentral()
    }
}
rootProject.name = "DescargadorHiFi"
include(":app")
