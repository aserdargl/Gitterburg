#include "main_window.h"
#include "layer_editor.h"
#include "file_picker.h"
#include "theme.h"

#include <QtCore/QDir>
#include <QtCore/QEvent>
#include <QtCore/QMetaObject>
#include <QtCore/QSettings>
#include <QtGui/QCloseEvent>
#include <QtWidgets/QAbstractSpinBox>
#include <QtWidgets/QColorDialog>
#include <QtWidgets/QFormLayout>
#include <QtWidgets/QFrame>
#include <QtWidgets/QGridLayout>
#include <QtWidgets/QMessageBox>
#include <QtWidgets/QScrollArea>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <utility>

namespace gitterburg {

namespace {
enum FamilyTab {
    NormalTab, GradientTab, AnisotropicTab, HybridTab, ShiftTab, HierarchicTab,
    WallLayersTab, MorphTab, CoreLayersTab, CustomFieldTab
};

class WheelSafeFilter final : public QObject {
public:
    explicit WheelSafeFilter(QObject *parent = nullptr)
        : QObject(parent)
    {
    }

protected:
    bool eventFilter(QObject *watched, QEvent *event) override
    {
        if (event->type() == QEvent::Wheel) {
            if (auto *widget = qobject_cast<QWidget *>(watched)) {
                if (!widget->hasFocus()) {
                    event->ignore();
                    return true;
                }
            }
        }
        return QObject::eventFilter(watched, event);
    }
};

QFrame *createVerticalSeparator(QWidget *parent = nullptr)
{
    auto *line = new QFrame(parent);
    line->setFrameShape(QFrame::VLine);
    line->setFrameShadow(QFrame::Plain);
    line->setFixedWidth(1);
    line->setFixedHeight(24);
    line->setStyleSheet(QStringLiteral("background-color: #CBD5E1; border: none;"));
    return line;
}

void updateColorSwatchStyle(QPushButton *btn, const QColor &c)
{
    const int luma = (299 * c.red() + 587 * c.green() + 114 * c.blue()) / 1000;
    const QString fg = (luma >= 150) ? QStringLiteral("#111827") : QStringLiteral("#FFFFFF");
    btn->setStyleSheet(QStringLiteral(
        "QPushButton { background-color: %1; color: %2; border: 1px solid #64748B; "
        "border-radius: 4px; min-height: 24px; max-height: 24px; padding: 0px 6px; }"
        "QPushButton:hover { border: 1px solid #34465A; }")
                           .arg(c.name(), fg));
}
} // namespace

MainWindow::MainWindow(QWidget *parent)
    : QMainWindow(parent)
    , cancelToken_(gitterburg_cancel_token_new())
{
    setWindowTitle(QStringLiteral("Gitterburg Native  |  C++20 Qt6 + Rust Core"));
    setMinimumSize(theme::kMinWindowWidth, theme::kMinWindowHeight);
    resize(theme::kDefaultWindowWidth, theme::kDefaultWindowHeight);

    wheelFilter_ = new WheelSafeFilter(this);
    buildUi();
    restoreWindowState();
    selectCategoryAndSubMode(1, 0);
    applyLanguage();
    updateGridPointSummary();
}

MainWindow::~MainWindow()
{
    cancelGeneration();
    if (workerThread_.joinable()) {
        workerThread_.join();
    }
}

void MainWindow::closeEvent(QCloseEvent *event)
{
    saveWindowState();
    cancelGeneration();
    if (workerThread_.joinable()) {
        workerThread_.join();
    }
    QMainWindow::closeEvent(event);
}

void MainWindow::buildUi()
{
    auto *central = new QWidget(this);
    central->setObjectName(QStringLiteral("CentralRoot"));
    auto *rootLayout = new QVBoxLayout(central);
    rootLayout->setContentsMargins(8, 8, 8, 8);
    rootLayout->setSpacing(6);

    rootLayout->addWidget(buildHeaderBar());

    mainSplitter_ = new QSplitter(Qt::Horizontal, central);
    mainSplitter_->setChildrenCollapsible(false);
    mainSplitter_->setHandleWidth(5);

    auto *leftPanel = buildInspectorPanel();
    mainSplitter_->addWidget(leftPanel);

    auto *rightContainer = new QFrame(mainSplitter_);
    rightContainer->setObjectName(QStringLiteral("PanelFrame"));
    auto *rightLayout = new QHBoxLayout(rightContainer);
    rightLayout->setContentsMargins(6, 6, 6, 6);
    rightLayout->setSpacing(6);

    viewport_ = new ViewportWidget(rightContainer);
    rightLayout->addWidget(viewport_, 1);
    rightLayout->addWidget(buildRightControlColumn(), 0);

    mainSplitter_->addWidget(rightContainer);
    mainSplitter_->setStretchFactor(0, 0);
    mainSplitter_->setStretchFactor(1, 1);
    mainSplitter_->setSizes({theme::kDefaultInspectorWidth,
                             theme::kDefaultWindowWidth - theme::kDefaultInspectorWidth - 24});

    rootLayout->addWidget(mainSplitter_, 1);
    rootLayout->addWidget(buildCommandBar(), 0);

    setCentralWidget(central);
}

QWidget *MainWindow::buildHeaderBar()
{
    auto *header = new QFrame(this);
    header->setObjectName(QStringLiteral("HeaderBar"));
    auto *vbox = new QVBoxLayout(header);
    vbox->setContentsMargins(8, 6, 8, 6);
    vbox->setSpacing(5);

    auto *topRow = new QHBoxLayout();
    topRow->setSpacing(6);

    mainTabGroup_ = new QButtonGroup(this);
    mainTabGroup_->setExclusive(true);

    const std::array<QString, 4> tabTitles{
        QStringLiteral("Truss Lattice"),
        QStringLiteral("TPMS"),
        QStringLiteral("Porous"),
        QStringLiteral("Fusion"),
    };
    for (int i = 0; i < 4; ++i) {
        auto *btn = new QPushButton(tabTitles[static_cast<size_t>(i)], header);
        btn->setCheckable(true);
        btn->setFocusPolicy(Qt::NoFocus);
        btn->setProperty("role", QStringLiteral("mainTab"));
        mainTabGroup_->addButton(btn, i);
        mainTabButtons_[static_cast<size_t>(i)] = btn;
        topRow->addWidget(btn);
        QObject::connect(btn, &QPushButton::clicked, this, [this, i]() {
            selectCategoryAndSubMode(i, 0);
        });
    }

    topRow->addStretch(1);

    archBadgeLabel_ = new QLabel(QStringLiteral("Qt6 C++20  +  Rust Rayon"), header);
    archBadgeLabel_->setObjectName(QStringLiteral("SectionTitle"));
    topRow->addWidget(archBadgeLabel_);

    langButton_ = new QPushButton(QStringLiteral("TR"), header);
    langButton_->setFixedWidth(48);
    langButton_->setToolTip(QStringLiteral("Switch interface language (EN / TR)"));
    QObject::connect(langButton_, &QPushButton::clicked, this, [this]() {
        turkish_ = !turkish_;
        applyLanguage();
    });
    topRow->addWidget(langButton_);
    vbox->addLayout(topRow);

    subTabContainer_ = new QWidget(header);
    subTabLayout_ = new QHBoxLayout(subTabContainer_);
    subTabLayout_->setContentsMargins(0, 0, 0, 0);
    subTabLayout_->setSpacing(5);
    subTabGroup_ = new QButtonGroup(this);
    subTabGroup_->setExclusive(true);
    vbox->addWidget(subTabContainer_);

    return header;
}

QWidget *MainWindow::buildInspectorPanel()
{
    auto *panelFrame = new QFrame(this);
    panelFrame->setObjectName(QStringLiteral("PanelFrame"));
    panelFrame->setMinimumWidth(theme::kMinInspectorWidth);
    panelFrame->setMaximumWidth(theme::kMaxInspectorWidth);

    auto *frameLayout = new QVBoxLayout(panelFrame);
    frameLayout->setContentsMargins(4, 4, 4, 4);
    frameLayout->setSpacing(0);

    auto *scroll = new QScrollArea(panelFrame);
    scroll->setObjectName(QStringLiteral("InspectorScroll"));
    scroll->setWidgetResizable(true);
    scroll->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);

