#include "main_window.h"
#include "rust_bridge.h"
#include "theme.h"

#include <QtCore/QCommandLineOption>
#include <QtCore/QCommandLineParser>
#include <QtCore/QDir>
#include <QtCore/QElapsedTimer>
#include <QtCore/QThread>
#include <cmath>
#include <QtCore/QFileInfo>
#include <QtGui/QFontDatabase>
#include <QtGui/QPixmap>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <iostream>

namespace {

int runSelfTest(gitterburg::MainWindow &window, const QString &tempDir)
{
    QDir().mkpath(tempDir);

    // 1. TPMS Gyroid single-volume
    window.selectCategoryAndSubMode(1, 0);
    window.setChunkedMode(false);
    if (!window.generateBlocking() || !window.currentMesh()) {
        std::cerr << "[FAIL] TPMS Gyroid generation failed.\n";
        return 1;
    }
    const gitterburg::MeshView singleView(window.currentMesh());
    if (!singleView.stats().is_watertight || singleView.stats().used_chunked_mode) {
        std::cerr << "[FAIL] TPMS single-volume topology/chunk flag mismatch.\n";
        return 1;
    }

    // 2. TPMS Gyroid explicit Chunked Mode
    window.setChunkedMode(true);
    if (!window.generateBlocking() || !window.currentMesh()) {
        std::cerr << "[FAIL] TPMS Chunked generation failed.\n";
        return 1;
    }
    const gitterburg::MeshView chunkedView(window.currentMesh());
    if (!chunkedView.stats().used_chunked_mode || chunkedView.stats().chunk_count < 2
        || chunkedView.stats().face_count != singleView.stats().face_count) {
        std::cerr << "[FAIL] Chunked vs unchunked face parity failed.\n";
        return 1;
    }

    // 3. Export STL, OBJ, PLY verification
    const std::array<const char *, 3> exts{"stl", "obj", "ply"};
    for (int fmt = 0; fmt < 3; ++fmt) {
        const QString outPath =
            tempDir + QStringLiteral("/selftest_mesh.") + QString::fromLatin1(exts[static_cast<size_t>(fmt)]);
        QString err;
        if (!gitterburg::exportMeshToFile(window.currentMesh(), outPath, fmt, &err)) {
            std::cerr << "[FAIL] Export failed: " << err.toStdString() << "\n";
            return 1;
        }
        if (QFileInfo(outPath).size() <= 84) {
            std::cerr << "[FAIL] Exported file unexpectedly small: " << outPath.toStdString() << "\n";
            return 1;
        }
    }

    auto* generate = window.findChild<QPushButton*>(QStringLiteral("GenerateStructure"));
    if (!generate)
        return 1;
    auto generateFromButton = [&] {
        generate->click();
        QElapsedTimer timer;
        timer.start();
        while (!generate->isEnabled() && timer.elapsed() < 60000) {
            QApplication::processEvents();
            QThread::msleep(1);
        }
        return generate->isEnabled();
    };
    for (int subMode = 3; subMode <= 9; ++subMode) {
        window.selectCategoryAndSubMode(1, subMode);
        window.setChunkedMode(false);
        if (!window.generateBlocking())
            return 1;
        const auto direct = gitterburg::MeshView(window.currentMesh()).stats();
        window.setChunkedMode(true);
        if (!generateFromButton())
            return 1;
        const auto chunked = gitterburg::MeshView(window.currentMesh()).stats();
        if (!direct.face_count || !direct.is_watertight || !chunked.is_watertight || !chunked.used_chunked_mode || direct.face_count != chunked.face_count
            || direct.vertex_count != chunked.vertex_count || direct.body_count != chunked.body_count
            || std::abs(direct.surface_area_mm2 - chunked.surface_area_mm2) > 1e-5) {
            std::cerr << "[FAIL] TPMS submode " << subMode << " chunk mismatch.\n";
            return 1;
        }
    }
    auto* expression = window.findChild<QLineEdit*>(QStringLiteral("CustomFieldExpression"));
    if (!expression)
        return 1;
    auto previous = window.currentMesh();
    expression->setText(QStringLiteral("missing_parameter + X"));
    if (!generateFromButton() || window.currentMesh() != previous) return 1;
    expression->setText(QStringLiteral("where(X<Y,sin(X),cos(Z))"));
    if (!generateFromButton() || window.currentMesh() == previous) return 1;
    std::cout << "[PASS] C++20 Qt6 + Rust FFI self-test succeeded ("
              << chunkedView.stats().face_count << " triangles, watertight="
              << chunkedView.stats().is_watertight << ").\n";
    return 0;
}

int captureScreenshots(gitterburg::MainWindow &window, const QString &outDir)
{
    QDir().mkpath(outDir);
    window.resize(gitterburg::theme::kDefaultWindowWidth, gitterburg::theme::kDefaultWindowHeight);
    window.show();
    QApplication::processEvents();

    struct Scenario {
        int category;
        int subMode;
        bool chunked;
        bool sectionCut;
        bool meshEdges;
        const char *filename;
    };

    const std::array<Scenario, 11> scenarios{{
        {1, 3, false, false, false, "06_hybrid.png"},
        {1, 4, false, false, false, "07_shift.png"},
        {1, 5, false, false, false, "08_hierarchic.png"},
        {1, 6, false, false, false, "09_wall_layers.png"},
        {1, 7, false, false, false, "10_morph.png"},
        {1, 8, false, false, false, "11_core_layers.png"},
        {1, 9, false, false, false, "12_custom.png"},
        {1, 0, false, false, false, "01_tpms_gyroid_1360x880.png"},
        {0, 0, false, false, true,  "02_truss_octet_mesh_edges.png"},
        {2, 0, true,  false, false, "03_porous_voronoi_chunked.png"},
        {3, 0, false, true,  false, "04_fusion_gyroid_diamond_section.png"},
    }};

    for (const auto &sc : scenarios) {
        window.selectCategoryAndSubMode(sc.category, sc.subMode);
        window.setChunkedMode(sc.chunked);
        window.viewport()->setSectionEnabled(sc.sectionCut);
        window.viewport()->setShowMeshEdges(sc.meshEdges);
        if (!window.generateBlocking()) {
            std::cerr << "[FAIL] Scenario generation failed: " << sc.filename << "\n";
            return 1;
        }
        QApplication::processEvents();
        const QPixmap shot = window.grab();
        const QString fullPath = outDir + QStringLiteral("/") + QString::fromLatin1(sc.filename);
        if (!shot.save(fullPath, "PNG")) {
            std::cerr << "[FAIL] Could not save screenshot: " << fullPath.toStdString() << "\n";
            return 1;
        }
        std::cout << "[SAVED] " << fullPath.toStdString() << "\n";
    }

    // Also verify minimum window size layout safety (1120 x 700)
    window.resize(gitterburg::theme::kMinWindowWidth, gitterburg::theme::kMinWindowHeight);
    QApplication::processEvents();
    const QString minShotPath = outDir + QStringLiteral("/05_min_size_1120x700.png");
    if (!window.grab().save(minShotPath, "PNG")) {
        return 1;
    }
    std::cout << "[SAVED] " << minShotPath.toStdString() << "\n";
    return 0;
}

} // namespace

