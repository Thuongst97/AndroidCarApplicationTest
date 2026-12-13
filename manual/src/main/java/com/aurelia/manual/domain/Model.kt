package com.aurelia.manual.domain

enum class Level { BASICS, ADVANCED }

enum class SimulatorKind { SUNROOF, AMBIENT, MASSAGE }

/** Filter chips on the Category screen. */
enum class GuideFilter(val tag: String, val label: String) {
    ALL("all", "All"), BASICS("basics", "Basics"), ADVANCED("advanced", "Advanced"), VIDEO("video", "Video");

    fun matches(feature: Feature): Boolean = when (this) {
        ALL -> true
        BASICS -> feature.level == Level.BASICS
        ADVANCED -> feature.level == Level.ADVANCED
        VIDEO -> feature.hasVideo
    }
}

data class Category(val id: String, val name: String, val icon: String)

data class Step(val title: String, val body: String)

data class Feature(
    val id: String,
    val categoryId: String,
    val title: String,
    val summary: String,
    val minutes: Int,
    val level: Level,
    val hasVideo: Boolean = false,
    val steps: List<Step>,
    val simulator: SimulatorKind? = null,
    val icon: String = "lighting",
) {
    /** "2 min · Basics" */
    val meta: String get() = "$minutes min · " + level.name.lowercase().replaceFirstChar { it.uppercase() }
}

data class MassageProgram(val id: String, val name: String, val description: String)
