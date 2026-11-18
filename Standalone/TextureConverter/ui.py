# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'main.ui'
##
## Created by: Qt User Interface Compiler version 6.9.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QProgressBar,
    QPushButton, QSizePolicy, QSpacerItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget)
import res_rc

class Ui_Main(object):
    def setupUi(self, Main):
        if not Main.objectName():
            Main.setObjectName(u"Main")
        Main.resize(596, 494)
        Main.setAcceptDrops(True)
        self.verticalLayout_2 = QVBoxLayout(Main)
        self.verticalLayout_2.setSpacing(0)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.verticalLayout_2.setContentsMargins(0, 0, 0, 0)
        self.topBar = QWidget(Main)
        self.topBar.setObjectName(u"topBar")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.topBar.sizePolicy().hasHeightForWidth())
        self.topBar.setSizePolicy(sizePolicy)
        self.horizontalLayout = QHBoxLayout(self.topBar)
        self.horizontalLayout.setSpacing(7)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.horizontalLayout.setContentsMargins(7, 7, 7, 7)
        self.addButton = QPushButton(self.topBar)
        self.addButton.setObjectName(u"addButton")
        self.addButton.setMinimumSize(QSize(30, 30))
        self.addButton.setMaximumSize(QSize(30, 30))
        self.addButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        icon = QIcon()
        icon.addFile(u":/icons/plus", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.addButton.setIcon(icon)
        self.addButton.setIconSize(QSize(16, 16))

        self.horizontalLayout.addWidget(self.addButton)

        self.clearButton = QPushButton(self.topBar)
        self.clearButton.setObjectName(u"clearButton")
        self.clearButton.setMinimumSize(QSize(30, 30))
        self.clearButton.setMaximumSize(QSize(16777215, 30))
        self.clearButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.horizontalLayout.addWidget(self.clearButton)

        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout.addItem(self.horizontalSpacer)

        self.label = QLabel(self.topBar)
        self.label.setObjectName(u"label")

        self.horizontalLayout.addWidget(self.label)

        self.formatsCombo = QComboBox(self.topBar)
        self.formatsCombo.setObjectName(u"formatsCombo")
        self.formatsCombo.setMinimumSize(QSize(90, 30))

        self.horizontalLayout.addWidget(self.formatsCombo)

        self.bitsCombo = QComboBox(self.topBar)
        self.bitsCombo.setObjectName(u"bitsCombo")
        self.bitsCombo.setMinimumSize(QSize(90, 30))

        self.horizontalLayout.addWidget(self.bitsCombo)

        self.compressionCombo = QComboBox(self.topBar)
        self.compressionCombo.setObjectName(u"compressionCombo")
        self.compressionCombo.setMinimumSize(QSize(90, 30))

        self.horizontalLayout.addWidget(self.compressionCombo)

        self.settingsButton = QPushButton(self.topBar)
        self.settingsButton.setObjectName(u"settingsButton")
        self.settingsButton.setMinimumSize(QSize(30, 30))
        self.settingsButton.setMaximumSize(QSize(30, 30))
        self.settingsButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        icon1 = QIcon()
        icon1.addFile(u":/icons/gear", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.settingsButton.setIcon(icon1)

        self.horizontalLayout.addWidget(self.settingsButton)


        self.verticalLayout_2.addWidget(self.topBar)

        self.infoBar = QWidget(Main)
        self.infoBar.setObjectName(u"infoBar")
        self.infoBar.setMaximumSize(QSize(16777215, 30))
        self.horizontalLayout_3 = QHBoxLayout(self.infoBar)
        self.horizontalLayout_3.setSpacing(7)
        self.horizontalLayout_3.setObjectName(u"horizontalLayout_3")
        self.horizontalLayout_3.setContentsMargins(7, 0, 7, 0)
        self.infoLabel = QLabel(self.infoBar)
        self.infoLabel.setObjectName(u"infoLabel")
        font = QFont()
        font.setPointSize(9)
        font.setBold(True)
        font.setStyleStrategy(QFont.PreferAntialias)
        self.infoLabel.setFont(font)

        self.horizontalLayout_3.addWidget(self.infoLabel)

        self.closeInfoButton = QPushButton(self.infoBar)
        self.closeInfoButton.setObjectName(u"closeInfoButton")
        self.closeInfoButton.setMinimumSize(QSize(24, 24))
        self.closeInfoButton.setMaximumSize(QSize(24, 24))
        self.closeInfoButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        icon2 = QIcon()
        icon2.addFile(u":/icons/close_bw", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.closeInfoButton.setIcon(icon2)
        self.closeInfoButton.setFlat(False)

        self.horizontalLayout_3.addWidget(self.closeInfoButton)


        self.verticalLayout_2.addWidget(self.infoBar)

        self.progressBar = QProgressBar(Main)
        self.progressBar.setObjectName(u"progressBar")
        self.progressBar.setMaximumSize(QSize(16777215, 30))
        self.progressBar.setValue(24)
        self.progressBar.setAlignment(Qt.AlignCenter)
        self.progressBar.setTextVisible(False)

        self.verticalLayout_2.addWidget(self.progressBar)

        self.body = QVBoxLayout()
        self.body.setSpacing(7)
        self.body.setObjectName(u"body")
        self.body.setContentsMargins(7, 7, 7, 7)
        self.treeWidget = QTreeWidget(Main)
        self.treeWidget.setObjectName(u"treeWidget")
        self.treeWidget.setFocusPolicy(Qt.NoFocus)
        self.treeWidget.setDragDropOverwriteMode(True)
        self.treeWidget.setDragDropMode(QAbstractItemView.DropOnly)
        self.treeWidget.setAlternatingRowColors(True)
        self.treeWidget.setIndentation(0)
        self.treeWidget.setSortingEnabled(True)
        self.treeWidget.setAnimated(True)
        self.treeWidget.header().setCascadingSectionResizes(False)

        self.body.addWidget(self.treeWidget)


        self.verticalLayout_2.addLayout(self.body)

        self.bottomBar = QWidget(Main)
        self.bottomBar.setObjectName(u"bottomBar")
        sizePolicy.setHeightForWidth(self.bottomBar.sizePolicy().hasHeightForWidth())
        self.bottomBar.setSizePolicy(sizePolicy)
        self.horizontalLayout_2 = QHBoxLayout(self.bottomBar)
        self.horizontalLayout_2.setSpacing(7)
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.horizontalLayout_2.setContentsMargins(7, 7, 7, 7)
        self.label_2 = QLabel(self.bottomBar)
        self.label_2.setObjectName(u"label_2")

        self.horizontalLayout_2.addWidget(self.label_2)

        self.outPathLine = QLineEdit(self.bottomBar)
        self.outPathLine.setObjectName(u"outPathLine")
        self.outPathLine.setMinimumSize(QSize(0, 30))

        self.horizontalLayout_2.addWidget(self.outPathLine)

        self.outButton = QPushButton(self.bottomBar)
        self.outButton.setObjectName(u"outButton")
        self.outButton.setMinimumSize(QSize(30, 30))
        self.outButton.setMaximumSize(QSize(30, 30))
        self.outButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        icon3 = QIcon()
        icon3.addFile(u":/icons/folder", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.outButton.setIcon(icon3)
        self.outButton.setIconSize(QSize(16, 16))

        self.horizontalLayout_2.addWidget(self.outButton)

        self.horizontalSpacer_2 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_2.addItem(self.horizontalSpacer_2)

        self.runButton = QPushButton(self.bottomBar)
        self.runButton.setObjectName(u"runButton")
        self.runButton.setMinimumSize(QSize(30, 30))
        self.runButton.setMaximumSize(QSize(16777215, 30))
        self.runButton.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        icon4 = QIcon()
        icon4.addFile(u":/icons/play", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.runButton.setIcon(icon4)
        self.runButton.setIconSize(QSize(16, 16))

        self.horizontalLayout_2.addWidget(self.runButton)


        self.verticalLayout_2.addWidget(self.bottomBar)


        self.retranslateUi(Main)

        QMetaObject.connectSlotsByName(Main)
    # setupUi

    def retranslateUi(self, Main):
        Main.setWindowTitle(QCoreApplication.translate("Main", u"Texture Converter", None))
        self.addButton.setText("")
        self.clearButton.setText(QCoreApplication.translate("Main", u"Clear All", None))
        self.label.setText(QCoreApplication.translate("Main", u"Convert To", None))
#if QT_CONFIG(tooltip)
        self.compressionCombo.setToolTip(QCoreApplication.translate("Main", u"<html><head/><body><p><span style=\" font-size:11pt;\">Output </span><span style=\" font-size:11pt; font-weight:600; color:#2f98f9;\">Compression</span><span style=\" font-size:11pt;\"> method for EXR file.</span></p></body></html>", None))
#endif // QT_CONFIG(tooltip)
#if QT_CONFIG(whatsthis)
        self.compressionCombo.setWhatsThis("")
#endif // QT_CONFIG(whatsthis)
        self.settingsButton.setText("")
        self.infoLabel.setText(QCoreApplication.translate("Main", u"PRMAN Not available", None))
        self.closeInfoButton.setText("")
        ___qtreewidgetitem = self.treeWidget.headerItem()
        ___qtreewidgetitem.setText(2, QCoreApplication.translate("Main", u"SIZE", None));
        ___qtreewidgetitem.setText(1, QCoreApplication.translate("Main", u"FORMAT", None));
        ___qtreewidgetitem.setText(0, QCoreApplication.translate("Main", u"NAME", None));
        self.label_2.setText(QCoreApplication.translate("Main", u"Output Path", None))
        self.outPathLine.setPlaceholderText(QCoreApplication.translate("Main", u"Default (Same Folder)", None))
        self.outButton.setText("")
        self.runButton.setText(QCoreApplication.translate("Main", u"Convert", None))
    # retranslateUi

