/* Experimental PICOTRON/232/W bring-up, RP2040 Pico and Pico W. See README. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/stdio_usb.h"
#include "pico/multicore.h"
#include "pico/bootrom.h"
#include "version.h"
#include "wipe.h"
#if !PICOTRON_RS232_ONLY
#include "pico/cyw43_arch.h"
#include "wifi_diag.h"
#endif
#include "hardware/clocks.h"
#include "hardware/irq.h"
#include "hardware/pio.h"
#include "hardware/sync.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "cpc_bus.pio.h"
#include "pins.h"
#include "protocol.h"
#include "safety.h"
#include "perrynet.h"
#include "pn_store.h"
#include "sysinst.h"
#include "tcp_serial.h"

static protocol serial;
static network_bridge network;
static uint32_t route_epoch;
static spin_lock_t *safety_lock;
static volatile bool wanted, armed, worker_ready;
static volatile uint32_t fault, heartbeat;
static uint32_t cycles[2], aborted, resets;
static bool led_ok, watchdog_boot;
/* Scratch 0 survives a watchdog reboot. The RP2040 SDK uses scratch 4-7. */
#define FACTORY_RESET_MAGIC 0x50444652u
static const char *factory_reset_notice;
static uint32_t initial_actual_baud,initial_baud;
#if !PICOTRON_RS232_ONLY
static bool initial_wifi;
static bool bridge_retry_paused;
#endif
static sysinst setup_ui;
/* Atomically published on UART changes, not on every bus-service iteration. */
static uint32_t live_baud,live_actual_baud,live_pending_baud;
static uint32_t uart_deadline, switching_baud;
static bool uart_paused;
typedef struct { unsigned phase; bool control, consume; uint8_t value; } transaction;
static transaction transactions[2];

/* One request at a time. Release/acquire barriers transfer ownership of buffers. */
static struct {
    volatile uint32_t pending;
    char line[256];
    char result[640];
} mailbox;

