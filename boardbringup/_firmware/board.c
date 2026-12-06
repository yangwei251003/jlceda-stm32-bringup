/* STM32F103x8 register definitions per RM0008. Start on reset HSI, 8 MHz. */
#include "board.h"
#include "board_config.h"

#define REG32(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define RCC 0x40021000u
#define MAPR REG32(0x40010004u)
#define I2C 0x40005400u
#define DMA 0x40020000u
#define DMA_CH (DMA + 8u + 20u * (UART_DMA_TX - 1u))
#define TIMEOUT 80000u

static volatile uint8_t rx_queue[16];
static volatile unsigned rx_head, rx_tail;

static void gpio_config(uint32_t gpio, unsigned pin, unsigned mode) {
    unsigned shift = (pin % 8u) * 4u;
    uint32_t reg = gpio + (pin / 8u) * 4u;
    REG32(reg) = (REG32(reg) & ~(15u << shift)) | (mode << shift);
}

void board_init(void) {
    REG32(RCC + 0x14) |= 1u; /* DMA1 */
    REG32(RCC + 0x18) |= (1u | (1u << 2) | (1u << 3) | UART_APB2_ENABLE);
    REG32(RCC + 0x1c) |= ((1u << 21) | UART_APB1_ENABLE);
    (void)REG32(RCC + 0x1c);
    /* Sole owner at reset. SWJ_CFG = 000 keeps JTAG and SWD available. */
    MAPR = BOARD_MAPR;
    gpio_config(0x40010c00u, I2C_SCL_PIN, 14u);
    gpio_config(0x40010c00u, I2C_SDA_PIN, 14u);
    gpio_config(UART_GPIO, UART_TX_PIN, 10u);
    gpio_config(UART_GPIO, UART_RX_PIN, 4u);

    REG32(I2C + 4u) = 8u;       /* CR2.FREQ = APB1 MHz */
    REG32(I2C + 8u) = 1u << 14; /* OAR1 required bit */
    REG32(I2C + 0x1cu) = 40u;   /* standard mode, 100 kHz */
    REG32(I2C + 0x20u) = 9u;
    REG32(I2C) = 1u;

    REG32(UART_BASE + 8u) = (8000000u + 115200u / 2u) / 115200u;
    REG32(UART_BASE + 0x14u) = 1u << 7; /* CR3.DMAT */
    REG32(DMA_CH) = (1u << 7) | (1u << 4); /* memory increment, mem to peripheral */
    REG32(DMA_CH + 8u) = UART_BASE + 4u;
    REG32(UART_BASE + 0x0cu) = (1u << 13) | (1u << 5) | (1u << 3) | (1u << 2);
    REG32(0xe000e100u + 4u * (UART_IRQ / 32u)) = 1u << (UART_IRQ % 32u);
}

void uart_receive_irq(void) {
    uint32_t status = REG32(UART_BASE);
    if (status & ((1u << 5) | 15u)) {
        uint8_t byte = (uint8_t)REG32(UART_BASE + 4u);
        unsigned next = (rx_head + 1u) & 15u;
        if ((status & 15u) == 0 && next != rx_tail) {
            rx_queue[rx_head] = byte;
            rx_head = next;
        }
    }
}

int uart_read(void) {
    if (rx_head == rx_tail) return -1;
    uint8_t byte = rx_queue[rx_tail];
    rx_tail = (rx_tail + 1u) & 15u;
    return byte;
}

int uart_write(const char *message) {
    unsigned count = 0;
    while (message[count] && count < 65535u) ++count;
    if (!count) return 0;
    unsigned shift = 4u * (UART_DMA_TX - 1u);
    REG32(DMA + 4u) = 15u << shift;
    REG32(DMA_CH + 4u) = count;
    REG32(DMA_CH + 12u) = (uint32_t)(uintptr_t)message;
    REG32(DMA_CH) |= 1u;
    unsigned wait = TIMEOUT;
    while (!(REG32(DMA) & (10u << shift)) && --wait) {}
    int ok = (REG32(DMA) & (2u << shift)) != 0;
    REG32(DMA_CH) &= ~1u;
    return ok ? 0 : -1;
}

int i2c_probe(uint8_t address) {
    if (address < 8u || address > 0x77u) return -2;
    unsigned wait = TIMEOUT;
    while ((REG32(I2C + 0x18u) & 2u) && --wait) {}
    if (!wait) return -1;
    REG32(I2C) |= 1u << 8; /* START */
    wait = TIMEOUT;
    while (!(REG32(I2C + 0x14u) & 1u) && --wait) {}
    if (!wait) {
        REG32(I2C) |= 1u << 9;
        return -1;
    }
    REG32(I2C + 0x10u) = (uint32_t)address << 1;
    uint32_t sr = 0u;
    wait = TIMEOUT;
    do {
        sr = REG32(I2C + 0x14u);
    } while (!(sr & ((1u << 1) | 0x0f00u)) && --wait);
    if (sr & (1u << 1)) (void)REG32(I2C + 0x18u); /* clear ADDR */
    REG32(I2C) |= 1u << 9; /* STOP */
    if (sr & 0x0f00u) REG32(I2C + 0x14u) = ~(sr & 0x0f00u);
    if (sr & ((1u << 8) | (1u << 9) | (1u << 11))) return -1;
    if (sr & (1u << 1)) return 1;
    return (sr & (1u << 10)) ? 0 : -1;
}