    auto *content = new QWidget(scroll);
    content->setObjectName(QStringLiteral("InspectorContent"));
    auto *vbox = new QVBoxLayout(content);
    vbox->setContentsMargins(6, 4, 6, 8);
    vbox->setSpacing(8);

    auto installWheelGuard = [this](QWidget *w) {
        w->setFocusPolicy(Qt::StrongFocus);
        w->installEventFilter(wheelFilter_);
    };

    // 1. Structure Family Group
    familyGroup_ = new QGroupBox(QStringLiteral("v  Structure Family"), content);
    auto *famForm = new QFormLayout(familyGroup_);
    famForm->setContentsMargins(6, 4, 6, 6);
    famForm->setSpacing(6);

    primaryFamilyLabel_ = new QLabel(QStringLiteral("Surface / Type:"), familyGroup_);
    primaryFamilyCombo_ = new QComboBox(familyGroup_);
    installWheelGuard(primaryFamilyCombo_);
    famForm->addRow(primaryFamilyLabel_, primaryFamilyCombo_);

    secondaryFamilyLabel_ = new QLabel(QStringLiteral("Secondary Type:"), familyGroup_);
    secondaryFamilyCombo_ = new QComboBox(familyGroup_);
    secondaryFamilyCombo_->addItems(RustCatalog::tpmsFamilies());
    secondaryFamilyCombo_->addItems(RustCatalog::trussFamilies());
    secondaryFamilyCombo_->setCurrentText(QStringLiteral("S. Diamond"));
    installWheelGuard(secondaryFamilyCombo_);
    famForm->addRow(secondaryFamilyLabel_, secondaryFamilyCombo_);

    fusionMethodLabel_ = new QLabel(QStringLiteral("Blend Method:"), familyGroup_);
    fusionMethodCombo_ = new QComboBox(familyGroup_);
    fusionMethodCombo_->addItems(RustCatalog::fusionMethods());
    fusionMethodCombo_->setCurrentText(QStringLiteral("Sigmoid"));
    installWheelGuard(fusionMethodCombo_);
    famForm->addRow(fusionMethodLabel_, fusionMethodCombo_);

    solidModeLabel_ = new QLabel(QStringLiteral("Solid Mode:"), familyGroup_);
    solidModeCombo_ = new QComboBox(familyGroup_);
    solidModeCombo_->addItems({QStringLiteral("Sheet (Shell)"), QStringLiteral("Skeletal (Network)")});
    installWheelGuard(solidModeCombo_);
    famForm->addRow(solidModeLabel_, solidModeCombo_);

    porousSeedsLabel_ = new QLabel(QStringLiteral("Pore Seeds:"), familyGroup_);
    porousSeedsSpin_ = new QSpinBox(familyGroup_);
    porousSeedsSpin_->setRange(6, 800);
    porousSeedsSpin_->setValue(48);
    installWheelGuard(porousSeedsSpin_);
    famForm->addRow(porousSeedsLabel_, porousSeedsSpin_);

    vbox->addWidget(familyGroup_);
    modeGroup_ = new QGroupBox(content);
    auto* modeForm = new QFormLayout(modeGroup_);
    auto number = [&](const QString& label, double minimum, double maximum, double value) {
        auto* spin = new QDoubleSpinBox(modeGroup_);
        spin->setRange(minimum, maximum);
        spin->setDecimals(3);
        spin->setSingleStep(0.1);
        spin->setValue(value);
        installWheelGuard(spin);
        modeForm->addRow(label, spin);
        return spin;
    };
    modeAxis_ = new QComboBox(modeGroup_);
    modeAxis_->addItems({ "X", "Y", "Z" });
    modeAxis_->setCurrentIndex(2);
    installWheelGuard(modeAxis_);
    modeForm->addRow(QStringLiteral("Axis"), modeAxis_);
    angle_ = number(QStringLiteral("Shift angle (deg)"), -88.999, 88.999, 45);
    blend_ = number(QStringLiteral("Blend"), 0, 1, 0.35);
    secondaryCell_ = number(QStringLiteral("Secondary cell (mm)"), 0.05, 500, 10);
    wallGap_ = number(QStringLiteral("Center gap (mm)"), 0, 500, 0.2);
    expression_ = new QLineEdit(QStringLiteral("sin(X)*cos(Y)+sin(Y)*cos(Z)+sin(Z)*cos(X)"), modeGroup_);
    expression_->setCursorPosition(0);
    expression_->setObjectName(QStringLiteral("CustomFieldExpression"));
    modeForm->addRow(QStringLiteral("F(X,Y,Z)"), expression_);
    parameters_ = new QLineEdit(modeGroup_);
    parameters_->setPlaceholderText(QStringLiteral("a=1; b=2"));
    modeForm->addRow(QStringLiteral("Parameters"), parameters_);
    auto choice = [&](const QString& label, const QStringList& items) {
        auto* combo = new QComboBox(modeGroup_);
        combo->addItems(items);
        installWheelGuard(combo);
        modeForm->addRow(label, combo);
        return combo;
    };
    morphVariant_ = choice("Variant", { "Normal", "Phased", "TransitionPhase" });
    phaseTarget_ = choice("Phase material", { "Primary", "Secondary" });
    phaseTarget_->setCurrentIndex(1);
    matchDensity_ = new QCheckBox("Match relative density", modeGroup_);
    modeForm->addRow(matchDensity_);
    matchDensity_->setChecked(true);
    targetDensity_ = number("Relative density (%)", 0.1, 99.9, 30.0);
    fixedBlend_ = new QCheckBox("Fixed blend", modeGroup_);
    fullTransition_ = new QCheckBox("Full transition", modeGroup_);
    fullTransition_->setChecked(true);
    modeForm->addRow(fixedBlend_);
    modeForm->addRow(fullTransition_);
    morphStart_ = number("Transition start (mm)", -10000, 10000, 5);
    morphEnd_ = number("Transition end (mm)", -10000, 10000, 15);
    amplitude_ = number("Phase amplitude", -10, 10, 0.6);
    for (int a = 0; a < 3; ++a)
        phaseShift_[a] = number(QString("Phase shift %1 (%)").arg(QString("XYZ").at(a)), -1000, 1000, 0);
    auto refreshMorph = [this] { syncControlsForMode(); };
    connect(matchDensity_, &QCheckBox::toggled, this, refreshMorph);
    connect(fixedBlend_, &QCheckBox::toggled, this, refreshMorph);
    connect(fullTransition_, &QCheckBox::toggled, this, refreshMorph);
    connect(morphVariant_, &QComboBox::currentIndexChanged, this, refreshMorph);
    hybridLayers_ = new LayerEditor(false, wheelFilter_, modeGroup_);
    coreLayers_ = new LayerEditor(true, wheelFilter_, modeGroup_);
    modeForm->addRow(hybridLayers_);
    modeForm->addRow(coreLayers_);
    vbox->addWidget(modeGroup_);

