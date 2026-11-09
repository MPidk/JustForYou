from PyQt6.QtGui import QPalette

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

##Prüfen ob ungespeicherte Berechnungen
CHECK_IF_UNSAVED=True

##Passwort DB initial zu verschlüsseln
INIT_DB_PASSWORD= "123"
##Nach welchem falschen Versuch soll Info über Löschung kommen
NOTIFY_MAX_DECRYPT_TRY=2
##Nach welchem falschen Versuch soll DB gelöscht werden
MAX_DECRYPT_TRYS=3
