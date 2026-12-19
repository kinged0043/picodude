cmake_minimum_required(VERSION 3.13)
include(pico_sdk_import.cmake)

get_filename_component(PROJ ${CMAKE_CURRENT_SOURCE_DIR} NAME)
project(${PROJ} C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

file(GLOB SRC src/*.c)
add_executable(${PROJ} ${SRC})
target_link_libraries(${PROJ} pico_stdlib)
pico_add_extra_outputs(${PROJ})
