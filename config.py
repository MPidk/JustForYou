from PyQt6.QtGui import QPalette, QColor, QFont, QAction, QActionGroup

PALETTE_LIGHT = {
    QPalette.ColorRole.Window: "#F0F0F0", QPalette.ColorRole.WindowText: "#000000",
    QPalette.ColorRole.Base: "#FFFFFF", QPalette.ColorRole.Text: "#000000",
    QPalette.ColorRole.Button: "#F0F0F0", QPalette.ColorRole.ButtonText: "#000000",
}
PALETTE_DARK = {
    QPalette.ColorRole.Window: "#2B2B2B", QPalette.ColorRole.WindowText: "#EEEEEE",
    QPalette.ColorRole.Base: "#1E1E1E", QPalette.ColorRole.Text: "#EEEEEE",
    QPalette.ColorRole.Button: "#3C3F41", QPalette.ColorRole.ButtonText: "#EEEEEE",
}

CHECK_IF_UNSAVED=True
