cmake_minimum_required(VERSION 3.24)
project(GitterburgNative VERSION 1.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(GITTERBURG_WIN32_GUI "Use Windows GUI subsystem (no console window)" OFF)
set(GITTERBURG_QT_INCLUDE_DIR "" CACHE PATH "Fallback Qt6 include directory (e.g. PySide6/include)")
set(GITTERBURG_QT_IMPORT_LIB_DIR "" CACHE PATH "Fallback directory containing generated Qt6Core/Gui/Widgets .lib files")
set(GITTERBURG_FFI_LIB "" CACHE FILEPATH "Path to gitterburg_ffi.dll.lib import library")
set(GITTERBURG_FFI_INCLUDE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/include" CACHE PATH "Path to gitterburg_ffi.h")

set(SOURCES
    src/main.cpp
    src/main_window.cpp
    src/layer_editor.cpp
    src/viewport_widget.cpp
    src/rust_bridge.cpp
    src/file_picker.cpp
    src/caption.cpp
    src/theme.cpp
)

if(WIN32 AND GITTERBURG_WIN32_GUI)
    add_executable(GitterburgNative WIN32 ${SOURCES})
else()
    add_executable(GitterburgNative ${SOURCES})
endif()

target_include_directories(GitterburgNative PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${GITTERBURG_FFI_INCLUDE_DIR}"
)

if(MSVC)
    target_compile_options(GitterburgNative PRIVATE /utf-8 /W4 /EHsc /DNOMINMAX /DWIN32_LEAN_AND_MEAN)
endif()

find_package(Qt6 COMPONENTS Core Gui Widgets QUIET)
if(Qt6_FOUND)
    message(STATUS "Using installed Qt6 C++ SDK: ${Qt6_DIR}")
    target_link_libraries(GitterburgNative PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets)
elseif(GITTERBURG_QT_INCLUDE_DIR AND GITTERBURG_QT_IMPORT_LIB_DIR)
    message(STATUS "Using embedded Qt6 headers/import-libs from: ${GITTERBURG_QT_INCLUDE_DIR}")
    target_include_directories(GitterburgNative SYSTEM PRIVATE
        "${GITTERBURG_QT_INCLUDE_DIR}"
        "${GITTERBURG_QT_INCLUDE_DIR}/QtCore"
        "${GITTERBURG_QT_INCLUDE_DIR}/QtGui"
        "${GITTERBURG_QT_INCLUDE_DIR}/QtWidgets"
    )
    target_compile_definitions(GitterburgNative PRIVATE QT_CORE_LIB QT_GUI_LIB QT_WIDGETS_LIB QT_NO_KEYWORDS=0)
    target_link_libraries(GitterburgNative PRIVATE
        "${GITTERBURG_QT_IMPORT_LIB_DIR}/Qt6Core.lib"
        "${GITTERBURG_QT_IMPORT_LIB_DIR}/Qt6Gui.lib"
        "${GITTERBURG_QT_IMPORT_LIB_DIR}/Qt6Widgets.lib"
    )
else()
    message(FATAL_ERROR "Qt6 SDK not found. Set CMAKE_PREFIX_PATH / GITTERBURG_QT_SDK or pass GITTERBURG_QT_INCLUDE_DIR and GITTERBURG_QT_IMPORT_LIB_DIR.")
endif()

if(NOT GITTERBURG_FFI_LIB)
    message(FATAL_ERROR "GITTERBURG_FFI_LIB must point to gitterburg_ffi.dll.lib (or libgitterburg_ffi).")
endif()
target_link_libraries(GitterburgNative PRIVATE "${GITTERBURG_FFI_LIB}")
if(WIN32)
    target_link_libraries(GitterburgNative PRIVATE comctl32)
endif()
