// ARM64 arithmetic only, synthetic input. No system or display interfaces.
#include <stdio.h>
#include <stdint.h>

int main(void) {
    unsigned differences = 0;
    for (int i = -4096; i < 4096; ++i) {
        int32_t x = i, t;
        __asm__("lsr %w1, %w0, #12\n"
                "and %w0, %w0, #0xfff\n"
                "bfi %w0, %w1, #14, #1\n"
                "sbfx %w0, %w0, #0, #15\n"
                : "+r"(x), "=&r"(t));
        if (x != (i < 0 ? i-12288 : i)) return 1;
        differences += x != i;
    }
    printf("8192 inputs, %u differ from conventional signed 13-bit\n", differences);
    return differences != 4096;
}
