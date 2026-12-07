import QtQuick
import QtQuick.Controls
import org.kde.kirigami as Kirigami
import "Appearance.js" as Appearance

Kirigami.ScrollablePage {
    id: page

    property alias cfg_widgetOpacity: widgetOpacity.value
    property alias cfg_transparentBackground: transparentBackground.checked
    property alias cfg_widgetScale: widgetScale.value
    property alias cfg_cardOpacity: cardOpacity.value
    property alias cfg_outerOpacity: outerOpacity.value
    property alias cfg_outerBorder: outerBorder.checked
    property alias cfg_cardBorders: cardBorders.checked
    property alias cfg_cardRadius: cardRadius.value
    property alias cfg_cardSpacing: cardSpacing.value
    property alias cfg_cardPadding: cardPadding.value
    property alias cfg_textScale: textScale.value
    property alias cfg_barThickness: barThickness.value
    property alias cfg_showStatus: showStatus.checked
    property alias cfg_showCountdowns: showCountdowns.checked
    property alias cfg_showPrices: showPrices.checked
    property alias cfg_showRecommendation: showRecommendation.checked
    property alias cfg_showUpdated: showUpdated.checked
    property alias cfg_widgetTheme: widgetTheme.currentIndex

    function applyPreset(name) {
        const values = Appearance.preset(name)
        for (const key of Object.keys(values))
            page["cfg_" + key] = values[key]
    }

    component Measurement: SpinBox {
        id: control
        property string suffix: " px"
        textFromValue: (number, locale) => Number(number).toLocaleString(locale, "f", 0) + control.suffix
    }

    Kirigami.FormLayout {

        ComboBox {
            Kirigami.FormData.label: "Appearance preset"
            model: ["Select a preset", "Minimal", "Glass", "Floating", "Classic"]
            onActivated: {
                if (currentIndex > 0)
                    page.applyPreset(currentText)
                currentIndex = 0
            }
        }
        Measurement {
            id: widgetOpacity
            Kirigami.FormData.label: "Overall widget opacity"
            suffix: "%"; from: 0; to: 100
        }
        Measurement {
            id: widgetScale
            Kirigami.FormData.label: "Widget scale"
            suffix: "%"; from: 50; to: 100; stepSize: 5
        }
        CheckBox { id: transparentBackground; text: "Transparent background" }
        Measurement {
            id: cardOpacity
            Kirigami.FormData.label: "Provider card background opacity"
            suffix: "%"; from: 0; to: 100
            enabled: !transparentBackground.checked
        }
        Measurement {
            id: outerOpacity
            Kirigami.FormData.label: "Outer background opacity"
            suffix: "%"; from: 0; to: 100
            enabled: !transparentBackground.checked
        }
        CheckBox { id: outerBorder; text: "Show outer border"; enabled: !transparentBackground.checked }
        CheckBox { id: cardBorders; text: "Show provider card borders"; enabled: !transparentBackground.checked }
        Measurement {
            id: cardRadius
            Kirigami.FormData.label: "Card corner radius"
            from: 0; to: 24
        }
        Measurement {
            id: cardSpacing
            Kirigami.FormData.label: "Card spacing"
            from: 0; to: 20
        }
        Measurement {
            id: cardPadding
            Kirigami.FormData.label: "Internal padding"
            from: 0; to: 24
        }
        Measurement {
            id: textScale
            Kirigami.FormData.label: "Text scaling"
            suffix: "%"; from: 75; to: 150
        }
        Measurement {
            id: barThickness
            Kirigami.FormData.label: "Progress bar thickness"
            from: 2; to: 8
        }
        CheckBox { id: showStatus; text: "Show provider status" }
        CheckBox { id: showCountdowns; text: "Show reset countdowns" }
        CheckBox { id: showPrices; text: "Show subscription prices" }
        CheckBox { id: showRecommendation; text: "Show recommendation" }
        CheckBox { id: showUpdated; text: "Show last updated information" }
        ComboBox {
            id: widgetTheme
            Kirigami.FormData.label: "Theme"
            model: Appearance.themes
        }
        Button {
            text: "Reset Appearance Defaults"
            onClicked: {
                page.applyPreset("Minimal")
                page.cfg_widgetTheme = Appearance.defaultTheme
            }
        }
    }
}