    // 2. Domain & Unit Cell Group
    domainGroup_ = new QGroupBox(QStringLiteral("v  Domain & Unit Cell (mm)"), content);
    auto* domGrid = new QGridLayout(domainGroup_);
    domGrid->setContentsMargins(6, 4, 6, 6);
    domGrid->setSpacing(5);

    domGrid->addWidget(new QLabel(QStringLiteral("Dimensions X / Y / Z (mm):"), domainGroup_), 0, 0, 1, 3);
    for (int a = 0; a < 3; ++a) {
        auto *sp = new QDoubleSpinBox(domainGroup_);
        sp->setRange(1.0, 1000.0);
        sp->setDecimals(1);
        sp->setSingleStep(2.0);
        sp->setValue(20.0);
        installWheelGuard(sp);
        dimSpins_[static_cast<size_t>(a)] = sp;
        domGrid->addWidget(sp, 1, a);
    }

    domGrid->addWidget(new QLabel(QStringLiteral("Unit Cell X / Y / Z (mm):"), domainGroup_), 2, 0, 1, 3);
    for (int a = 0; a < 3; ++a) {
        auto *sp = new QDoubleSpinBox(domainGroup_);
        sp->setRange(0.5, 500.0);
        sp->setDecimals(2);
        sp->setSingleStep(1.0);
        sp->setValue(10.0);
        installWheelGuard(sp);
        cellSpins_[static_cast<size_t>(a)] = sp;
        domGrid->addWidget(sp, 3, a);
    }

    boundaryLabel_ = new QLabel(QStringLiteral("Envelope:"), domainGroup_);
    boundaryCombo_ = new QComboBox(domainGroup_);
    boundaryCombo_->addItems({
        QStringLiteral("Box"),
        QStringLiteral("Cylindrical"),
        QStringLiteral("Spherical"),
    });
    installWheelGuard(boundaryCombo_);
    domGrid->addWidget(boundaryLabel_, 4, 0);
    domGrid->addWidget(boundaryCombo_, 4, 1, 1, 2);

    vbox->addWidget(domainGroup_);

    // 3. Wall Thickness & Grading Group
    thicknessGroup_ = new QGroupBox(QStringLiteral("v  Thickness & Grading"), content);
    auto *thForm = new QFormLayout(thicknessGroup_);
    thForm->setContentsMargins(6, 4, 6, 6);
    thForm->setSpacing(6);

    thicknessLabel_ = new QLabel(QStringLiteral("Thickness (t):"), thicknessGroup_);
    thicknessSpin_ = new QDoubleSpinBox(thicknessGroup_);
    thicknessSpin_->setRange(0.05, 1.80);
    thicknessSpin_->setDecimals(2);
    thicknessSpin_->setSingleStep(0.05);
    thicknessSpin_->setValue(0.45);
    installWheelGuard(thicknessSpin_);
    thForm->addRow(thicknessLabel_, thicknessSpin_);

    isoOffsetLabel_ = new QLabel(QStringLiteral("Iso Offset:"), thicknessGroup_);
    isoOffsetSpin_ = new QDoubleSpinBox(thicknessGroup_);
    isoOffsetSpin_->setRange(-0.90, 0.90);
    isoOffsetSpin_->setDecimals(2);
    isoOffsetSpin_->setSingleStep(0.05);
    isoOffsetSpin_->setValue(0.0);
    installWheelGuard(isoOffsetSpin_);
    thForm->addRow(isoOffsetLabel_, isoOffsetSpin_);

    gradientCheck_ = new QCheckBox(QStringLiteral("Spatial Thickness Gradient"), thicknessGroup_);
    thForm->addRow(gradientCheck_);

    thicknessEndLabel_ = new QLabel(QStringLiteral("End Thickness:"), thicknessGroup_);
    thicknessEndSpin_ = new QDoubleSpinBox(thicknessGroup_);
    thicknessEndSpin_->setRange(0.05, 1.80);
    thicknessEndSpin_->setDecimals(2);
    thicknessEndSpin_->setSingleStep(0.05);
    thicknessEndSpin_->setValue(0.85);
    installWheelGuard(thicknessEndSpin_);
    thForm->addRow(thicknessEndLabel_, thicknessEndSpin_);

    gradientAxisLabel_ = new QLabel(QStringLiteral("Gradient Axis:"), thicknessGroup_);
    gradientAxisCombo_ = new QComboBox(thicknessGroup_);
    gradientAxisCombo_->addItems({QStringLiteral("X Axis"), QStringLiteral("Y Axis"), QStringLiteral("Z Axis")});
    gradientAxisCombo_->setCurrentIndex(2);
    installWheelGuard(gradientAxisCombo_);
    thForm->addRow(gradientAxisLabel_, gradientAxisCombo_);

    sharpnessLabel_ = new QLabel(QStringLiteral("Transition Width:"), thicknessGroup_);
    sharpnessSpin_ = new QDoubleSpinBox(thicknessGroup_);
    sharpnessSpin_->setRange(0.05, 2.00);
    sharpnessSpin_->setDecimals(2);
    sharpnessSpin_->setSingleStep(0.05);
    sharpnessSpin_->setValue(0.35);
    installWheelGuard(sharpnessSpin_);
    thForm->addRow(sharpnessLabel_, sharpnessSpin_);

    QObject::connect(gradientCheck_, &QCheckBox::toggled, this, [this](bool on) {
        thicknessEndSpin_->setEnabled(on);
        gradientAxisCombo_->setEnabled(on);
    });
    thicknessEndSpin_->setEnabled(false);
    gradientAxisCombo_->setEnabled(false);

    vbox->addWidget(thicknessGroup_);

    // 4. Mesh Grid Group
    meshGridGroup_ = new QGroupBox(QStringLiteral("v  Sampling Grid & Chunking"), content);
    auto *meshGrid = new QGridLayout(meshGridGroup_);
    meshGrid->setContentsMargins(6, 4, 6, 6);
    meshGrid->setSpacing(5);

    meshGrid->addWidget(new QLabel(QStringLiteral("Grid Resolution Nx / Ny / Nz:"), meshGridGroup_), 0, 0, 1, 3);
    for (int a = 0; a < 3; ++a) {
        auto *sp = new QSpinBox(meshGridGroup_);
        sp->setRange(10, 320);
        sp->setSingleStep(4);
        sp->setValue(44);
        installWheelGuard(sp);
        resSpins_[static_cast<size_t>(a)] = sp;
        meshGrid->addWidget(sp, 1, a);
        QObject::connect(sp, &QSpinBox::valueChanged, this, [this](int) {
            updateGridPointSummary();
        });
    }

    gridPointsLabel_ = new QLabel(meshGridGroup_);
    gridPointsLabel_->setObjectName(QStringLiteral("MutedStatus"));
    meshGrid->addWidget(gridPointsLabel_, 2, 0, 1, 3);

    chunkSlabLabel_ = new QLabel(QStringLiteral("Chunk Z-Slabs:"), meshGridGroup_);
    chunkSlabSpin_ = new QSpinBox(meshGridGroup_);
    chunkSlabSpin_->setRange(4, 128);
    chunkSlabSpin_->setValue(12);
    chunkSlabSpin_->setToolTip(QStringLiteral("Z-slabs per partition when Chunked Mode is active."));
    installWheelGuard(chunkSlabSpin_);
    meshGrid->addWidget(chunkSlabLabel_, 3, 0, 1, 2);
    meshGrid->addWidget(chunkSlabSpin_, 3, 2, 1, 1);

