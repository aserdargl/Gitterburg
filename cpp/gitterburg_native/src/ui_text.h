#pragma once

#include <QString>

struct UiText {
    const char *turkish = "";
    const char *english = "";

    QString in(bool useTurkish) const
    {
        return QString::fromUtf8(useTurkish ? turkish : english);
    }
};
