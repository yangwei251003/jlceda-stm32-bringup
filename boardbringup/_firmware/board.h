#pragma once
#include <stdint.h>

void board_init(void);
void uart_receive_irq(void);
int uart_read(void);
int uart_write(const char *message);
int i2c_probe(uint8_t address);
