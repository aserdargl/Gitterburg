#pragma once
#include "rust_bridge.h"
#include <QtWidgets/QComboBox>
#include <QtWidgets/QStackedWidget>

namespace gitterburg {
class LayerEditor : public QWidget {
public:
    LayerEditor(bool physical, QObject* wheelFilter, QWidget* parent);
    void collect(GenerationRequest& request) const;

private:
    void append();
    bool physical_;
    QObject* wheelFilter_;
    QComboBox* selector_;
    QStackedWidget* pages_;
};
}
