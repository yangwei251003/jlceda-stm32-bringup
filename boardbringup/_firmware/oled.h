#pragma once
/* Opt-in SSD1306, 128x64, 7-bit address. HSI and I2C1 configured by board_init. */
#include "board_config.h"
#define OLED_REG(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define BUS_CR1 OLED_REG(0x40005400u)
#define BUS_DR  OLED_REG(0x40005410u)
#define BUS_SR1 OLED_REG(0x40005414u)
#define BUS_SR2 OLED_REG(0x40005418u)
#define TICK_VAL OLED_REG(0xe000e018u)

/* SWD can inspect these without a serial adapter. Frames count finished writes. */
volatile struct {
    uint32_t frames, failures, elapsed_ms, last_sr1, stage;
} oled_status;
static uint8_t pixels[8][128], sent[8][128];

static int wait_event(unsigned mask) {
    for (unsigned n = 0; n < 20000; ++n) {
        unsigned s = BUS_SR1;
        if (s & 0x0f00u) return 0;
        if (s & mask) return 1;
    }
    return 0;
}

#define SCL (1u << I2C_SCL_PIN)
#define SDA (1u << I2C_SDA_PIN)
#define PB_CFG OLED_REG(0x40010c00u + 4u * (I2C_SCL_PIN / 8u))
#define PB_IN OLED_REG(0x40010c08u)
#define PB_SET OLED_REG(0x40010c10u)
#define PB_CLR OLED_REG(0x40010c14u)
static void gap(void) {
    uint32_t then = TICK_VAL;
    while (((then - TICK_VAL) & 0xffffffu) < 80u) {}
}

/* Dedicated, single-master display only. Release a target stuck mid-byte
 * per UM10204 section 3.1.16. Never drive either line high. */
static void release_bus(void) {
    unsigned shift = 4u * (I2C_SCL_PIN % 8u);
    uint32_t config = PB_CFG;
    BUS_CR1 = 0;
    PB_SET = SCL | SDA;
    PB_CFG = (config & ~(0xffu << shift)) | (0x66u << shift);
    gap();
    for (unsigned n=0; n<9 && !(PB_IN & SDA) && (PB_IN & SCL); ++n) {
        PB_CLR = SCL;
        gap();
        PB_SET = SCL;
        gap();
    }
    if (PB_IN & SCL) {
        PB_CLR = SCL;
        gap();
        PB_CLR = SDA;
        gap();
        PB_SET = SCL;
        gap();
        PB_SET = SDA;
        gap();
    }
    PB_CFG = config;
}

/* Bound the STOP wait. Leave both lines idle before requesting START again.
 * Recover the peripheral after a timeout or misplaced STOP (ES096 2.8.4).
 * 8 MHz PCLK1 / (2 * 80) = 50 kHz for this display profile (ES096 2.8.5). */
static void bus_reset(void) {
    BUS_CR1 = 1u << 15;
    BUS_CR1 = 0;
    OLED_REG(0x40005404u) = 8;
    OLED_REG(0x40005408u) = 1u << 14;
    OLED_REG(0x4000541cu) = 80;
    OLED_REG(0x40005420u) = 9;
    BUS_CR1 = 1;
}

static int stopped(void) {
    unsigned wait = 20000;
    while (((BUS_CR1 & 0x300u) || (BUS_SR2 & 2u)) && --wait) {}
    if (!wait) return 0;
    gap();
    return 1;
}

static int packet(unsigned control, const uint8_t *bytes, unsigned count) {
    unsigned wait = 20000;
    while ((BUS_SR2 & 2u) && --wait) {}
    if (!wait) goto failed;
    BUS_CR1 = 0x101u;
    if (!wait_event(1u)) goto failed;          /* SB */
    BUS_DR = OLED_SSD1306 << 1;
    if (!wait_event(2u)) goto failed;          /* ADDR */
    (void)BUS_SR2;
    BUS_DR = control;
    for (unsigned i = 0; i < count; ++i) {
        if (!wait_event(0x80u)) goto failed;  /* TxE */
        BUS_DR = bytes[i];
    }
    if (!wait_event(4u)) goto failed;          /* BTF on final byte */
    BUS_CR1 = 0x201u;
    if (!stopped()) goto failed;
    return 1;
failed:
    oled_status.last_sr1 = BUS_SR1;
    if (BUS_SR2 & 1u) {
        BUS_CR1 = 0x201u;
        (void)stopped();
    }
    release_bus();
    bus_reset();
    return 0;
}

static int display(unsigned first) {
    /* Page addressing. Keep the panel off until all eight pages are written. */
    static const uint8_t init[] = {
        0xae,0xd5,0x80,0xa8,0x3f,0xd3,0,0x40,0x8d,0x14,0x20,2,
        0xa1,0xc8,0xda,0x12,0x81,0x65,0xd9,0xf1,0xdb,0x20,0xa4,0xa6,0x2e
    };
    static const uint8_t on[] = {0xaf};
    oled_status.stage = 1;
    if (first && !packet(0, init, sizeof init)) return 0;
    for (unsigned i = 0; i < 8; ++i) {
        unsigned x = 0, end = 128;
        if (!first) {
            while (x < end && pixels[i][x] == sent[i][x]) ++x;
            if (x == end) continue;
            while (pixels[i][end-1] == sent[i][end-1]) --end;
        }
        uint8_t page[] = {(uint8_t)(0xb0u + i),x & 15u,0x10u | (x >> 4)};
        oled_status.stage = 2 + i;
        if (!packet(0, page, sizeof page) || !packet(0x40, &pixels[i][x], end-x)) return 0;
        for (; x < end; ++x) sent[i][x] = pixels[i][x];
    }
    oled_status.stage = 10;
    if (first && !packet(0, on, sizeof on)) return 0;
    oled_status.stage = 0;
    return 1;
}

