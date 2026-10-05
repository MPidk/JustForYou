# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'startmodul.ui'
##
## Created by: Qt User Interface Compiler version 6.11.2
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWidgets import (QApplication, QGridLayout, QLayout, QListView,
    QMainWindow, QMenu, QMenuBar, QPushButton,
    QSizePolicy, QStatusBar, QTabWidget, QWidget)

class Ui_startmodul(object):
    def setupUi(self, startmodul):
        if not startmodul.objectName():
            startmodul.setObjectName(u"startmodul")
        startmodul.resize(836, 600)
        self.action_speichern = QAction(startmodul)
        self.action_speichern.setObjectName(u"action_speichern")
        self.action_prozent = QAction(startmodul)
        self.action_prozent.setObjectName(u"action_prozent")
        self.action_kredit = QAction(startmodul)
        self.action_kredit.setObjectName(u"action_kredit")
        self.action_mathe = QAction(startmodul)
        self.action_mathe.setObjectName(u"action_mathe")
        self.action_noten = QAction(startmodul)
        self.action_noten.setObjectName(u"action_noten")
        self.action_it = QAction(startmodul)
        self.action_it.setObjectName(u"action_it")
        self.action_finanz = QAction(startmodul)
        self.action_finanz.setObjectName(u"action_finanz")
        self.centralwidget = QWidget(startmodul)
        self.centralwidget.setObjectName(u"centralwidget")
        self.tabWidget = QTabWidget(self.centralwidget)
        self.tabWidget.setObjectName(u"tabWidget")
        self.tabWidget.setGeometry(QRect(20, 20, 801, 191))
        self.tab = QWidget()
        self.tab.setObjectName(u"tab")
        self.tab.setEnabled(False)
        self.tabWidget.addTab(self.tab, "")
        self.tab_3 = QWidget()
        self.tab_3.setObjectName(u"tab_3")
        self.tabWidget.addTab(self.tab_3, "")
        self.tab_2 = QWidget()
        self.tab_2.setObjectName(u"tab_2")
        self.tabWidget.addTab(self.tab_2, "")
        self.tab_4 = QWidget()
        self.tab_4.setObjectName(u"tab_4")
        self.tabWidget.addTab(self.tab_4, "")
        self.tab_5 = QWidget()
        self.tab_5.setObjectName(u"tab_5")
        self.tabWidget.addTab(self.tab_5, "")
        self.tab_6 = QWidget()
        self.tab_6.setObjectName(u"tab_6")
        self.tabWidget.addTab(self.tab_6, "")
        self.gridLayoutWidget = QWidget(self.centralwidget)
        self.gridLayoutWidget.setObjectName(u"gridLayoutWidget")
        self.gridLayoutWidget.setGeometry(QRect(450, 230, 370, 321))
        self.gridLayout = QGridLayout(self.gridLayoutWidget)
        self.gridLayout.setSpacing(10)
        self.gridLayout.setObjectName(u"gridLayout")
        self.gridLayout.setSizeConstraint(QLayout.SizeConstraint.SetDefaultConstraint)
        self.gridLayout.setContentsMargins(10, 10, 10, 10)
        self.pushButton_9 = QPushButton(self.gridLayoutWidget)
        self.pushButton_9.setObjectName(u"pushButton_9")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.pushButton_9.sizePolicy().hasHeightForWidth())
        self.pushButton_9.setSizePolicy(sizePolicy)
        self.pushButton_9.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_9, 4, 1, 1, 1)

        self.pushButton_12 = QPushButton(self.gridLayoutWidget)
        self.pushButton_12.setObjectName(u"pushButton_12")
        sizePolicy.setHeightForWidth(self.pushButton_12.sizePolicy().hasHeightForWidth())
        self.pushButton_12.setSizePolicy(sizePolicy)
        self.pushButton_12.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_12, 5, 0, 1, 1)

        self.pushButton_27 = QPushButton(self.gridLayoutWidget)
        self.pushButton_27.setObjectName(u"pushButton_27")
        sizePolicy.setHeightForWidth(self.pushButton_27.sizePolicy().hasHeightForWidth())
        self.pushButton_27.setSizePolicy(sizePolicy)
        self.pushButton_27.setMinimumSize(QSize(35, 35))
        self.pushButton_27.setAutoFillBackground(False)
        self.pushButton_27.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_27, 4, 3, 1, 1)

        self.pushButton_10 = QPushButton(self.gridLayoutWidget)
        self.pushButton_10.setObjectName(u"pushButton_10")
        sizePolicy.setHeightForWidth(self.pushButton_10.sizePolicy().hasHeightForWidth())
        self.pushButton_10.setSizePolicy(sizePolicy)
        self.pushButton_10.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_10, 5, 1, 1, 1)

        self.pushButton = QPushButton(self.gridLayoutWidget)
        self.pushButton.setObjectName(u"pushButton")
        sizePolicy.setHeightForWidth(self.pushButton.sizePolicy().hasHeightForWidth())
        self.pushButton.setSizePolicy(sizePolicy)
        self.pushButton.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton, 2, 0, 1, 1)

        self.pushButton_8 = QPushButton(self.gridLayoutWidget)
        self.pushButton_8.setObjectName(u"pushButton_8")
        sizePolicy.setHeightForWidth(self.pushButton_8.sizePolicy().hasHeightForWidth())
        self.pushButton_8.setSizePolicy(sizePolicy)
        self.pushButton_8.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_8, 3, 2, 1, 1)

        self.pushButton_2 = QPushButton(self.gridLayoutWidget)
        self.pushButton_2.setObjectName(u"pushButton_2")
        sizePolicy.setHeightForWidth(self.pushButton_2.sizePolicy().hasHeightForWidth())
        self.pushButton_2.setSizePolicy(sizePolicy)
        self.pushButton_2.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_2, 3, 0, 1, 1)

        self.pushButton_11 = QPushButton(self.gridLayoutWidget)
        self.pushButton_11.setObjectName(u"pushButton_11")
        sizePolicy.setHeightForWidth(self.pushButton_11.sizePolicy().hasHeightForWidth())
        self.pushButton_11.setSizePolicy(sizePolicy)
        self.pushButton_11.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_11, 5, 2, 1, 1)

        self.pushButton_3 = QPushButton(self.gridLayoutWidget)
        self.pushButton_3.setObjectName(u"pushButton_3")
        sizePolicy.setHeightForWidth(self.pushButton_3.sizePolicy().hasHeightForWidth())
        self.pushButton_3.setSizePolicy(sizePolicy)
        self.pushButton_3.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_3, 4, 0, 1, 1)

        self.pushButton_29 = QPushButton(self.gridLayoutWidget)
        self.pushButton_29.setObjectName(u"pushButton_29")
        sizePolicy.setHeightForWidth(self.pushButton_29.sizePolicy().hasHeightForWidth())
        self.pushButton_29.setSizePolicy(sizePolicy)
        self.pushButton_29.setMinimumSize(QSize(35, 35))
        self.pushButton_29.setAutoFillBackground(False)
        self.pushButton_29.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_29, 1, 3, 1, 1)

        self.pushButton_25 = QPushButton(self.gridLayoutWidget)
        self.pushButton_25.setObjectName(u"pushButton_25")
        sizePolicy.setHeightForWidth(self.pushButton_25.sizePolicy().hasHeightForWidth())
        self.pushButton_25.setSizePolicy(sizePolicy)
        self.pushButton_25.setMinimumSize(QSize(35, 35))
        self.pushButton_25.setAutoFillBackground(False)
        self.pushButton_25.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_25, 2, 3, 1, 1)

        self.pushButton_5 = QPushButton(self.gridLayoutWidget)
        self.pushButton_5.setObjectName(u"pushButton_5")
        sizePolicy.setHeightForWidth(self.pushButton_5.sizePolicy().hasHeightForWidth())
        self.pushButton_5.setSizePolicy(sizePolicy)
        self.pushButton_5.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_5, 2, 2, 1, 1)

        self.pushButton_7 = QPushButton(self.gridLayoutWidget)
        self.pushButton_7.setObjectName(u"pushButton_7")
        sizePolicy.setHeightForWidth(self.pushButton_7.sizePolicy().hasHeightForWidth())
        self.pushButton_7.setSizePolicy(sizePolicy)
        self.pushButton_7.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_7, 2, 1, 1, 1)

        self.pushButton_26 = QPushButton(self.gridLayoutWidget)
        self.pushButton_26.setObjectName(u"pushButton_26")
        sizePolicy.setHeightForWidth(self.pushButton_26.sizePolicy().hasHeightForWidth())
        self.pushButton_26.setSizePolicy(sizePolicy)
        self.pushButton_26.setMinimumSize(QSize(35, 35))
        self.pushButton_26.setAutoFillBackground(False)
        self.pushButton_26.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_26, 3, 3, 1, 1)

        self.pushButton_6 = QPushButton(self.gridLayoutWidget)
        self.pushButton_6.setObjectName(u"pushButton_6")
        sizePolicy.setHeightForWidth(self.pushButton_6.sizePolicy().hasHeightForWidth())
        self.pushButton_6.setSizePolicy(sizePolicy)
        self.pushButton_6.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_6, 4, 2, 1, 1)

        self.pushButton_28 = QPushButton(self.gridLayoutWidget)
        self.pushButton_28.setObjectName(u"pushButton_28")
        sizePolicy.setHeightForWidth(self.pushButton_28.sizePolicy().hasHeightForWidth())
        self.pushButton_28.setSizePolicy(sizePolicy)
        self.pushButton_28.setMinimumSize(QSize(35, 35))
        self.pushButton_28.setAutoFillBackground(False)
        self.pushButton_28.setStyleSheet(u"background-color: #0066C4;")

        self.gridLayout.addWidget(self.pushButton_28, 5, 3, 1, 1)

        self.pushButton_4 = QPushButton(self.gridLayoutWidget)
        self.pushButton_4.setObjectName(u"pushButton_4")
        sizePolicy.setHeightForWidth(self.pushButton_4.sizePolicy().hasHeightForWidth())
        self.pushButton_4.setSizePolicy(sizePolicy)
        self.pushButton_4.setMinimumSize(QSize(35, 35))

        self.gridLayout.addWidget(self.pushButton_4, 3, 1, 1, 1)

        self.pushButton_31 = QPushButton(self.gridLayoutWidget)
        self.pushButton_31.setObjectName(u"pushButton_31")
        sizePolicy.setHeightForWidth(self.pushButton_31.sizePolicy().hasHeightForWidth())
        self.pushButton_31.setSizePolicy(sizePolicy)
        self.pushButton_31.setMinimumSize(QSize(35, 35))
        self.pushButton_31.setAutoFillBackground(False)
        self.pushButton_31.setStyleSheet(u"background-color: #F0F0F0;")
        icon = QIcon(QIcon.fromTheme(u"go-previous"))
        self.pushButton_31.setIcon(icon)

        self.gridLayout.addWidget(self.pushButton_31, 0, 3, 1, 1)

        self.pushButton_32 = QPushButton(self.gridLayoutWidget)
        self.pushButton_32.setObjectName(u"pushButton_32")
        sizePolicy.setHeightForWidth(self.pushButton_32.sizePolicy().hasHeightForWidth())
        self.pushButton_32.setSizePolicy(sizePolicy)
        self.pushButton_32.setMinimumSize(QSize(35, 35))
        self.pushButton_32.setAutoFillBackground(False)
        self.pushButton_32.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_32, 1, 1, 1, 1)

        self.pushButton_33 = QPushButton(self.gridLayoutWidget)
        self.pushButton_33.setObjectName(u"pushButton_33")
        sizePolicy.setHeightForWidth(self.pushButton_33.sizePolicy().hasHeightForWidth())
        self.pushButton_33.setSizePolicy(sizePolicy)
        self.pushButton_33.setMinimumSize(QSize(35, 35))
        self.pushButton_33.setAutoFillBackground(False)
        self.pushButton_33.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_33, 1, 2, 1, 1)

        self.pushButton_35 = QPushButton(self.gridLayoutWidget)
        self.pushButton_35.setObjectName(u"pushButton_35")
        sizePolicy.setHeightForWidth(self.pushButton_35.sizePolicy().hasHeightForWidth())
        self.pushButton_35.setSizePolicy(sizePolicy)
        self.pushButton_35.setMinimumSize(QSize(35, 35))
        self.pushButton_35.setAutoFillBackground(False)
        self.pushButton_35.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_35, 0, 1, 1, 1)

        self.pushButton_30 = QPushButton(self.gridLayoutWidget)
        self.pushButton_30.setObjectName(u"pushButton_30")
        sizePolicy.setHeightForWidth(self.pushButton_30.sizePolicy().hasHeightForWidth())
        self.pushButton_30.setSizePolicy(sizePolicy)
        self.pushButton_30.setMinimumSize(QSize(35, 35))
        self.pushButton_30.setAutoFillBackground(False)
        self.pushButton_30.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_30, 1, 0, 1, 1)

        self.pushButton_34 = QPushButton(self.gridLayoutWidget)
        self.pushButton_34.setObjectName(u"pushButton_34")
        sizePolicy.setHeightForWidth(self.pushButton_34.sizePolicy().hasHeightForWidth())
        self.pushButton_34.setSizePolicy(sizePolicy)
        self.pushButton_34.setMinimumSize(QSize(35, 35))
        self.pushButton_34.setAutoFillBackground(False)
        self.pushButton_34.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_34, 0, 2, 1, 1)

        self.pushButton_36 = QPushButton(self.gridLayoutWidget)
        self.pushButton_36.setObjectName(u"pushButton_36")
        sizePolicy.setHeightForWidth(self.pushButton_36.sizePolicy().hasHeightForWidth())
        self.pushButton_36.setSizePolicy(sizePolicy)
        self.pushButton_36.setMinimumSize(QSize(35, 35))
        self.pushButton_36.setAutoFillBackground(False)
        self.pushButton_36.setStyleSheet(u"background-color: #F0F0F0;")

        self.gridLayout.addWidget(self.pushButton_36, 0, 0, 1, 1)

        self.gridLayout.setRowStretch(0, 35)
        self.gridLayout.setRowStretch(1, 35)
        self.gridLayout.setRowStretch(2, 35)
        self.gridLayout.setRowStretch(3, 35)
        self.gridLayout.setRowStretch(4, 35)
        self.gridLayout.setRowStretch(5, 35)
        self.gridLayout.setColumnStretch(0, 35)
        self.gridLayout.setColumnStretch(1, 35)
        self.gridLayout.setColumnStretch(2, 35)
        self.gridLayout.setColumnStretch(3, 35)
        self.listView = QListView(self.centralwidget)
        self.listView.setObjectName(u"listView")
        self.listView.setGeometry(QRect(20, 230, 421, 321))
        startmodul.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(startmodul)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 836, 21))
        self.menu_datei = QMenu(self.menubar)
        self.menu_datei.setObjectName(u"menu_datei")
        self.menu_neu = QMenu(self.menu_datei)
        self.menu_neu.setObjectName(u"menu_neu")
        startmodul.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(startmodul)
        self.statusbar.setObjectName(u"statusbar")
        startmodul.setStatusBar(self.statusbar)

        self.menubar.addAction(self.menu_datei.menuAction())
        self.menu_datei.addAction(self.menu_neu.menuAction())
        self.menu_datei.addAction(self.action_speichern)
        self.menu_neu.addAction(self.action_prozent)
        self.menu_neu.addAction(self.action_kredit)
        self.menu_neu.addAction(self.action_mathe)
        self.menu_neu.addAction(self.action_noten)
        self.menu_neu.addAction(self.action_it)
        self.menu_neu.addAction(self.action_finanz)

        self.retranslateUi(startmodul)

        self.tabWidget.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(startmodul)
    # setupUi

    def retranslateUi(self, startmodul):
        startmodul.setWindowTitle(QCoreApplication.translate("startmodul", u"JustForYou", None))
        self.action_speichern.setText(QCoreApplication.translate("startmodul", u"Berechnung speichern", None))
        self.action_prozent.setText(QCoreApplication.translate("startmodul", u"Prozentrechnung", None))
        self.action_kredit.setText(QCoreApplication.translate("startmodul", u"Kreditberechnung", None))
        self.action_mathe.setText(QCoreApplication.translate("startmodul", u"mathematische Berechnung", None))
        self.action_noten.setText(QCoreApplication.translate("startmodul", u"Notenberechnung", None))
        self.action_it.setText(QCoreApplication.translate("startmodul", u"IT-Berechnung", None))
        self.action_finanz.setText(QCoreApplication.translate("startmodul", u"Finanzberechnung", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab), QCoreApplication.translate("startmodul", u"mathematische Berechnungen", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab_3), QCoreApplication.translate("startmodul", u"Prozentrechnung", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab_2), QCoreApplication.translate("startmodul", u"Finanzberechnungen", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab_4), QCoreApplication.translate("startmodul", u"Kreditberechnungen", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab_5), QCoreApplication.translate("startmodul", u"IT-Berechnungen", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tab_6), QCoreApplication.translate("startmodul", u"Notenberechnung", None))
        self.pushButton_9.setText(QCoreApplication.translate("startmodul", u"2", None))
        self.pushButton_12.setText(QCoreApplication.translate("startmodul", u"(-)", None))
        self.pushButton_27.setText(QCoreApplication.translate("startmodul", u"+", None))
        self.pushButton_10.setText(QCoreApplication.translate("startmodul", u"0", None))
        self.pushButton.setText(QCoreApplication.translate("startmodul", u"7", None))
        self.pushButton_8.setText(QCoreApplication.translate("startmodul", u"6", None))
        self.pushButton_2.setText(QCoreApplication.translate("startmodul", u"4", None))
        self.pushButton_11.setText(QCoreApplication.translate("startmodul", u",", None))
        self.pushButton_3.setText(QCoreApplication.translate("startmodul", u"1", None))
        self.pushButton_29.setText(QCoreApplication.translate("startmodul", u"/", None))
        self.pushButton_25.setText(QCoreApplication.translate("startmodul", u"*", None))
        self.pushButton_5.setText(QCoreApplication.translate("startmodul", u"9", None))
        self.pushButton_7.setText(QCoreApplication.translate("startmodul", u"8", None))
        self.pushButton_26.setText(QCoreApplication.translate("startmodul", u"-", None))
        self.pushButton_6.setText(QCoreApplication.translate("startmodul", u"3", None))
        self.pushButton_28.setText(QCoreApplication.translate("startmodul", u"=", None))
        self.pushButton_4.setText(QCoreApplication.translate("startmodul", u"5", None))
        self.pushButton_32.setText(QCoreApplication.translate("startmodul", u"(", None))
        self.pushButton_33.setText(QCoreApplication.translate("startmodul", u")", None))
        self.pushButton_35.setText(QCoreApplication.translate("startmodul", u"\u221a", None))
        self.pushButton_30.setText(QCoreApplication.translate("startmodul", u"C", None))
        self.pushButton_34.setText(QCoreApplication.translate("startmodul", u"Ans", None))
        self.pushButton_36.setText(QCoreApplication.translate("startmodul", u"x\u00b2", None))
        self.menu_datei.setTitle(QCoreApplication.translate("startmodul", u"Datei", None))
        self.menu_neu.setTitle(QCoreApplication.translate("startmodul", u"Neue Berechnung", None))
    # retranslateUi

