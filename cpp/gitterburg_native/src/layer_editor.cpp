#include "layer_editor.h"
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QLabel>
#include <QtWidgets/QFormLayout>
#include <QtWidgets/QPushButton>
#include <QtWidgets/QVBoxLayout>

namespace gitterburg {
namespace {
struct VolumeFields {
    QComboBox* shape;
    std::array<QDoubleSpinBox*, 3> center, size;
};

class LayerPage : public QWidget {
public:
    LayerPage(bool physical, int index, QObject* filter, QWidget* parent)
        : QWidget(parent)
    {
        auto* form = new QFormLayout(this);
        auto guard = [filter](QWidget* w) {
            w->setFocusPolicy(Qt::StrongFocus);
            w->installEventFilter(filter);
        };
        auto number = [&](double low, double high, double value) {
            auto* spin = new QDoubleSpinBox(this);
            spin->setRange(low, high);
            spin->setDecimals(3);
            spin->setSingleStep(0.1);
            spin->setValue(value);
            guard(spin);
            return spin;
        };
        auto choice = [&](const QStringList& items) {
            auto* combo = new QComboBox(this);
            combo->addItems(items);
            guard(combo);
            return combo;
        };
        family = choice(RustCatalog::tpmsFamilies() + RustCatalog::trussFamilies());
        family->setCurrentText(index == 0 ? "Gyroid" : "S. Diamond");
        form->addRow("Structure", family);
        cell = number(0.05, 500, 10);
        thickness = number(0.01, 2, 0.45);
        form->addRow("Cell (mm)", cell);
        auto* control = choice({ "Relative density", "Wall thickness" });
        density = number(0.1, 99.9, 30);
        form->addRow("Control", control);
        form->addRow("Density (%)", density);
        form->addRow("Thickness (mm)", thickness);
        form->setRowVisible(thickness, false);
        connect(control, &QComboBox::currentIndexChanged, this, [this, form](int mode) {
            useDensity = mode == 0;
            form->setRowVisible(density, useDensity);
            form->setRowVisible(thickness, !useDensity);
        });
        profile = choice({ "Linear", "Cubic smoothstep", "Hermite smootherstep", "Cosine", "Hard", "Wendland",
            "Periodic", "Union", "Intersection", "Difference", "IQ smooth min", "R-function union",
            "R-function intersection" });
        profile->setCurrentIndex(physical ? 4 : 2);
        width = number(0, 1, 0.18);
        strength = number(0.001, 64, 1);
        if (!physical) {
            boundary = number(0, 1, 1.0 - 1.0 / (index + 1));
            interphase = number(0, 1000, 0);
            form->addRow("Boundary (fraction)", boundary);
            form->addRow("Solid interphase (mm)", interphase);
        }
        form->addRow("Transition", profile);
        form->addRow("Width (fraction)", width);
        form->addRow("Strength", strength);
        QObject::connect(profile, &QComboBox::currentIndexChanged, this, [this, form](int id) {
            auto* label = static_cast<QLabel*>(form->labelForField(strength));
            label->setText(id == 6 ? "Frequency" : id == 10 ? "Smoothing" : "Sharpness");
            strength->setValue(id == 6 ? 3.0 : id == 10 ? 0.12 : 2.0);
            form->setRowVisible(strength, id == 6 || id >= 10);
        });
        if (!physical)
            return;
        auto triple = [&](const QString& label, double low, double value, auto& spins) {
            auto* row = new QWidget(this);
            auto* layout = new QHBoxLayout(row);
            layout->setContentsMargins(0, 0, 0, 0);
            layout->setSpacing(2);
            for (auto& spin : spins) {
                spin = number(low, 10000, value);
                spin->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Fixed);
                layout->addWidget(spin, 1);
            }
            form->addRow(label, row);
            return row;
        };
        auto volume = [&](VolumeFields& fields, bool cut) {
            QStringList shapes { "Box", "Cylinder", "Sphere" };
            if (cut)
                shapes.prepend("None");
            fields.shape = choice(shapes);
            form->addRow(cut ? "Subtract" : "Volume", fields.shape);
            auto* center = triple("Center XYZ (mm)", -10000, 10, fields.center);
            auto* size = triple("Size XYZ (mm)", 0.01, cut ? 3 : 20.0 / (index + 1), fields.size);
            if (cut) {
                auto update = [form, center, size](int selected) {
                    form->setRowVisible(center, selected > 0);
                    form->setRowVisible(size, selected > 0);
                };
                QObject::connect(fields.shape, &QComboBox::currentIndexChanged, this, update);
                update(0);
            }
        };
        volume(region, false);
        volume(cutout, true);
    }