    vbox->addWidget(meshGridGroup_);
    vbox->addStretch(1);

    scroll->setWidget(content);
    frameLayout->addWidget(scroll);
    return panelFrame;
}

QWidget *MainWindow::buildRightControlColumn()
{
    auto *col = new QFrame(this);
    col->setObjectName(QStringLiteral("RightColumnFrame"));
    col->setFixedWidth(theme::kRightColumnWidth);

    auto *vbox = new QVBoxLayout(col);
    vbox->setContentsMargins(8, 8, 8, 8);
    vbox->setSpacing(8);

    // Orientation / Camera Views
    viewSectionTitle_ = new QLabel(QStringLiteral("Orientation / View"), col);
    viewSectionTitle_->setObjectName(QStringLiteral("SectionTitle"));
    vbox->addWidget(viewSectionTitle_);

    auto *viewGrid = new QGridLayout();
    viewGrid->setSpacing(4);
    auto makeViewBtn = [this, col](const QString &txt, ViewportWidget::ViewPreset preset) {
        auto *b = new QPushButton(txt, col);
        QObject::connect(b, &QPushButton::clicked, this, [this, preset]() {
            viewport_->applyViewPreset(preset);
        });
        return b;
    };
    viewGrid->addWidget(makeViewBtn(QStringLiteral("Iso"), ViewportWidget::ViewPreset::Isometric), 0, 0);
    viewGrid->addWidget(makeViewBtn(QStringLiteral("Top"), ViewportWidget::ViewPreset::Top), 0, 1);
    viewGrid->addWidget(makeViewBtn(QStringLiteral("Front"), ViewportWidget::ViewPreset::Front), 1, 0);
    viewGrid->addWidget(makeViewBtn(QStringLiteral("Right"), ViewportWidget::ViewPreset::Right), 1, 1);

    auto *fitBtn = new QPushButton(QStringLiteral("Reset / Fit"), col);
    QObject::connect(fitBtn, &QPushButton::clicked, this, [this]() {
        viewport_->fitToView();
    });
    viewGrid->addWidget(fitBtn, 2, 0, 1, 2);
    vbox->addLayout(viewGrid);

    // Display Group
    displaySectionTitle_ = new QLabel(QStringLiteral("Display"), col);
    displaySectionTitle_->setObjectName(QStringLiteral("SectionTitle"));
    vbox->addWidget(displaySectionTitle_);

    auto *colorRow = new QHBoxLayout();
    colorRow->setSpacing(4);
    colorSwatchButton_ = new QPushButton(QStringLiteral("Color"), col);
    updateColorSwatchStyle(colorSwatchButton_, theme::defaultModelColor());
    QObject::connect(colorSwatchButton_, &QPushButton::clicked, this, [this]() {
        pickMaterialColor();
    });
    colorDefaultButton_ = new QPushButton(QStringLiteral("Default"), col);
    QObject::connect(colorDefaultButton_, &QPushButton::clicked, this, [this]() {
        viewport_->setMaterialColor(theme::defaultModelColor());
        updateColorSwatchStyle(colorSwatchButton_, theme::defaultModelColor());
    });
    colorRow->addWidget(colorSwatchButton_, 1);
    colorRow->addWidget(colorDefaultButton_, 1);
    vbox->addLayout(colorRow);

    meshEdgesButton_ = new QPushButton(QStringLiteral("Mesh Edges"), col);
    meshEdgesButton_->setCheckable(true);
    meshEdgesButton_->setToolTip(QStringLiteral("Show triangle mesh lines in the 3D preview."));
    QObject::connect(meshEdgesButton_, &QPushButton::toggled, this, [this](bool on) {
        viewport_->setShowMeshEdges(on);
    });
    vbox->addWidget(meshEdgesButton_);

    auto *opRow = new QHBoxLayout();
    opRow->addWidget(new QLabel(QStringLiteral("Opacity:"), col));
    opacitySlider_ = new QSlider(Qt::Horizontal, col);
    opacitySlider_->setRange(20, 100);
    opacitySlider_->setValue(100);
    QObject::connect(opacitySlider_, &QSlider::valueChanged, this, [this](int val) {
        viewport_->setOpacity(static_cast<float>(val) / 100.0f);
    });
    opRow->addWidget(opacitySlider_, 1);
    vbox->addLayout(opRow);

    // Section Plane Group
    cutSectionTitle_ = new QLabel(QStringLiteral("Section Cut"), col);
    cutSectionTitle_->setObjectName(QStringLiteral("SectionTitle"));
    vbox->addWidget(cutSectionTitle_);

    sectionToggleButton_ = new QPushButton(QStringLiteral("Enable Cut"), col);
    sectionToggleButton_->setCheckable(true);
    QObject::connect(sectionToggleButton_, &QPushButton::toggled, this, [this](bool on) {
        viewport_->setSectionEnabled(on);
    });
    vbox->addWidget(sectionToggleButton_);

    auto *axisRow = new QHBoxLayout();
    axisRow->setSpacing(3);
    auto *axisGroup = new QButtonGroup(this);
    axisGroup->setExclusive(true);
    const std::array<const char *, 3> axNames{"X", "Y", "Z"};
    for (int a = 0; a < 3; ++a) {
        auto *ab = new QPushButton(QString::fromLatin1(axNames[static_cast<size_t>(a)]), col);
        ab->setCheckable(true);
        ab->setChecked(a == 2);
        axisGroup->addButton(ab, a);
        sectionAxisButtons_[static_cast<size_t>(a)] = ab;
        axisRow->addWidget(ab);
        QObject::connect(ab, &QPushButton::clicked, this, [this, a]() {
            viewport_->setSectionAxis(a);
        });
    }
    vbox->addLayout(axisRow);

    sectionSlider_ = new QSlider(Qt::Horizontal, col);
    sectionSlider_->setRange(-90, 90);
    sectionSlider_->setValue(0);
    QObject::connect(sectionSlider_, &QSlider::valueChanged, this, [this](int v) {
        viewport_->setSectionRatio(static_cast<float>(v) / 100.0f);
    });
    vbox->addWidget(sectionSlider_);

    vbox->addStretch(1);
    return col;
}

