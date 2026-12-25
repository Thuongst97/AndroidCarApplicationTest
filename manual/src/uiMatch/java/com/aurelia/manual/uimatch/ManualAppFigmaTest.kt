// Tự sinh bởi ui-match gen, không sửa tay
package com.aurelia.manual.uimatch

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.DeviceConfigurationOverride
import androidx.compose.ui.test.FontScale
import androidx.compose.ui.test.Locales
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.text.intl.LocaleList
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Chỉ chụp và ghi dữ liệu. Việc so với Figma do UI Match làm. */
@RunWith(AndroidJUnit4::class)
class ManualAppFigmaTest {
    @Suppress("DEPRECATION")
    @get:Rule val rule = createComposeRule()

    @Test
    fun ambient_default() {
        rule.setContent {
            DeviceConfigurationOverride(DeviceConfigurationOverride.Locales(LocaleList("en-US"))) {
                DeviceConfigurationOverride(DeviceConfigurationOverride.FontScale(1.0f)) {
                    Box(Modifier.fillMaxSize(), propagateMinConstraints = true) { AmbientDefault() }
                }
            }
        }
        rule.captureForUiMatch("ambient_default")
    }

    @Test
    fun home_default() {
        rule.setContent {
            DeviceConfigurationOverride(DeviceConfigurationOverride.Locales(LocaleList("en-US"))) {
                DeviceConfigurationOverride(DeviceConfigurationOverride.FontScale(1.0f)) {
                    Box(Modifier.fillMaxSize(), propagateMinConstraints = true) { HomeDefault() }
                }
            }
        }
        rule.captureForUiMatch("home_default")
    }

    @Test
    fun sunroof_open() {
        rule.setContent {
            DeviceConfigurationOverride(DeviceConfigurationOverride.Locales(LocaleList("en-US"))) {
                DeviceConfigurationOverride(DeviceConfigurationOverride.FontScale(1.0f)) {
                    Box(Modifier.fillMaxSize(), propagateMinConstraints = true) { Sunroof() }
                }
            }
        }
        rule.openSunroof()
        rule.captureForUiMatch("sunroof_open")
    }
}
