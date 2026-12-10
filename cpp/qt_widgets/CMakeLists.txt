cmake_minimum_required(VERSION 3.24)
project(GitterburgQtWidgets LANGUAGES CXX)

find_package(Qt6 6.11 REQUIRED COMPONENTS Widgets)

add_library(gitterburg_qt_widgets SHARED workbench.cpp file_picker.cpp form_controls.cpp)
target_compile_features(gitterburg_qt_widgets PRIVATE cxx_std_17)
target_link_libraries(gitterburg_qt_widgets PRIVATE Qt6::Widgets)

install(TARGETS gitterburg_qt_widgets RUNTIME DESTINATION . LIBRARY DESTINATION .)
