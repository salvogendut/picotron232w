cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD pico_w CACHE STRING "PICOTRON/232/W requires RP2040 Pico W")
if(NOT PICO_BOARD STREQUAL "pico_w")
    message(FATAL_ERROR "This GPIO map is only for PICOTRON/232/W with RP2040 Pico W/WH")
endif()
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(picotron232w C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()
if(NOT PICO_PLATFORM STREQUAL "rp2040")
    message(FATAL_ERROR "PICOTRON/232/W firmware requires RP2040, not RP2350")
endif()
foreach(variant bench cpc)
    set(target picotron232w_${variant})
    add_executable(${target} src/main.c src/protocol.c src/wifi_diag.c src/perrynet.c src/pn_net.c src/tcp_serial.c src/pn_store.c src/pn_store_pico.c src/sysinst.c)
    target_include_directories(${target} PRIVATE src)
    target_compile_options(${target} PRIVATE -Wall -Wextra -Werror -fstack-usage)
    target_compile_definitions(${target} PRIVATE
        REV_D_AUTOSTART=$<STREQUAL:${variant},cpc>
        PICO_USE_STACK_GUARDS=1
        PICO_STACK_SIZE=4096
        PICO_CORE1_STACK_SIZE=4096
        PICO_STDIO_USB_STDOUT_TIMEOUT_US=1000
        PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS=0
        "CYW43_RESOURCE_ATTRIBUTE=__attribute__((aligned(4),section(\".flashdata.cyw43\")))")
    target_link_libraries(${target} pico_stdlib pico_multicore hardware_pio hardware_uart
        hardware_watchdog hardware_sync hardware_clocks hardware_flash
        pico_cyw43_arch_lwip_poll)
    pico_generate_pio_header(${target} ${CMAKE_CURRENT_LIST_DIR}/src/cpc_bus.pio)
    pico_set_binary_type(${target} copy_to_ram)
    pico_enable_stdio_usb(${target} 1)
    pico_enable_stdio_uart(${target} 0)
    pico_set_program_name(${target} "PICOTRON/232/W ${variant}")
    pico_set_program_version(${target} "1.0.0-bridge-dev.4")
    pico_add_extra_outputs(${target})
endforeach()
