#pragma once
/* Explicit bench profile for a current-limited active-low LED on PC13.
 * Flashing a pattern reports the power-on sample. UART queries are independent.
 */
#include "board.h"

#define LED_REG(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
#define APB2_ENABLE LED_REG(0x40021018u)
#define GPIOC_CRH   LED_REG(0x40011004u)
#define GPIOC_BSRR  LED_REG(0x40011010u)
#define LED_PIN     (1u << 13)
#define SYST_CTRL   LED_REG(0xe000e010u)
#define SYST_LOAD   LED_REG(0xe000e014u)
#define SYST_VAL    LED_REG(0xe000e018u)

static void led_begin(void) {
    APB2_ENABLE |= 1u << 4;
    (void)APB2_ENABLE;
    GPIOC_BSRR = LED_PIN; /* release before selecting open-drain, 2 MHz */
    GPIOC_CRH = (GPIOC_CRH & ~(15u << 20)) | (6u << 20);
    SYST_LOAD = 8000u - 1u; /* reset HSI 8 MHz, poll COUNTFLAG every millisecond */
    SYST_VAL = 0;
    SYST_CTRL = 5u;
}

static void led_tick(void) {
    static unsigned settle_ms = 400;
    static unsigned pulses = 1;
    static unsigned phase;
    if (!(SYST_CTRL & (1u << 16))) return;
    if (settle_ms) {
        if (--settle_ms) return;
#ifdef BENCH_ADDRESS
        int reply = i2c_probe(BENCH_ADDRESS);
        pulses = reply == 1 ? 2u : 3u;
        if (reply == 1) uart_write("BOOT ACK\r\n");
        else if (reply == 0) uart_write("BOOT NACK\r\n");
        else uart_write("BOOT BUS ERROR\r\n");
#endif
    }
    /* 180 ms on, 220 ms off, then a longer gap at the end of the group. */
    if (phase < pulses * 400u) {
        unsigned within = phase % 400u;
        if (within == 0) GPIOC_BSRR = LED_PIN << 16;
        if (within == 180u) GPIOC_BSRR = LED_PIN;
    }
    if (++phase == 2400u) phase = 0;
}