int main(int argc, char *argv[])
{
    if (qEnvironmentVariableIsEmpty("QT_QPA_FONTDIR") && QFileInfo::exists(QStringLiteral("C:/Windows/Fonts"))) {
        qputenv("QT_QPA_FONTDIR", QByteArrayLiteral("C:/Windows/Fonts"));
    }
    QApplication app(argc, argv);
    for (const char *fontPath : {
             "C:/Windows/Fonts/segoeui.ttf",
             "C:/Windows/Fonts/seguisb.ttf",
             "C:/Windows/Fonts/segoeuib.ttf",
         }) {
        if (QFileInfo::exists(QString::fromLatin1(fontPath))) {
            QFontDatabase::addApplicationFont(QString::fromLatin1(fontPath));
        }
    }
    app.setFont(QFont(QStringLiteral("Segoe UI"), 10));
    QApplication::setApplicationName(QStringLiteral("Gitterburg Native"));
    QApplication::setOrganizationName(QStringLiteral("Gitterburg"));
    app.setStyleSheet(gitterburg::theme::applicationStyleSheet());

    QCommandLineParser parser;
    parser.addHelpOption();
    QCommandLineOption selfTestOpt(
        QStringLiteral("self-test"),
        QStringLiteral("Run headless C++/Qt6 + Rust FFI verification and exit."),
        QStringLiteral("temp_dir"));
    QCommandLineOption captureOpt(
        QStringLiteral("capture-screenshots"),
        QStringLiteral("Render UI scenarios to the target directory and exit."),
        QStringLiteral("output_dir"));
    parser.addOption(selfTestOpt);
    parser.addOption(captureOpt);
    parser.process(app);

    gitterburg::MainWindow window;

    if (parser.isSet(selfTestOpt)) {
        return runSelfTest(window, parser.value(selfTestOpt));
    }
    if (parser.isSet(captureOpt)) {
        return captureScreenshots(window, parser.value(captureOpt));
    }

    window.show();
    // Generate initial Gyroid preview on launch
    window.generateBlocking();
    return app.exec();
}
