#include <stdio.h>

int h, a;

int main() {
    scanf("%d%d", &h, &a);
    printf("%d\n", (h + a - 1) / a);
}   