QWidget *MainWindow::buildCommandBar()
{
    auto *bar = new QFrame(this);
    bar->setObjectName(QStringLiteral("CommandBar"));
    auto *hbox = new QHBoxLayout(bar);
    hbox->setContentsMargins(10, 6, 10, 6);
    hbox->setSpacing(6);

    // Format -> Auto Mesh -> Separator -> Export -> Feature actions (per STYLE_GUIDE.md)
    formatLabel_ = new QLabel(QStringLiteral("Format:"), bar);
    hbox->addWidget(formatLabel_);

    formatCombo_ = new QComboBox(bar);
    formatCombo_->addItems({QStringLiteral("STL"), QStringLiteral("OBJ"), QStringLiteral("PLY")});
    formatCombo_->setFixedWidth(74);
    hbox->addWidget(formatCombo_);

    autoMeshButton_ = new QPushButton(QStringLiteral("Auto Mesh"), bar);
    QObject::connect(autoMeshButton_, &QPushButton::clicked, this, [this]() {
        applyAutoMesh();
    });
    hbox->addWidget(autoMeshButton_);

    autoMeshTargetCombo_ = new QComboBox(bar);
    autoMeshTargetCombo_->addItem(QStringLiteral("Draft (40k)"), 40000u);
    autoMeshTargetCombo_->addItem(QStringLiteral("Standard (100k)"), 100000u);
    autoMeshTargetCombo_->addItem(QStringLiteral("Fine (250k)"), 250000u);
    autoMeshTargetCombo_->setCurrentIndex(1);
    autoMeshTargetCombo_->setFixedWidth(122);
    hbox->addWidget(autoMeshTargetCombo_);

    hbox->addWidget(createVerticalSeparator(bar));

    exportButton_ = new QPushButton(QStringLiteral("Export"), bar);
    exportButton_->setEnabled(false);
    QObject::connect(exportButton_, &QPushButton::clicked, this, [this]() {
        exportCurrentMesh();
    });
    hbox->addWidget(exportButton_);

    chunkedModeButton_ = new QPushButton(QStringLiteral("Chunked Mode"), bar);
    chunkedModeButton_->setCheckable(true);
    chunkedModeButton_->setChecked(false);
    chunkedModeButton_->setToolTip(
        QStringLiteral("User-controlled partitioned slab generation. Never auto-enabled."));
    hbox->addWidget(chunkedModeButton_);

    hbox->addSpacing(4);

    progressBar_ = new QProgressBar(bar);
    progressBar_->setRange(0, 100);
    progressBar_->setValue(0);
    progressBar_->setFixedWidth(96);
    hbox->addWidget(progressBar_);

    statusLabel_ = new QLabel(QStringLiteral("Ready"), bar);
    statusLabel_->setObjectName(QStringLiteral("MutedStatus"));
    statusLabel_->setMinimumWidth(90);
    hbox->addWidget(statusLabel_, 1);

    cancelButton_ = new QPushButton(QStringLiteral("Cancel"), bar);
    cancelButton_->setProperty("role", QStringLiteral("danger"));
    cancelButton_->setEnabled(false);
    QObject::connect(cancelButton_, &QPushButton::clicked, this, [this]() {
        cancelGeneration();
    });
    hbox->addWidget(cancelButton_);

    generateButton_ = new QPushButton(QStringLiteral("Generate"), bar);
    generateButton_->setObjectName(QStringLiteral("GenerateStructure"));
    generateButton_->setProperty("role", QStringLiteral("primary"));
    generateButton_->setFixedWidth(112);
    QObject::connect(generateButton_, &QPushButton::clicked, this, [this]() {
        startAsyncGeneration();
    });
    hbox->addWidget(generateButton_);

    return bar;
}

void MainWindow::selectCategoryAndSubMode(int category, int subModeIndex)
{
    currentCategory_ = std::clamp(category, 0, 3);
    currentSubMode_ = std::clamp(subModeIndex, 0, std::array{7, 9, 1, 3}[currentCategory_]);
    if (auto *btn = mainTabButtons_[static_cast<size_t>(currentCategory_)]) {
        btn->setChecked(true);
    }

    primaryFamilyCombo_->clear();
    if (currentCategory_ == 0) {
        primaryFamilyCombo_->addItems(RustCatalog::trussFamilies());
        primaryFamilyCombo_->setCurrentText(QStringLiteral("Octet Truss"));
    } else if (currentCategory_ == 1) {
        primaryFamilyCombo_->addItems(RustCatalog::tpmsFamilies());
        primaryFamilyCombo_->setCurrentText(QStringLiteral("Gyroid"));
    } else if (currentCategory_ == 2) {
        primaryFamilyCombo_->addItems(RustCatalog::porousFamilies());
        primaryFamilyCombo_->setCurrentIndex(std::min(currentSubMode_, 1));
    } else {
        primaryFamilyCombo_->addItems(RustCatalog::tpmsFamilies());
        primaryFamilyCombo_->addItems(RustCatalog::trussFamilies());
        primaryFamilyCombo_->setCurrentText(QStringLiteral("Gyroid"));
    }

    rebuildSubTabs();
    syncControlsForMode();
}

void MainWindow::rebuildSubTabs()
{
    while (QLayoutItem* item = subTabLayout_->takeAt(0)) {
        if (QWidget* w = item->widget()) {
            subTabGroup_->removeButton(qobject_cast<QPushButton*>(w));
            w->deleteLater();
        }
        delete item;
    }

    QStringList subLabels;
    if (currentCategory_ == 0 || currentCategory_ == 1) {
        subLabels = turkish_ ? QStringList { QStringLiteral("Normal"), QStringLiteral("Gradyan"),
            QStringLiteral("Anizotropik") }
                             : QStringList { QStringLiteral("Normal"), QStringLiteral("Gradient"),
                                   QStringLiteral("Anisotropic") };
    } else if (currentCategory_ == 2) {
        subLabels = turkish_
            ? QStringList { QStringLiteral("Voronoi Hucresel"), QStringLiteral("Spinodal Kopuk") }
            : QStringList { QStringLiteral("Voronoi Cellular"), QStringLiteral("Spinodal Foam") };
    } else {
        subLabels = turkish_ ? QStringList { QStringLiteral("Sigmoid Gecis"), QStringLiteral("Dogrusal"),
            QStringLiteral("Radyal"), QStringLiteral("Boolean") }
                             : QStringList { QStringLiteral("Sigmoid Blend"), QStringLiteral("Linear"),
                                   QStringLiteral("Radial"), QStringLiteral("Boolean") };
    }

    if (currentCategory_ <= 1) {
        subLabels.append(turkish_
                ? QStringList { "Hibrit", "Kaydirma", "Hiyerarsik", "Duvar Katmanlari", "Morf" }
                : QStringList { "Hybrid", "Shift", "Hierarchic", "Wall Layers", "Morph" });
        if (currentCategory_ == 1)
            subLabels.append(turkish_ ? QStringList { "Cekirdek Katmanlari", "Ozel Alan" }
                                      : QStringList { "Core Layers", "Custom Field" });
    }
    for (int i = 0; i < subLabels.size(); ++i) {
        auto* sb = new QPushButton(subLabels[i], subTabContainer_);
        sb->setCheckable(true);
        sb->setFocusPolicy(Qt::NoFocus);
        sb->setProperty("role", QStringLiteral("subTab"));
        sb->setChecked(i == currentSubMode_);
        subTabGroup_->addButton(sb, i);
        subTabLayout_->addWidget(sb);
        QObject::connect(sb, &QPushButton::clicked, this, [this, i]() {
            currentSubMode_ = i;
            syncControlsForMode();
        });
    }
    subTabLayout_->addStretch(1);
}