static void box(unsigned x, unsigned y, unsigned w, unsigned h, int light) {
    for (unsigned j = y; j < y + h && j < 64; ++j) {
        uint8_t mask = 1u << (j % 8);
        for (unsigned i = x; i < x + w && i < 128; ++i) {
            if (light) pixels[j / 8][i] |= mask;
            else pixels[j / 8][i] &= ~mask;
        }
    }
}

static void label(unsigned x, unsigned y, const char *s, unsigned scale) {
    static const uint8_t glyph[][5] = {
        {62,81,73,69,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},
        {24,20,18,127,16},{39,69,69,69,57},{60,74,73,73,48},{1,113,9,5,3},
        {54,73,73,73,54},{6,73,73,41,30},{0,54,54,0,0},
        ['A'-'0']={126,9,9,9,126}, ['B'-'0']={127,73,73,73,54},
        ['C'-'0']={62,65,65,65,34}, ['D'-'0']={127,65,65,34,28},
        ['E'-'0']={127,73,73,73,65}, ['F'-'0']={127,9,9,9,1},
        ['J'-'0']={32,64,65,63,1}, ['L'-'0']={127,64,64,64,64},
        ['O'-'0']={62,65,65,65,62}, ['P'-'0']={127,9,9,9,6},
        ['X'-'0']={99,20,8,20,99}
    };
    for (; *s; ++s, x += 6 * scale) {
        unsigned index = (unsigned)(*s - '0');
        if (index >= sizeof glyph / sizeof glyph[0]) continue;
        for (unsigned i = 0; i < 5; ++i)
            for (unsigned j = 0; j < 7; ++j)
                if (glyph[index][i] & (1u << j))
                    box(x+i*scale, y+j*scale, scale, scale, 1);
    }
}

static void draw(unsigned ms) {
    static const uint8_t bob[] = {0,1,2,3,3,2,1,0};
    unsigned step = ms / 160, y = 20 + bob[step % 8];
    unsigned sec = ms / 1000, min = sec / 60;
    char timer[] = {'0'+min/10%10,'0'+min%10,':','0'+sec%60/10,'0'+sec%10,0};
    char pins[] = {'P','B','0'+I2C_SCL_PIN,' ','P','B','0'+I2C_SDA_PIN,0};
    box(0,0,128,64,0);
    label(4,2,"JLCEDA",1);
    label(100,2,"F103",1);
    box(4,11,120,1,1);
    for (unsigned i=0; i<4; ++i) box(47+i*4,7-i*2,2,2+i*2,1);

    /* A hovering robot with a blinking face and a little antenna. */
    box(24,y-4,2,5,1);
    box(22,y-6,6,4,1);
    box(8,y,34,24,1);
    box(5,y+3,40,18,1);
    box(2,y+7,2,10,1);
    box(46,y+7,2,10,1);
    box(10,y+4,30,16,0);
    unsigned h = step % 19 ? 6 : 1;
    unsigned gaze = step % 32 < 16 ? 0 : 2;
    box(14+gaze,y+8,4,h,1);
    box(30+gaze,y+8,4,h,1);
    box(22,y+15,6,1,1);
    box(21,y+14,1,1,1);
    box(28,y+14,1,1,1);
    box(15,y+24,6,3,1);
    box(29,y+24,6,3,1);

    label(61,16,"CODEX",2);
    label(61,35,timer,2);
    box(4,52,120,1,1);
    label(4,56,pins,1);
    label(53,56, OLED_SSD1306 == 0x3c ? "3C" : "3D",1);
    for (unsigned i=0; i<10; ++i) box(75+i*5,57,3,i <= step%10 ? 5 : 1,1);
}

/* Poll a free-running 24-bit downcounter. Count I2C transfer time too. */
static uint32_t last_tick, sub_ms, due;
static void oled_begin(void) {
    OLED_REG(0xe000e014u) = 0xffffffu;
    TICK_VAL = 0;
    OLED_REG(0xe000e010u) = 5;
    last_tick = TICK_VAL;
    bus_reset();
    due = 400;
}

static void oled_tick(void) {
    static int initialized;
    uint32_t tick = TICK_VAL;
    sub_ms += (last_tick - tick) & 0xffffffu;
    last_tick = tick;
    if (sub_ms < 8000u) return;
    oled_status.elapsed_ms += sub_ms / 8000u;
    sub_ms %= 8000u;
    uint32_t now = oled_status.elapsed_ms;
    if ((int32_t)(now - due) < 0) return;
    draw(now);
    initialized = display(!initialized);
    if (initialized) ++oled_status.frames;
    else ++oled_status.failures;
    due = now + (initialized ? 160u : 500u);
}
