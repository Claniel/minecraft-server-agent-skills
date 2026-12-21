plugins {
    java
    // ./gradlew runServer downloads Paper and starts it with this plugin installed.
    id("xyz.jpenilla.run-paper") version "3.2.0"
}

group = "com.example"
version = "1.0.0"
description = "Example Paper plugin"

val paperApi: String by project
val javaVersion: String by project
val apiVersion: String by project
val runVersion: String by project

repositories {
    mavenCentral()
    maven("https://repo.papermc.io/repository/maven-public/")
}

dependencies {
    // compileOnly: the server provides the API at runtime, never shade it.
    compileOnly("io.papermc.paper:paper-api:$paperApi")
}

java {
    toolchain.languageVersion.set(JavaLanguageVersion.of(javaVersion.toInt()))
}

tasks.withType<JavaCompile>().configureEach {
    options.encoding = "UTF-8"
    options.release.set(javaVersion.toInt())
}

tasks.processResources {
    val props = mapOf("version" to project.version, "apiVersion" to apiVersion, "description" to project.description)
    inputs.properties(props)
    filteringCharset = "UTF-8"
    filesMatching("plugin.yml") {
        expand(props)
    }
}

tasks.runServer {
    minecraftVersion(runVersion)
}