void MainWindow::syncControlsForMode()
{
    const bool isFusion = (currentCategory_ == 3);
    const bool isPorous = (currentCategory_ == 2);
    const bool isTpms = (currentCategory_ == 1);

    const int mode = currentCategory_ <= 1 ? currentSubMode_ : 0;
    if (currentCategory_ <= 1) {
        const auto families = currentCategory_ == 0 && mode != MorphTab ? RustCatalog::trussFamilies()
                                                                        : RustCatalog::tpmsFamilies();
        if (primaryFamilyCombo_->count() && !families.contains(primaryFamilyCombo_->currentText())) {
            primaryFamilyCombo_->clear();
            primaryFamilyCombo_->addItems(families);
        }
    }
    const auto secondaryFamilies = mode == MorphTab
        ? RustCatalog::tpmsFamilies()
        : RustCatalog::tpmsFamilies() + RustCatalog::trussFamilies();
    if (secondaryFamilyCombo_->count() != secondaryFamilies.size()) {
        const QString previous = secondaryFamilyCombo_->currentText();
        secondaryFamilyCombo_->clear();
        secondaryFamilyCombo_->addItems(secondaryFamilies);
        secondaryFamilyCombo_->setCurrentText(
            secondaryFamilies.contains(previous) ? previous : QStringLiteral("S. Diamond"));
    }
    const bool twoFamilies = isFusion || mode == HierarchicTab || mode == MorphTab;
    secondaryFamilyLabel_->setVisible(twoFamilies);
    secondaryFamilyCombo_->setVisible(twoFamilies);
    primaryFamilyLabel_->setVisible(mode != CustomFieldTab && mode != HybridTab && mode != CoreLayersTab);
    primaryFamilyCombo_->setVisible(mode != CustomFieldTab && mode != HybridTab && mode != CoreLayersTab);
    modeGroup_->setVisible(mode >= HybridTab);
    if (mode == HybridTab && modeAxis_->count() == 3)
        modeAxis_->addItems({ "Cartesian", "Cylindrical", "Spherical" });
    if (mode != HybridTab && modeAxis_->count() > 3) {
        if (modeAxis_->currentIndex() > 2)
            modeAxis_->setCurrentIndex(2);
        while (modeAxis_->count() > 3)
            modeAxis_->removeItem(modeAxis_->count() - 1);
    }
    if (mode >= HybridTab) {
        modeGroup_->setTitle(subTabGroup_->button(mode)->text());
        auto* form = static_cast<QFormLayout*>(modeGroup_->layout());
        form->setRowVisible(modeAxis_, mode == HybridTab || mode == ShiftTab || mode == MorphTab);
        form->setRowVisible(angle_, mode == ShiftTab);
        form->setRowVisible(blend_, mode == HierarchicTab || (mode == MorphTab && fixedBlend_->isChecked()));
        auto* label = static_cast<QLabel*>(form->labelForField(blend_));
        label->setText(
            mode == MorphTab ? QStringLiteral("Blend fraction") : QStringLiteral("Blend strength"));
        form->setRowVisible(secondaryCell_, mode == HierarchicTab || mode == MorphTab);
        form->setRowVisible(wallGap_, mode == WallLayersTab);
        form->setRowVisible(expression_, mode == CustomFieldTab);
        form->setRowVisible(parameters_, mode == CustomFieldTab);
        form->setRowVisible(coreLayers_, mode == CoreLayersTab);
        form->setRowVisible(hybridLayers_, mode == HybridTab);
        form->setRowVisible(morphVariant_, mode == MorphTab);
        const bool densityMode = mode == ShiftTab || mode == HierarchicTab || mode == WallLayersTab
            || mode == MorphTab || mode == CustomFieldTab;
        form->setRowVisible(matchDensity_, densityMode);
        form->setRowVisible(targetDensity_, densityMode && matchDensity_->isChecked());
        form->setRowVisible(fixedBlend_, mode == MorphTab);
        form->setRowVisible(fullTransition_, mode == MorphTab && !fixedBlend_->isChecked());
        const bool interval = mode == MorphTab && !fullTransition_->isChecked() && !fixedBlend_->isChecked();
        form->setRowVisible(morphStart_, interval);
        form->setRowVisible(morphEnd_, interval);
        form->setRowVisible(phaseTarget_, mode == MorphTab);
        form->setRowVisible(amplitude_, mode == MorphTab && morphVariant_->currentIndex() != 0);
        for (auto* spin : phaseShift_)
            form->setRowVisible(spin, mode == MorphTab);
    }
    fusionMethodLabel_->setVisible(isFusion);
    fusionMethodCombo_->setVisible(isFusion);
    sharpnessLabel_->setVisible(isFusion);
    sharpnessSpin_->setVisible(isFusion);

    const bool hasSolidSelector = (isTpms || isFusion) && mode != MorphTab && mode != WallLayersTab;
    solidModeLabel_->setVisible(hasSolidSelector);
    solidModeCombo_->setVisible(hasSolidSelector);
    const bool layered = mode == HybridTab || mode == CoreLayersTab;
    const bool calibrated = mode == ShiftTab || mode == HierarchicTab || mode == WallLayersTab
        || mode == MorphTab || mode == CustomFieldTab;
    thicknessLabel_->setText(
        calibrated ? QStringLiteral("Wall thickness (mm):") : QStringLiteral("Thickness (t):"));
    thicknessLabel_->setVisible(!layered);
    thicknessSpin_->setVisible(!layered);
    thicknessSpin_->setEnabled(!calibrated || !matchDensity_->isChecked());
    gradientCheck_->setVisible(!layered && !calibrated);
    for (auto* widget :
        { static_cast<QWidget*>(gradientAxisLabel_), static_cast<QWidget*>(gradientAxisCombo_),
            static_cast<QWidget*>(thicknessEndLabel_), static_cast<QWidget*>(thicknessEndSpin_) })
        widget->setVisible(!layered && !calibrated);
    isoOffsetLabel_->setVisible(mode != MorphTab);
    isoOffsetSpin_->setVisible(mode != MorphTab);
    for (auto* cell : cellSpins_)
        cell->setEnabled(!layered);
    for (auto* dim : dimSpins_)
        dim->setEnabled(mode != CoreLayersTab);
    familyGroup_->setVisible(!layered || hasSolidSelector);

    porousSeedsLabel_->setVisible(isPorous && currentSubMode_ == 0);
    porousSeedsSpin_->setVisible(isPorous && currentSubMode_ == 0);

    if (currentCategory_ == 0 || currentCategory_ == 1) {
        gradientCheck_->setChecked(currentSubMode_ == 1);
        if (currentSubMode_ == 2) {
            cellSpins_[0]->setValue(10.0);
            cellSpins_[1]->setValue(10.0);
            cellSpins_[2]->setValue(5.0);
        }
    } else if (isPorous) {
        primaryFamilyCombo_->setCurrentIndex(std::min(currentSubMode_, primaryFamilyCombo_->count() - 1));
    } else if (isFusion) {
        switch (currentSubMode_) {
        case 0:
            fusionMethodCombo_->setCurrentText(QStringLiteral("Sigmoid"));
            break;
        case 1:
            fusionMethodCombo_->setCurrentText(QStringLiteral("Linear"));
            break;
        case 2:
            fusionMethodCombo_->setCurrentText(QStringLiteral("Radial"));
            break;
        case 3:
            fusionMethodCombo_->setCurrentText(QStringLiteral("Union"));
            break;
        default:
            break;
        }
    }
}