    void setFirst(bool first)
    {

        auto* form = static_cast<QFormLayout*>(layout());
        if (boundary) {
            form->setRowVisible(boundary, !first);
            form->setRowVisible(interphase, !first);
        }
        form->setRowVisible(
            strength, !first && (profile->currentIndex() == 6 || profile->currentIndex() >= 10));
        form->setRowVisible(width, !first);
        form->setRowVisible(profile, !first);
    }
    GitterburgLayer values() const
    {
        GitterburgLayer l {};
        l.cell = static_cast<float>(cell->value());
        l.density = useDensity ? static_cast<float>(density->value() / 100.0) : 0.0f;
        l.thickness = static_cast<float>(thickness->value());
        l.cut_shape = -1;
        l.profile = profile->currentIndex();
        l.width = static_cast<float>(width->value());
        l.strength = static_cast<float>(strength->value());
        if (boundary) {
            l.interphase_mm = static_cast<float>(interphase->value());
            l.boundary = static_cast<float>(boundary->value());
        } else {
            l.shape = region.shape->currentIndex();
            l.cut_shape = cutout.shape->currentIndex() - 1;
            for (size_t a = 0; a < 3; ++a) {
                l.center[a] = static_cast<float>(region.center[a]->value());
                l.size[a] = static_cast<float>(region.size[a]->value());
                l.cut_center[a] = static_cast<float>(cutout.center[a]->value());
                l.cut_size[a] = static_cast<float>(cutout.size[a]->value());
            }
        }
        return l;
    }
    QComboBox* family = nullptr;

private:
    QDoubleSpinBox *cell = nullptr, *thickness = nullptr, *boundary = nullptr, *width = nullptr,
                   *strength = nullptr, *interphase = nullptr;
    QComboBox* profile = nullptr;
    QDoubleSpinBox* density = nullptr;
    bool useDensity = true;
    VolumeFields region {}, cutout {};
};
}

LayerEditor::LayerEditor(bool physical, QObject* filter, QWidget* parent)
    : QWidget(parent)
    , physical_(physical)
    , wheelFilter_(filter)
{
    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(0, 0, 0, 0);
    auto* bar = new QHBoxLayout;
    selector_ = new QComboBox(this);
    selector_->installEventFilter(filter);
    auto* add = new QPushButton("Add", this);
    auto* remove = new QPushButton("Remove", this);
    bar->addWidget(selector_, 1);
    bar->addWidget(add);
    bar->addWidget(remove);
    layout->addLayout(bar);
    pages_ = new QStackedWidget(this);
    layout->addWidget(pages_);
    QObject::connect(selector_, &QComboBox::currentIndexChanged, pages_, &QStackedWidget::setCurrentIndex);
    QObject::connect(add, &QPushButton::clicked, this, [this] { append(); });
    QObject::connect(remove, &QPushButton::clicked, this, [this] {
        if (pages_->count() <= 1)
            return;
        const int index = selector_->currentIndex();
        auto* page = pages_->widget(index);
        pages_->removeWidget(page);
        page->deleteLater();
        selector_->removeItem(index);
        for (int i = 0; i < pages_->count(); ++i)
            selector_->setItemText(i, QString("Layer %1").arg(i + 1));
        static_cast<LayerPage*>(pages_->widget(0))->setFirst(true);
    });
    append();
    append();
    selector_->setCurrentIndex(0);
}
void LayerEditor::append()
{
    const int index = pages_->count();
    auto* page = new LayerPage(physical_, index, wheelFilter_, pages_);
    page->setFirst(index == 0);
    pages_->addWidget(page);
    selector_->addItem(QString("Layer %1").arg(index + 1));
    selector_->setCurrentIndex(index);
}
void LayerEditor::collect(GenerationRequest& req) const
{
    for (int i = 0; i < pages_->count(); ++i) {
        const auto* page = static_cast<const LayerPage*>(pages_->widget(i));
        req.layerFamilies.push_back(page->family->currentText().toStdString());
        req.layers.push_back(page->values());
    }
}
}
