#include "board.h"
#include "board_config.h"
#include <stdint.h>

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
extern void app_main(void);

static void trap(void) { for (;;) {} }
void Reset_Handler(void) {
    uint32_t *in = &_sidata;
    for (uint32_t *out = &_sdata; out < &_edata; ++out) *out = *in++;
    for (uint32_t *out = &_sbss; out < &_ebss; ++out) *out = 0;
    board_init();
    app_main();
    trap();
}

__attribute__((section(".isr_vector"), used))
const uintptr_t vectors[16 + 60] = {
    [0] = (uintptr_t)&_estack, [1] = (uintptr_t)Reset_Handler,
    [2] = (uintptr_t)trap, [3] = (uintptr_t)trap,
    [4] = (uintptr_t)trap, [5] = (uintptr_t)trap, [6] = (uintptr_t)trap,
    [16 + UART_IRQ] = (uintptr_t)uart_receive_irq
};