void MainWindow::applyLanguage()
{
    langButton_->setText(turkish_ ? QStringLiteral("EN") : QStringLiteral("TR"));
    mainTabButtons_[0]->setText(turkish_ ? QStringLiteral("Kafes (Truss)") : QStringLiteral("Truss Lattice"));
    mainTabButtons_[1]->setText(QStringLiteral("TPMS"));
    mainTabButtons_[2]->setText(turkish_ ? QStringLiteral("Gozenekli") : QStringLiteral("Porous"));
    mainTabButtons_[3]->setText(turkish_ ? QStringLiteral("Birlesim") : QStringLiteral("Fusion"));

    familyGroup_->setTitle(turkish_ ? QStringLiteral("v  Yapi Ailesi") : QStringLiteral("v  Structure Family"));
    domainGroup_->setTitle(turkish_ ? QStringLiteral("v  Hacim ve Birim Hucre (mm)") : QStringLiteral("v  Domain & Unit Cell (mm)"));
    thicknessGroup_->setTitle(turkish_ ? QStringLiteral("v  Kalinlik ve Gradyan") : QStringLiteral("v  Thickness & Grading"));
    meshGridGroup_->setTitle(turkish_ ? QStringLiteral("v  Ornekleme Agi ve Parcali Mod") : QStringLiteral("v  Sampling Grid & Chunking"));

    viewSectionTitle_->setText(turkish_ ? QStringLiteral("Yon / Gorunum") : QStringLiteral("Orientation / View"));
    displaySectionTitle_->setText(turkish_ ? QStringLiteral("Gorunum") : QStringLiteral("Display"));
    cutSectionTitle_->setText(turkish_ ? QStringLiteral("Kesit Duzlemi") : QStringLiteral("Section Cut"));
    sectionToggleButton_->setText(turkish_ ? QStringLiteral("Kesiti Ac") : QStringLiteral("Enable Cut"));
    meshEdgesButton_->setText(turkish_ ? QStringLiteral("Mesh Cizgileri") : QStringLiteral("Mesh Edges"));
    colorDefaultButton_->setText(turkish_ ? QStringLiteral("Varsayilan") : QStringLiteral("Default"));

    autoMeshButton_->setText(turkish_ ? QStringLiteral("Oto Mesh") : QStringLiteral("Auto Mesh"));
    exportButton_->setText(turkish_ ? QStringLiteral("Disa Aktar") : QStringLiteral("Export"));
    chunkedModeButton_->setText(turkish_ ? QStringLiteral("Parcali Mod") : QStringLiteral("Chunked Mode"));
    generateButton_->setText(turkish_ ? QStringLiteral("Uret") : QStringLiteral("Generate"));
    cancelButton_->setText(turkish_ ? QStringLiteral("Iptal") : QStringLiteral("Cancel"));
    viewport_->setEmptyHint(
        turkish_
            ? QStringLiteral("Parametreleri secip 'Uret' dugmesine tiklayin")
            : QStringLiteral("Select parameters and click Generate"));

    rebuildSubTabs();
    if (currentCategory_<=1 && currentSubMode_>=HybridTab)
        modeGroup_->setTitle(subTabGroup_->button(currentSubMode_)->text());
    updateGridPointSummary();
}

void MainWindow::setChunkedMode(bool enabled) { chunkedModeButton_->setChecked(enabled); }

GenerationRequest MainWindow::collectRequest() const
{
    GenerationRequest req;
    req.category = currentCategory_;
    req.mode.kind = currentCategory_ <= 1 && currentSubMode_ >= HybridTab
        ? currentSubMode_ - HybridTab + GB_MODE_HYBRID
        : GB_MODE_NORMAL;
    req.mode.axis = static_cast<uint32_t>(modeAxis_->currentIndex());
    req.mode.angle = static_cast<float>(angle_->value());
    req.mode.fraction = static_cast<float>(blend_->value());
    req.mode.secondary_cell = static_cast<float>(secondaryCell_->value());
    req.mode.gap = static_cast<float>(wallGap_->value());
    req.mode.target_density
        = matchDensity_->isChecked() ? static_cast<float>(targetDensity_->value() / 100.0) : 0.0f;
    req.mode.morph_variant = morphVariant_->currentIndex();
    req.mode.phase_target = phaseTarget_->currentIndex() + 1;
    req.mode.fixed_blend = fixedBlend_->isChecked();
    req.mode.full_transition = fullTransition_->isChecked();
    req.mode.start_mm = static_cast<float>(morphStart_->value());
    req.mode.end_mm = static_cast<float>(morphEnd_->value());
    req.mode.amplitude = static_cast<float>(amplitude_->value());
    for (size_t a = 0; a < 3; ++a)
        req.mode.phase_shift[a] = static_cast<float>(phaseShift_[a]->value() / 100.0);
    if (req.mode.kind == GB_MODE_HYBRID)
        hybridLayers_->collect(req);
    if (req.mode.kind == GB_MODE_CORE_LAYERS)
        coreLayers_->collect(req);
    req.parameters = parameters_->text().toStdString();
    req.expression = expression_->text().toStdString();
    req.primaryFamily = primaryFamilyCombo_->currentText().toStdString();
    req.secondaryFamily = secondaryFamilyCombo_->currentText().toStdString();
    req.fusionMethod = fusionMethodCombo_->currentText().toStdString();
    req.solidMode = req.mode.kind == GB_MODE_WALL_LAYERS || req.mode.kind == GB_MODE_MORPH
        ? 0
        : solidModeCombo_->currentIndex();
    req.boundaryShape = boundaryCombo_->currentIndex();
    for (size_t a = 0; a < 3; ++a) {
        req.dimensionsMm[a] = static_cast<float>(dimSpins_[a]->value());
        req.cellSizeMm[a] = static_cast<float>(cellSpins_[a]->value());
        req.resolution[a] = static_cast<uint32_t>(resSpins_[a]->value());
    }
    req.thickness = static_cast<float>(thicknessSpin_->value());
    req.thicknessEnd = static_cast<float>(thicknessEndSpin_->value());
    req.enableGradient = gradientCheck_->isChecked();
    req.gradientAxis = static_cast<uint32_t>(gradientAxisCombo_->currentIndex());
    req.isoOffset = req.mode.kind == GB_MODE_MORPH ? 0.0f : static_cast<float>(isoOffsetSpin_->value());
    req.transitionSharpness = static_cast<float>(sharpnessSpin_->value());
    req.porousSeeds = static_cast<uint32_t>(porousSeedsSpin_->value());
    req.randomSeed = 42;
    // Strictly propagate user-selected Chunked Mode button state.
    req.chunkedMode = chunkedModeButton_->isChecked();
    req.chunkSlabSize = static_cast<uint32_t>(chunkSlabSpin_->value());
    return req;
}

void MainWindow::applyAutoMesh()
{
    const uint32_t target = autoMeshTargetCombo_->currentData().toUInt();
    const auto counts = RustCatalog::autoMeshResolution(
        static_cast<float>(dimSpins_[0]->value()),
        static_cast<float>(dimSpins_[1]->value()),
        static_cast<float>(dimSpins_[2]->value()),
        target > 0 ? target : 100000u);
    for (size_t a = 0; a < 3; ++a) {
        resSpins_[a]->setValue(static_cast<int>(counts[a]));
    }
    updateGridPointSummary();
}

bool MainWindow::generateBlocking()
{
    if (generating_) {
        return false;
    }
    GenerationRequest req = collectRequest();
    gitterburg_cancel_token_reset(cancelToken_.get());

    const auto raw = req.rawParams();

    char *rawErr = nullptr;
    auto mode = req.bindModeOptions();
    MeshHandlePtr handle(gitterburg_generate_mode(&raw, &mode, cancelToken_.get(), nullptr, nullptr, &rawErr));
    QString errMsg;
    if (rawErr != nullptr) {
        errMsg = QString::fromUtf8(rawErr);
        gitterburg_string_free(rawErr);
    }

    const QString title = req.mode.kind ? subTabGroup_->checkedButton()->text() : (req.category == 3)
        ? QStringLiteral("%1 + %2 (%3)")
              .arg(QString::fromStdString(req.primaryFamily),
                   QString::fromStdString(req.secondaryFamily),
                   QString::fromStdString(req.fusionMethod))
        : QString::fromStdString(req.primaryFamily);

    const bool ok = (handle != nullptr);
    onGenerationFinished(std::move(handle), title, errMsg);
    return ok;
}

