plugins {
    // Lets Gradle download the right JDK (25 for 26.x, 21 for 1.21.x) if it is not installed.
    id("org.gradle.toolchains.foojay-resolver-convention") version "1.0.0"
}

rootProject.name = "example-plugin"
