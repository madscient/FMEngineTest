# opmq.py と opnq.py の曲を模型で鳴らす道具（opmsim と opnsim）を組む。dev/hwtest で：
#
#   cmake -S pgref -B <DIR> -A x64
#   cmake --build <DIR> --config Release
#
# 模型のソースはこのリポジトリに入れない。このリポジトリの隣に、fmgen-fix・ymfm-fix・NukedEngine（中の Nuked-OPM と
# Nuked-OPN2）・YM2414-LLE・Nuked-OPNB を clone しておく。別の場所に置いたときは、下の変数で渡す。
cmake_minimum_required(VERSION 3.20)
project(hwtest_models LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(REPOS "${CMAKE_CURRENT_SOURCE_DIR}/../../../.." CACHE PATH "隣のリポジトリを置いたディレクトリ")
set(FMGEN_DIR "${REPOS}/fmgen-fix/src" CACHE PATH "fmgen の src")
set(YMFM_DIR "${REPOS}/ymfm-fix/src" CACHE PATH "ymfm の src")
set(NUKED_OPM_DIR "${REPOS}/NukedEngine/cores/opm" CACHE PATH "Nuked-OPM")
set(NUKED_OPN2_DIR "${REPOS}/NukedEngine/cores/opn2" CACHE PATH "Nuked-OPN2")
set(NUKED_OPNB_DIR "${REPOS}/Nuked-OPNB" CACHE PATH "Nuked-OPNB")
set(OPZ_LLE_DIR "${REPOS}/YM2414-LLE" CACHE PATH "YM2414-LLE")

if (MSVC)
    add_compile_options(/utf-8 /W0)
endif()

add_library(ymfm STATIC ${YMFM_DIR}/ymfm_opm.cpp ${YMFM_DIR}/ymfm_opz.cpp ${YMFM_DIR}/ymfm_opn.cpp ${YMFM_DIR}/ymfm_ssg.cpp ${YMFM_DIR}/ymfm_adpcm.cpp)
target_include_directories(ymfm PUBLIC ${YMFM_DIR})

set(FMGEN_SOURCES ${FMGEN_DIR}/fmgen.cpp ${FMGEN_DIR}/fmtimer.cpp ${FMGEN_DIR}/file.cpp ${FMGEN_DIR}/psg.cpp ${FMGEN_DIR}/opm.cpp
    ${FMGEN_DIR}/opp.cpp ${FMGEN_DIR}/opz.cpp ${FMGEN_DIR}/opna.cpp ${FMGEN_DIR}/opna_ext.cpp)

function (add_model name)
    add_executable(${name} ${name}.cpp ${FMGEN_SOURCES} ${ARGN})
    target_include_directories(${name} PRIVATE ${FMGEN_DIR})
    target_compile_definitions(${name} PRIVATE NOMINMAX)
    target_link_libraries(${name} PRIVATE ymfm)
    # fmgen.h は types.h を include しない
    foreach (source ${name}.cpp ${FMGEN_SOURCES})
        set_source_files_properties(${source} PROPERTIES COMPILE_OPTIONS "/FI${FMGEN_DIR}/types.h")
    endforeach()
endfunction()

add_model(opmsim ${NUKED_OPM_DIR}/opm.c ${OPZ_LLE_DIR}/opz_lle.c)
target_include_directories(opmsim PRIVATE ${OPZ_LLE_DIR})
target_compile_definitions(opmsim PRIVATE NUKED_OPM_H="${NUKED_OPM_DIR}/opm.h")

if (EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/opnsim.cpp")
    add_model(opnsim ${NUKED_OPN2_DIR}/ym3438.c ${NUKED_OPNB_DIR}/opnb.c)
    target_compile_definitions(opnsim PRIVATE NUKED_OPN2_H="${NUKED_OPN2_DIR}/ym3438.h" NUKED_OPNB_H="${NUKED_OPNB_DIR}/opnb.h")
endif()
