#include <stdio.h>

int main() {
    long x, y, z;
    scanf("%ld %ld %ld", &x, &y, &z);
    x -= z;
    printf("%ld\n", x/(y+z));
}
