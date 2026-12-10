#pragma once

#include "rust_bridge.h"
#include "viewport_widget.h"

#include <QtWidgets/QButtonGroup>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QComboBox>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QGroupBox>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QPushButton>
#include <QtWidgets/QSlider>
#include <QtWidgets/QSpinBox>
#include <QtWidgets/QSplitter>

#include <array>
#include <thread>

namespace gitterburg {

class LayerEditor;
class MainWindow final : public QMainWindow {
public:
    explicit MainWindow(QWidget *parent = nullptr);
    ~MainWindow() override;

    void selectCategoryAndSubMode(int category, int subModeIndex = 0);
    void setChunkedMode(bool enabled);
    bool generateBlocking();
    ViewportWidget *viewport() const noexcept { return viewport_; }
    const GitterburgMeshHandle *currentMesh() const noexcept { return currentMesh_.get(); }

protected:
    void closeEvent(QCloseEvent *event) override;

private:
    void buildUi();
    QWidget *buildHeaderBar();
    QWidget *buildInspectorPanel();
    QWidget *buildRightControlColumn();
    QWidget *buildCommandBar();

    void rebuildSubTabs();
    void syncControlsForMode();
    void applyLanguage();
    GenerationRequest collectRequest() const;
    void applyAutoMesh();
    void startAsyncGeneration();
    void cancelGeneration();
    void onGenerationFinished(MeshHandlePtr handle, QString title, QString errorMsg);
    void exportCurrentMesh();
    void pickMaterialColor();
    void updateGridPointSummary();
    void restoreWindowState();
    void saveWindowState() const;

    bool turkish_ = false;
    int currentCategory_ = 1; // 0=Truss, 1=TPMS, 2=Porous, 3=Fusion
    int currentSubMode_ = 0;
    bool generating_ = false;

    // Navigation
    QButtonGroup *mainTabGroup_ = nullptr;
    std::array<QPushButton *, 4> mainTabButtons_{};
    QWidget *subTabContainer_ = nullptr;
    QHBoxLayout *subTabLayout_ = nullptr;
    QButtonGroup *subTabGroup_ = nullptr;
    QPushButton *langButton_ = nullptr;
    QLabel *archBadgeLabel_ = nullptr;

    // Splitter & Inspector
    QSplitter *mainSplitter_ = nullptr;
    QObject *wheelFilter_ = nullptr;

    QGroupBox *familyGroup_ = nullptr;
    QLabel *primaryFamilyLabel_ = nullptr;
    QComboBox *primaryFamilyCombo_ = nullptr;
    QLabel *secondaryFamilyLabel_ = nullptr;
    QComboBox *secondaryFamilyCombo_ = nullptr;
    QLabel *fusionMethodLabel_ = nullptr;
    QComboBox *fusionMethodCombo_ = nullptr;
    QLabel *solidModeLabel_ = nullptr;
    QComboBox *solidModeCombo_ = nullptr;
    QLabel *porousSeedsLabel_ = nullptr;
    QSpinBox *porousSeedsSpin_ = nullptr;

    QGroupBox *modeGroup_ = nullptr;
    QComboBox *modeAxis_ = nullptr;
    QDoubleSpinBox *angle_ = nullptr;
    QDoubleSpinBox *blend_ = nullptr;
    QDoubleSpinBox *secondaryCell_ = nullptr;
    QDoubleSpinBox *wallGap_ = nullptr;
    QComboBox *morphVariant_ = nullptr;
    QComboBox *phaseTarget_ = nullptr;
    QCheckBox *matchDensity_ = nullptr;
    QDoubleSpinBox *targetDensity_ = nullptr;
    QCheckBox *fixedBlend_ = nullptr;
    QCheckBox *fullTransition_ = nullptr;
    QDoubleSpinBox *morphStart_ = nullptr;
    QDoubleSpinBox *morphEnd_ = nullptr;
    QDoubleSpinBox *amplitude_ = nullptr;
    std::array<QDoubleSpinBox *,3> phaseShift_{};
    LayerEditor *hybridLayers_ = nullptr;
    LayerEditor *coreLayers_ = nullptr;
    QLineEdit *parameters_ = nullptr;
    QLineEdit *expression_ = nullptr;

    QGroupBox *domainGroup_ = nullptr;
    std::array<QDoubleSpinBox *, 3> dimSpins_{};
    std::array<QDoubleSpinBox *, 3> cellSpins_{};
    QLabel *boundaryLabel_ = nullptr;
    QComboBox *boundaryCombo_ = nullptr;

    QGroupBox *thicknessGroup_ = nullptr;
    QLabel *thicknessLabel_ = nullptr;
    QDoubleSpinBox *thicknessSpin_ = nullptr;
    QCheckBox *gradientCheck_ = nullptr;
    QLabel *thicknessEndLabel_ = nullptr;
    QDoubleSpinBox *thicknessEndSpin_ = nullptr;
    QLabel *gradientAxisLabel_ = nullptr;
    QComboBox *gradientAxisCombo_ = nullptr;
    QLabel *isoOffsetLabel_ = nullptr;
    QDoubleSpinBox *isoOffsetSpin_ = nullptr;
    QLabel *sharpnessLabel_ = nullptr;
    QDoubleSpinBox *sharpnessSpin_ = nullptr;

    QGroupBox *meshGridGroup_ = nullptr;
    std::array<QSpinBox *, 3> resSpins_{};
    QLabel *gridPointsLabel_ = nullptr;
    QLabel *chunkSlabLabel_ = nullptr;
    QSpinBox *chunkSlabSpin_ = nullptr;

    // Right workspace
    ViewportWidget *viewport_ = nullptr;
    QLabel *viewSectionTitle_ = nullptr;
    QLabel *displaySectionTitle_ = nullptr;
    QPushButton *colorSwatchButton_ = nullptr;
    QPushButton *colorDefaultButton_ = nullptr;
    QPushButton *meshEdgesButton_ = nullptr;
    QSlider *opacitySlider_ = nullptr;
    QLabel *cutSectionTitle_ = nullptr;
    QPushButton *sectionToggleButton_ = nullptr;
    std::array<QPushButton *, 3> sectionAxisButtons_{};
    QSlider *sectionSlider_ = nullptr;

    // Bottom command bar
    QLabel *formatLabel_ = nullptr;
    QComboBox *formatCombo_ = nullptr;
    QPushButton *autoMeshButton_ = nullptr;
    QComboBox *autoMeshTargetCombo_ = nullptr;
    QPushButton *exportButton_ = nullptr;
    QPushButton *chunkedModeButton_ = nullptr;
    QPushButton *generateButton_ = nullptr;
    QPushButton *cancelButton_ = nullptr;
    QProgressBar *progressBar_ = nullptr;
    QLabel *statusLabel_ = nullptr;

    // Engine handles
    MeshHandlePtr currentMesh_;
    CancelTokenPtr cancelToken_;
    std::thread workerThread_;
};

} // namespace gitterburg
