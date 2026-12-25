cmake_minimum_required(VERSION 3.13)
# One build directory per board: build.py configures pico, pico_w, pico2 and pico2_w.
set(PICO_BOARD pico_w CACHE STRING "pico, pico_w, pico2 or pico2_w")
if(NOT PICO_BOARD MATCHES "^(pico|pico_w|pico2|pico2_w)$")
    message(FATAL_ERROR "Select pico (Pico/H), pico_w (Pico W/WH), pico2 (Pico 2) or pico2_w (Pico 2 W)")
endif()
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(picotron232w_c128 C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

if(PICO_BOARD MATCHES "_w$")
    set(wifi 1)
else()
    set(wifi 0)
endif()
set(target picotron232w_c128_${PICO_BOARD})
add_executable(${target} src/main.c src/bus.c src/acia.c src/store.c src/store_flash.c)
target_include_directories(${target} PRIVATE src)
target_compile_options(${target} PRIVATE -Wall -Wextra -Werror -fstack-usage)
target_compile_definitions(${target} PRIVATE
    C128_WIFI=${wifi}
    PICO_USE_STACK_GUARDS=1
    PICO_STACK_SIZE=4096
    PICO_CORE1_STACK_SIZE=4096
    PICO_STDIO_USB_STDOUT_TIMEOUT_US=1000
    PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS=0)
if(wifi)
    target_sources(${target} PRIVATE src/modem.c src/net_lwip.c)
    target_link_libraries(${target} pico_cyw43_arch_lwip_poll pico_lwip_sntp)
    # The CYW43 firmware stays in flash; everything else runs from RAM.
    target_compile_definitions(${target} PRIVATE
        "CYW43_RESOURCE_ATTRIBUTE=__attribute__((aligned(4),section(\".flashdata.cyw43\")))")
endif()
target_link_libraries(${target} pico_stdlib pico_multicore hardware_pio hardware_dma hardware_uart
    hardware_watchdog hardware_sync hardware_flash)
pico_generate_pio_header(${target} ${CMAKE_CURRENT_LIST_DIR}/src/c128_bus.pio)
# Both cores execute from SRAM, so flash writes never stall the C128 bus.
pico_set_binary_type(${target} copy_to_ram)
pico_enable_stdio_usb(${target} 1)
pico_enable_stdio_uart(${target} 0)
pico_set_program_name(${target} "PICOTRON/232/W C128")
pico_set_program_version(${target} "0.1.0-dev")
pico_add_extra_outputs(${target})