static uint32_t gpio_snapshot(uint32_t rotated) {
    return (rotated << PIN_A5) | (rotated >> (32 - PIN_A5));
}
static void force_safe(void) {
    /* Always disconnect the data bus BEFORE releasing a potentially held CPU. */
    gpio_set_outover(PIN_DISABLE, GPIO_OVERRIDE_HIGH);
    gpio_set_outover(PIN_WAIT, GPIO_OVERRIDE_HIGH);
}
static void latch_fault(uint32_t reason) {
    uint32_t saved = spin_lock_blocking(safety_lock);
    force_safe(); wanted = false;
    if (!fault) fault = reason;
    spin_unlock(safety_lock, saved);
}
static void stop_bus(void) {
    uint32_t saved = spin_lock_blocking(safety_lock);
    force_safe();
    pio_set_sm_mask_enabled(pio0, 3, false);
    armed = false;
    gpio_set_dir_in_masked(DATA_MASK);
    gpio_put(PIN_DIR, false);
    memset(transactions, 0, sizeof transactions);
    for (unsigned sm = 0; sm < 2; ++sm) {
        pio_sm_clear_fifos(pio0, sm);
        pio_interrupt_clear(pio0, sm);
        pio_interrupt_clear(pio0, sm + 4);
    }
    spin_unlock(safety_lock, saved);
}
static void start_bus(void) {
    uint32_t saved = spin_lock_blocking(safety_lock);
    if (!wanted || fault || !gpio_get(PIN_RESET) || !gpio_get(PIN_IORQ)) {
        spin_unlock(safety_lock, saved); return;
    }
    force_safe();
    for (unsigned sm = 0; sm < 2; ++sm) {
        pio_sm_config cfg = cpc_bus_program_get_default_config(0);
        sm_config_set_in_pins(&cfg, PIN_A5);
        sm_config_set_in_shift(&cfg, false, false, 32);
        sm_config_set_out_pins(&cfg, PIN_DISABLE, 1);
        sm_config_set_set_pins(&cfg, PIN_DISABLE, 1);
        sm_config_set_out_shift(&cfg, true, false, 32);
        sm_config_set_sideset_pins(&cfg, PIN_WAIT);
        sm_config_set_clkdiv(&cfg, 1.0f);
        pio_sm_init(pio0, sm, 0, &cfg);
        pio_sm_set_pins_with_mask(pio0, sm, (1u << PIN_DISABLE) | (1u << PIN_WAIT),
                                 (1u << PIN_DISABLE) | (1u << PIN_WAIT));
        pio_sm_set_consecutive_pindirs(pio0, sm, PIN_DISABLE, 1, true);
        pio_sm_set_consecutive_pindirs(pio0, sm, PIN_WAIT, 1, true);
        pio_sm_put(pio0, sm, sm == 0 ? READ_CONTROL : WRITE_CONTROL);
        pio_sm_exec(pio0, sm, pio_encode_pull(false, true));
        pio_sm_exec(pio0, sm, pio_encode_mov(pio_y, pio_osr));
        pio_interrupt_clear(pio0, sm);
        pio_interrupt_clear(pio0, sm + 4);
    }
    gpio_set_outover(PIN_DISABLE, GPIO_OVERRIDE_NORMAL);
    gpio_set_outover(PIN_WAIT, GPIO_OVERRIDE_NORMAL);
    armed = true;
    pio_enable_sm_mask_in_sync(pio0, 3);
    spin_unlock(safety_lock, saved);
}
static bool qualified(uint32_t pins, unsigned sm) {
    return ((pins & CONTROL_MASK) >> PIN_A5) == (sm ? WRITE_CONTROL : READ_CONTROL);
}
static void service_bus(void) {
    /* Commit flags precede finish flags, and all finishes precede new requests. */
    /* One atomic snapshot prevents observing a new finish after having missed
       its release flag earlier in this same pass. */
    uint32_t flags = pio0->irq;
    for (unsigned sm = 0; sm < 2; ++sm) {
        transaction *t = &transactions[sm];
        if (flags & (1u << (sm + 4))) {
            pio_interrupt_clear(pio0, sm + 4);
            if (t->phase != 2) { latch_fault(FAULT_FIFO); return; }
            if (sm) protocol_write(&serial, t->control, t->value);
            else if (t->consume) protocol_read_commit(&serial, false);
            ++cycles[sm]; t->phase = 3;
        }
        if (flags & (1u << sm)) {
            if (t->phase != 3) ++aborted;
            /* The SM waits on this IRQ: no new cycle can race FIFO draining. */
            pio_sm_clear_fifos(pio0, sm);
            gpio_set_dir_in_masked(DATA_MASK);
            gpio_put(PIN_DIR, false);
            memset(t, 0, sizeof *t);
            pio_interrupt_clear(pio0, sm);
        }
    }
    for (unsigned sm = 0; sm < 2; ++sm) {
        transaction *t = &transactions[sm];
        if (pio_sm_is_rx_fifo_empty(pio0, sm)) continue;
        uint32_t pins = gpio_snapshot(pio_sm_get(pio0, sm));
        if (!qualified(pins, sm) || !qualified(gpio_get_all(), sm) ||
            pio_interrupt_get(pio0, sm)) continue; /* finish IRQ drains the abort */
        if (t->phase == 0) {
            if (transactions[1-sm].phase || !gpio_get(PIN_DISABLE)) {
                latch_fault(FAULT_FIFO); return;
            }
            t->control = (pins & (1u << PIN_A0)) != 0;
            t->consume = !sm && !t->control && queue_count(&serial.rx) != 0;
            gpio_set_dir_in_masked(DATA_MASK);
            if (!sm) {
                gpio_put_masked(DATA_MASK, (uint32_t)protocol_read(&serial, t->control) << PIN_DATA);
                gpio_put(PIN_DIR, true);
                gpio_set_dir_out_masked(DATA_MASK);
            } else gpio_put(PIN_DIR, false);
            t->phase = 1;
            pio_sm_put(pio0, sm, cpc_bus_offset_capture << 1);
        } else if (t->phase == 1) {
            t->value = (uint8_t)(pins >> PIN_DATA);
            t->phase = 2;
            pio_sm_put(pio0, sm, cpc_bus_offset_release << 1);
        } else { latch_fault(FAULT_FIFO); return; }
    }
}
static void service_uart(uint32_t now) {
    if (serial.pending_baud && !uart_paused) {
        /* SDK's baud setter waits 15 bit times. Split that wait across iterations
           so changing from 300 baud never stalls bus service for 50 ms. */
        switching_baud = serial.pending_baud;
        bridge_store(&live_pending_baud,switching_baud);
        uart_get_hw(uart0)->cr = 0;
        uart_deadline = now + (15000000u + serial.actual_baud - 1) / serial.actual_baud;
        uart_paused = true;
    }
    if (uart_paused) {
        if ((int32_t)(now - uart_deadline) < 0) return;
        uint32_t actual = uart_init(uart0, switching_baud); /* reset leaves CR=0 */
        protocol_baud_applied(&serial, switching_baud, actual);
        bridge_store(&live_baud,serial.baud);bridge_store(&live_actual_baud,actual);
        bridge_store(&live_pending_baud,serial.pending_baud);
        uart_paused = false;
        return;
    }
    /* Bounded batches preserve bus-service latency under continuous serial input. */
    for (unsigned i = 0; i < 16 && uart_is_readable(uart0); ++i) {
        uint32_t data = uart_get_hw(uart0)->dr;
        if (data & 0xf00u) { ++serial.uart_errors; uart_get_hw(uart0)->rsr = 0; }
        else if (!serial.wifi) protocol_receive(&serial, (uint8_t)data);
    }
    if (serial.wifi) return;
    uint8_t value;
    for (unsigned i = 0; i < 16 && uart_is_writable(uart0); ++i) {
        if (!queue_get(&serial.tx, &value)) break;
        uart_get_hw(uart0)->dr = value;
    }
}
static void reset_uart(void) {
    gpio_set_function(PIN_TX, GPIO_FUNC_SIO); gpio_put(PIN_TX, true);
    uart_deinit(uart0); /* discard old hardware FIFO bytes too */
    serial.actual_baud = uart_init(uart0, serial.baud);
    bridge_store(&live_actual_baud,serial.actual_baud);
    uart_paused = false;
    if (!serial.wifi) gpio_set_function(PIN_TX, GPIO_FUNC_UART);
}
/* Core 1 owns the CPC queues. A new epoch quiesces both PerryNet rings until
   core 0 resets the session and acknowledges it. */
