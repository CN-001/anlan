cmake_minimum_required(VERSION 3.24)
project(HydroCampus VERSION 0.4 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(MSVC)
  add_compile_options(/utf-8 /W4 /fp:precise /permissive- /EHsc)
endif()
add_library(hydro_core native/core.cpp native/measure.cpp native/section.cpp native/hydraulics.cpp native/resample.cpp native/steady.cpp native/runoff.cpp native/event.cpp)
target_include_directories(hydro_core PUBLIC native)
add_library(hydro_project native/project.cpp)
target_link_libraries(hydro_project PUBLIC hydro_core winsqlite3)
add_executable(hydro native/main.cpp)
target_link_libraries(hydro PRIVATE hydro_project)
enable_testing()
add_test(NAME core COMMAND hydro test)

find_package(Python3 3.9 EXACT REQUIRED COMPONENTS Interpreter)
add_test(NAME compatibility COMMAND "${Python3_EXECUTABLE}" tools/verify.py $<TARGET_FILE:hydro>)
set_tests_properties(compatibility PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")

add_executable(accuracy native/accuracy.cpp)
target_link_libraries(accuracy PRIVATE hydro_core)
add_test(NAME accuracy COMMAND accuracy)

# Required fixtures: missing originals must not silently turn into a green run.
add_test(NAME external_projects COMMAND "${Python3_EXECUTABLE}" tools/verify.py $<TARGET_FILE:hydro>
    fixtures/HMS/H-001 fixtures/HMS/H-002 fixtures/HMS/H-003 fixtures/RAS/template fixtures/RAS/EX1 fixtures/GIS/world)
set_tests_properties(external_projects PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")

set(HEC_DIR "${CMAKE_BINARY_DIR}/vendor/hecdss/lib")
add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/hecdss.lib"
    COMMAND lib.exe /nologo /machine:x64 "/def:${CMAKE_SOURCE_DIR}/native/hecdss.def" "/out:${CMAKE_BINARY_DIR}/hecdss.lib"
    DEPENDS native/hecdss.def)
add_executable(dss7 native/dss7.cpp "${CMAKE_BINARY_DIR}/hecdss.lib")
target_include_directories(dss7 PRIVATE "${HEC_DIR}")
target_link_libraries(dss7 PRIVATE hydro_core "${CMAKE_BINARY_DIR}/hecdss.lib")
configure_file("${HEC_DIR}/hecdss.dll" "${CMAKE_BINARY_DIR}/hecdss.dll" COPYONLY)

add_test(NAME M1_DSS_HMS_RAS_GIS COMMAND "${Python3_EXECUTABLE}" tools/m1_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M1_DSS_HMS_RAS_GIS PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 120)

add_test(NAME G01_R2 COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s extensions/G01)
add_test(NAME path_matrix COMMAND "${Python3_EXECUTABLE}" tools/path_matrix.py $<TARGET_FILE:hydro>)
add_test(NAME M12_interchange COMMAND "${Python3_EXECUTABLE}" tools/m12_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(G01_R2 path_matrix M12_interchange PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 120)

add_test(NAME DSS7_quality COMMAND "${Python3_EXECUTABLE}" tools/quality_verify.py)
set_tests_properties(DSS7_quality PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 60)

add_test(NAME M13_batch_projects COMMAND "${Python3_EXECUTABLE}" tools/m13_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M13_batch_projects PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)

add_test(NAME R12_unit COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s extensions/M12/R12)
add_test(NAME R12_EX1 COMMAND "${Python3_EXECUTABLE}" extensions/M12/R12/audit.py $<TARGET_FILE:hydro>)
set_tests_properties(R12_unit R12_EX1 PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 60)

add_test(NAME M14_hydrology COMMAND "${Python3_EXECUTABLE}" tools/m14_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M14_hydrology PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)

add_test(NAME M15_hydraulics COMMAND "${Python3_EXECUTABLE}" tools/m15_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M15_hydraulics PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)

add_test(NAME M16_steady_runoff COMMAND "${Python3_EXECUTABLE}" tools/m16_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M16_steady_runoff PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)

add_test(NAME M17_coupled COMMAND "${Python3_EXECUTABLE}" tools/m17_verify.py $<TARGET_FILE:hydro> $<TARGET_FILE:dss7>)
set_tests_properties(M17_coupled PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 200)
add_executable(dynamic1d native/dynamic.cpp)
add_test(NAME M18_dynamic COMMAND "${Python3_EXECUTABLE}" tools/m18_verify.py $<TARGET_FILE:dynamic1d> $<TARGET_FILE:hydro>)
set_tests_properties(M18_dynamic PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)
target_link_libraries(dynamic1d PRIVATE hydro_core)

add_test(NAME M19_network COMMAND "${Python3_EXECUTABLE}" tools/m19_verify.py $<TARGET_FILE:dynamic1d> $<TARGET_FILE:hydro>)
set_tests_properties(M19_network PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 180)

add_test(NAME M20_desktop COMMAND "${Python3_EXECUTABLE}" tools/gui20.py)
set_tests_properties(M20_desktop PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 360)

add_test(NAME M21_compound COMMAND "${Python3_EXECUTABLE}" tools/gui21.py)
set_tests_properties(M21_compound PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 420)
add_test(NAME M21_uniform COMMAND "${Python3_EXECUTABLE}" tools/compound21.py)
set_tests_properties(M21_uniform PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 60)
