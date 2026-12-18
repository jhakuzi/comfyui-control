import QtQuick 2.15

Rectangle {
    id: card

    required property var theme
    // "card", "tile", "banner-warning", "banner-error"
    property string variant: "card"

    radius: variant === "tile"
        ? (theme ? theme.controlRadius : 8)
        : (theme ? theme.panelRadius : 14)

    color: {
        if (variant === "banner-warning") return "#292012"
        if (variant === "banner-error") return "#2A1617"
        if (variant === "tile") return theme ? theme.consoleBg : "#151517"
        return theme ? theme.panelBg : "#1C1C1C"
    }

    border.width: 1
    border.color: {
        if (variant === "banner-warning") return "#5C4218"
        if (variant === "banner-error") return "#632422"
        if (variant === "tile") return theme ? theme.divider : "#26262A"
        return theme ? theme.border : "#2C2C2C"
    }
}
