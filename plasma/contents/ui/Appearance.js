.pragma library

function preset(name) {
    const minimal = {
        widgetOpacity: 100, transparentBackground: false, widgetScale: 100,
        cardOpacity: 65, outerOpacity: 0,
        outerBorder: false, cardBorders: false, cardRadius: 12,
        cardSpacing: 8, cardPadding: 8, textScale: 100, barThickness: 4,
        showStatus: true, showCountdowns: true,
        showPrices: false, showRecommendation: false, showUpdated: false
    }
    switch (name) {
    case "Glass":
        return Object.assign(minimal, {cardOpacity: 38, cardBorders: true})
    case "Floating":
        return Object.assign(minimal, {cardOpacity: 0, showStatus: false})
    case "Classic":
        return Object.assign(minimal, {cardOpacity: 90, cardSpacing: 12, cardPadding: 11})
    default:
        return minimal
    }
}

const defaultTheme = 0
const themes = ["Follow TST Pulse", "Mocha", "Macchiato", "Frappé", "Latte"]