void MainWindow::startAsyncGeneration()
{
    if (generating_) {
        return;
    }
    if (workerThread_.joinable()) {
        workerThread_.join();
    }

    generating_ = true;
    generateButton_->setEnabled(false);
    cancelButton_->setEnabled(true);
    progressBar_->setValue(2);
    statusLabel_->setText(turkish_ ? QStringLiteral("Uretiliyor...") : QStringLiteral("Generating..."));

    GenerationRequest req = collectRequest();
    gitterburg_cancel_token_reset(cancelToken_.get());
    const GitterburgCancelToken *tokenPtr = cancelToken_.get();

    const QString title = req.mode.kind ? subTabGroup_->checkedButton()->text() : (req.category == 3)
        ? QStringLiteral("%1 + %2 (%3)")
              .arg(QString::fromStdString(req.primaryFamily),
                   QString::fromStdString(req.secondaryFamily),
                   QString::fromStdString(req.fusionMethod))
        : QString::fromStdString(req.primaryFamily);

    struct CallbackCtx {
        MainWindow *self;
    };

    workerThread_ = std::thread([this, req = std::move(req), tokenPtr, title]() mutable {
        CallbackCtx ctx{this};
        auto progressThunk = [](float pct, const char *stageUtf8, void *userData) {
            auto *cbCtx = static_cast<CallbackCtx *>(userData);
            const int pctInt = std::clamp(static_cast<int>(pct * 100.0f), 0, 100);
            const QString stage = stageUtf8 ? QString::fromUtf8(stageUtf8) : QString{};
            QMetaObject::invokeMethod(
                cbCtx->self,
                [self = cbCtx->self, pctInt, stage]() {
                    self->progressBar_->setValue(pctInt);
                    if (!stage.isEmpty()) {
                        self->statusLabel_->setText(stage);
                    }
                },
                Qt::QueuedConnection);
        };

        const auto raw = req.rawParams();
        auto mode = req.bindModeOptions();

        char *rawErr = nullptr;
        GitterburgMeshHandle *rawHandle =
            gitterburg_generate_mode(&raw, &mode, tokenPtr, progressThunk, &ctx, &rawErr);
        QString errMsg;
        if (rawErr != nullptr) {
            errMsg = QString::fromUtf8(rawErr);
            gitterburg_string_free(rawErr);
        }

        QMetaObject::invokeMethod(
            this,
            [this, rawHandle, title, errMsg]() {
                onGenerationFinished(MeshHandlePtr(rawHandle), title, errMsg);
            },
            Qt::QueuedConnection);
    });
}

void MainWindow::cancelGeneration()
{
    if (cancelToken_) {
        gitterburg_cancel_token_cancel(cancelToken_.get());
    }
}

void MainWindow::onGenerationFinished(MeshHandlePtr handle, QString title, QString errorMsg)
{
    generating_ = false;
    generateButton_->setEnabled(true);
    cancelButton_->setEnabled(false);

    if (!handle) {
        progressBar_->setValue(0);
        statusLabel_->setText(errorMsg.isEmpty() ? QStringLiteral("Generation stopped") : errorMsg);
        return;
    }

    currentMesh_ = std::move(handle);
    const MeshView view(currentMesh_.get());
    viewport_->setMesh(view, title);
    exportButton_->setEnabled(view.stats().face_count > 0);
    progressBar_->setValue(100);

    statusLabel_->setText(
        QStringLiteral("%L1 tris  |  %2 ms  |  %3")
            .arg(view.stats().face_count)
            .arg(view.stats().elapsed_ms, 0, 'f', 1)
            .arg(view.stats().used_chunked_mode ? QStringLiteral("Chunked") : QStringLiteral("Direct")));
}

void MainWindow::exportCurrentMesh()
{
    if (!currentMesh_) {
        return;
    }
    const int fmtIdx = formatCombo_->currentIndex();
    QString ext = QStringLiteral("stl");
    QString filter = QStringLiteral("Binary STL (*.stl)");
    if (fmtIdx == 1) {
        ext = QStringLiteral("obj");
        filter = QStringLiteral("Wavefront OBJ (*.obj)");
    } else if (fmtIdx == 2) {
        ext = QStringLiteral("ply");
        filter = QStringLiteral("Stanford Binary PLY (*.ply)");
    }

    const QString defaultFile =
        QDir::homePath() + QStringLiteral("/gitterburg_structure.") + ext;
    const QString chosen = pickExportFilePath(
        this,
        turkish_ ? QStringLiteral("Yuzey Agin Disa Aktar") : QStringLiteral("Export Surface Mesh"),
        defaultFile,
        filter,
        turkish_);
    if (chosen.isEmpty()) {
        return;
    }

    QString errMsg;
    if (exportMeshToFile(currentMesh_.get(), chosen, fmtIdx, &errMsg)) {
        statusLabel_->setText(QStringLiteral("Exported: %1").arg(chosen));
    } else {
        QMessageBox::warning(this, QStringLiteral("Export Error"), errMsg);
    }
}

void MainWindow::pickMaterialColor()
{
    const QColor selected = QColorDialog::getColor(
        viewport_->materialColor(), this, QStringLiteral("Material Color"));
    if (selected.isValid()) {
        viewport_->setMaterialColor(selected);
        updateColorSwatchStyle(colorSwatchButton_, selected);
    }
}

void MainWindow::updateGridPointSummary()
{
    const uint64_t nx = static_cast<uint64_t>(resSpins_[0]->value());
    const uint64_t ny = static_cast<uint64_t>(resSpins_[1]->value());
    const uint64_t nz = static_cast<uint64_t>(resSpins_[2]->value());
    const uint64_t total = nx * ny * nz;
    gridPointsLabel_->setText(
        turkish_
            ? QStringLiteral("Toplam ornek noktasi: %L1 (%2 x %3 x %4)")
                  .arg(total)
                  .arg(nx)
                  .arg(ny)
                  .arg(nz)
            : QStringLiteral("Total sample points: %L1 (%2 x %3 x %4)")
                  .arg(total)
                  .arg(nx)
                  .arg(ny)
                  .arg(nz));
}

void MainWindow::restoreWindowState()
{
    QSettings settings(QStringLiteral("Gitterburg"), QStringLiteral("GitterburgNative"));
    const QByteArray geom = settings.value(QStringLiteral("window_geometry")).toByteArray();
    if (!geom.isEmpty()) {
        restoreGeometry(geom);
    }
    const int inspectorWidth = std::clamp(
        settings.value(QStringLiteral("inspector_width"), theme::kDefaultInspectorWidth).toInt(),
        theme::kMinInspectorWidth,
        theme::kMaxInspectorWidth);
    mainSplitter_->setSizes({inspectorWidth, std::max(480, width() - inspectorWidth - 24)});
}

void MainWindow::saveWindowState() const
{
    QSettings settings(QStringLiteral("Gitterburg"), QStringLiteral("GitterburgNative"));
    settings.setValue(QStringLiteral("window_geometry"), saveGeometry());
    const QList<int> sizes = mainSplitter_->sizes();
    if (!sizes.isEmpty()) {
        settings.setValue(
            QStringLiteral("inspector_width"),
            std::clamp(sizes.front(), theme::kMinInspectorWidth, theme::kMaxInspectorWidth));
    }
}

} // namespace gitterburg
