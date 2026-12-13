package com.aurelia.manual.data

import com.aurelia.manual.domain.Category
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.domain.Level.ADVANCED
import com.aurelia.manual.domain.Level.BASICS
import com.aurelia.manual.domain.MassageProgram
import com.aurelia.manual.domain.SimulatorKind
import com.aurelia.manual.domain.Step

/** Sample content for the Aurelia GT (fictional car). Same data as the Figma file. */
object ManualCatalog {
    const val CAR_NAME = "Aurelia GT"

    val categories = listOf(
        Category("assist", "Driving Assist", "assist"),
        Category("comfort", "Comfort", "comfort"),
        Category("lighting", "Lighting", "lighting"),
        Category("infotainment", "Infotainment", "infotainment"),
        Category("safety", "Safety", "safety"),
        Category("care", "Care & Service", "care"),
    )

    private fun steps(vararg pairs: Pair<String, String>) = pairs.map { Step(it.first, it.second) }

    val features = listOf(
        // Lighting (5)
        Feature("ambient", "lighting", "Ambient light", "Choose a colour and brightness", 2, BASICS,
            steps = steps(
                "Open the light menu" to "On the home screen tap Comfort, then Ambient light. The menu opens on the colour page.",
                "Pick a colour" to "Drag along the colour bar. The cabin changes as you move; stop when it looks right.",
                "Set the brightness" to "Drag the second slider. 70 % suits night driving without glare.",
                "Save as a mood" to "Tap Save and name it. Your moods follow your driver profile.",
            ), simulator = SimulatorKind.AMBIENT, icon = "lighting"),
        Feature("headlights", "lighting", "Adaptive headlights", "How the beam follows the road", 3, ADVANCED,
            steps = steps("Switch to Auto" to "Turn the light switch to AUTO.", "Drive" to "Above 40 km/h the beam follows the road and dims for oncoming cars."), icon = "sun"),
        Feature("welcome", "lighting", "Welcome light carpet", "Light the ground as you approach", 1, BASICS,
            steps = steps("Approach" to "Walk up with the key. The ground lights up beside the doors."), icon = "lighting"),
        Feature("night", "lighting", "Night vision assist", "See people and animals in the dark", 4, ADVANCED, hasVideo = true,
            steps = steps("Turn on" to "Press the night vision button on the light switch.", "Watch the display" to "People and animals are outlined on the driver display."), icon = "moon"),
        Feature("interior", "lighting", "Reading lights", "Touch and gesture control", 1, BASICS,
            steps = steps("Touch" to "Touch the lens to switch on.", "Gesture" to "Hold your hand under the lens to dim."), icon = "lighting"),
        // Comfort
        Feature("sunroof", "comfort", "Panoramic sunroof", "Open, tilt and shade with one swipe", 3, BASICS,
            steps = steps(
                "Find the roof console" to "The touch pad is above the rear-view mirror.",
                "Open" to "Swipe back (down on the screen) to open fully.",
                "Close" to "Swipe forward (up on the screen) to close. Tap to stop halfway.",
            ), simulator = SimulatorKind.SUNROOF, icon = "sunroof"),
        Feature("massage", "comfort", "Massage seats", "Five programs for long drives", 3, BASICS, hasVideo = true,
            steps = steps("Open seat settings" to "Tap the seat icon on the bottom bar.", "Choose a program" to "Pick one of five programs and an intensity.", "Start" to "Tap Start. A session lasts 8 minutes."),
            simulator = SimulatorKind.MASSAGE, icon = "comfort"),
        Feature("climate", "comfort", "Four-zone climate", "Set each seat's temperature", 2, ADVANCED,
            steps = steps("Select a zone" to "Tap the seat position on the climate screen.", "Set" to "Drag the temperature up or down."), icon = "comfort"),
        // Driving assist
        Feature("lane", "assist", "Lane keeping assist", "Gentle steering keeps you centred", 3, ADVANCED, hasVideo = true,
            steps = steps("Turn on" to "Press the steering-wheel assist button.", "Drive" to "A green lane symbol means the assist is active."), icon = "assist"),
        Feature("cruise", "assist", "Adaptive cruise", "Keeps the distance to the car ahead", 2, BASICS,
            steps = steps("Set speed" to "Press SET at the speed you want.", "Distance" to "Use the distance rocker to choose 1 to 4 bars."), icon = "assist"),
        // Infotainment / safety / care
        Feature("phone", "infotainment", "Pair a phone", "Bluetooth and wireless projection", 2, BASICS,
            steps = steps("Open Bluetooth" to "Settings, then Connections.", "Pair" to "Confirm the code on both screens."), icon = "infotainment"),
        Feature("airbags", "safety", "Airbag overview", "Where the eight airbags are", 2, BASICS,
            steps = steps("Front" to "Driver and passenger airbags are in the wheel and dashboard."), icon = "safety"),
        Feature("service", "care", "Service reminder", "When and how to book a service", 1, BASICS,
            steps = steps("Check" to "The service date is in Settings, then Vehicle."), icon = "care"),
        Feature("tyres", "care", "Tyre pressure", "Check and reset the monitor", 2, BASICS,
            steps = steps("Check" to "Pressures are on the Vehicle page.", "Reset" to "After inflating, tap Reset."), icon = "care"),
    )

    /** The three home-carousel features, in order. */
    val featured: List<Feature> get() = listOf("sunroof", "ambient", "massage").map(::feature)

    val massagePrograms = listOf(
        MassageProgram("wave", "Wave", "Gentle rolling along the back"),
        MassageProgram("pulse", "Pulse", "Short pulses for the shoulders"),
        MassageProgram("stretch", "Stretch", "Opens up the lower back"),
        MassageProgram("relax", "Relax", "Slow and soft, for long trips"),
        MassageProgram("activate", "Activate", "Quick and firm, wakes you up"),
    )

    val recentSearches = listOf("Sunroof", "Seat heating", "Lane assist")

    fun feature(id: String): Feature = features.first { it.id == id }
    fun category(id: String): Category = categories.first { it.id == id }
    fun featuresIn(categoryId: String): List<Feature> = features.filter { it.categoryId == categoryId }

    /** Case-insensitive match on title or summary. Blank query gives no results. */
    fun search(query: String): List<Feature> {
        val q = query.trim()
        if (q.isEmpty()) return emptyList()
        return features.filter { it.title.contains(q, ignoreCase = true) || it.summary.contains(q, ignoreCase = true) }
    }
}
