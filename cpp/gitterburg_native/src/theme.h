#pragma once

#include <QtGui/QColor>
#include <QtCore/QString>

namespace gitterburg::theme {

inline constexpr const char *kBgMain = "#F5F5F3";
inline constexpr const char *kBgSoft = "#F8FAFC";
inline constexpr const char *kBgPanel = "#FFFFFF";
inline constexpr const char *kBgHeader = "#EFEFEF";
inline constexpr const char *kDropdownBg = "#E5E7EB";
inline constexpr const char *kBorder = "#CBD5E1";
inline constexpr const char *kBtnGreen = "#15803D";
inline constexpr const char *kAccentGreen = "#16A34A";
inline constexpr const char *kBtnBeige = "#E4EDF6";
inline constexpr const char *kBtnRed = "#DC2626";
inline constexpr const char *kBtnBlue = "#2563EB";
inline constexpr const char *kTextBlue = "#1F4F80";
inline constexpr const char *kStickyBg = "#E8EEE6";
inline constexpr const char *kModelColor = "#8DA8BE";

inline constexpr int kDefaultWindowWidth = 1360;
inline constexpr int kDefaultWindowHeight = 880;
inline constexpr int kMinWindowWidth = 1120;
inline constexpr int kMinWindowHeight = 700;
inline constexpr int kDefaultInspectorWidth = 385;
inline constexpr int kMinInspectorWidth = 320;
inline constexpr int kMaxInspectorWidth = 720;
inline constexpr int kRightColumnWidth = 186;
inline constexpr int kActionButtonHeight = 30;
inline constexpr int kCompactButtonHeight = 26;

QString applicationStyleSheet();
QColor defaultModelColor();

} // namespace gitterburg::theme