static void service_route(void) {
    uint32_t request = (serial.route_epoch << 1) | (serial.wifi ? 1u : 0u);
    if (route_epoch != serial.route_epoch) {
        route_epoch = serial.route_epoch;
        reset_uart();
        bridge_store(&network.request, request);
    }
    if (!serial.wifi || bridge_load(&network.acknowledge) != request) return;
    for (unsigned i = 0; i < 16; ++i) {
        uint8_t value;
        if (queue_count(&serial.tx) && bridge_free(&network.to_net)) {
            queue_get(&serial.tx, &value); (void)bridge_write(&network.to_net, &value, 1);
        }
        if (queue_count(&serial.rx) < QUEUE_SIZE && bridge_read(&network.from_net, &value))
            queue_put(&serial.rx, value);
    }
}
/* The bus worker owns the UART in all modes. Core 0 waits for acknowledge
   before touching the rings and never reads the UART registers. */
#if !PICOTRON_RS232_ONLY
static void switch_bridge_uart(uint32_t request, enum serial_owner previous) {
    enum serial_owner owner = serial_owner_of(request);
    if (armed) stop_bus();
    if (owner != SERIAL_CPC) {
        serial.baud = bridge_load(&bridge_uart.baud);
        bridge_store(&live_baud, serial.baud);
    }
    if (previous == SERIAL_CPC || owner == SERIAL_CPC) {
        protocol_select(&serial, false);
        serial.pending_baud = 0;
        bridge_store(&live_pending_baud, 0);
        service_route();
    } else reset_uart();
    tcp_serial_uart_ack(&bridge_uart, request);
}
static void service_bridge_uart(bool connected) {
    for (unsigned i = 0; i < 16 && uart_is_readable(uart0); ++i) {
        uint32_t data = uart_get_hw(uart0)->dr;
        uint8_t byte = (uint8_t)data;
        if (data & 0xf00u) {
            bridge_store(&bridge_uart.uart_errors, bridge_load(&bridge_uart.uart_errors) + 1);
            uart_get_hw(uart0)->rsr = 0;
        } else if (connected && !bridge_write(&bridge_uart.from_uart, &byte, 1)) {
            bridge_store(&bridge_uart.rx_dropped, bridge_load(&bridge_uart.rx_dropped) + 1);
        }
    }
    if (!connected) return;
    for (unsigned i = 0; i < 16 && uart_is_writable(uart0); ++i) {
        bridge_ring *tx = &bridge_uart.to_uart;
        uint32_t tail = bridge_load(&tx->tail);
        if (tail == bridge_load(&tx->head)) break;
        uart_get_hw(uart0)->dr = tx->data[tail & (BRIDGE_SIZE - 1)];
        bridge_store(&tx->tail, tail + 1); /* now eligible for TCP receive credit */
    }
    if (!(uart_get_hw(uart0)->fr & UART_UARTFR_BUSY_BITS))
        bridge_store(&bridge_uart.drained_tail, bridge_load(&bridge_uart.to_uart.tail));
}
#endif
static void service_console(void) {
    if (!mailbox.pending || transactions[0].phase || transactions[1].phase) return;
    __dmb();
    const char *line = mailbox.line;
    char *out = mailbox.result;
    size_t cap = sizeof mailbox.result;
#if PICOTRON_RS232_ONLY
    const char *stream = serial.wifi ? "local discovery" : "rs232";
#else
    bool bridging = serial_owner_of(bridge_load(&bridge_uart.acknowledge)) != SERIAL_CPC;
    const char *stream = bridging ? "tcp/rs232" : serial.wifi ? "wifi/perrynet" : "rs232";
#endif
    if (!strcmp(line, "status")) {
        snprintf(out, cap,
            "PICOTRON/232/W " REV_D_VERSION " %s; ready=%u armed=%u requested=%u fault=%lu wd_boot=%u led=%u\r\n"
            "mode=%s baud=%lu actual=%lu pending=%lu RX=%u TX=%u reads=%lu writes=%lu aborts=%lu resets=%lu\r\n"
            "dropped RX=%lu TX=%lu replies=%lu UART_errors=%lu unsupported=%lu\r\n"
            "GPIO=%08lx (/RESET=%u /IORQ=%u READY=%u /WAIT_EN=%u /OE=%u)",
            REV_D_AUTOSTART ? "cpc" : "bench", worker_ready, armed, wanted,
            (unsigned long)fault, watchdog_boot, led_ok,
            stream, (unsigned long)serial.baud, (unsigned long)serial.actual_baud,
            (unsigned long)serial.pending_baud, (unsigned)queue_count(&serial.rx),
            (unsigned)queue_count(&serial.tx), (unsigned long)cycles[0], (unsigned long)cycles[1],
            (unsigned long)aborted, (unsigned long)resets,
            (unsigned long)serial.rx_dropped, (unsigned long)serial.tx_dropped,
            (unsigned long)serial.reply_dropped, (unsigned long)serial.uart_errors,
            (unsigned long)serial.unsupported, (unsigned long)gpio_get_all(),
            gpio_get(PIN_RESET), gpio_get(PIN_IORQ), gpio_get(PIN_READY),
            gpio_get(PIN_WAIT), gpio_get(PIN_DISABLE));
#if !PICOTRON_RS232_ONLY
    } else if (bridging) {
        snprintf(out, cap, "%s", !strcmp(line,"mode") ? "Mode: bridge (TCP to DB9)" :
                 "DB9 belongs to the TCP bridge. Disable it in sysinst first.");
#endif
    } else if (PICOTRON_RS232_ONLY && !strcmp(line, "mode wifi")) {
        snprintf(out, cap, "Wi-Fi unavailable on the RS232-only Pico");
    } else if (!strcmp(line, "mode") || !strcmp(line, "mode rs232") || !strcmp(line, "mode wifi")) {
        if (strcmp(line, "mode")) protocol_select(&serial, !strcmp(line, "mode wifi"));
        snprintf(out, cap, "Mode: %s", serial.wifi ? (PICOTRON_RS232_ONLY ? "local discovery" : "wifi (PerryNet v1)") : "rs232 (DB9)");
    } else if (!strcmp(line, "clear")) {
        protocol_write(&serial, true, 1); snprintf(out, cap, "RX cleared");
    } else if (!strcmp(line, "reset")) {
        protocol_reset(&serial); snprintf(out, cap, "Serial reset requested; 115200 8N1");
    } else if (!strcmp(line, "rx")) {
        size_t pos = 0; uint8_t v;
        while (pos < 3 * 128 && queue_get(&serial.rx, &v))
            pos += (size_t)snprintf(out + pos, cap - pos, "%02X ", v);
        if (!pos) snprintf(out, cap, "RX empty");
    } else if (!strncmp(line, "baud ", 5)) {
        char *end; unsigned long baud = strtoul(line + 5, &end, 10);
        if (*end || !protocol_baud_supported(baud)) snprintf(out, cap, "Unsupported baud");
        else { protocol_set_baud(&serial, baud, false); snprintf(out, cap, "Baud change queued"); }
    } else if (!strncmp(line, "tx ", 3)) {
        uint8_t bytes[64]; size_t count = 0; const char *p = line + 3; bool valid = true;
        while (*p) {
            while (*p == ' ') ++p;
            if (!*p) break;
            char *end; unsigned long v = strtoul(p, &end, 16);
            if (end == p || end - p != 2 || v > 255 || (*end && *end != ' ') || count == sizeof bytes) {
                valid = false; break;
            }
            bytes[count++] = (uint8_t)v; p = end;
        }
        if (!valid || !count) snprintf(out, cap, "Use tx 00 55 AA FF (two hex digits per byte)");
        else if (count > QUEUE_SIZE - queue_count(&serial.tx)) snprintf(out, cap, "TX queue full");
        else {
            for (size_t i = 0; i < count; ++i) protocol_write(&serial, false, bytes[i]);
            snprintf(out, cap, "Queued %u bytes", (unsigned)count);
        }
    } else snprintf(out, cap, "Unknown command; type help");
    __dmb(); mailbox.pending = 0;
}
static void worker(void) {
    (void)save_and_disable_interrupts();
    protocol_init(&serial);
    serial.baud = initial_baud;
    serial.actual_baud = initial_actual_baud;
    bridge_store(&live_baud,serial.baud);bridge_store(&live_actual_baud,serial.actual_baud);
#if !PICOTRON_RS232_ONLY
    uint32_t bridge_generation = 0;
    if (initial_wifi) protocol_select(&serial, true);
#endif
    bool reset_was_high = gpio_get(PIN_RESET);
    uint32_t last_clock = 0;
    safety_state local_monitor = {0};
    worker_ready = true;
    while (true) {
        uint32_t now = time_us_32(); heartbeat = now;
        bool reset_high = gpio_get(PIN_RESET);
#if !PICOTRON_RS232_ONLY
        uint32_t request = bridge_load(&bridge_uart.request);
        if (request != bridge_generation) {
            switch_bridge_uart(request, serial_owner_of(bridge_generation));
            bridge_generation = request;
            reset_was_high = reset_high;
            if (serial_owner_of(request) == SERIAL_CPC) {
                last_clock = 0;
                pio_interrupt_clear(pio0, 6);
            }
        }
        enum serial_owner owner = serial_owner_of(bridge_generation);
        if (owner != SERIAL_CPC) {
            service_bridge_uart(owner == SERIAL_CLIENT);
            service_console();
            continue;
        }
#endif
        if (pio_interrupt_get(pio0, 6)) {
            pio_interrupt_clear(pio0, 6); last_clock = now;
        }
        if (!reset_high && reset_was_high) {
            stop_bus(); protocol_reset(&serial); ++resets;
        }
        reset_was_high = reset_high;
        bool host_present = reset_high && last_clock && (uint32_t)(now - last_clock) < 10000;
        if (armed && (!wanted || fault || !host_present)) stop_bus();
        if (!armed && wanted && !fault && host_present && gpio_get(PIN_IORQ)) start_bus();
        if (armed) service_bus();
        /* This SRAM-only safety check also runs while core 0 programs one
           pre-erased flash page with interrupts masked. */
        uint32_t reason = safety_poll(&local_monitor, now, armed, !gpio_get(PIN_WAIT),
                                     !gpio_get(PIN_DISABLE), now);
        if (reason) latch_fault(reason);
        service_route();
        service_uart(now);
        service_console();
    }
}
static bool safety_tick(repeating_timer_t *timer) {
    (void)timer;
    static safety_state monitor;
    uint32_t now = time_us_32();
    /* Never block an interrupt on a stalled second core holding the lock. The
       watchdog remains the fallback during an interrupted arm/stop operation. */
    if (!spin_try_lock_unsafe(safety_lock)) return true;
    uint32_t reason = safety_poll(&monitor, now, armed, !gpio_get(PIN_WAIT),
                                  !gpio_get(PIN_DISABLE), heartbeat);
    if (reason) { force_safe(); wanted = false; if (!fault) fault = reason; }
    bool diagnostic_healthy = true;
#if !PICOTRON_RS232_ONLY
    diagnostic_healthy = !wifi_diag_busy || (int32_t)(wifi_diag_deadline - now) > 0;
#endif
    if (worker_ready && (uint32_t)(now - heartbeat) < 10000 && diagnostic_healthy) watchdog_update();
    spin_unlock_unsafe(safety_lock);
    return true;
}
static void safe_pins(void) {
    gpio_init_mask(DATA_MASK | (1u << PIN_DIR) | (1u << PIN_DISABLE) | (1u << PIN_WAIT));
    gpio_put(PIN_DISABLE, true); gpio_put(PIN_WAIT, true); gpio_put(PIN_DIR, false);
    gpio_set_dir(PIN_DISABLE, GPIO_OUT); gpio_set_dir(PIN_WAIT, GPIO_OUT);
    gpio_set_dir(PIN_DIR, GPIO_OUT);
    for (unsigned pin = PIN_DATA; pin <= PIN_READY; ++pin) gpio_disable_pulls(pin);
    gpio_disable_pulls(PIN_WAIT);
    for (unsigned pin = PIN_A0; pin <= PIN_READY; ++pin) gpio_init(pin);
    /* gpio_init re-enables default pulls on some SDK/platform variants. */
    for (unsigned pin = PIN_A0; pin <= PIN_READY; ++pin) gpio_disable_pulls(pin);
    gpio_init(PIN_TX); gpio_put(PIN_TX, true); gpio_set_dir(PIN_TX, GPIO_OUT);
    initial_actual_baud = uart_init(uart0, 115200);
    gpio_set_function(PIN_TX, GPIO_FUNC_UART); gpio_set_function(PIN_RX, GPIO_FUNC_UART);
    gpio_disable_pulls(PIN_RX);
    force_safe();
}
static bool startup_led(void) {
#if PICOTRON_RS232_ONLY
    gpio_init(PICO_DEFAULT_LED_PIN);
    gpio_set_dir(PICO_DEFAULT_LED_PIN, GPIO_OUT);
    for (unsigned i = 0; i < 3; ++i) {
        gpio_put(PICO_DEFAULT_LED_PIN, true);
        sleep_ms(200);
        gpio_put(PICO_DEFAULT_LED_PIN, false);
        sleep_ms(200);
    }
    return true;
#else
    /* Reserve PIO0 before CYW43 allocation. This LED check uses no station/AP;
       saved PerryNet credentials may start association afterwards. */
    if (cyw43_arch_init()) return false;
    bool ok = true;
    for (unsigned i = 0; i < 3 && ok; ++i) {
        ok = cyw43_gpio_set(&cyw43_state, CYW43_WL_GPIO_LED_PIN, true) == 0;
        if (!ok) break;
        sleep_ms(200);
        ok = cyw43_gpio_set(&cyw43_state, CYW43_WL_GPIO_LED_PIN, false) == 0;
        sleep_ms(200);
    }
    cyw43_arch_deinit();
    return ok;
#endif
}
static void setup_write(const char *text) {
    /* Prompts/ANSI updates have no newline. Bypass libc stream buffering. */
    stdio_put_string(text,-1,false,false);
}
static void setup_load(pn_settings *settings) {
    pn_settings_defaults(settings);(void)pn_settings_load(settings);
}
static uint8_t setup_save(const pn_settings *settings) {
    pn_settings proposed=*settings;
    /* The menu edits startup settings, not PerryNet's virtual UART state. */
    proposed.baud=pn_config.baud;
    uint8_t result=pn_settings_save(&proposed);
    if(result==PN_OK)pn_config=proposed;
    wipe_bytes(&proposed,sizeof proposed);
    return result;
}
#if !PICOTRON_RS232_ONLY
static uint8_t setup_join(const pn_settings *settings) {
    if(fault)return PN_IO_ERROR;
    bridge_retry_paused=false;
    return pn_net_join(settings->ssid,settings->password);
}
static bool setup_bridge(bool enable) {
    if (enable) {
        uint32_t saved = spin_lock_blocking(safety_lock);
        if (fault) { spin_unlock(safety_lock, saved); return false; }
        wanted = false;
        force_safe();
        spin_unlock(safety_lock, saved);
        bridge_retry_paused = false;
        tcp_serial_enable(pn_config.bridge_port, pn_config.serial_baud);
    } else tcp_serial_disable();
    return true;
}
#endif
static void setup_factory_reset(void) {
    uint32_t saved=spin_lock_blocking(safety_lock);
    wanted=false;
    force_safe();
    spin_unlock(safety_lock,saved);
    watchdog_hw->scratch[0]=FACTORY_RESET_MAGIC;
    watchdog_reboot(0,0,0);
    for(;;)tight_loop_contents();
}
static void setup_status(sysinst_status *s) {
    memset(s,0,sizeof *s);
    s->reset_notice=factory_reset_notice;
#if !PICOTRON_RS232_ONLY
    uint8_t net[28];pn_net_status(net);
    s->radio=wifi_diag_radio();s->connected=net[1]!=0;s->link=wifi_diag_link();
    memcpy(s->ssid,wifi_diag_ssid(),strlen(wifi_diag_ssid())+1);
    s->rssi=(int32_t)pn_u32(net+2);
    memcpy(s->ip,net+6,4);memcpy(s->gateway,net+10,4);memcpy(s->mask,net+14,4);
    memcpy(s->dns,net+18,4);memcpy(s->mac,net+22,6);
    if(s->connected)s->bssid_valid=cyw43_wifi_get_bssid(&cyw43_state,s->bssid)==0;
    s->bridge=bridge_status;
    s->rx_dropped=bridge_load(&bridge_uart.rx_dropped);
    s->uart_errors=bridge_load(&bridge_uart.uart_errors);
#endif
    s->armed=armed;s->wanted=wanted;s->fault=fault;s->wifi=(bridge_load(&network.request)&1)!=0;
    s->baud=bridge_load(&live_baud);s->actual_baud=bridge_load(&live_actual_baud);
    s->pending_baud=bridge_load(&live_pending_baud);
}
static const sysinst_ops setup_ops={
    .write=setup_write, .load=setup_load, .save=setup_save, .status=setup_status,
    .factory_reset=setup_factory_reset,
#if !PICOTRON_RS232_ONLY
    .join=setup_join, .set_bridge=setup_bridge,
#endif
};
int main(void) {
    safe_pins();
    if (clock_get_hz(clk_sys) != 125000000u) panic("PICOTRON/232/W requires 125 MHz sysclk");
    watchdog_boot = watchdog_caused_reboot();
    bool factory_reset=(watchdog_hw->reason & WATCHDOG_REASON_FORCE_BITS) &&
                       watchdog_hw->scratch[0]==FACTORY_RESET_MAGIC;
    watchdog_hw->scratch[0]=0;
    safety_lock = spin_lock_instance((uint)spin_lock_claim_unused(true));
    pio_claim_sm_mask(pio0, 15); /* CYW43 startup must use PIO1 */
    pio_add_program_at_offset(pio0, &cpc_bus_program, 0);
    uint clock_offset = pio_add_program(pio0, &cpc_clock_program);
    pio_sm_config clock_cfg = cpc_clock_program_get_default_config(clock_offset);
    pio_sm_init(pio0, 2, clock_offset, &clock_cfg);
    pio_interrupt_clear(pio0, 6);
    pio_sm_set_enabled(pio0, 2, true);
    pio_gpio_init(pio0, PIN_DISABLE); pio_gpio_init(pio0, PIN_WAIT);
    stdio_init_all();
    watchdog_enable(8000, false); /* also bound a stuck wireless/LED initialization */
    bool store_ok=pn_store_init(factory_reset);
    if(factory_reset)factory_reset_notice=store_ok?"Factory defaults restored at startup.":
        "Factory reset incomplete. Check saved settings and retry D in setup.";
    setup_load(&pn_config);
    initial_baud=pn_config.serial_baud;
#if !PICOTRON_RS232_ONLY
    initial_wifi=pn_config.startup_mode==START_PERRYNET;
    if (pn_config.startup_mode==START_BRIDGE) tcp_serial_enable(pn_config.bridge_port, initial_baud);
#endif
    initial_actual_baud=uart_set_baudrate(uart0,initial_baud);
    multicore_launch_core1(worker);
    while (!worker_ready) tight_loop_contents();
    led_ok = startup_led();
    if (!led_ok) fault = FAULT_LED;
    watchdog_enable(100, false);
    static repeating_timer_t timer;
    /* Dedicated high-priority alarm pool, separate from USB's default pool. */
    alarm_pool_t *pool = alarm_pool_create_with_unused_hardware_alarm(1);
    irq_set_priority(TIMER_IRQ_0 + alarm_pool_hardware_alarm_num(pool), 0);
    if (!alarm_pool_add_repeating_timer_us(pool, -100, safety_tick, NULL, &timer)) panic("safety timer");
    pn_init(&network);
    bool auto_arm = REV_D_AUTOSTART && !watchdog_boot && led_ok;
#if !PICOTRON_RS232_ONLY
    auto_arm = auto_arm && !bridge_status.enabled;
    if (!led_ok && bridge_status.enabled) tcp_serial_disable();
#endif
    wanted = auto_arm;
    puts("\r\nPICOTRON/232/W " REV_D_VERSION " experimental; type help. Three onboard flashes = startup complete.");
    char line[sizeof mailbox.line]; size_t used = 0; bool overflow = false, submitted = false;
    while (true) {
#if !PICOTRON_RS232_ONLY
        wifi_diag_quiet(setup_ui.active);
        wifi_diag_poll();
#endif
        pn_poll();
#if !PICOTRON_RS232_ONLY
        pn_bridge_poll(!bridge_retry_paused && !fault);
#endif
        if (submitted && !mailbox.pending) {
            __dmb(); puts(mailbox.result); submitted = false;
        }
        if (setup_ui.active) {
            if (!stdio_usb_connected()) sysinst_close(&setup_ui);
            else sysinst_poll(&setup_ui,to_ms_since_boot(get_absolute_time()));
        }
        int c = getchar_timeout_us(0);
        if (c == PICO_ERROR_TIMEOUT) { sleep_us(100); continue; }
        if (setup_ui.active) {sysinst_input(&setup_ui,c);continue;}
        if (c == '\r' || c == '\n') {
            if (!used && !overflow) continue;
            line[used] = 0; used = 0;
            if (overflow) { overflow = false; wipe_bytes(line, sizeof line); puts("Line too long"); continue; }
            if (!strcmp(line, "help")) {
#if PICOTRON_RS232_ONLY
                puts("RP2040 Pico: RS232 only. CPC ports FBD0/FBD1.\r\n"
                     "help | sysinst | sysinst status | status | mode [rs232] | arm | disarm | "
                     "baud N | tx 00 55 AA FF | rx | clear | reset | bootsel");
#else
                puts("help | sysinst | status | mode [rs232|wifi] | arm | disarm | baud N | tx 00 55 AA FF | rx | clear | reset | bootsel\r\n"
                     "wifi scan | wifi status | wifi join \"SSID\" \"PASSWORD\" | wifi join-open \"SSID\" | wifi off\r\n"
                     "arm enables experimental CPC bus when clock/reset permit; disarm is immediate.\r\n"
                     "rx consumes up to 128 stream bytes. mode wifi selects PerryNet v1 on CPC ports FBD0/FBD1.\r\n"
                     "USB join is RAM-only; sysinst or PerryNet SETTINGS_SAVE persists credentials. Scan needs disarm and wifi off.\r\n"
                     "sysinst: ANSI 80x24 setup; turn local echo OFF before entering passwords.\r\n"
                     "sysinst status: live configuration, connected AP, IP/gateway/DNS; read-only.");
#endif
            } else if (!strcmp(line, "sysinst") || !strcmp(line, "sysinst status")) {
                bool show_status=!strcmp(line,"sysinst status");
                wipe_bytes(line,sizeof line);
                if (submitted) puts("Busy; retry command");
                else {
                    sysinst_open(&setup_ui,&setup_ops);
                    if(show_status)sysinst_show_status(&setup_ui);
                }
            } else if (!strncmp(line, "wifi", 4)) {
#if PICOTRON_RS232_ONLY
                puts("Wi-Fi unavailable on the RS232-only Pico");
#else
                if (submitted) { wipe_bytes(line, sizeof line); puts("Busy; retry command"); continue; }
                uint32_t saved = spin_lock_blocking(safety_lock);
                bool allowed = !armed && !wanted && !fault;
                bool healthy = !fault;
                spin_unlock(safety_lock, saved);
                if (!strcmp(line, "wifi off")) bridge_retry_paused = true;
                wifi_diag_command(line, allowed, healthy);
#endif
                wipe_bytes(line, sizeof line);
            } else if (!strcmp(line, "arm") || !strcmp(line, "disarm") || !strcmp(line, "bootsel")) {
                bool arm = !strcmp(line, "arm");
#if !PICOTRON_RS232_ONLY
                if (arm && (bridge_status.enabled ||
                            serial_owner_of(bridge_load(&bridge_uart.acknowledge)) != SERIAL_CPC)) {
                    puts("Disable the TCP bridge in sysinst before arming the CPC bus"); continue;
                }
#endif
                uint32_t saved = spin_lock_blocking(safety_lock);
                force_safe(); wanted = false;
                if (arm) { fault = 0; } /* explicit request only; no automatic fault retry */
                spin_unlock(safety_lock, saved);
                /* Stop completion is required before a new arm request. */
                uint32_t deadline = time_us_32() + 20000;
                while (armed && (int32_t)(time_us_32() - deadline) < 0) tight_loop_contents();
                if (!strcmp(line, "bootsel")) reset_usb_boot(0, 0);
                if (armed) puts("Disarm timed out; watchdog recovery pending");
                else { wanted = arm; puts(arm ? "Arm requested; waiting for CPC clock/reset" : "Bus disabled"); }
            } else if (submitted) puts("Busy; retry command");
            else {
                strcpy(mailbox.line, line); __dmb(); mailbox.pending = 1; submitted = true;
            }
        } else if (c == 8 || c == 127) { if (used) --used; }
        else if (c >= 32 && c < 127) {
            if (used + 1 < sizeof line) line[used++] = (char)c;
            else overflow = true;
        }
    }
}
