#include "board.h"
#include "profile.h"
#ifdef OLED_SSD1306
#include "oled.h"
#endif
#ifdef BENCH_PC13
#include "bench_led.h"
#endif

static int hex_digit(int c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

void app_main(void) {
#ifdef BENCH_PC13
    led_begin();
#endif
    uart_write("F103 READY 115200; ? or Pxx\r\n");
#ifdef OLED_SSD1306
    oled_begin();
#endif
    unsigned digits = 0, address = 0;
    for (;;) {
#ifdef BENCH_PC13
        led_tick();
#endif
#ifdef OLED_SSD1306
        oled_tick();
#endif
        int c = uart_read();
        if (c == -1) continue;
        if (c == 'P' || c == 'p') {
            digits = 2;
            address = 0;
        } else if (digits) {
            int nibble = hex_digit(c);
            if (nibble < 0) {
                digits = 0;
                uart_write("BAD ADDRESS\r\n");
                continue;
            }
            address = address * 16u + (unsigned)nibble;
            if (--digits == 0) {
                int result = i2c_probe((uint8_t)address);
                uart_write(result == 1 ? "ACK\r\n" : result == 0 ? "NACK\r\n" :
                           result == -2 ? "BAD ADDRESS\r\n" : "BUS ERROR\r\n");
            }
        } else if (c == '?') {
            uart_write("F103 READY\r\n");
        }
    }
}
